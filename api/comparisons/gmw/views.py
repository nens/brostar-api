import re

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api import models as api_models
from api.bro_upload.upload_datamodels import UploadTaskMetadata
from api.comparisons.gmn.serializers import today_nl

from . import client
from .compare import Action, compare
from .serializers import GMWComparisonSerializer
from .xml_reader import ParsedGMW, parse_gmw_response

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
        "Stuur (een deel van) de huidige stand van de put, met dezelfde veldnamen "
        "als GMW_Construction; wat ontbreekt, wordt niet vergeleken. Per verschil "
        "bepaalt event_date (standaard vandaag) wat er gebeurt: dezelfde datum als "
        "waarop de BRO-waarde is gezet wordt een correctie (replace) van die "
        "gebeurtenis, een latere datum een nieuwe gebeurtenis. Bij een andere "
        "bovenkant buis geef je tube_changed: true (opgelengd of ingekort, de "
        "richting bepaalt welke) of false (opnieuw ingemeten). Een ander maaiveld "
        "is een nieuwe inmeting, of GMW_Shift bij meer dan 50 cm. Zonder "
        "meetmethode geldt die uit de BRO. Zonder confirm geeft dit endpoint de acties (200) en maakt het niets aan; met "
        "confirm=true maakt het een uploadtaak per actie (201). Met removal_date "
        "(als enige wijziging) wordt de put opgeruimd; een geslaagde GMW_Removal "
        "start automatische acties voor andere domeinen."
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
        gmw = parse_gmw_response(
            client.fetch_gmw_xml(gmw_id, full_history=False),
            client.fetch_gmw_xml(gmw_id, full_history=True),
        )

        actions, errors = compare(gmw, data, today=today_nl())
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)

        if not data["confirm"] or not actions:
            return Response({"actions": [action.to_dict() for action in actions]})

        created = []
        for action in actions:
            upload_task = api_models.UploadTask.objects.create(
                data_owner=organisation,
                bro_domain="GMW",
                project_number=data["project_number"],
                registration_type=action.registration_type,
                request_type=action.request_type,
                metadata=build_metadata(gmw, action, data["correction_reason"]),
                sourcedocument_data=action.sourcedocument,
            )
            created.append({**action.to_dict(), "uuid": str(upload_task.uuid)})

        return Response({"actions": created}, status=status.HTTP_201_CREATED)

    def _get_organisation(self, request: Request) -> api_models.Organisation:
        profile = getattr(request.user, "userprofile", None)
        organisation = getattr(profile, "organisation", None)
        if not organisation:
            raise ValidationError(
                "Deze gebruiker is niet aan een organisatie gekoppeld."
            )
        return organisation
