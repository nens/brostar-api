"""A GMW_Removal closes what hangs on the well according to the public BRO (#244).

Only the HTTP calls to the BRO are faked. Nothing but the organisation is in the
BROSTAR database, so every object found here comes from the BRO.
"""

from collections import Counter
from unittest import mock

import pytest
import requests

from api import signals
from api.models import UploadTask
from api.tests import fixtures

organisation = fixtures.organisation

WELL = "GMW123456789"
OTHER_WELL = "GMW999999999"
OWN_KVK = "12345678"  # kvk_number of the organisation fixture
CLIENT_KVK = "87654321"  # the organisation delivers on behalf of this party
OTHER_KVK = "11111111"


class FakeBRO:
    """The public BRO: the relations of WELL and the state of each object."""

    def __init__(self):
        self.references = []  # (domain, tube, reference)
        self.statuses = {}
        self.nets = {}
        self.failures = 0  # number of requests that fail before the BRO is back

    def add_dossier(self, domain, bro_id, tube=1, kvk=CLIENT_KVK, status="aangevuld"):
        self._refer(domain, bro_id, tube, kvk)
        self.statuses[bro_id] = status

    def add_net(self, bro_id, points, kvk=CLIENT_KVK, ended=False):
        """``points``: (code, well, tube number, ended) per measuring point."""
        for _, well, tube, _ in points:
            if well == WELL:
                self._refer("gmn", bro_id, tube, kvk)
        self.nets[bro_id] = (points, ended)

    def _refer(self, domain, bro_id, tube, kvk):
        characteristics = {"qualityRegime": "IMBRO/A"}
        reference = {
            "broId": bro_id,
            "accountableParty": kvk,
            "characteristics": characteristics,
        }
        self.references.append((domain, tube, reference))

    def get(self, url, params=None, timeout=None):
        if self.failures:
            self.failures -= 1
            raise requests.ConnectionError("BRO is down")
        bro_id = url.rsplit("/", 1)[-1]
        response = mock.Mock(status_code=200)
        if "/gmw-relations/" in url:
            assert params == {"inclMetadata": "true"}
            response.json.return_value = self._relations(bro_id)
        elif "/gmn/" in url:
            response.text = self._net_xml(bro_id)
        else:
            response.text = (
                '<response xmlns:brocom="http://www.broservices.nl/xsd/brocommon/3.0">'
                f"<brocom:registrationStatus>{self.statuses[bro_id]}"
                "</brocom:registrationStatus></response>"
            )
        return response

    def _relations(self, well):
        tubes = {}
        for domain, number, reference in self.references if well == WELL else []:
            empty = {"gldReferences": [], "frdReferences": [], "gmnReferences": []}
            tube = tubes.setdefault(number, {"tubeNumber": number, **empty})
            tube[f"{domain}References"].append(reference)
        return {"gmwBroId": well, "monitoringTubeReferences": list(tubes.values())}

    def _net_xml(self, bro_id):
        points, net_ended = self.nets[bro_id]
        end = "<endDate><brocom:date>2026-01-01</brocom:date></endDate>"
        net_end = end.replace("endDate", "endDateMonitoring") if net_ended else ""
        return (
            '<dispatchDataResponse xmlns="http://www.broservices.nl/xsd/dsgmn/1.0"'
            ' xmlns:brocom="http://www.broservices.nl/xsd/brocommon/3.0">'
            f"<dispatchDocument><GMN_PPO><brocom:broId>{bro_id}</brocom:broId>"
            f"<monitoringNetHistory>{net_end}</monitoringNetHistory>"
            + "".join(
                f"<measuringPoint><MeasuringPoint>"
                f"<measuringPointCode>{code}</measuringPointCode>{end if ended else ''}"
                f"<monitoringTube><GroundwaterMonitoringTube><broId>{well}</broId>"
                f"<tubeNumber>{tube}</tubeNumber>"
                f"</GroundwaterMonitoringTube></monitoringTube>"
                f"</MeasuringPoint></measuringPoint>"
                for code, well, tube, ended in points
            )
            + "</GMN_PPO></dispatchDocument></dispatchDataResponse>"
        )


@pytest.fixture
def bro(monkeypatch):
    fake = FakeBRO()
    monkeypatch.setattr("api.comparisons.client.get_with_retry", fake.get)
    monkeypatch.setattr("api.comparisons.gmn.client.get_with_retry", fake.get)
    return fake


