"""After a well removal, close what hangs on that well (#244)."""

from api.models import UploadTask
from gld.models import GLD


def close_related_objects(removal: UploadTask) -> None:
    """Create an upload task per registration on the removed well.

    Only when the user ticked closeRelatedObjects: a removed well is often
    replaced, and its measuring point then moves to the new well instead.
    """
    if not removal.metadata.get("closeRelatedObjects"):
        return
    for gld in GLD.objects.filter(
        gmw_bro_id=removal.bro_id, data_owner=removal.data_owner
    ):
        create_follow_up(removal, "GLD", "GLD_Closure", gld)


def create_follow_up(removal: UploadTask, domain: str, registration_type: str, obj):
    """One upload task, in the project and organisation of the removal."""
    UploadTask.objects.create(
        data_owner=removal.data_owner,
        project_number=removal.project_number,
        bro_domain=domain,
        registration_type=registration_type,
        request_type="registration",
        metadata={
            "requestReference": f"{registration_type}_{obj.bro_id}_na_{removal.bro_id}",
            "qualityRegime": obj.quality_regime
            or removal.metadata.get("qualityRegime"),
            "deliveryAccountableParty": obj.delivery_accountable_party
            or removal.metadata.get("deliveryAccountableParty"),
            "broId": obj.bro_id,
        },
        sourcedocument_data={},
    )
