import dataclasses
from datetime import date
from pathlib import Path
from unittest import mock

import pytest
from django.db.models.signals import post_save
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from api.bro_upload.object_upload import XMLGenerator
from api.comparisons.gmw.compare import compare
from api.comparisons.gmw.serializers import GMWComparisonSerializer
from api.comparisons.gmw.views import build_metadata
from api.comparisons.gmw.xml_reader import parse_gmw_response
from api.corrections.exceptions import BROUnavailable, ObjectNotFound
from api.models import UploadTask, WorkflowRun
from api.tests import fixtures

organisation = fixtures.organisation
user = fixtures.user
userprofile = fixtures.userprofile

XML_DIR = Path(__file__).parent / "xml_strings"
CURRENT = (XML_DIR / "gmw_comparison_current.xml").read_text(encoding="utf-8")
HISTORY = (XML_DIR / "gmw_comparison_history.xml").read_text(encoding="utf-8")
GMW_ID = "GMW000000099999"
METHOD = "RTKGPS0tot4cm"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def bro(monkeypatch):
    """Mock the public BRO; it is never contacted for real."""
    from api.comparisons.gmw import client

    def fetch(bro_id, full_history):
        return HISTORY if full_history else CURRENT

    fetch_mock = mock.Mock(side_effect=fetch)
    monkeypatch.setattr(client, "fetch_gmw_xml", fetch_mock)
    return fetch_mock


@pytest.fixture
def celery(monkeypatch):
    """Keep the post_save signal from starting an actual delivery."""
    from api import signals

    upload = mock.Mock()
    monkeypatch.setattr(signals.tasks, "upload_task", upload)
    monkeypatch.setattr(
        signals.transaction,
        "on_commit",
        lambda callback, using=None, robust=False: callback(),
    )
    return upload


def login(api_client, user):
    user.refresh_from_db()
    api_client.force_authenticate(user=user)


def url(gmw_id: str = GMW_ID) -> str:
    return reverse("api:gmw-comparison", kwargs={"gmw_id": gmw_id})


def post(api_client, payload, gmw_id: str = GMW_ID):
    response = api_client.post(url(gmw_id), payload, format="json")
    if response.status_code == status.HTTP_202_ACCEPTED:
        from api.tasks import execute_workflow_run

        execute_workflow_run.apply(args=[response.data["uuid"]], throw=False)
        response = api_client.get(response.data["result_url"])
    return response


def payload(**extra):
    return {"project_number": "1255", "event_date": "2026-11-01", **extra}


def test_url():
    assert url() == f"/api/uploadtasks/gmw/{GMW_ID}/comparison/"


# ------------------------------------------------------------------ two steps


@pytest.mark.django_db
def test_preview_creates_nothing(api_client, user, userprofile, bro, celery):
    login(api_client, user)

    response = post(api_client, payload(owner="33333333"))

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "actions": [
            {
                "registration_type": "GMW_Owner",
                "request_type": "registration",
                "event_date": "2026-11-01",
                "changes": [
                    {
                        "field": "owner",
                        "old": "22222222",
                        "new": "33333333",
                        "since": "2022-01-01",
                    }
                ],
            }
        ]
    }
    assert UploadTask.objects.count() == 0
    assert bro.call_count == 2


@pytest.mark.django_db
def test_confirm_creates_upload_tasks(
    api_client, user, userprofile, organisation, bro, celery
):
    login(api_client, user)

    response = post(
        api_client,
        payload(
            event_date="2022-01-01",
            owner="33333333",
            monitoring_tubes=[{"tube_number": 1, "tube_status": "nietGebruiksklaar"}],
            confirm=True,
        ),
    )

    assert response.status_code == status.HTTP_200_OK
    actions = response.json()["actions"]
    assert [(a["registration_type"], a["request_type"]) for a in actions] == [
        ("GMW_Owner", "replace"),
        ("GMW_TubeStatus", "registration"),
    ]

    replace = UploadTask.objects.get(uuid=actions[0]["uuid"])
    assert replace.data_owner == organisation
    assert replace.bro_domain == "GMW"
    assert replace.project_number == "1255"
    assert replace.request_type == "replace"
    assert replace.metadata == {
        "requestReference": f"{GMW_ID}_GMW_Owner_2022-01-01",
        "deliveryAccountableParty": "27376655",
        "broId": GMW_ID,
        "qualityRegime": "IMBRO",
        "correctionReason": "eigenCorrectie",
    }
    assert replace.sourcedocument_data == {
        "eventDate": "2022-01-01",
        "owner": "33333333",
    }

    registration = UploadTask.objects.get(uuid=actions[1]["uuid"])
    assert "correctionReason" not in registration.metadata
    assert registration.sourcedocument_data == {
        "eventDate": "2022-01-01",
        "monitoringTubes": [{"tubeNumber": 1, "tubeStatus": "nietGebruiksklaar"}],
    }
    assert celery.call_count == 2


@pytest.mark.django_db
def test_confirm_without_differences_creates_nothing(
    api_client, user, userprofile, bro, celery
):
    login(api_client, user)

    response = post(api_client, payload(owner="22222222", confirm=True))

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"actions": []}
    assert UploadTask.objects.count() == 0