@pytest.fixture(autouse=True)
def upload(monkeypatch):
    """Run the follow-up task at once, and deliver nothing to the BRO."""
    upload = mock.Mock()
    monkeypatch.setattr(signals.tasks, "upload_task", upload)
    follow_up = signals.tasks.close_related_objects_task
    monkeypatch.setattr(
        follow_up, "delay", lambda *args: follow_up.apply(args=args).get()
    )
    return upload


def remove_well(organisation):
    """A GMW_Removal that the BRO has just accepted."""
    removal = UploadTask.objects.create(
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
            "deliveryAccountableParty": CLIENT_KVK,
            "broId": WELL,
        },
        sourcedocument_data={"eventDate": "2026-03-01"},
    )
    removal.refresh_from_db()
    return removal


def ended_codes():
    ends = UploadTask.objects.filter(registration_type="GMN_MeasuringPointEndDate")
    return sorted(end.sourcedocument_data["measuringPointCode"] for end in ends)


@pytest.mark.django_db
@pytest.mark.parametrize("domain", ["GLD", "FRD"])
def test_removal_closes_the_dossier_on_the_well(organisation, bro, domain):
    bro.add_dossier(domain.lower(), f"{domain}123456789")

    remove_well(organisation)

    closure = UploadTask.objects.get(registration_type=f"{domain}_Closure")
    assert closure.bro_domain == domain
    assert closure.request_type == "registration"
    assert closure.project_number == "1255"
    assert closure.data_owner == organisation
    assert closure.metadata == {
        "requestReference": f"{domain}_Closure_{domain}123456789_na_GMW123456789",
        # The regime of the dossier itself, not the IMBRO of the well.
        "qualityRegime": "IMBRO/A",
        "deliveryAccountableParty": CLIENT_KVK,
        "broId": f"{domain}123456789",
    }
    assert closure.sourcedocument_data == {}


@pytest.mark.django_db
def test_removal_ends_the_measuring_point_on_the_well(organisation, bro):
    bro.add_net("GMN123456789", [("MP123456", WELL, 1, False)])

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
        "deliveryAccountableParty": CLIENT_KVK,
        "broId": "GMN123456789",
    }
    assert end.sourcedocument_data == {
        "eventDate": "2026-03-01",
        "measuringPointCode": "MP123456",
        # The well and tube, so that BROSTAR can update its own measuring point.
        "broId": WELL,
        "tubeNumber": 1,
    }


@pytest.mark.django_db
def test_completed_dossiers_are_left_alone(organisation, bro):
    # The BRO keeps listing a dossier after it has been closed.
    bro.add_dossier("gld", "GLD000000015112", status="voltooid")
    bro.add_dossier("frd", "FRD000000025112", status="voltooid")
    bro.add_dossier("gld", "GLD000000165112", status="geregistreerd")

    remove_well(organisation)

    closures = UploadTask.objects.exclude(registration_type="GMW_Removal")
    assert [closure.metadata["broId"] for closure in closures] == ["GLD000000165112"]


@pytest.mark.django_db
def test_only_current_measuring_points_on_this_well_are_ended(organisation, bro):
    bro.add_net(
        "GMN_A",
        [
            ("TUBE1", WELL, 1, False),
            ("TUBE2", WELL, 2, False),
            ("ENDED", WELL, 3, True),
            ("ELSEWHERE", OTHER_WELL, 1, False),
        ],
    )
    bro.add_net("GMN_ENDED", [("NET_ENDED", WELL, 1, False)], ended=True)

    remove_well(organisation)

    assert ended_codes() == ["TUBE1", "TUBE2"]


@pytest.mark.django_db
def test_only_objects_of_the_organisation_or_the_accountable_party_are_closed(
    organisation, bro
):
    bro.add_dossier("gld", "GLD000000015112", kvk=OWN_KVK)
    bro.add_dossier("gld", "GLD000000025187", kvk=CLIENT_KVK)
    bro.add_dossier("gld", "GLD000000035124", kvk=OTHER_KVK)
    bro.add_net("GMN_OTHER", [("MP1", WELL, 1, False)], kvk=OTHER_KVK)

    removal = remove_well(organisation)

    closures = UploadTask.objects.exclude(registration_type="GMW_Removal")
    assert {
        c.metadata["broId"]: c.metadata["deliveryAccountableParty"] for c in closures
    } == {
        "GLD000000015112": OWN_KVK,
        "GLD000000025187": CLIENT_KVK,
    }
    # The user can see that something of another party is still open.
    assert removal.log.endswith(
        "Niet gesloten, van een andere bronhouder: "
        "GLD_Closure GLD000000035124 (KvK 11111111), "
        "GMN_MeasuringPointEndDate GMN_OTHER MP1 (KvK 11111111)."
    )


