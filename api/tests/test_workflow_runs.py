from datetime import date, timedelta
from unittest import mock

import pytest
from celery.schedules import crontab
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from api import models as api_models
from api import tasks
from api.serializers import UploadTaskSerializer
from api.tests import fixtures

organisation = fixtures.organisation
user = fixtures.user
userprofile = fixtures.userprofile


def test_workflow_cleanup_is_scheduled_daily():
    assert settings.CELERY_BEAT_SCHEDULE["cleanup-expired-workflow-runs"] == {
        "task": "api.tasks.cleanup_expired_workflow_runs",
        "schedule": crontab(hour=3, minute=0),
    }


def test_workflow_retries_are_bounded_by_run_window_not_celery_limit():
    assert tasks.execute_workflow_run.max_retries is None


def test_uploadtask_api_does_not_accept_internal_workflow_linkage():
    serializer = UploadTaskSerializer(
        data={
            "bro_domain": "GMN",
            "project_number": "1255",
            "registration_type": "GMN_MeasuringPoint",
            "request_type": "registration",
            "metadata": {},
            "sourcedocument_data": {},
            "workflow_run": "00000000-0000-0000-0000-000000000001",
            "workflow_action_key": "client-controlled-key",
        }
    )

    assert serializer.is_valid(), serializer.errors
    assert "workflow_run" not in serializer.validated_data
    assert serializer.validated_data["workflow_action_key"] is None


@pytest.fixture
def api_client(user):
    api_client = APIClient()
    user.refresh_from_db()
    api_client.force_authenticate(user=user)
    return api_client


@pytest.mark.django_db
def test_gmw_comparison_is_accepted_without_fetching_bro(
    monkeypatch, api_client, userprofile, organisation
):
    monkeypatch.setattr(
        "api.comparisons.gmw.serializers.today_nl",
        lambda: date(2026, 12, 11),
    )
    fetch_gmw_xml = mock.Mock()
    enqueue = mock.Mock()
    monkeypatch.setattr("api.comparisons.gmw.client.fetch_gmw_xml", fetch_gmw_xml)
    monkeypatch.setattr(tasks.execute_workflow_run, "apply_async", enqueue)

    response = api_client.post(
        reverse("api:gmw-comparison", kwargs={"gmw_id": "GMW000000099999"}),
        {"project_number": "1255", "owner": "33333333"},
        format="json",
    )

    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.data["status"] == "QUEUED"
    assert response.data["uuid"]
    assert response.data["status_url"].endswith(
        f"/api/workflowruns/{response.data['uuid']}/"
    )
    run = api_models.WorkflowRun.objects.get(uuid=response.data["uuid"])
    assert run.data_owner == organisation
    assert run.workflow_type == "GMW_COMPARISON"
    assert run.state == "QUEUED"
    assert run.input_data["payload"]["project_number"] == "1255"
    assert run.input_data["payload"]["event_date"] == "2026-12-11"
    fetch_gmw_xml.assert_not_called()
    enqueue.assert_called_once_with(
        args=[response.data["uuid"]], queue="workflow", retry=False
    )

    status_response = api_client.get(response.data["status_url"])
    assert status_response.status_code == status.HTTP_200_OK
    assert status_response["Retry-After"] == "5"
    assert status_response.data["upload_task_uuids"] == []

    result_response = api_client.get(response.data["result_url"])
    assert result_response.status_code == status.HTTP_409_CONFLICT
    assert result_response["Retry-After"] == "5"


