"""Tests for the GMW comparison, on the fixture well GMW000000099999.

BRO state of the fixture (L = since when the value holds):
- owner 22222222 since 2022-01-01 (GMW_Owner)
- well head protector "pot" since 2023-04 (incomplete date)
- ground level 1.48 since 2019-06-12 (GMW_Shift)
- tube 1: top 2.28 / plain tube 10.5 since 2019-06-12 (GMW_Lengthening),
  status gebruiksklaar since 2021-08-03
- tube 2: top 2.35 / plain tube 20.5, status beperktGebruiksklaar since 2021-08-03
- well stability stabielNAP, ground level stable "nee", constructed 2015-03-02
"""

import dataclasses
from datetime import date
from pathlib import Path

import pytest

from api.comparisons.gmw.compare import compare
from api.comparisons.gmw.xml_reader import parse_gmw_response

XML_DIR = Path(__file__).parent / "xml_strings"
TODAY = date(2026, 12, 1)
METHOD = "RTKGPS0tot4cm"


@pytest.fixture
def gmw():
    return parse_gmw_response(
        (XML_DIR / "gmw_comparison_current.xml").read_text(encoding="utf-8"),
        (XML_DIR / "gmw_comparison_history.xml").read_text(encoding="utf-8"),
    )


def run(gmw, event_date=TODAY, **data):
    return compare(gmw, {"event_date": event_date, **data}, today=TODAY)


def tube(number, **values):
    return {"tube_number": number, **values}


def only_action(actions, errors):
    assert errors == []
    assert len(actions) == 1
    return actions[0]


def assert_error(errors, text):
    assert any(text in error for error in errors), errors


# ------------------------------------------------------------------ nothing


def test_nothing_sent_gives_no_actions(gmw):
    assert run(gmw) == ([], [])


def test_same_values_give_no_actions(gmw):
    actions, errors = run(
        gmw,
        owner="22222222",
        ground_level_position=1.48,
        monitoring_tubes=[tube(1, tube_status="gebruiksklaar", tube_top_position=2.28)],
    )
    assert (actions, errors) == ([], [])


# ---------------------------------------------------------- registrations


def test_new_owner_is_a_registration(gmw):
    action = only_action(*run(gmw, owner="33333333"))
    assert action.registration_type == "GMW_Owner"
    assert action.request_type == "registration"
    assert action.sourcedocument == {"eventDate": "2026-12-01", "owner": "33333333"}
    assert action.to_dict()["changes"] == [
        {"field": "owner", "old": "22222222", "new": "33333333", "since": "2022-01-01"}
    ]


def test_tube_statuses_on_one_date_are_one_task(gmw):
    action = only_action(
        *run(
            gmw,
            monitoring_tubes=[
                tube(1, tube_status="nietGebruiksklaar"),
                tube(2, tube_status="gebruiksklaar"),
            ],
        )
    )
    assert action.registration_type == "GMW_TubeStatus"
    assert action.sourcedocument["monitoringTubes"] == [
        {"tubeNumber": 1, "tubeStatus": "nietGebruiksklaar"},
        {"tubeNumber": 2, "tubeStatus": "gebruiksklaar"},
    ]


def test_ground_level_change_is_a_measurement_with_the_method_from_the_bro(gmw):
    action = only_action(*run(gmw, ground_level_position=1.2))
    assert action.registration_type == "GMW_GroundLevelMeasuring"
    assert action.sourcedocument == {
        "eventDate": "2026-12-01",
        "groundLevelPosition": 1.2,
        "groundLevelPositioningMethod": METHOD,
    }


@pytest.mark.parametrize(
    "position, registration_type",
    [(1.98, "GMW_GroundLevelMeasuring"), (1.99, "GMW_Shift"), (0.97, "GMW_Shift")],
)
def test_ground_level_change_above_50_cm_is_a_shift(gmw, position, registration_type):
    action = only_action(*run(gmw, ground_level_position=position))
    assert action.registration_type == registration_type


