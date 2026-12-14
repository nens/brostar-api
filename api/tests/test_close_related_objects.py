"""A GMW_Removal with closeRelatedObjects closes what hangs on the well (#244)."""

from unittest import mock

import pytest

from api import signals
from api.models import UploadTask
from api.tests import fixtures

organisation = fixtures.organisation
gmw = fixtures.gmw
gld = fixtures.gld

WELL = "GMW123456789"  # bro_id of the gmw fixture


@pytest.fixture
def celery(monkeypatch):
    """Keep the post_save signal from starting an actual delivery."""
    upload = mock.Mock()
    monkeypatch.setattr(signals.tasks, "upload_task", upload)
    return upload


def remove_well(organisation, close_related_objects=True):
    """A GMW_Removal that the BRO has just accepted."""
    metadata = {
        "requestReference": "verwijdering",
        "qualityRegime": "IMBRO",
        "deliveryAccountableParty": "87654321",
        "broId": WELL,
    }
    if close_related_objects:
        metadata["closeRelatedObjects"] = True
    return UploadTask.objects.create(
        data_owner=organisation,
        project_number="1255",
        bro_domain="GMW",
        registration_type="GMW_Removal",
        request_type="registration",
        status="COMPLETED",
        bro_id=WELL,
        metadata=metadata,
        sourcedocument_data={"eventDate": "2026-03-01"},
    )


@pytest.mark.django_db
def test_removal_with_flag_closes_the_gld_on_the_well(organisation, gmw, gld, celery):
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
def test_removal_without_flag_closes_nothing(organisation, gmw, gld, celery):
    remove_well(organisation, close_related_objects=False)

    assert not UploadTask.objects.exclude(registration_type="GMW_Removal").exists()
