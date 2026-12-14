"""After a well removal, close what hangs on that well (#244)."""

from api.models import UploadTask
from frd.models import FRD
from gld.models import GLD
from gmn.models import Measuringpoint


def close_related_objects(removal: UploadTask) -> None:
    """Create an upload task per registration on the removed well.

    This always happens. A measuring point that should move to a replacement
    well must be moved (GMN_TubeReference) before the removal: then it no
    longer counts as current and is left alone.
    """
    on_this_well = {"gmw_bro_id": removal.bro_id, "data_owner": removal.data_owner}
    results = []
    for gld in GLD.objects.filter(**on_this_well):
        results.append(create_follow_up(removal, "GLD", "GLD_Closure", gld, gld.bro_id))
    for frd in FRD.objects.filter(**on_this_well):
        results.append(create_follow_up(removal, "FRD", "FRD_Closure", frd, frd.bro_id))
    for point in current_measuring_points(on_this_well):
        results.append(
            create_follow_up(
                removal,
                "GMN",
                "GMN_MeasuringPointEndDate",
                point.gmn,
                f"{point.gmn.bro_id}_{point.measuringpoint_code}",
                {
                    "eventDate": removal.sourcedocument_data.get("eventDate"),
                    "measuringPointCode": point.measuringpoint_code,
                    "broId": point.gmw_bro_id,
                    "tubeNumber": int(point.tube_number),
                },
            )
        )
    add_to_log(removal, results)


def current_measuring_points(on_this_well: dict):
    """Measuring points that still refer to the well.

    A point that already moved to another well has a tube end date, one that
    ended has an end date. After an end date BROSTAR also stores a row for
    the end date itself, without end dates: that one does not count either.
    """
    return Measuringpoint.objects.filter(
        **on_this_well,
        tube_end_date__isnull=True,
        measuringpoint_end_date__isnull=True,
    ).exclude(event_type="GMN_MeasuringPointEndDate")


def create_follow_up(
    removal: UploadTask,
    domain: str,
    registration_type: str,
    registration,
    reference: str,
    sourcedocument_data: dict | None = None,
) -> tuple[str, bool]:
    """One upload task, in the project and organisation of the removal.

    Regime and accountable party come from the registration itself (GLD, FRD
    or GMN), and from the removal when the registration has none.

    Skipped when a task of this type for this registration already exists,
    whatever its status: the signal runs on every save of a completed
    removal, and a failed follow-up is retried by the user, not by BROSTAR.

    Returns a label for the log, and whether a task was created.
    """
    sourcedocument_data = sourcedocument_data or {}
    code = sourcedocument_data.get("measuringPointCode")
    label = " ".join(filter(None, [registration_type, registration.bro_id, code]))
    existing = UploadTask.objects.filter(
        data_owner=removal.data_owner,
        registration_type=registration_type,
        metadata__broId=registration.bro_id,
    )
    if code:
        # All points of a net share its broId; the code tells them apart.
        existing = existing.filter(sourcedocument_data__measuringPointCode=code)
    if existing.exists():
        return label, False
    UploadTask.objects.create(
        data_owner=removal.data_owner,
        project_number=removal.project_number,
        bro_domain=domain,
        registration_type=registration_type,
        request_type="registration",
        metadata={
            "requestReference": f"{registration_type}_{reference}_na_{removal.bro_id}",
            "qualityRegime": registration.quality_regime
            or removal.metadata.get("qualityRegime"),
            "deliveryAccountableParty": registration.delivery_accountable_party
            or removal.metadata.get("deliveryAccountableParty"),
            "broId": registration.bro_id,
        },
        sourcedocument_data=sourcedocument_data,
    )
    return label, True


def add_to_log(removal: UploadTask, results: list[tuple[str, bool]]) -> None:
    """Add one line to the removal's log about what followed.

    Saved with update(), so that the signal does not run again.
    """
    created = [label for label, is_new in results if is_new]
    skipped = [label for label, is_new in results if not is_new]
    parts = []
    if created:
        parts.append(f"Vervolgtaken: {', '.join(created)}.")
    if skipped:
        parts.append(f"Overgeslagen, er is al een taak: {', '.join(skipped)}.")
    line = " ".join(parts) or "Geen gekoppelde registraties gevonden."
    removal.log = f"{removal.log}\n{line}" if removal.log else line
    UploadTask.objects.filter(pk=removal.pk).update(log=removal.log)