@pytest.mark.django_db
def test_workflow_run_status_and_result_are_scoped_to_data_owner(
    api_client, user, userprofile, organisation
):
    other_organisation = api_models.Organisation.objects.create(
        name="Andere organisatie",
        kvk_number="87654321",
        bro_user_token="token",
        bro_user_password="password",
    )
    run = api_models.WorkflowRun.objects.create(
        data_owner=other_organisation,
        workflow_type="GMW_COMPARISON",
        state="COMPLETED",
        result_data={"actions": []},
    )

    status_response = api_client.get(
        reverse("api:workflowrun-status", kwargs={"uuid": run.uuid})
    )
    result_response = api_client.get(
        reverse("api:workflowrun-result", kwargs={"uuid": run.uuid})
    )

    assert status_response.status_code == status.HTTP_404_NOT_FOUND
    assert result_response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_workflow_status_includes_every_linked_upload_uuid(
    api_client, userprofile, organisation, monkeypatch
):
    monkeypatch.setattr("api.signals.tasks.upload_task", mock.Mock())
    run = api_models.WorkflowRun.objects.create(
        data_owner=organisation,
        workflow_type="GMN_COMPARISON",
        state="PARTIALLY_FAILED",
    )
    upload_task = api_models.UploadTask.objects.create(
        data_owner=organisation,
        workflow_run=run,
        workflow_action_key="0",
        bro_domain="GMN",
        project_number="1255",
        registration_type="GMN_MeasuringPoint",
        request_type="registration",
    )

    response = api_client.get(
        reverse("api:workflowrun-status", kwargs={"uuid": run.uuid})
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["upload_task_uuids"] == [str(upload_task.uuid)]


@pytest.mark.django_db
def test_workflow_run_can_be_resumed_after_failure(
    api_client, userprofile, organisation, monkeypatch
):
    run = api_models.WorkflowRun.objects.create(
        data_owner=organisation,
        workflow_type="GMN_COMPARISON",
        state="PARTIALLY_FAILED",
        error="BRO unavailable",
    )
    enqueue = mock.Mock()
    monkeypatch.setattr(tasks.execute_workflow_run, "apply_async", enqueue)

    response = api_client.post(
        reverse("api:workflowrun-resume", kwargs={"uuid": run.uuid})
    )

    assert response.status_code == status.HTTP_202_ACCEPTED
    run.refresh_from_db()
    assert run.state == "QUEUED"
    assert run.error == ""
    enqueue.assert_called_once_with(args=[str(run.uuid)], queue="workflow", retry=False)


@pytest.mark.django_db
def test_retry_budget_exhaustion_marks_run_failed(
    monkeypatch, organisation, userprofile
):
    from api.corrections.exceptions import BROUnavailable
    from api.tasks import execute_workflow_run

    run = api_models.WorkflowRun.objects.create(
        data_owner=organisation,
        workflow_type="GMW_COMPARISON",
        input_data={
            "gmw_id": "GMW000000099999",
            "payload": {"project_number": "1255", "event_date": "2026-12-11"},
        },
        retry_started_at=timezone.now() - timedelta(hours=2, seconds=1),
    )
    monkeypatch.setattr(
        "api.comparisons.gmw.client.fetch_gmw_xml",
        mock.Mock(side_effect=BROUnavailable()),
    )

    execute_workflow_run.apply(args=[str(run.uuid)], throw=True)

    run.refresh_from_db()
    assert run.state == "FAILED"
    assert run.finished_at is not None
    assert "BRO" in run.error


@pytest.mark.django_db
def test_workflow_retries_past_celery_default_retry_limit(
    monkeypatch, organisation, userprofile
):
    from api.corrections.exceptions import BROUnavailable

    run = api_models.WorkflowRun.objects.create(
        data_owner=organisation,
        workflow_type="GMW_COMPARISON",
        input_data={
            "gmw_id": "GMW000000099999",
            "payload": {"project_number": "1255", "event_date": "2026-12-11"},
        },
    )
    monkeypatch.setattr(
        "api.comparisons.gmw.client.fetch_gmw_xml",
        mock.Mock(side_effect=BROUnavailable()),
    )

    result = tasks.execute_workflow_run.apply(
        args=[str(run.uuid)],
        retries=4,
        throw=False,
    )

    run.refresh_from_db()
    assert result.state == "RETRY"
    assert run.state == "RETRYING"


@pytest.mark.django_db
def test_gmn_comparison_is_accepted_without_fetching_bro(
    monkeypatch, api_client, userprofile, organisation
):
    fetch_gmn_xml = mock.Mock()
    enqueue = mock.Mock()
    monkeypatch.setattr("api.comparisons.gmn.client.fetch_gmn_xml", fetch_gmn_xml)
    monkeypatch.setattr(tasks.execute_workflow_run, "apply_async", enqueue)

    response = api_client.post(
        reverse("api:gmn-comparison", kwargs={"gmn_id": "GMN000000000999"}),
        {"project_number": "1255", "measuring_points": []},
        format="json",
    )

    assert response.status_code == status.HTTP_202_ACCEPTED
    assert (
        api_models.WorkflowRun.objects.get(uuid=response.data["uuid"]).workflow_type
        == "GMN_COMPARISON"
    )
    fetch_gmn_xml.assert_not_called()
    enqueue.assert_called_once()


@pytest.mark.django_db
def test_gld_correction_is_accepted_without_fetching_bro(
    monkeypatch, api_client, userprofile, organisation
):
    fetch_observation = mock.Mock()
    enqueue = mock.Mock()
    monkeypatch.setattr(
        "api.corrections.gld.client.fetch_observation_xml", fetch_observation
    )
    monkeypatch.setattr(tasks.execute_workflow_run, "apply_async", enqueue)

    response = api_client.post(
        reverse(
            "api:gld-correction-measurements",
            kwargs={
                "gld_id": "GLD000000000024",
                "observation_id": "observationId_001",
            },
        ),
        {
            "project_number": "1255",
            "measurements": [{"time": "2021-01-05T12:00:00+01:00", "value": 0.99}],
        },
        format="json",
    )

    assert response.status_code == status.HTTP_202_ACCEPTED
    assert (
        api_models.WorkflowRun.objects.get(uuid=response.data["uuid"]).workflow_type
        == "GLD_CORRECTION"
    )
    fetch_observation.assert_not_called()
    enqueue.assert_called_once()


@pytest.mark.django_db
def test_dispatch_failure_marks_run_failed_and_returns_service_unavailable(
    monkeypatch, api_client, userprofile
):
    monkeypatch.setattr(
        tasks.execute_workflow_run,
        "apply_async",
        mock.Mock(side_effect=RuntimeError("broker unavailable")),
    )

    response = api_client.post(
        reverse("api:gmw-comparison", kwargs={"gmw_id": "GMW000000099999"}),
        {"project_number": "1255"},
        format="json",
    )

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    run = api_models.WorkflowRun.objects.get(uuid=response.data["uuid"])
    assert run.state == "FAILED"
    assert run.stage == "dispatch_failed"


@pytest.mark.django_db
@pytest.mark.django_db
def test_workflow_run_cleanup_preserves_upload_tasks(
    monkeypatch, organisation, userprofile
):
    from django.core.management import call_command

    monkeypatch.setattr("api.signals.tasks.upload_task", mock.Mock())
    run = api_models.WorkflowRun.objects.create(
        data_owner=organisation,
        workflow_type="GMN_COMPARISON",
        state="COMPLETED",
        result_data={"actions": []},
    )
    upload_task = api_models.UploadTask.objects.create(
        data_owner=organisation,
        workflow_run=run,
        workflow_action_key="0",
        bro_domain="GMN",
        project_number="1255",
        registration_type="GMN_MeasuringPoint",
        request_type="registration",
    )
    run.created = timezone.now() - timedelta(days=31)
    run.save(update_fields=["created"])

    call_command("cleanup_workflow_runs")

    assert not api_models.WorkflowRun.objects.filter(uuid=run.uuid).exists()
    upload_task.refresh_from_db()
    assert upload_task.workflow_run is None
