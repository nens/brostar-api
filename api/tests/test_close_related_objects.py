"""A GMW_Removal with closeRelatedObjects closes what hangs on the well (#244)."""

from datetime import date
from unittest import mock

import pytest

from api import signals
from api.models import UploadTask
from api.tests import fixtures
from gmn.models import Measuringpoint

organisation = fixtures.organisation
gmw = fixtures.gmw
gld = fixtures.gld
frd = fixtures.frd
gmn = fixtures.gmn
measuringpoint = fixtures.measuringpoint

WELL = "GMW123456789"  # bro_id of the gmw fixture


@pytest.fixture
def celery(monkeypatch):
    """Keep the post_save signal from starting an actual delivery."""
    upload = mock.Mock()
    monkeypatch.setattr(signals.tasks, "upload_task", upload)
    return upload


def remove_well(organisation):
    """A GMW_Removal that the BRO has just accepted; nothing ticked."""
    return UploadTask.objects.create(
        data_owner=organisation,
        project_number="1255",
        bro_domain="GMW",
        registration_type="GMW_Removal",
        request_type="registration",
        status="COMPLETED",
        log=f"Upload geslaagd: {WELL}",
        bro_id=WELL,
        metadata={
            "requestReference": "verwijdering",
            "qualityRegime": "IMBRO",
            "deliveryAccountableParty": "87654321",
            "broId": WELL,
        },
        sourcedocument_data={"eventDate": "2026-03-01"},
    )


@pytest.mark.django_db
def test_removal_closes_the_gld_on_the_well(organisation, gmw, gld, celery):
    remove_well(organisation)

    closure = UploadTask.objects.get(registration_type="GLD_Closure")
    assert closure.bro_domain == "GLD"
    assert closure.request_type == "registration"
    assert closure.project_number == "1255"
    assert closure.data_owner == organisation
    assert closure.metadata == {
        "requestReference": "GLD_Closure_GLD123456789_na_GMW123456789",
        # The GLD's own regime, not the IMBRO of the well.
        "qualityRegime": "IMBRO/A",
        # The GLD has none, so it comes from the removal.
        "deliveryAccountableParty": "87654321",
        "broId": "GLD123456789",
    }
    assert closure.sourcedocument_data == {}


@pytest.mark.django_db
def test_removal_closes_the_frd_on_the_well(organisation, gmw, frd, celery):
    remove_well(organisation)

    closure = UploadTask.objects.get(registration_type="FRD_Closure")
    assert closure.bro_domain == "FRD"
    assert closure.request_type == "registration"
    assert closure.project_number == "1255"
    assert closure.metadata == {
        "requestReference": "FRD_Closure_FRD123456789_na_GMW123456789",
        "qualityRegime": "IMBRO/A",
        "deliveryAccountableParty": "87654321",
        "broId": "FRD123456789",
    }
    assert closure.sourcedocument_data == {}


@pytest.mark.django_db
def test_removal_ends_the_measuring_point_on_the_well(
    organisation, gmw, measuringpoint, celery
):
    remove_well(organisation)

    end = UploadTask.objects.get(registration_type="GMN_MeasuringPointEndDate")
    assert end.bro_domain == "GMN"
    assert end.request_type == "registration"
    assert end.project_number == "1255"
    assert end.metadata == {
        "requestReference": (
            "GMN_MeasuringPointEndDate_GMN123456789_MP123456_na_GMW123456789"
        ),
        "qualityRegime": "IMBRO/A",
        "deliveryAccountableParty": "87654321",
        "broId": "GMN123456789",
    }
    assert end.sourcedocument_data == {
        "eventDate": "2026-03-01",
        "measuringPointCode": "MP123456",
        # The well and tube, so that BROSTAR can update its own measuring point.
        "broId": "GMW123456789",
        "tubeNumber": 1,
    }


@pytest.mark.django_db
def test_saving_the_removal_again_creates_nothing_twice(
    organisation, gmw, gld, frd, measuringpoint, celery
):
    removal = remove_well(organisation)
    # Any later save of the completed task runs the signal again,
    # for instance someone saving it in the admin.
    removal.log = "opnieuw opgeslagen"
    removal.save()

    for registration_type in [
        "GLD_Closure",
        "FRD_Closure",
        "GMN_MeasuringPointEndDate",
    ]:
        assert (
            UploadTask.objects.filter(registration_type=registration_type).count() == 1
        )


@pytest.mark.django_db
def test_the_removal_log_shows_created_and_skipped_follow_ups(
    organisation, gmw, gld, frd, measuringpoint, celery
):
    # The FRD was already closed through BROSTAR before.
    UploadTask.objects.create(
        data_owner=organisation,
        project_number="1255",
        bro_domain="FRD",
        registration_type="FRD_Closure",
        request_type="registration",
        status="COMPLETED",
        metadata={"broId": "FRD123456789"},
    )

    removal = remove_well(organisation)

    removal.refresh_from_db()
    assert removal.log == (
        "Upload geslaagd: GMW123456789\n"
        "Vervolgtaken: GLD_Closure GLD123456789, "
        "GMN_MeasuringPointEndDate GMN123456789 MP123456. "
        "Overgeslagen, er is al een taak: FRD_Closure FRD123456789."
    )


@pytest.mark.django_db
def test_the_removal_log_says_when_nothing_hangs_on_the_well(organisation, gmw, celery):
    removal = remove_well(organisation)

    removal.refresh_from_db()
    assert removal.log == (
        "Upload geslaagd: GMW123456789\nGeen gekoppelde registraties gevonden."
    )


@pytest.mark.django_db
def test_each_tube_in_the_same_net_gets_its_own_end_date(
    organisation, gmw, gmn, celery
):
    for code, tube in [("TUBE1", "1"), ("TUBE2", "2")]:
        Measuringpoint.objects.create(
            data_owner=organisation,
            gmn=gmn,
            measuringpoint_code=code,
            gmw_bro_id=WELL,
            tube_number=tube,
            event_type="GMN_MeasuringPoint",
        )

    remove_well(organisation)

    ends = UploadTask.objects.filter(registration_type="GMN_MeasuringPointEndDate")
    assert sorted(end.sourcedocument_data["measuringPointCode"] for end in ends) == [
        "TUBE1",
        "TUBE2",
    ]


@pytest.mark.django_db
def test_only_current_measuring_points_are_ended(organisation, gmw, gmn, celery):
    def row(code, **fields):
        Measuringpoint.objects.create(
            data_owner=organisation,
            gmn=gmn,
            measuringpoint_code=code,
            gmw_bro_id=WELL,
            tube_number="1",
            **{"event_type": "GMN_MeasuringPoint", **fields},
        )

    row("CURRENT")
    # Moved to a new well before the removal: its old row got a tube end date.
    row("MOVED", tube_end_date=date(2026, 2, 28))
    # Ended earlier through BROSTAR: the old row got the end date, and an
    # extra row for the end date itself has no end dates at all.
    row("ENDED", measuringpoint_end_date=date(2025, 1, 1))
    row("ENDED", event_type="GMN_MeasuringPointEndDate")

    remove_well(organisation)

    ends = UploadTask.objects.filter(registration_type="GMN_MeasuringPointEndDate")
    assert [end.sourcedocument_data["measuringPointCode"] for end in ends] == [
        "CURRENT"
    ]
