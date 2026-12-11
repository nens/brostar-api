from datetime import date
from pathlib import Path
from unittest import mock

import pytest
import requests

from api.comparisons.gmw import client
from api.comparisons.gmw.xml_reader import parse_gmw_response
from api.corrections.exceptions import (
    BRORequestRejected,
    BROUnavailable,
    ObjectNotFound,
)

XML_DIR = Path(__file__).parent / "xml_strings"


def read_xml(name: str) -> str:
    return (XML_DIR / name).read_text(encoding="utf-8")


@pytest.fixture
def gmw():
    return parse_gmw_response(
        read_xml("gmw_comparison_current.xml"),
        read_xml("gmw_comparison_history.xml"),
    )


# ------------------------------------------------------------------ xml reader


def test_current_values_come_from_the_current_document(gmw):
    assert gmw.bro_id == "GMW000000099999"
    assert gmw.delivery_accountable_party == "27376655"
    assert gmw.quality_regime == "IMBRO"
    assert not gmw.removed
    assert gmw.construction_date == date(2015, 3, 2)
    assert gmw.well_stability == "stabielNAP"
    assert gmw.ground_level_stable == "nee"
    # The history document still has the construction values (11111111, koker, 1.0).
    assert gmw.owner == "22222222"
    assert gmw.well_head_protector == "pot"
    assert gmw.ground_level_position == 1.48
    assert gmw.ground_level_positioning_method == "RTKGPS0tot4cm"


def test_tubes(gmw):
    assert set(gmw.tubes) == {1, 2}
    tube = gmw.tubes[2]
    assert tube.status == "beperktGebruiksklaar"
    assert tube.top_position == 2.35
    assert tube.top_positioning_method == "RTKGPS0tot4cm"
    assert tube.plain_tube_part_length == 20.5


def test_surveys(gmw):
    assert gmw.surveys == {"BHR000000111111"}


def test_events_come_from_the_history_document(gmw):
    assert [event.registration_type for event in gmw.events] == [
        "GMW_PositionsMeasuring",
        "GMW_GroundLevelMeasuring",
        "GMW_Shift",
        "GMW_Lengthening",
        "GMW_TubeStatus",
        "GMW_Owner",
        "GMW_WellHeadProtector",
    ]
    lengthening = gmw.events[3]
    assert lengthening.date == date(2019, 6, 12)
    assert lengthening.date_complete
    assert lengthening.tube_data[1]["tubeTopPosition"] == "2.280"
    # Nested elements are flattened.
    assert lengthening.tube_data[1]["plainTubePartLength"] == "10.500"


def test_partial_date_is_marked_incomplete(gmw):
    protector = gmw.events[-1]
    assert protector.date == date(2023, 4, 1)
    assert not protector.date_complete


def test_last_change_of_a_well_value(gmw):
    since, events = gmw.last_change("groundLevelPosition")
    assert since == date(2019, 6, 12)
    assert [event.registration_type for event in events] == ["GMW_Shift"]


def test_last_change_of_a_tube_value(gmw):
    since, events = gmw.last_change("tubeTopPosition", tube_number=1)
    assert since == date(2019, 6, 12)
    assert [event.registration_type for event in events] == ["GMW_Lengthening"]


def test_owner_change_without_value_still_counts(gmw):
    # The public BRO leaves the owner out of eigenaarVeranderd.
    since, events = gmw.last_change("owner")
    assert since == date(2022, 1, 1)
    assert events[0].well_data == {}


def test_value_without_events_comes_from_the_construction(gmw):
    since, events = gmw.last_change("tubeStatus", tube_number=3)
    assert since == date(2015, 3, 2)
    assert events == []


# ---------------------------------------------------------------------- client


def _response(status_code: int, text: str = "") -> mock.Mock:
    return mock.Mock(status_code=status_code, text=text)


def test_fetch_current_state_has_no_full_history():
    with mock.patch.object(
        client.requests, "get", return_value=_response(200, "<xml/>")
    ) as get:
        assert client.fetch_gmw_xml("GMW000000099999", full_history=False) == "<xml/>"
    assert get.call_args.kwargs["params"] is None


def test_fetch_history_asks_full_history():
    with mock.patch.object(
        client.requests, "get", return_value=_response(200, "<xml/>")
    ) as get:
        client.fetch_gmw_xml("GMW000000099999", full_history=True)
    assert get.call_args.kwargs["params"] == {"fullHistory": "ja"}


def test_unknown_well_is_not_found():
    with mock.patch.object(
        client.requests, "get", return_value=_response(400, "Object bestaat niet")
    ):
        with pytest.raises(ObjectNotFound):
            client.fetch_gmw_xml("GMW000000000002", full_history=False)


def test_bro_error_is_unavailable():
    with mock.patch.object(client.requests, "get", return_value=_response(500)):
        with pytest.raises(BROUnavailable):
            client.fetch_gmw_xml("GMW000000099999", full_history=False)


def test_rejected_bro_request_is_not_retryable():
    with mock.patch.object(
        client.requests, "get", return_value=_response(401, "unauthorized")
    ):
        with pytest.raises(BRORequestRejected):
            client.fetch_gmw_xml("GMW000000099999", full_history=False)


def test_bro_down_is_unavailable():
    with mock.patch.object(
        client.requests, "get", side_effect=requests.ConnectionError("down")
    ):
        with pytest.raises(BROUnavailable):
            client.fetch_gmw_xml("GMW000000099999", full_history=False)
