from typing import Any

from rest_framework import serializers

from api.bro_upload.type_helpers import CorrectionReasonOptions
from api.comparisons.gmn.serializers import today_nl
from api.corrections.serializers import normalize_keys

from . import compare as c

GROUND_LEVEL_CAUSES = [
    c.SHIFT,
    c.GROUND_LEVEL,
    c.GROUND_LEVEL_MEASURING,
    c.POSITIONS,
    c.POSITIONS_MEASURING,
]
TUBE_TOP_CAUSES = [
    c.LENGTHENING,
    c.SHORTENING,
    c.POSITIONS,
    c.POSITIONS_MEASURING,
    c.INSERTION,
]
INSERTED_PART = [
    "inserted_part_length",
    "inserted_part_diameter",
    "inserted_part_material",
]
CHANGE_FIELDS = [
    "owner",
    "well_head_protector",
    "ground_level_position",
    "ground_level_positioning_method",
    "ground_level_registration_type",
    "related_surveys",
    "monitoring_tubes",
]

NOT_PUBLIC = (
    "De onderhouder is niet publiek in de BRO en kan niet vergeleken worden. "
    "Gebruik een gewone uploadtaak (GMW_Maintainer)."
)
NO_ELECTRODES = (
    "Elektrodes worden nog niet vergeleken. Gebruik een gewone uploadtaak "
    "(GMW_ElectrodeStatus)."
)
UNSUPPORTED = {
    "maintenance_responsible_party": NOT_PUBLIC,
    "geo_ohm_cables": NO_ELECTRODES,
    "electrodes": NO_ELECTRODES,
}
NOT_COMPARED = (
    "Dit veld wordt niet vergeleken. Velden die alleen in de inrichting staan, "
    "zoals locatie of filterlengte, kunnen alleen met een gewone "
    "replace-uploadtaak gecorrigeerd worden."
)


def _reject_unknown(serializer: serializers.Serializer, data: Any) -> None:
    if not isinstance(data, dict):
        return
    unknown = sorted(set(data) - set(serializer.fields))
    if unknown:
        raise serializers.ValidationError(
            {key: [UNSUPPORTED.get(key, NOT_COMPARED)] for key in unknown}
        )


class ComparisonTubeSerializer(serializers.Serializer):
    tube_number = serializers.IntegerField(min_value=1)
    tube_status = serializers.CharField(required=False)
    tube_top_position = serializers.FloatField(required=False)
    tube_top_positioning_method = serializers.CharField(required=False)
    tube_top_registration_type = serializers.ChoiceField(
        TUBE_TOP_CAUSES, required=False
    )
    plain_tube_part_length = serializers.FloatField(required=False)
    inserted_part_length = serializers.FloatField(required=False)
    inserted_part_diameter = serializers.IntegerField(required=False)
    inserted_part_material = serializers.CharField(required=False)

    def to_internal_value(self, data: Any) -> Any:
        _reject_unknown(self, data)
        return super().to_internal_value(data)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        number = attrs["tube_number"]
        cause = attrs.get("tube_top_registration_type")
        if cause and "tube_top_position" not in attrs:
            raise serializers.ValidationError(
                f"buis {number}: tube_top_registration_type hoort bij "
                "tube_top_position."
            )
        if cause == c.INSERTION:
            missing = [key for key in INSERTED_PART if key not in attrs]
            if missing:
                raise serializers.ValidationError(
                    f"buis {number}: bij {c.INSERTION} zijn ook "
                    f"{', '.join(missing)} verplicht."
                )
        return attrs


class GMWComparisonSerializer(serializers.Serializer):
    project_number = serializers.CharField()
    event_date = serializers.DateField(required=False)
    removal_date = serializers.DateField(required=False)
    confirm = serializers.BooleanField(default=False)
    correction_reason = serializers.ChoiceField(
        list(CorrectionReasonOptions.__args__), default="eigenCorrectie"
    )
    owner = serializers.CharField(required=False)
    well_head_protector = serializers.CharField(required=False)
    ground_level_position = serializers.FloatField(required=False)
    ground_level_positioning_method = serializers.CharField(required=False)
    ground_level_registration_type = serializers.ChoiceField(
        GROUND_LEVEL_CAUSES, required=False
    )
    related_surveys = serializers.ListField(
        child=serializers.RegexField(
            r"^(BHR|CPT)\d{12}$",
            error_messages={
                "invalid": "Geen geldig BRO-ID van een booronderzoek of sondering, "
                "bijvoorbeeld BHR000000123456."
            },
        ),
        required=False,
    )
    monitoring_tubes = ComparisonTubeSerializer(many=True, required=False)

    def to_internal_value(self, data: Any) -> Any:
        data = normalize_keys(data)
        _reject_unknown(self, data)
        return super().to_internal_value(data)

    def validate_project_number(self, value: str) -> str:
        if not value.isdigit():
            raise serializers.ValidationError(
                "project_number mag alleen uit cijfers bestaan, bijvoorbeeld '1255'."
            )
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if "removal_date" in attrs:
            others = [key for key in ["event_date", *CHANGE_FIELDS] if key in attrs]
            if others:
                raise serializers.ValidationError(
                    "removal_date kan alleen zonder andere wijzigingen; haal "
                    f"{', '.join(others)} weg en stuur die in een eigen request."
                )
            return attrs
        if (
            "ground_level_registration_type" in attrs
            and "ground_level_position" not in attrs
        ):
            raise serializers.ValidationError(
                "ground_level_registration_type hoort bij ground_level_position."
            )
        attrs.setdefault("event_date", today_nl())
        return attrs
