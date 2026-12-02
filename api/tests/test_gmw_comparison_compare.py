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


def test_ground_level_needs_a_cause(gmw):
    _, errors = run(gmw, ground_level_position=1.2)
    assert_error(errors, "geef de oorzaak")


def test_ground_level_needs_a_method(gmw):
    _, errors = run(
        gmw, ground_level_position=1.2, ground_level_registration_type="GMW_Shift"
    )
    assert_error(errors, "geef de meetmethode")


def test_shift(gmw):
    action = only_action(
        *run(
            gmw,
            ground_level_position=1.98,
            ground_level_registration_type="GMW_Shift",
            ground_level_positioning_method=METHOD,
        )
    )
    assert action.registration_type == "GMW_Shift"
    assert action.sourcedocument == {
        "eventDate": "2026-12-01",
        "groundLevelPosition": 1.98,
        "groundLevelPositioningMethod": METHOD,
    }


def test_lengthening_calculates_the_plain_tube_part(gmw):
    action = only_action(
        *run(
            gmw,
            monitoring_tubes=[
                tube(
                    1,
                    tube_top_position=2.58,
                    tube_top_registration_type="GMW_Lengthening",
                    tube_top_positioning_method=METHOD,
                )
            ],
        )
    )
    assert action.sourcedocument["monitoringTubes"] == [
        {
            "tubeNumber": 1,
            "tubeTopPosition": 2.58,
            "tubeTopPositioningMethod": METHOD,
            "plainTubePartLength": 10.8,
        }
    ]
    fields = [change["field"] for change in action.to_dict()["changes"]]
    assert fields == ["tube_top_position", "plain_tube_part_length"]


def test_lengthening_must_go_up(gmw):
    _, errors = run(
        gmw,
        monitoring_tubes=[
            tube(
                1,
                tube_top_position=2.0,
                tube_top_registration_type="GMW_Lengthening",
                tube_top_positioning_method=METHOD,
            )
        ],
    )
    assert_error(errors, "moet de bovenkant buis hoger")


def test_wrong_plain_tube_part_length(gmw):
    _, errors = run(
        gmw,
        monitoring_tubes=[
            tube(
                1,
                tube_top_position=2.08,
                tube_top_registration_type="GMW_Shortening",
                tube_top_positioning_method=METHOD,
                plain_tube_part_length=10.5,
            )
        ],
    )
    assert_error(errors, "verwacht 10.3")


def test_plain_tube_part_only_changes_with_lengthening(gmw):
    _, errors = run(gmw, monitoring_tubes=[tube(1, plain_tube_part_length=11.0)])
    assert_error(errors, "verandert alleen bij")


def test_insertion(gmw):
    action = only_action(
        *run(
            gmw,
            monitoring_tubes=[
                tube(
                    2,
                    tube_top_position=2.4,
                    tube_top_registration_type="GMW_Insertion",
                    tube_top_positioning_method=METHOD,
                    inserted_part_length=3.0,
                    inserted_part_diameter=20,
                    inserted_part_material="pvc",
                )
            ],
        )
    )
    assert action.registration_type == "GMW_Insertion"
    assert action.sourcedocument["monitoringTubes"][0]["insertedPartLength"] == 3.0


def test_ground_level_natural_on_a_stable_well(gmw):
    action = only_action(
        *run(
            gmw,
            ground_level_position=1.3,
            ground_level_registration_type="GMW_GroundLevel",
            ground_level_positioning_method=METHOD,
        )
    )
    assert action.sourcedocument["wellStability"] == "stabielNAP"


def test_positions_needs_an_unstable_well(gmw):
    _, errors = run(
        gmw,
        ground_level_position=1.3,
        ground_level_registration_type="GMW_Positions",
        ground_level_positioning_method=METHOD,
    )
    assert_error(errors, "alleen bij een instabiele put")


def test_positions_needs_ground_level_and_all_tubes(gmw):
    gmw = dataclasses.replace(gmw, well_stability="instabiel")
    _, errors = run(
        gmw,
        monitoring_tubes=[
            tube(
                1,
                tube_top_position=2.0,
                tube_top_registration_type="GMW_Positions",
                tube_top_positioning_method=METHOD,
            )
        ],
    )
    assert_error(errors, "geef het maaiveld en alle buizen (1, 2)")


def test_positions_includes_unchanged_tubes(gmw):
    gmw = dataclasses.replace(gmw, well_stability="instabiel")
    action = only_action(
        *run(
            gmw,
            ground_level_position=1.2,
            ground_level_registration_type="GMW_Positions",
            ground_level_positioning_method=METHOD,
            monitoring_tubes=[
                tube(
                    1,
                    tube_top_position=2.0,
                    tube_top_registration_type="GMW_Positions",
                    tube_top_positioning_method=METHOD,
                ),
                tube(
                    2,
                    tube_top_position=2.35,
                    tube_top_registration_type="GMW_Positions",
                    tube_top_positioning_method=METHOD,
                ),
            ],
        )
    )
    assert action.registration_type == "GMW_Positions"
    assert [t["tubeNumber"] for t in action.sourcedocument["monitoringTubes"]] == [1, 2]
    assert action.sourcedocument["groundLevelPosition"] == 1.2


def test_positions_measuring_needs_a_tube(gmw):
    _, errors = run(
        gmw,
        ground_level_position=1.3,
        ground_level_registration_type="GMW_PositionsMeasuring",
        ground_level_positioning_method=METHOD,
    )
    assert_error(errors, "minstens één buis")


def test_unchanged_height_with_cause_is_no_action(gmw):
    actions, errors = run(
        gmw,
        ground_level_position=1.48,
        ground_level_registration_type="GMW_Shift",
    )
    assert (actions, errors) == ([], [])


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


def test_correction_with_another_cause(gmw):
    _, errors = run(
        gmw,
        event_date=date(2019, 6, 12),
        ground_level_position=1.5,
        ground_level_registration_type="GMW_GroundLevelMeasuring",
    )
    assert_error(errors, "op 2019-06-12 staat een GMW_Shift")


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
