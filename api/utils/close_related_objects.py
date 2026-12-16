"""After a well removal, close what hangs on that well"""

from defusedxml.ElementTree import fromstring

from api.comparisons.gmn.client import fetch_gmn_xml
from api.comparisons.gmn.xml_reader import parse_gmn_response
from api.corrections import client
from api.models import UploadTask

# We only need the status of a GLD, not years of measurements. So ask for the
# measurements of one day; which day does not matter.
ONE_DAY = {
    "observationPeriodBeginDate": "2021-01-01",
    "observationPeriodEndDate": "2021-01-01",
}


def close_related_objects(removal: UploadTask) -> None:
    """Create an upload task per registration on the removed well."""
    # Look up everything first: when the BRO fails halfway, nothing is created yet.
    relations = client.get_json(
        f"/gm/v1/gmw-relations/{removal.bro_id}", {"inclMetadata": "true"}
    )
    glds = open_dossiers(relations, "gld", ONE_DAY)
    frds = open_dossiers(relations, "frd")
    points = current_measuring_points(relations, removal.bro_id)

    results = []
    for gld in glds:
        results.append(create_follow_up(removal, "GLD", "GLD_Closure", gld, {}))
    for frd in frds:
        results.append(create_follow_up(removal, "FRD", "FRD_Closure", frd, {}))
    for gmn, point in points:
        end_date = {
            "eventDate": removal.sourcedocument_data.get("eventDate"),
            "measuringPointCode": point.code,
            "broId": point.tube.bro_id,
            "tubeNumber": point.tube.tube_number,
        }
        results.append(
            create_follow_up(removal, "GMN", "GMN_MeasuringPointEndDate", gmn, end_date)
        )
    log_results(removal, results)


def related(relations: dict, domain: str) -> list[dict]:
    """The GLDs, FRDs or GMNs of all tubes; one can be listed at several tubes."""
    found = {}
    for tube in relations["monitoringTubeReferences"]:
        for ref in tube[f"{domain}References"]:
            found[ref["broId"]] = ref
    return list(found.values())


def open_dossiers(relations: dict, domain: str, params: dict | None = None):
    """The BRO keeps listing a GLD or FRD after its closure: leave those out."""
    result = []
    for ref in related(relations, domain):
        xml = client.get_text(f"/gm/{domain}/v1/objects/{ref['broId']}", params)
        # {*} = in any XML namespace
        status = fromstring(xml).findtext(".//{*}registrationStatus")
        if status != "voltooid":
            result.append(ref)
    return result


def current_measuring_points(relations: dict, well: str):
    """Measuring points that still refer to the well, each with its GMN.

    Excludes points that have ended or have been moved to another well.
    """
    result = []
    for gmn in related(relations, "gmn"):
        net = parse_gmn_response(fetch_gmn_xml(gmn["broId"]))
        if net.ended:
            continue
        for point in net.active_measuring_points.values():
            if point.tube and point.tube.bro_id == well:
                result.append((gmn, point))
    return result


def create_follow_up(
    removal: UploadTask,
    domain: str,
    registration_type: str,
    registration: dict,
    sourcedocument_data: dict,
) -> tuple[str, str]:
    """One upload task, in the project and organisation of the removal.

    Regime and accountable party come from the registration itself (GLD, FRD
    or GMN).

    Skipped when a task of this type for this registration already exists, or
    when it belongs to another party than the organisation or the one it
    delivered the removal for.

    Returns a label for the log, and what happened.
    """
    bro_id = registration["broId"]
    label = f"{registration_type} {bro_id}"
    reference = f"{registration_type}_{bro_id}"
    existing = UploadTask.objects.filter(
        data_owner=removal.data_owner,
        registration_type=registration_type,
        metadata__broId=bro_id,
    )
    code = sourcedocument_data.get("measuringPointCode")
    if code:
        # All points of a net share its broId; the code tells them apart.
        label += f" {code}"
        reference += f"_{code}"
        existing = existing.filter(sourcedocument_data__measuringPointCode=code)

    party = registration["accountableParty"]
    our_parties = [
        removal.data_owner.kvk_number,
        removal.metadata.get("deliveryAccountableParty"),
    ]
    if party not in our_parties:
        return f"{label} (KvK {party})", "other"
    if existing.exists():
        return label, "skipped"

    UploadTask.objects.create(
        data_owner=removal.data_owner,
        project_number=removal.project_number,
        bro_domain=domain,
        registration_type=registration_type,
        request_type="registration",
        metadata={
            "requestReference": f"{reference}_na_{removal.bro_id}",
            "qualityRegime": registration["characteristics"]["qualityRegime"],
            "deliveryAccountableParty": party,
            "broId": bro_id,
        },
        sourcedocument_data=sourcedocument_data,
    )
    return label, "created"


def log_results(removal: UploadTask, results: list[tuple[str, str]]) -> None:
    """Tell in the removal's log what followed."""
    created = [label for label, outcome in results if outcome == "created"]
    skipped = [label for label, outcome in results if outcome == "skipped"]
    others = [label for label, outcome in results if outcome == "other"]
    parts = []
    if created:
        parts.append(f"Vervolgtaken: {', '.join(created)}.")
    if skipped:
        parts.append(f"Overgeslagen, er is al een taak: {', '.join(skipped)}.")
    if others:
        parts.append(f"Niet gesloten, van een andere bronhouder: {', '.join(others)}.")
    add_to_log(removal, " ".join(parts) or "Geen gekoppelde registraties gevonden.")


def add_to_log(removal: UploadTask, line: str) -> None:
    """Saved with update(), so that the signal does not run again."""
    removal.log = f"{removal.log}\n{line}" if removal.log else line
    UploadTask.objects.filter(pk=removal.pk).update(log=removal.log)