@pytest.mark.django_db
def test_resume_after_partial_failure_reuses_created_upload_tasks(
    api_client, user, userprofile, bro, celery, monkeypatch
):
    login(api_client, user)
    enqueue = mock.Mock()
    monkeypatch.setattr("api.tasks.execute_workflow_run.apply_async", enqueue)
    create_count = 0

    def fail_after_one_upload(sender, instance, created, **kwargs):
        nonlocal create_count
        if created and instance.workflow_run_id:
            create_count += 1
        if created and instance.workflow_run_id and create_count == 2:
            raise RuntimeError("simulated worker interruption")

    dispatch_uid = "test_fail_second_workflow_upload"
    post_save.connect(
        fail_after_one_upload,
        sender=UploadTask,
        weak=False,
        dispatch_uid=dispatch_uid,
    )
    try:
        request_payload = payload(
            event_date="2022-01-01",
            owner="33333333",
            monitoring_tubes=[{"tube_number": 1, "tube_status": "nietGebruiksklaar"}],
            confirm=True,
        )
        accepted = api_client.post(url(), request_payload, format="json")
        assert accepted.status_code == status.HTTP_202_ACCEPTED

        from api.tasks import execute_workflow_run

        execute_workflow_run.apply(args=[accepted.data["uuid"]], throw=False)
    finally:
        post_save.disconnect(sender=UploadTask, dispatch_uid=dispatch_uid)

    run = WorkflowRun.objects.get(uuid=accepted.data["uuid"])
    assert run.state == "PARTIALLY_FAILED"
    first_upload_uuid = run.upload_tasks.get().uuid

    resumed = api_client.post(
        reverse("api:workflowrun-resume", kwargs={"uuid": run.uuid})
    )
    assert resumed.status_code == status.HTTP_202_ACCEPTED
    execute_workflow_run.apply(args=[str(run.uuid)], throw=True)

    run.refresh_from_db()
    assert run.state == "COMPLETED"
    assert run.upload_tasks.count() == 2
    assert run.upload_tasks.filter(uuid=first_upload_uuid).count() == 1


