import re

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api import models as api_models
from api.bro_upload.upload_datamodels import UploadTaskMetadata
from api.workflow_dispatch import create_and_dispatch_workflow

from .compare import Action
from .serializers import GMWComparisonSerializer
from .xml_reader import ParsedGMW

GMW_ID = re.compile(r"GMW\d{12}")


def build_metadata(gmw: ParsedGMW, action: Action, correction_reason: str) -> dict:
    return UploadTaskMetadata(
        request_reference=(
            f"{gmw.bro_id}_{action.registration_type}_{action.event_date.isoformat()}"
        ),
        delivery_accountable_party=gmw.delivery_accountable_party,
        bro_id=gmw.bro_id,
        quality_regime=gmw.quality_regime or "IMBRO",
        correction_reason=correction_reason
        if action.request_type == "replace"
        else None,
    ).model_dump(by_alias=True, exclude_none=True)


@extend_schema(
    summary="Vergelijk een GMW met de BRO en maak uploadtaken voor de verschillen",
    description=(
        "Accepteert de vergelijking asynchroon en geeft HTTP 202 met een "
        "WorkflowRun-status-URL en een aparte result-URL. De worker vergelijkt "
        "dezelfde velden en bevestigingsoptie als voorheen: zonder confirm worden "
        "acties als preview opgeslagen; met confirm worden UploadTasks aangemaakt. "
        "Eventuele BRO- of vergelijkingsfouten zijn via de WorkflowRun-status en "
        "result-URL beschikbaar."
    ),
    request=GMWComparisonSerializer,
)
class GMWComparisonView(APIView):
    def post(self, request: Request, gmw_id: str) -> Response:
        if not GMW_ID.fullmatch(gmw_id):
            raise ValidationError(
                f"{gmw_id} is geen geldig GMW-ID, bijvoorbeeld GMW000000083218."
            )

        serializer = GMWComparisonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        organisation = self._get_organisation(request)
        return create_and_dispatch_workflow(
            request=request,
            data_owner=organisation,
            workflow_type="GMW_COMPARISON",
            input_data={"gmw_id": gmw_id, "payload": data},
        )

    def _get_organisation(self, request: Request) -> api_models.Organisation:
        profile = getattr(request.user, "userprofile", None)
        organisation = getattr(profile, "organisation", None)
        if not organisation:
            raise ValidationError(
                "Deze gebruiker is niet aan een organisatie gekoppeld."
            )
        return organisation