def test_method_needed_when_the_bro_has_none(gmw):
    gmw = dataclasses.replace(gmw, ground_level_positioning_method=None)
    _, errors = run(gmw, ground_level_position=1.2)
    assert_error(errors, "de BRO kent geen meetmethode")


def test_tube_top_needs_tube_changed(gmw):
    _, errors = run(gmw, monitoring_tubes=[tube(1, tube_top_position=2.58)])
    assert_error(errors, "buis 1, tube_top_position: geef tube_changed")


@pytest.mark.parametrize(
    "position, registration_type, length",
    [(2.58, "GMW_Lengthening", 10.8), (2.08, "GMW_Shortening", 10.3)],
)
def test_changed_tube_follows_the_direction(gmw, position, registration_type, length):
    action = only_action(
        *run(
            gmw,
            monitoring_tubes=[tube(1, tube_top_position=position, tube_changed=True)],
        )
    )
    assert action.registration_type == registration_type
    assert action.sourcedocument["monitoringTubes"] == [
        {
            "tubeNumber": 1,
            "tubeTopPosition": position,
            "tubeTopPositioningMethod": METHOD,
            "plainTubePartLength": length,
        }
    ]
    fields = [change["field"] for change in action.to_dict()["changes"]]
    assert fields == ["tube_top_position", "plain_tube_part_length"]


def test_measured_tubes_and_ground_level_are_one_document(gmw):
    action = only_action(
        *run(
            gmw,
            ground_level_position=1.5,
            monitoring_tubes=[
                tube(1, tube_top_position=2.3, tube_changed=False),
                tube(2, tube_top_position=2.35, tube_changed=False),
            ],
        )
    )
    assert action.registration_type == "GMW_PositionsMeasuring"
    assert action.sourcedocument["groundLevelPosition"] == 1.5
    assert action.sourcedocument["monitoringTubes"] == [
        {"tubeNumber": 1, "tubeTopPosition": 2.3, "tubeTopPositioningMethod": METHOD},
        {"tubeNumber": 2, "tubeTopPosition": 2.35, "tubeTopPositioningMethod": METHOD},
    ]


def test_wrong_plain_tube_part_length(gmw):
    _, errors = run(
        gmw,
        monitoring_tubes=[
            tube(
                1,
                tube_top_position=2.08,
                tube_changed=True,
                plain_tube_part_length=10.5,
            )
        ],
    )
    assert_error(errors, "verwacht 10.3")


def test_plain_tube_part_only_changes_with_lengthening(gmw):
    _, errors = run(gmw, monitoring_tubes=[tube(1, plain_tube_part_length=11.0)])
    assert_error(errors, "verandert alleen bij")


def test_new_survey(gmw):
    action = only_action(
        *run(gmw, related_surveys=["BHR000000111111", "CPT000000222222"])
    )
    assert action.registration_type == "GMW_SubsequentAdditionalSurvey"
    assert action.sourcedocument["relatedSurveys"] == ["CPT000000222222"]


def test_known_survey_gives_no_action(gmw):
    assert run(gmw, related_surveys=["BHR000000111111"]) == ([], [])


# ------------------------------------------------------------- corrections


def test_same_date_as_last_change_is_a_correction(gmw):
    action = only_action(*run(gmw, event_date=date(2022, 1, 1), owner="33333333"))
    assert action.registration_type == "GMW_Owner"
    assert action.request_type == "replace"
    assert action.event_date == date(2022, 1, 1)
    assert action.sourcedocument == {"eventDate": "2022-01-01", "owner": "33333333"}


def test_tube_status_correction_keeps_the_other_tubes(gmw):
    action = only_action(
        *run(
            gmw,
            event_date=date(2021, 8, 3),
            monitoring_tubes=[tube(2, tube_status="nietGebruiksklaar")],
        )
    )
    assert action.request_type == "replace"
    assert action.sourcedocument["monitoringTubes"] == [
        {"tubeNumber": 1, "tubeStatus": "gebruiksklaar"},
        {"tubeNumber": 2, "tubeStatus": "nietGebruiksklaar"},
    ]