@pytest.mark.django_db
def test_camel_case_is_accepted(api_client, user, userprofile, bro, celery):
    login(api_client, user)

    response = post(
        api_client,
        {
            "projectNumber": "1255",
            "eventDate": "2026-11-01",
            "groundLevelPosition": 1.98,
            "groundLevelRegistrationType": "GMW_Shift",
            "groundLevelPositioningMethod": METHOD,
            "monitoringTubes": [{"tubeNumber": 2, "tubeStatus": "gebruiksklaar"}],
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert [a["registration_type"] for a in response.json()["actions"]] == [
        "GMW_Shift",
        "GMW_TubeStatus",
    ]


@pytest.mark.django_db
def test_removal(api_client, user, userprofile, bro, celery):
    login(api_client, user)

    response = post(
        api_client, {"project_number": "1255", "removal_date": "2026-11-01"}
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["actions"][0]["registration_type"] == "GMW_Removal"


# --------------------------------------------------------------------- errors


@pytest.mark.django_db
def test_comparison_errors_are_reported_by_the_workflow_result(
    api_client, user, userprofile, bro, celery
):
    login(api_client, user)

    response = post(api_client, payload(ground_level_position=1.2, confirm=True))

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["result"] == {
        "errors": [
            "ground_level_position: geef de oorzaak van de wijziging in "
            "ground_level_registration_type."
        ]
    }
    assert UploadTask.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    "extra",
    [
        {"maintenance_responsible_party": "12345678"},
        {"delivered_location": "155000 463000"},
        {"monitoring_tubes": [{"tube_number": 1, "screen_length": 2.0}]},
        {"removal_date": "2026-11-01"},
        {"ground_level_registration_type": "GMW_Shift"},
        {"related_surveys": ["GMW000000000001"]},
        {"project_number": "abc"},
    ],
)
def test_wrong_payload_gives_400(api_client, user, userprofile, bro, celery, extra):
    login(api_client, user)

    response = post(api_client, payload(**extra))

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    bro.assert_not_called()


@pytest.mark.django_db
def test_invalid_gmw_id_gives_400(api_client, user, userprofile, bro, celery):
    login(api_client, user)

    response = post(api_client, payload(), gmw_id="GMW123")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    bro.assert_not_called()


@pytest.mark.django_db
def test_unknown_gmw_gives_404(api_client, user, userprofile, bro, celery):
    login(api_client, user)
    bro.side_effect = ObjectNotFound()

    response = post(api_client, payload())

    assert response.status_code == status.HTTP_409_CONFLICT


@pytest.mark.django_db
def test_bro_unavailable_gives_502(api_client, user, userprofile, bro, celery):
    login(api_client, user)
    bro.side_effect = BROUnavailable()

    response = post(api_client, payload())

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.data["state"] == "RETRYING"


@pytest.mark.django_db
def test_login_required(api_client, bro, celery):
    response = post(api_client, payload())

    assert response.status_code in (
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
    )


@pytest.mark.django_db
def test_user_without_organisation(api_client, user, bro, celery):
    login(api_client, user)

    response = post(api_client, payload(owner="33333333", confirm=True))

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert UploadTask.objects.count() == 0


# ------------------------------------------------- serializer (no database)


def validate(data):
    serializer = GMWComparisonSerializer(data=data)
    valid = serializer.is_valid()
    return valid, serializer


def test_event_date_defaults_to_the_dutch_today():
    with mock.patch(
        "api.comparisons.gmw.serializers.today_nl", return_value=date(2026, 11, 28)
    ):
        valid, serializer = validate({"project_number": "1255"})
    assert valid
    assert serializer.validated_data["event_date"] == date(2026, 11, 28)
    assert serializer.validated_data["correction_reason"] == "eigenCorrectie"


def test_unsupported_fields_say_why():
    valid, serializer = validate(
        {"project_number": "1255", "maintenanceResponsibleParty": "12345678"}
    )
    assert not valid
    assert "niet publiek" in str(serializer.errors["maintenance_responsible_party"])


def test_insertion_needs_the_inserted_part():
    valid, serializer = validate(
        {
            "project_number": "1255",
            "monitoring_tubes": [
                {
                    "tube_number": 1,
                    "tube_top_position": 2.0,
                    "tube_top_registration_type": "GMW_Insertion",
                    "inserted_part_length": 3.0,
                }
            ],
        }
    )
    assert not valid
    assert "inserted_part_diameter, inserted_part_material" in str(serializer.errors)


def test_removal_only_alone():
    valid, serializer = validate(
        {"project_number": "1255", "removal_date": "2026-11-01", "owner": "1"}
    )
    assert not valid
    assert "removal_date kan alleen" in str(serializer.errors)


# ------------------------------------------------- templates (no database)


def _render_all(gmw, data):
    actions, errors = compare(gmw, data, today=date(2026, 12, 1))
    assert errors == []
    rendered = {}
    for action in actions:
        rendered[(action.registration_type, action.request_type)] = XMLGenerator(
            registration_type=action.registration_type,
            request_type=action.request_type,
            metadata=build_metadata(gmw, action, "eigenCorrectie"),
            sourcedocs_data=action.sourcedocument,
        ).create_xml_file()
    return rendered


@pytest.fixture
def gmw():
    return parse_gmw_response(CURRENT, HISTORY)


def test_registrations_render_with_existing_templates(gmw):
    rendered = _render_all(
        gmw,
        {
            "event_date": date(2026, 11, 1),
            "owner": "33333333",
            "well_head_protector": "koker",
            "ground_level_position": 1.98,
            "ground_level_registration_type": "GMW_Shift",
            "ground_level_positioning_method": METHOD,
            "related_surveys": ["CPT000000222222"],
            "monitoring_tubes": [
                {
                    "tube_number": 1,
                    "tube_status": "nietGebruiksklaar",
                    "tube_top_position": 2.58,
                    "tube_top_registration_type": "GMW_Lengthening",
                    "tube_top_positioning_method": METHOD,
                },
                {
                    "tube_number": 2,
                    "tube_top_position": 2.4,
                    "tube_top_registration_type": "GMW_Insertion",
                    "tube_top_positioning_method": METHOD,
                    "inserted_part_length": 3.0,
                    "inserted_part_diameter": 20,
                    "inserted_part_material": "pvc",
                },
            ],
        },
    )
    assert set(rendered) == {
        ("GMW_Owner", "registration"),
        ("GMW_WellHeadProtector", "registration"),
        ("GMW_Shift", "registration"),
        ("GMW_TubeStatus", "registration"),
        ("GMW_Lengthening", "registration"),
        ("GMW_Insertion", "registration"),
        ("GMW_SubsequentAdditionalSurvey", "registration"),
    }
    for xml in rendered.values():
        assert f">{GMW_ID}<" in xml
    assert "10.8" in rendered[("GMW_Lengthening", "registration")]
    assert (
        "CPT000000222222"
        in rendered[("GMW_SubsequentAdditionalSurvey", "registration")]
    )


def test_positions_and_corrections_render(gmw):
    unstable = dataclasses.replace(gmw, well_stability="instabiel")
    positions = _render_all(
        unstable,
        {
            "event_date": date(2026, 11, 1),
            "ground_level_position": 1.2,
            "ground_level_registration_type": "GMW_Positions",
            "ground_level_positioning_method": METHOD,
            "monitoring_tubes": [
                {
                    "tube_number": number,
                    "tube_top_position": 2.0,
                    "tube_top_registration_type": "GMW_Positions",
                    "tube_top_positioning_method": METHOD,
                }
                for number in (1, 2)
            ],
        },
    )
    assert "instabiel" in positions[("GMW_Positions", "registration")]

    corrections = _render_all(
        gmw, {"event_date": date(2019, 6, 12), "ground_level_position": 1.5}
    )
    xml = corrections[("GMW_Shift", "replace")]
    assert "eigenCorrectie" in xml
    assert "1.5" in xml

    removal = _render_all(gmw, {"removal_date": date(2026, 11, 1)})
    assert "2026-11-01" in removal[("GMW_Removal", "registration")]
