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
from .serializers import GMNComparisonSerializer
from .xml_reader import ParsedGMN

GMN_ID = re.compile(r"GMN\d{12}")


def build_metadata(gmn: ParsedGMN, action: Action) -> dict:
    return UploadTaskMetadata(
        request_reference=(
            f"{gmn.bro_id}_{action.registration_type}_"
            f"{action.measuring_point_code}_{action.event_date.isoformat()}"
        ),
        delivery_accountable_party=gmn.delivery_accountable_party,
        bro_id=gmn.bro_id,
        quality_regime=gmn.quality_regime or "IMBRO",
    ).model_dump(by_alias=True, exclude_none=True)


@extend_schema(
    summary="Vergelijk een GMN met de BRO en maak uploadtaken voor de verschillen",
    description=(
        "Accepteert de vergelijking asynchroon en geeft HTTP 202 met een "
        "WorkflowRun-status-URL en een aparte result-URL. Zonder confirm worden "
        "acties als preview opgeslagen; met confirm worden UploadTasks aangemaakt. "
        "Eventuele BRO- of vergelijkingsfouten zijn via de WorkflowRun-status en "
        "result-URL beschikbaar."
    ),
    request=GMNComparisonSerializer,
)
class GMNComparisonView(APIView):
    def post(self, request: Request, gmn_id: str) -> Response:
        if not GMN_ID.fullmatch(gmn_id):
            raise ValidationError(
                f"{gmn_id} is geen geldig GMN-ID, bijvoorbeeld GMN000000000703."
            )

        serializer = GMNComparisonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        organisation = self._get_organisation(request)
        return create_and_dispatch_workflow(
            request=request,
            data_owner=organisation,
            workflow_type="GMN_COMPARISON",
            input_data={"gmn_id": gmn_id, "payload": data},
        )

    def _get_organisation(self, request: Request) -> api_models.Organisation:
        profile = getattr(request.user, "userprofile", None)
        organisation = getattr(profile, "organisation", None)
        if not organisation:
            raise ValidationError(
                "Deze gebruiker is niet aan een organisatie gekoppeld."
            )
        return organisation
