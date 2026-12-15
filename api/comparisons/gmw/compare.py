"""Compare the GMW a client sends with the GMW in the BRO.

Per value that differs, ``event_date`` (D) is compared with the date since when
the BRO value holds (L): D = L corrects that event, D > L registers a new
event, D < L is an error.

The client gives no cause for a new height: ``_fill_in`` derives it from
``tube_changed`` and the size of the change.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pydantic import ValidationError

from api.choices import registration_type_datamodel_mapping

from .xml_reader import Event, ParsedGMW, TubeState

OWNER = "GMW_Owner"
WELL_HEAD_PROTECTOR = "GMW_WellHeadProtector"
TUBE_STATUS = "GMW_TubeStatus"
SHIFT = "GMW_Shift"
GROUND_LEVEL_MEASURING = "GMW_GroundLevelMeasuring"
POSITIONS = "GMW_Positions"
POSITIONS_MEASURING = "GMW_PositionsMeasuring"
LENGTHENING = "GMW_Lengthening"
SHORTENING = "GMW_Shortening"
INSERTION = "GMW_Insertion"
REMOVAL = "GMW_Removal"
SURVEY = "GMW_SubsequentAdditionalSurvey"

# Heights in these events depend on the state before the event (Q11 #4).
NOT_CORRECTABLE_HEIGHTS = {LENGTHENING, SHORTENING, INSERTION}
TOLERANCE = 0.0005
# A ground level that moves more than this (m) was raised or dug off: GMW_Shift.
# Our own agreement, not a BRO rule; the BRO names the cause, not the size.
SHIFT_LIMIT = 0.5


@dataclass
class Change:
    field: str
    old: Any
    new: Any
    since: date | None
    tube_number: int | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"field": self.field}
        if self.tube_number is not None:
            result["tube_number"] = self.tube_number
        result.update(
            old=self.old,
            new=self.new,
            since=self.since.isoformat() if self.since else None,
        )
        return result


@dataclass
class Action:
    registration_type: str
    request_type: str
    event_date: date
    changes: list[Change]
    sourcedocument: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "registration_type": self.registration_type,
            "request_type": self.request_type,
            "event_date": self.event_date.isoformat(),
            "changes": [change.to_dict() for change in self.changes],
        }


@dataclass
class Difference:
    """One value the client sent, compared with the BRO."""

    field: str
    key: str
    old: Any
    new: Any
    tube_number: int | None = None
    simple_type: str | None = None
    cause: str | None = None
    method: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    since: date | None = None

    @property
    def label(self) -> str:
        if self.tube_number is None:
            return self.field
        return f"buis {self.tube_number}, {self.field}"

    @property
    def is_height(self) -> bool:
        return self.simple_type is None

    def change(self) -> Change:
        return Change(self.field, self.old, self.new, self.since, self.tube_number)


@dataclass
class Plan:
    """What the comparison found, before the documents are built."""

    registrations: dict[str, list[Difference]] = field(
        default_factory=lambda: defaultdict(list)
    )
    corrections: dict[int, tuple[Event, list[Difference]]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def _differs(old: Any, new: Any) -> bool:
    if isinstance(old, float) and isinstance(new, float):
        return abs(old - new) > TOLERANCE
    return old != new


def _date_errors(label: str, value: date, start: date | None, today: date) -> list[str]:
    if value > today:
        return [f"{label} {value} ligt in de toekomst."]
    if start and value < start:
        return [f"{label} {value} ligt vóór de inrichtingsdatum van de put ({start})."]
    return []


# ---------------------------------------------------------- filling in causes


def _tube_cause(current: TubeState, tube: dict[str, Any]) -> str | None:
    """tube_changed false: measured again; true: the direction says which."""
    changed = tube.get("tube_changed")
    if changed is None:
        return None  # _registration_errors asks for it.
    if not changed:
        return POSITIONS_MEASURING
    if current.top_position is not None and tube["tube_top_position"] < (
        current.top_position
    ):
        return SHORTENING
    return LENGTHENING


def _ground_cause(old: float | None, new: float, tube_causes: set[str]) -> str:
    """A measurement, in one document with measured tubes; GMW_Shift if it moved a lot."""
    if old is not None and round(abs(new - old), 3) > SHIFT_LIMIT:
        return SHIFT
    if POSITIONS_MEASURING in tube_causes:
        return POSITIONS_MEASURING
    return GROUND_LEVEL_MEASURING


def _fill_in(gmw: ParsedGMW, data: dict[str, Any]) -> dict[str, Any]:
    """A copy of ``data`` with the cause of each height, and a missing method
    taken from the BRO."""
    tubes = []
    for tube in data.get("monitoring_tubes", []):
        tube = dict(tube)
        if "tube_top_position" in tube:
            current = gmw.tubes[tube["tube_number"]]
            tube["tube_top_registration_type"] = _tube_cause(current, tube)
            tube.setdefault(
                "tube_top_positioning_method", current.top_positioning_method
            )
        tubes.append(tube)
    data = {**data, "monitoring_tubes": tubes}
    if "ground_level_position" in data:
        data["ground_level_registration_type"] = _ground_cause(
            gmw.ground_level_position,
            data["ground_level_position"],
            {tube.get("tube_top_registration_type") for tube in tubes},
        )
        data.setdefault(
            "ground_level_positioning_method", gmw.ground_level_positioning_method
        )
    return data


# ------------------------------------------------------------- differences


def _well_differences(gmw: ParsedGMW, data: dict[str, Any]) -> list[Difference]:
    differences = []
    for name, key, old, simple_type in (
        ("owner", "owner", gmw.owner, OWNER),
        (
            "well_head_protector",
            "wellHeadProtector",
            gmw.well_head_protector,
            WELL_HEAD_PROTECTOR,
        ),
    ):
        if name in data and _differs(old, data[name]):
            differences.append(
                Difference(name, key, old, data[name], None, simple_type)
            )
    if "ground_level_position" in data:
        differences.append(
            Difference(
                "ground_level_position",
                "groundLevelPosition",
                gmw.ground_level_position,
                data["ground_level_position"],
                cause=data.get("ground_level_registration_type"),
                method=data.get("ground_level_positioning_method"),
            )
        )
    return differences


def _tube_differences(gmw: ParsedGMW, tube: dict[str, Any]) -> list[Difference]:
    number = tube["tube_number"]
    current = gmw.tubes[number]
    differences = []
    if "tube_status" in tube and _differs(current.status, tube["tube_status"]):
        differences.append(
            Difference(
                "tube_status",
                "tubeStatus",
                current.status,
                tube["tube_status"],
                number,
                TUBE_STATUS,
            )
        )
    if "tube_top_position" in tube:
        differences.append(
            Difference(
                "tube_top_position",
                "tubeTopPosition",
                current.top_position,
                tube["tube_top_position"],
                number,
                cause=tube.get("tube_top_registration_type"),
                method=tube.get("tube_top_positioning_method"),
                extra={
                    key: tube[key] for key in ("plain_tube_part_length",) if key in tube
                },
            )
        )
    return differences


def _tube_number_errors(gmw: ParsedGMW, tubes: list[dict[str, Any]]) -> list[str]:
    numbers = [tube["tube_number"] for tube in tubes]
    errors = [
        f"buis {number} staat meer dan één keer in de lijst."
        for number in sorted(set(numbers))
        if numbers.count(number) > 1
    ]
    errors += [
        f"buis {number} bestaat niet in {gmw.bro_id}. Buizen toevoegen kan niet "
        "via een gebeurtenis."
        for number in sorted(set(numbers))
        if number not in gmw.tubes
    ]
    return errors


def _plain_length_errors(gmw: ParsedGMW, tubes: list[dict[str, Any]]) -> list[str]:
    """The plain tube part only changes when a tube is lengthened or shortened."""
    errors = []
    for tube in tubes:
        if "plain_tube_part_length" not in tube:
            continue
        current = gmw.tubes[tube["tube_number"]]
        top_changes = "tube_top_position" in tube and _differs(
            current.top_position, tube["tube_top_position"]
        )
        if top_changes and tube.get("tube_top_registration_type") in (
            LENGTHENING,
            SHORTENING,
        ):
            continue  # Checked against our own calculation later.
        if _differs(current.plain_tube_part_length, tube["plain_tube_part_length"]):
            errors.append(
                f"buis {tube['tube_number']}, plain_tube_part_length: verandert "
                f"alleen bij {LENGTHENING} of {SHORTENING}."
            )
    return errors


# ------------------------------------------------------------ classifying


def _correction_errors(diff: Difference, events: list[Event]) -> list[str]:
    label = diff.label
    if not events:
        return [
            f"{label}: de huidige waarde komt uit de inrichting ({diff.since}). "
            "Een correctie van de inrichting wordt nog niet ondersteund; gebruik "
            "een gewone replace-uploadtaak."
        ]
    if len(events) > 1:
        names = ", ".join(sorted(str(event.registration_type) for event in events))
        return [
            f"{label}: op {diff.since} zetten meerdere gebeurtenissen deze waarde "
            f"({names}). Corrigeer met een gewone replace-uploadtaak."
        ]
    event = events[0]
    if not event.date_complete:
        return [
            f"{label}: de gebeurtenis van {diff.since} heeft geen volledige datum "
            "en kan hier niet gecorrigeerd worden."
        ]
    if diff.is_height and event.registration_type in NOT_CORRECTABLE_HEIGHTS:
        return [
            f"{label}: de waarde komt uit een {event.registration_type}. Die "
            "corrigeren we niet; gebruik een gewone replace-uploadtaak."
        ]
    if diff.simple_type and event.registration_type != diff.simple_type:
        return [
            f"{label}: de waarde komt uit een {event.registration_type}. "
            "Corrigeer die met een gewone replace-uploadtaak."
        ]
    return []


def _registration_errors(diff: Difference) -> list[str]:
    if not diff.is_height:
        return []
    label = diff.label
    if not diff.cause:  # Only a tube without tube_changed.
        return [
            f"{label}: geef tube_changed: true als de buis zelf is veranderd "
            "(opgelengd of ingekort), false als hij alleen opnieuw is ingemeten."
        ]
    method = (
        "ground_level_positioning_method"
        if diff.tube_number is None
        else "tube_top_positioning_method"
    )
    if not diff.method:
        return [f"{label}: de BRO kent geen meetmethode; geef die in {method}."]
    return []


def _classify(gmw: ParsedGMW, differences: list[Difference], event_date: date) -> Plan:
    plan = Plan()
    for diff in differences:
        diff.since, events = gmw.last_change(diff.key, diff.tube_number)
        if diff.since and event_date < diff.since:
            plan.errors.append(
                f"{diff.label}: de BRO heeft op {diff.since} nog een wijziging. "
                f"Een stand per {event_date} kan niet meer."
            )
        elif diff.since and event_date == diff.since:
            errors = _correction_errors(diff, events)
            plan.errors += errors
            if not errors:
                event = events[0]
                plan.corrections.setdefault(id(event), (event, []))[1].append(diff)
        else:
            errors = _registration_errors(diff)
            plan.errors += errors
            if not errors:
                plan.registrations[diff.simple_type or diff.cause].append(diff)
    return plan


# ------------------------------------------------------------- checks per type


def _length_errors(gmw: ParsedGMW, diffs: list[Difference]) -> list[str]:
    """Fill in the new plain tube part length."""
    errors = []
    for diff in diffs:
        current = gmw.tubes[diff.tube_number]
        if current.top_position is None or current.plain_tube_part_length is None:
            errors.append(
                f"{diff.label}: de BRO kent de huidige bovenkant buis of lengte "
                "stijgbuisdeel niet; die is nodig om de nieuwe lengte te berekenen."
            )
            continue
        delta = diff.new - current.top_position
        new_length = round(current.plain_tube_part_length + delta, 3)
        sent = diff.extra.get("plain_tube_part_length")
        if sent is not None and _differs(sent, new_length):
            errors.append(
                f"buis {diff.tube_number}, plain_tube_part_length: {sent} klopt niet "
                f"met de nieuwe bovenkant; verwacht {new_length}."
            )
        diff.extra["new_plain_tube_part_length"] = new_length
    return errors


# ------------------------------------------------------------ documents


def _tube_position(tube_number: int, top: Any, method: Any) -> dict[str, Any]:
    return {
        "tubeNumber": tube_number,
        "tubeTopPosition": top,
        "tubeTopPositioningMethod": method,
    }


def _measured_tubes(data: dict[str, Any], cause: str) -> list[dict[str, Any]]:
    """Tubes with this cause, also when the height is the same."""
    return [
        _tube_position(
            tube["tube_number"],
            tube["tube_top_position"],
            tube.get("tube_top_positioning_method"),
        )
        for tube in data.get("monitoring_tubes", [])
        if tube.get("tube_top_registration_type") == cause
        and "tube_top_position" in tube
    ]


def _ground(data: dict[str, Any], cause: str) -> dict[str, Any]:
    if data.get("ground_level_registration_type") != cause:
        return {}
    return {
        "groundLevelPosition": data["ground_level_position"],
        "groundLevelPositioningMethod": data.get("ground_level_positioning_method"),
    }


def _registration_document(
    registration_type: str, diffs: list[Difference], data: dict[str, Any]
) -> dict[str, Any]:
    by_field = {diff.field: diff for diff in diffs if diff.tube_number is None}
    if registration_type == OWNER:
        return {"owner": by_field["owner"].new}
    if registration_type == WELL_HEAD_PROTECTOR:
        return {"wellHeadProtector": by_field["well_head_protector"].new}
    if registration_type == TUBE_STATUS:
        return {
            "monitoringTubes": [
                {"tubeNumber": diff.tube_number, "tubeStatus": diff.new}
                for diff in diffs
            ]
        }
    if registration_type in (SHIFT, GROUND_LEVEL_MEASURING):
        return _ground(data, registration_type)
    if registration_type == POSITIONS_MEASURING:
        return {
            **_ground(data, registration_type),
            "monitoringTubes": _measured_tubes(data, registration_type),
        }
    tubes = []
    for diff in diffs:  # GMW_Lengthening or GMW_Shortening
        tube = _tube_position(diff.tube_number, diff.new, diff.method)
        tube["plainTubePartLength"] = diff.extra["new_plain_tube_part_length"]
        tubes.append(tube)
    return {"monitoringTubes": tubes}


def _replace_document(event: Event, diffs: list[Difference]) -> dict[str, Any]:
    """The whole document of ``event``, with the corrections applied."""
    by_field = {diff.field: diff for diff in diffs if diff.tube_number is None}
    by_tube = defaultdict(dict)
    for diff in diffs:
        if diff.tube_number is not None:
            by_tube[diff.tube_number][diff.field] = diff
    kind = event.registration_type

    if kind == OWNER:
        return {"owner": by_field["owner"].new}
    if kind == WELL_HEAD_PROTECTOR:
        return {"wellHeadProtector": by_field["well_head_protector"].new}
    if kind == TUBE_STATUS:
        return {
            "monitoringTubes": [
                {
                    "tubeNumber": number,
                    "tubeStatus": by_tube[number]["tube_status"].new
                    if "tube_status" in by_tube[number]
                    else values.get("tubeStatus"),
                }
                for number, values in event.tube_data.items()
            ]
        }

    document: dict[str, Any] = {}
    if "groundLevelPosition" in event.well_data:
        ground = by_field.get("ground_level_position")
        document["groundLevelPosition"] = (
            ground.new if ground else float(event.well_data["groundLevelPosition"])
        )
        document["groundLevelPositioningMethod"] = (
            ground.method if ground and ground.method else None
        ) or event.well_data.get("groundLevelPositioningMethod")
    if kind in (POSITIONS, POSITIONS_MEASURING):
        tubes = []
        for number, values in event.tube_data.items():
            top = by_tube[number].get("tube_top_position")
            tubes.append(
                _tube_position(
                    number,
                    top.new if top else float(values["tubeTopPosition"]),
                    (top.method if top and top.method else None)
                    or values.get("tubeTopPositioningMethod"),
                )
            )
        document["monitoringTubes"] = tubes
    return document


def _validated(
    registration_type: str, event_date: date, document: dict[str, Any]
) -> tuple[dict[str, Any] | None, list[str]]:
    model = registration_type_datamodel_mapping[registration_type]
    document = {"eventDate": event_date.isoformat(), **document}
    try:
        instance = model(**document)
    except ValidationError as exc:
        details = "; ".join(error["msg"] for error in exc.errors())
        return None, [f"{registration_type}: {details}"]
    return instance.model_dump(by_alias=True, exclude_none=True), []


# ------------------------------------------------------------------ actions


def _length_changes(diffs: list[Difference], gmw: ParsedGMW) -> list[Change]:
    return [
        Change(
            "plain_tube_part_length",
            gmw.tubes[diff.tube_number].plain_tube_part_length,
            diff.extra["new_plain_tube_part_length"],
            diff.since,
            diff.tube_number,
        )
        for diff in diffs
        if "new_plain_tube_part_length" in diff.extra
    ]


def _build_actions(
    gmw: ParsedGMW, plan: Plan, data: dict[str, Any], event_date: date
) -> tuple[list[Action], list[str]]:
    actions, errors = [], []
    for event, diffs in plan.corrections.values():
        document, document_errors = _validated(
            event.registration_type, event.date, _replace_document(event, diffs)
        )
        errors += document_errors
        if document:
            changes = [diff.change() for diff in diffs]
            actions.append(
                Action(
                    event.registration_type, "replace", event.date, changes, document
                )
            )
    for registration_type in sorted(plan.registrations):
        diffs = plan.registrations[registration_type]
        document, document_errors = _validated(
            registration_type,
            event_date,
            _registration_document(registration_type, diffs, data),
        )
        errors += document_errors
        if document:
            changes = [diff.change() for diff in diffs] + _length_changes(diffs, gmw)
            actions.append(
                Action(registration_type, "registration", event_date, changes, document)
            )
    actions.sort(key=lambda action: action.request_type != "replace")
    return actions, errors


def _survey_action(
    gmw: ParsedGMW, data: dict[str, Any], event_date: date
) -> Action | None:
    new = sorted(set(data.get("related_surveys", [])) - gmw.surveys)
    if not new:
        return None
    return Action(
        SURVEY,
        "registration",
        event_date,
        [Change("related_surveys", sorted(gmw.surveys), new, None)],
        {"eventDate": event_date.isoformat(), "relatedSurveys": new},
    )


def _compare_removal(
    gmw: ParsedGMW, removal_date: date, today: date
) -> tuple[list[Action], list[str]]:
    errors = _date_errors("removal_date", removal_date, gmw.construction_date, today)
    if errors:
        return [], errors
    action = Action(
        REMOVAL,
        "registration",
        removal_date,
        [Change("removed", "nee", "ja", None)],
        {"eventDate": removal_date.isoformat()},
    )
    return [action], []


def _same_day_errors(gmw: ParsedGMW, types: set[str], event_date: date) -> list[str]:
    """Date and type identify an event, so a second one on that day cannot."""
    existing = {
        event.registration_type for event in gmw.events if event.date == event_date
    }
    return [
        f"{registration_type}: op {event_date} staat in de BRO al een "
        f"{registration_type}. Een tweede op dezelfde dag kan niet; kies een "
        "andere datum of gebruik een gewone replace-uploadtaak."
        for registration_type in sorted(types & existing)
    ]


def _type_errors(gmw: ParsedGMW, plan: Plan, data: dict[str, Any]) -> list[str]:
    types = set(plan.registrations)
    errors = _same_day_errors(gmw, types, data["event_date"])
    for cause in (LENGTHENING, SHORTENING):
        errors += _length_errors(gmw, plan.registrations.get(cause, []))
    return errors


def compare(
    gmw: ParsedGMW, data: dict[str, Any], today: date
) -> tuple[list[Action], list[str]]:
    """Return the actions that bring the BRO in line with ``data``.

    Any error means no actions at all.
    """
    if gmw.removed:
        return [], [
            f"{gmw.bro_id} is in de BRO opgeruimd. Er zijn geen wijzigingen meer "
            "mogelijk."
        ]
    if data.get("removal_date"):
        return _compare_removal(gmw, data["removal_date"], today)

    event_date = data["event_date"]
    tubes = data.get("monitoring_tubes", [])
    errors = _date_errors("event_date", event_date, gmw.construction_date, today)
    errors += _tube_number_errors(gmw, tubes)
    if errors:
        return [], errors

    data = _fill_in(gmw, data)
    tubes = data["monitoring_tubes"]
    differences = _well_differences(gmw, data)
    for tube in tubes:
        differences += _tube_differences(gmw, tube)
    # Heights that did not change only matter as part of a Positions document.
    differences = [
        diff
        for diff in differences
        if not diff.is_height or _differs(diff.old, diff.new)
    ]

    plan = _classify(gmw, differences, event_date)
    errors = plan.errors + _plain_length_errors(gmw, tubes)
    errors += _type_errors(gmw, plan, data)
    if errors:
        return [], errors

    actions, errors = _build_actions(gmw, plan, data, event_date)
    if errors:
        return [], errors
    survey = _survey_action(gmw, data, event_date)
    return actions + ([survey] if survey else []), []
