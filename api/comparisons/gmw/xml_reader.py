"""Read the current state and the history of a GMW from BRO dispatch responses.

The current values come from the GMW_PO (fetched without ``fullHistory``). The
data per event only exists in the GMW_PPO (fetched with ``fullHistory``); there
the values of the well itself are the values at construction.
"""

import xml.etree.ElementTree as ET  # nosec B405
from dataclasses import dataclass
from datetime import date

from defusedxml.ElementTree import fromstring

from api.bro_import.bro_xml_reader import parse_flexible_date
from api.bro_import.gmw_history_importer import GMW_EVENT_MAPPING
from api.bro_import.namespaces import ns_reg_gmw as NS

# Events that set a well value even when the public BRO leaves the value out.
NAMES_SETTING = {
    "owner": {"eigenaarVeranderd"},
    "wellHeadProtector": {"beschermconstructieVeranderd"},
    "groundLevelPosition": {
        "maaiveldVerlegd",
        "nieuweBepalingMaaiveld",
        "nieuweInmetingMaaiveld",
        "nieuweBepalingPosities",
    },
}


@dataclass
class TubeState:
    tube_number: int
    status: str | None
    top_position: float | None
    top_positioning_method: str | None
    plain_tube_part_length: float | None


@dataclass
class Event:
    name: str
    date: date | None
    # False for a year or year-month: a replace cannot keep that precision.
    date_complete: bool
    well_data: dict[str, str]
    tube_data: dict[int, dict[str, str]]

    @property
    def registration_type(self) -> str | None:
        return GMW_EVENT_MAPPING.get(self.name)

    def sets(self, key: str, tube_number: int | None = None) -> bool:
        if tube_number is not None:
            return key in self.tube_data.get(tube_number, {})
        return key in self.well_data or self.name in NAMES_SETTING.get(key, set())


@dataclass
class ParsedGMW:
    bro_id: str
    delivery_accountable_party: str | None
    quality_regime: str | None
    removed: bool
    construction_date: date | None
    well_stability: str | None
    ground_level_stable: str | None
    owner: str | None
    well_head_protector: str | None
    ground_level_position: float | None
    ground_level_positioning_method: str | None
    tubes: dict[int, TubeState]
    surveys: set[str]
    events: list[Event]

    def last_change(
        self, key: str, tube_number: int | None = None
    ) -> tuple[date | None, list[Event]]:
        """Return since when the current value holds, and the events of that day.

        No events means the value comes from the construction.
        """
        setting = [
            event
            for event in self.events
            if event.date and event.sets(key, tube_number)
        ]
        if not setting:
            return self.construction_date, []
        last = max(event.date for event in setting)
        return last, [event for event in setting if event.date == last]


def _local(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _text(element: ET.Element | None, path: str) -> str | None:
    if element is None:
        return None
    found = element.find(path, NS)
    return found.text if found is not None else None


def _float(value: str | None) -> float | None:
    return float(value) if value not in (None, "") else None


def _date(element: ET.Element | None) -> tuple[date | None, bool]:
    if element is None:
        return None, False
    exact = element.find("brocom:date", NS)
    if exact is not None and exact.text:
        return date.fromisoformat(exact.text), True
    for tag in ("yearMonth", "year"):
        partial = element.find(f"brocom:{tag}", NS)
        if partial is not None and partial.text:
            return date.fromisoformat(parse_flexible_date(partial.text)), False
    return None, False


def _leaves(element: ET.Element | None) -> dict[str, str]:
    """All values below ``element`` by element name, nesting flattened."""
    if element is None:
        return {}
    return {
        _local(child): (child.text or "").strip()
        for child in element.iter()
        if child is not element and len(child) == 0
    }


def _parse_event(element: ET.Element) -> Event:
    event_date, complete = _date(element.find("eventDate", NS))
    tube_data = {}
    for tube in element.findall("eventData/tubeData", NS):
        values = _leaves(tube)
        tube_data[int(values.pop("tubeNumber"))] = values
    return Event(
        name=_text(element, "eventName") or "",
        date=event_date,
        date_complete=complete,
        well_data=_leaves(element.find("eventData/wellData", NS)),
        tube_data=tube_data,
    )


def _parse_tube(element: ET.Element) -> TubeState:
    return TubeState(
        tube_number=int(_text(element, "tubeNumber") or 0),
        status=_text(element, "tubeStatus"),
        top_position=_float(_text(element, "tubeTopPosition")),
        top_positioning_method=_text(element, "tubeTopPositioningMethod"),
        plain_tube_part_length=_float(
            _text(element, "plainTubePart/gmwcom:plainTubePartLength")
        ),
    )


def _surveys(document: ET.Element) -> set[str]:
    return {
        (bro_id.text or "").strip()
        for survey in document.iter()
        if _local(survey) == "survey"
        for bro_id in survey.iter()
        if _local(bro_id) == "broId"
    }


def _document(xml_string: str) -> ET.Element:
    root = fromstring(xml_string.encode("utf-8"))
    document = root.find("dispatchDocument/*", NS)
    if document is None:
        raise ValueError("Het BRO-antwoord bevat geen GMW.")
    return document


def parse_gmw_response(current_xml: str, history_xml: str) -> ParsedGMW:
    current = _document(current_xml)
    history = _document(history_xml)
    vertical = current.find("deliveredVerticalPosition", NS)
    construction_date, _ = _date(current.find("wellHistory/wellConstructionDate", NS))
    tubes = [_parse_tube(tube) for tube in current.findall("monitoringTube", NS)]

    return ParsedGMW(
        bro_id=_text(current, "brocom:broId") or "",
        delivery_accountable_party=_text(current, "brocom:deliveryAccountableParty"),
        quality_regime=_text(current, "brocom:qualityRegime"),
        removed=_text(current, "removed") == "ja",
        construction_date=construction_date,
        well_stability=_text(current, "wellStability"),
        ground_level_stable=_text(current, "groundLevelStable"),
        owner=_text(current, "owner"),
        well_head_protector=_text(current, "wellHeadProtector"),
        ground_level_position=_float(_text(vertical, "gmwcom:groundLevelPosition")),
        ground_level_positioning_method=_text(
            vertical, "gmwcom:groundLevelPositioningMethod"
        ),
        tubes={tube.tube_number: tube for tube in tubes},
        surveys=_surveys(current),
        events=[
            _parse_event(event)
            for event in history.findall("wellHistory/intermediateEvent", NS)
        ],
    )
