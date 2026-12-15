from datetime import timedelta
from unittest.mock import Mock

import pytest
from celery.exceptions import MaxRetriesExceededError, Retry
from django.utils import timezone
from requests import Response
from requests.exceptions import HTTPError

from api import models as api_models
from api.bro_import import config, object_import
from api.tasks import (
    _retry_after_seconds,
    continue_import_task,
    fetch_bro_ids_and_dispatch_task,
    import_bro_id_task,
    recover_bulk_import_tasks,
)
from api.tests import fixtures

organisation = fixtures.organisation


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


@pytest.fixture
def import_task(organisation):
    return api_models.ImportTask.objects.create(
        data_owner=organisation,
        bro_domain="GMN",
        kvk_number=organisation.kvk_number,
        status="PROCESSING",
    )


@pytest.fixture
def importer(monkeypatch):
    importer = Mock()

    def importer_class(bro_id, data_owner):
        importer.bro_id = bro_id
        return importer

    monkeypatch.setitem(config.object_importer_mapping, "GMN", importer_class)
    return importer


@pytest.mark.django_db
def test_recovery_resets_only_stalled_imports_and_dispatches_pending(
    import_task, organisation, monkeypatch
):
    dispatch = Mock()
    monkeypatch.setattr("api.tasks.fetch_bro_ids_and_dispatch_task.delay", dispatch)
    fresh = api_models.ImportTask.objects.create(
        data_owner=organisation, bro_domain="GMN", status="PROCESSING"
    )
    api_models.ImportTask.objects.filter(uuid=import_task.uuid).update(
        updated=timezone.now() - timedelta(minutes=31)
    )

    result = recover_bulk_import_tasks.run()

    import_task.refresh_from_db()
    fresh.refresh_from_db()
    assert import_task.status == "PENDING"
    assert fresh.status == "PROCESSING"
    assert result == {"stalled_imports": 1, "dispatched_imports": 1}
    dispatch.assert_called_once_with(str(import_task.uuid))


@pytest.mark.django_db
def test_import_resumes_at_current_id_with_sorted_bro_ids(import_task, monkeypatch):
    api_models.ImportTask.objects.filter(uuid=import_task.uuid).update(
        status="PENDING", current_id="GMN000000000003"
    )
    monkeypatch.setattr(
        "api.tasks.bulk_import.fetch_sorted_bro_ids",
        lambda *_: [f"GMN00000000000{i}" for i in range(1, 6)],
    )
    dispatch = Mock()
    monkeypatch.setattr("api.tasks._dispatch_import_window", dispatch)

    fetch_bro_ids_and_dispatch_task.run(str(import_task.uuid))

    dispatch.assert_called_once()
    args, kwargs = dispatch.call_args
    assert args[2] == 2
    assert kwargs == {
        "expected_id": "GMN000000000003",
        "force": False,
        "resumed": True,
    }


@pytest.mark.django_db
def test_import_is_only_started_once(import_task, monkeypatch):
    fetch = Mock()
    monkeypatch.setattr("api.tasks.bulk_import.fetch_sorted_bro_ids", fetch)

    fetch_bro_ids_and_dispatch_task.run(str(import_task.uuid))

    fetch.assert_not_called()


@pytest.mark.django_db
def test_bro_id_import_moves_current_id_and_progress(import_task, importer):
    import_bro_id_task.apply(
        args=[str(import_task.uuid), "GMN000000000001", None, 0, 4], throw=True
    )

    import_task.refresh_from_db()
    importer.run.assert_called_once_with(force=False)
    assert import_task.current_id == "GMN000000000001"
    assert import_task.progress == 25.0


@pytest.mark.django_db
def test_duplicate_chain_stops_without_importing(import_task, importer):
    api_models.ImportTask.objects.filter(uuid=import_task.uuid).update(
        current_id="GMN000000000002"
    )

    import_bro_id_task.apply(
        args=[
            str(import_task.uuid),
            "GMN000000000002",
            "GMN000000000001",
            1,
            4,
        ],
        throw=True,
    )

    importer.run.assert_not_called()
    import_task.refresh_from_db()
    assert import_task.current_id == "GMN000000000002"


@pytest.mark.django_db
def test_failed_bro_id_is_logged_and_skipped(import_task, importer):
    importer.run.side_effect = ValueError("kapot")

    import_bro_id_task.apply(
        args=[str(import_task.uuid), "GMN000000000001", None, 0, 2], throw=True
    )

    import_task.refresh_from_db()
    assert import_task.status == "PROCESSING"
    assert import_task.current_id == "GMN000000000001"
    assert import_task.progress == 50.0
    assert "Mislukt: GMN000000000001: kapot" in import_task.log


@pytest.mark.django_db
def test_rate_limit_retries_with_retry_after_delay(import_task, importer, monkeypatch):
    importer.run.side_effect = HTTPError(
        "Too many requests",
        response=Mock(status_code=429, headers={"Retry-After": "120"}),
    )
    retry = Mock(side_effect=Retry())
    monkeypatch.setattr(import_bro_id_task, "retry", retry)

    result = import_bro_id_task.apply(
        args=[str(import_task.uuid), "GMN000000000001", None, 0, 2]
    )

    assert isinstance(result.result, Retry)
    assert retry.call_args.kwargs["countdown"] == 120
    import_task.refresh_from_db()
    assert import_task.current_id == "GMN000000000001"


@pytest.mark.django_db
def test_rate_limit_that_persists_is_logged_as_failure(
    import_task, importer, monkeypatch
):
    importer.run.side_effect = HTTPError(
        "Too many requests",
        response=Mock(status_code=429, headers={"Retry-After": "1"}),
    )
    monkeypatch.setattr(
        import_bro_id_task, "retry", Mock(side_effect=MaxRetriesExceededError())
    )

    import_bro_id_task.apply(
        args=[str(import_task.uuid), "GMN000000000001", None, 0, 2], throw=True
    )

    import_task.refresh_from_db()
    assert "Mislukt: GMN000000000001" in import_task.log


@pytest.mark.django_db
def test_chain_completes_import_task_after_last_bro_id(import_task, monkeypatch):
    api_models.ImportTask.objects.filter(uuid=import_task.uuid).update(
        current_id="GMN000000000002"
    )
    monkeypatch.setattr(
        "api.tasks.bulk_import.fetch_sorted_bro_ids",
        lambda *_: ["GMN000000000001", "GMN000000000002"],
    )

    continue_import_task.run(str(import_task.uuid), "GMN000000000002")

    import_task.refresh_from_db()
    assert import_task.status == "COMPLETED"
    assert import_task.progress == 100.0


@pytest.mark.django_db
def test_chain_dispatches_next_window_after_last_id(import_task, monkeypatch):
    api_models.ImportTask.objects.filter(uuid=import_task.uuid).update(
        current_id="GMN000000000001"
    )
    monkeypatch.setattr(
        "api.tasks.bulk_import.fetch_sorted_bro_ids",
        lambda *_: ["GMN000000000001", "GMN000000000002"],
    )
    dispatch = Mock()
    monkeypatch.setattr("api.tasks._dispatch_import_window", dispatch)

    continue_import_task.run(str(import_task.uuid), "GMN000000000001")

    dispatch.assert_called_once_with(
        str(import_task.uuid),
        ["GMN000000000001", "GMN000000000002"],
        1,
        "GMN000000000001",
        False,
    )