def test_ground_level_correction_keeps_the_method(gmw):
    # A correction keeps the type of the event; the derived cause plays no part.
    action = only_action(
        *run(gmw, event_date=date(2019, 6, 12), ground_level_position=1.5)
    )
    assert action.registration_type == "GMW_Shift"
    assert action.request_type == "replace"
    assert action.sourcedocument == {
        "eventDate": "2019-06-12",
        "groundLevelPosition": 1.5,
        "groundLevelPositioningMethod": METHOD,
    }


def test_height_from_lengthening_is_not_corrected(gmw):
    _, errors = run(
        gmw,
        event_date=date(2019, 6, 12),
        monitoring_tubes=[tube(1, tube_top_position=2.3)],
    )
    assert_error(errors, "komt uit een GMW_Lengthening")


def test_incomplete_date_is_not_corrected(gmw):
    _, errors = run(gmw, event_date=date(2023, 4, 1), well_head_protector="koker")
    assert_error(errors, "geen volledige datum")


def test_construction_is_not_corrected(gmw):
    gmw = dataclasses.replace(gmw, events=[])
    _, errors = run(gmw, event_date=date(2015, 3, 2), owner="33333333")
    assert_error(errors, "komt uit de inrichting")


def test_two_events_on_one_day(gmw):
    shift = gmw.events[2]
    gmw.events.append(dataclasses.replace(shift, name="nieuweInmetingMaaiveld"))
    _, errors = run(gmw, event_date=date(2019, 6, 12), ground_level_position=1.5)
    assert_error(errors, "meerdere gebeurtenissen")


def test_second_event_of_a_type_on_one_day(gmw):
    # On 2021-08-03 the BRO has a GMW_TubeStatus for tube 1 only. Tube 2 would
    # need a second GMW_TubeStatus on that day, which the BRO does not accept.
    gmw.events[4].tube_data.pop(2)
    _, errors = run(
        gmw,
        event_date=date(2021, 8, 3),
        monitoring_tubes=[tube(2, tube_status="nietGebruiksklaar")],
    )
    assert_error(errors, "op 2021-08-03 staat in de BRO al een GMW_TubeStatus")


def test_replaces_come_first(gmw):
    actions, errors = run(
        gmw,
        event_date=date(2022, 1, 1),
        owner="33333333",
        monitoring_tubes=[tube(1, tube_status="nietGebruiksklaar")],
    )
    assert errors == []
    assert [(a.registration_type, a.request_type) for a in actions] == [
        ("GMW_Owner", "replace"),
        ("GMW_TubeStatus", "registration"),
    ]


# ------------------------------------------------------------------ errors


def test_before_last_change_is_an_error(gmw):
    _, errors = run(gmw, event_date=date(2021, 6, 1), owner="33333333")
    assert_error(errors, "de BRO heeft op 2022-01-01 nog een wijziging")


def test_date_in_the_future(gmw):
    _, errors = run(gmw, event_date=date(2027, 1, 1))
    assert_error(errors, "ligt in de toekomst")


def test_date_before_construction(gmw):
    _, errors = run(gmw, event_date=date(2010, 1, 1))
    assert_error(errors, "vóór de inrichtingsdatum")


def test_unknown_and_duplicate_tubes(gmw):
    _, errors = run(
        gmw,
        monitoring_tubes=[tube(1), tube(1), tube(3)],
    )
    assert_error(errors, "buis 1 staat meer dan één keer")
    assert_error(errors, "buis 3 bestaat niet")


def test_removed_well(gmw):
    gmw = dataclasses.replace(gmw, removed=True)
    _, errors = run(gmw, owner="33333333")
    assert_error(errors, "opgeruimd")


def test_removal(gmw):
    actions, errors = compare(gmw, {"removal_date": date(2026, 11, 30)}, today=TODAY)
    action = only_action(actions, errors)
    assert action.registration_type == "GMW_Removal"
    assert action.sourcedocument == {"eventDate": "2026-11-30"}


def test_any_error_means_no_actions(gmw):
    actions, errors = run(
        gmw, owner="33333333", monitoring_tubes=[tube(3, tube_status="x")]
    )
    assert actions == []
    assert errors