@pytest.mark.django_db
def test_saving_the_removal_again_creates_nothing_twice(organisation, bro):
    bro.add_dossier("gld", "GLD123456789")
    bro.add_dossier("frd", "FRD123456789")
    bro.add_net("GMN123456789", [("MP1", WELL, 1, False), ("MP2", WELL, 2, False)])

    removal = remove_well(organisation)
    # Any later save of the completed task runs the signal again, for instance
    # someone saving it in the admin.
    removal.save()

    assert UploadTask.objects.exclude(pk=removal.pk).count() == 4


@pytest.mark.django_db
def test_the_removal_log_shows_created_and_skipped_follow_ups(organisation, bro):
    bro.add_dossier("gld", "GLD123456789")
    bro.add_dossier("frd", "FRD123456789")
    bro.add_net("GMN123456789", [("MP123456", WELL, 1, False)])
    # The closure of the FRD is already on its way.
    UploadTask.objects.create(
        data_owner=organisation,
        project_number="1255",
        bro_domain="FRD",
        registration_type="FRD_Closure",
        request_type="registration",
        metadata={"broId": "FRD123456789"},
    )

    removal = remove_well(organisation)

    assert removal.log == (
        "Upload geslaagd: GMW123456789\n"
        "Vervolgtaken: GLD_Closure GLD123456789, "
        "GMN_MeasuringPointEndDate GMN123456789 MP123456. "
        "Overgeslagen, er is al een taak: FRD_Closure FRD123456789."
    )


@pytest.mark.django_db
def test_the_removal_log_says_when_nothing_hangs_on_the_well(organisation, bro):
    removal = remove_well(organisation)

    assert removal.log == (
        "Upload geslaagd: GMW123456789\nGeen gekoppelde registraties gevonden."
    )


@pytest.mark.django_db
def test_follow_ups_are_still_made_when_the_bro_is_back(organisation, bro):
    bro.add_dossier("gld", "GLD123456789")
    bro.failures = 2

    removal = remove_well(organisation)

    assert UploadTask.objects.filter(registration_type="GLD_Closure").count() == 1
    assert removal.status == "COMPLETED"


@pytest.mark.django_db
def test_the_removal_stays_completed_when_the_bro_keeps_failing(organisation, bro):
    bro.add_dossier("gld", "GLD123456789")
    bro.failures = 1000

    removal = remove_well(organisation)

    assert removal.status == "COMPLETED"
    assert UploadTask.objects.exclude(pk=removal.pk).count() == 0
    assert removal.log == (
        "Upload geslaagd: GMW123456789\n"
        "Gekoppelde registraties niet gesloten: de BRO gaf geen antwoord. "
        "Sluit ze zelf, of sla deze taak opnieuw op om het nog eens te proberen."
    )


@pytest.mark.django_db
def test_a_well_with_many_registrations_closes_exactly_those(organisation, bro, upload):
    tubes = range(1, 6)
    for tube in tubes:
        bro.add_dossier("gld", f"GLD_{tube}_1", tube)
        bro.add_dossier("gld", f"GLD_{tube}_2", tube)
        bro.add_dossier("frd", f"FRD_{tube}", tube)
    for net in ("GMN_A", "GMN_B"):
        # Both nets use the same code for a tube.
        bro.add_net(net, [(f"MP{tube}", WELL, tube, False) for tube in tubes])

    removal = remove_well(organisation)

    follow_ups = UploadTask.objects.exclude(pk=removal.pk)
    assert Counter(task.registration_type for task in follow_ups) == {
        "GLD_Closure": 10,
        "FRD_Closure": 5,
        "GMN_MeasuringPointEndDate": 10,
    }
    # Every follow-up is a different one, and is sent once.
    assert len({task.metadata["requestReference"] for task in follow_ups}) == 25
    assert upload.call_count == 25
