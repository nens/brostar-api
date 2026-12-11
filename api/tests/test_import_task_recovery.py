from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.utils import timezone
from requests import Response
from requests.exceptions import HTTPError

from api import models as api_models
from api.bro_import import config, object_import
from api.tasks import (
    _acquire_import_task_lock,
    _refresh_import_task_status,
    _release_import_task_lock,
    _retry_after_seconds,
    import_task_item_task,
    recover_bulk_import_tasks,
)


def test_retry_after_seconds_uses_server_value():
    response = Mock(headers={"Retry-After": "120"})

    assert _retry_after_seconds(response) == 120


def test_retry_after_seconds_uses_fallback_for_invalid_header(monkeypatch):
    monkeypatch.setattr("api.tasks.random.uniform", lambda _minimum, _maximum: 2.0)
    response = Mock(headers={"Retry-After": "invalid"})

    assert _retry_after_seconds(response) == 7.0


def test_gld_bulk_import_defers_rate_limit_without_sleeping(monkeypatch):
    importer = object_import.GLDObjectImporter("GLD000000000001", None)
    importer.defer_rate_limits = True
    response = Response()
    response.status_code = 429
    response.headers["Retry-After"] = "120"
    importer.s.get = Mock(return_value=response)
    sleep = Mock()
    monkeypatch.setattr(object_import.time, "sleep", sleep)

    with pytest.raises(HTTPError):
        importer._observation_summary()

    sleep.assert_not_called()


@pytest.mark.django_db
def test_recovery_dispatches_stale_and_due_items_but_not_future_items(
    organisation, monkeypatch
):
    dispatch_item = Mock()
    monkeypatch.setattr("api.tasks.import_task_item_task.delay", dispatch_item)
    import_task = api_models.ImportTask.objects.create(
        data_owner=organisation,
        bro_domain="GMN",
        kvk_number=organisation.kvk_number,
        status="PROCESSING",
    )
    stale = api_models.ImportTaskItem.objects.create(
        import_task=import_task, bro_id="GMN000000000001", status="PROCESSING"
    )
    due = api_models.ImportTaskItem.objects.create(
        import_task=import_task, bro_id="GMN000000000002", status="PENDING"
    )
    future = api_models.ImportTaskItem.objects.create(
        import_task=import_task,
        bro_id="GMN000000000003",
        status="PENDING",
        next_attempt_at=timezone.now() + timedelta(hours=1),
    )
    api_models.ImportTaskItem.objects.filter(uuid=stale.uuid).update(
        updated=timezone.now() - timedelta(hours=2)
    )

    result = recover_bulk_import_tasks.run()

    stale.refresh_from_db()
    assert stale.status == "PENDING"
    assert stale.force_import
    assert result["recovered_stale_items"] == 1
    dispatched_ids = {call.args[0] for call in dispatch_item.call_args_list}
    assert dispatched_ids == {str(stale.uuid), str(due.uuid)}
    assert str(future.uuid) not in dispatched_ids


@pytest.mark.django_db
def test_rate_limited_import_is_deferred_and_domain_cooldown_is_saved(
    organisation, monkeypatch
):
    import_task = api_models.ImportTask.objects.create(
        data_owner=organisation,
        bro_domain="GMN",
        kvk_number=organisation.kvk_number,
        status="PROCESSING",
    )
    item = api_models.ImportTaskItem.objects.create(
        import_task=import_task, bro_id="GMN000000000001"
    )
    response = Mock(status_code=429, headers={"Retry-After": "120"})
    rate_limit_error = HTTPError("Too many requests", response=response)

    class RateLimitedImporter:
        def __init__(self, bro_id, data_owner):
            self.bro_id = bro_id

        def run(self, force=False):
            raise rate_limit_error

    monkeypatch.setitem(config.object_importer_mapping, "GMN", RateLimitedImporter)
    schedule_retry = Mock()
    monkeypatch.setattr("api.tasks.import_task_item_task.apply_async", schedule_retry)

    import_task_item_task.apply(
        args=[str(item.uuid)], task_id="celery-import-task", throw=True
    )

    item.refresh_from_db()
    cooldown = api_models.ImportDomainCooldown.objects.get(bro_domain="GMN")
    assert item.status == "PENDING"
    assert item.force_import
    assert item.attempt_count == 1
    assert item.next_attempt_at is not None
    assert item.next_attempt_at == cooldown.retry_after_until
    schedule_retry.assert_called_once()


@pytest.mark.django_db
def test_imports_for_same_kvk_and_domain_are_serialized(organisation, monkeypatch):
    dispatch_next = Mock()
    monkeypatch.setattr(
        "api.tasks.fetch_bro_ids_and_dispatch_task.delay", dispatch_next
    )
    first = api_models.ImportTask.objects.create(
        data_owner=organisation,
        bro_domain="GMN",
        kvk_number=organisation.kvk_number,
        status="PENDING",
    )
    second = api_models.ImportTask.objects.create(
        data_owner=organisation,
        bro_domain="GMN",
        kvk_number=organisation.kvk_number,
        status="PENDING",
    )

    assert _acquire_import_task_lock(str(first.uuid))
    assert not _acquire_import_task_lock(str(second.uuid))

    first.status = "COMPLETED"
    first.save(update_fields=["status"])
    _release_import_task_lock(str(first.uuid))

    lock = api_models.ImportTaskDomainLock.objects.get(
        kvk_number=organisation.kvk_number, bro_domain="GMN"
    )
    assert lock.active_import_task_id == second.uuid
    dispatch_next.assert_called_once_with(str(second.uuid))


@pytest.mark.django_db
def test_parent_import_completes_after_partial_success(organisation):
    import_task = api_models.ImportTask.objects.create(
        data_owner=organisation,
        bro_domain="GMN",
        kvk_number=organisation.kvk_number,
        status="PROCESSING",
    )
    api_models.ImportTaskItem.objects.create(
        import_task=import_task, bro_id="GMN000000000001", status="COMPLETED"
    )
    api_models.ImportTaskItem.objects.create(
        import_task=import_task,
        bro_id="GMN000000000002",
        status="FAILED",
        log="Import failed",
    )

    _refresh_import_task_status(str(import_task.uuid))

    import_task.refresh_from_db()
    assert import_task.status == "COMPLETED"
    assert import_task.progress == 100
