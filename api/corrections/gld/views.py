"""Views for the GLD correction endpoints.

Each view is thin: validate, fetch the current truth from the BRO, merge the
correction into it and create a GLD_Addition / replace UploadTask.
"""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api import models as api_models
from api.workflow_dispatch import create_and_dispatch_workflow

from ..exceptions import CorrectionValidationError, ObservationNotFound
from ..kvk import wants_organisation_kvk
from . import client, timespan
from .merging import measurement_from_payload, merge_measurements, merge_procedure
from .serializers import (
    GLDMeasurementCorrectionSerializer,
    GLDProcedureCorrectionSerializer,
)
from .xml_reader import ParsedGLD, ParsedObservation, parse_gld_response


class BaseGLDCorrectionView(APIView):
    """Shared plumbing for the GLD correction endpoints."""

    serializer_class: Any = None
    changed_key = "changed"

    def post(self, request: Request, gld_id: str, observation_id: str) -> Response:
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        organisation = self._get_organisation(request)
        return create_and_dispatch_workflow(
            request=request,
            data_owner=organisation,
            workflow_type="GLD_CORRECTION",
            input_data={
                "correction_type": (
                    "measurements"
                    if self.changed_key == "measurements_changed"
                    else "procedure"
                ),
                "gld_id": gld_id,
                "observation_id": observation_id,
                "payload": data,
                "use_organisation_kvk": wants_organisation_kvk(request, data),
            },
        )

    # ------------------------------------------------------------------ helpers

    def _get_organisation(self, request: Request) -> api_models.Organisation:
        profile = getattr(request.user, "userprofile", None)
        organisation = getattr(profile, "organisation", None)
        if not organisation:
            raise CorrectionValidationError(
                "Deze gebruiker is niet aan een organisatie gekoppeld."
            )
        return organisation

    def _fetch_observation(
        self, gld_id: str, observation_id: str
    ) -> tuple[ParsedGLD, ParsedObservation]:
        xml_string = client.fetch_observation_xml(gld_id, observation_id)
        parsed = parse_gld_response(xml_string)

        observation = parsed.get_observation(observation_id)
        if observation is None:
            raise ObservationNotFound(gld_id, observation_id)

        return parsed, observation

    def apply_correction(
        self,
        parsed: ParsedGLD,
        observation: ParsedObservation,
        data: dict[str, Any],
        request: Request | None,
    ) -> tuple[list[Any], dict[str, Any], tuple[str, str, str | None], int, list[str]]:
        raise NotImplementedError


@extend_schema(
    summary="Corrigeer metingen binnen een bestaande GLD-observatie",
    description=(
        "Valideert en accepteert de correctie asynchroon met HTTP 202. De "
        "WorkflowRun-status-URL en aparte result-URL staan in de response; de "
        "worker haalt de observatie op en maakt de GLD_Addition (replace) "
        "UploadTask aan."
    ),
    request=GLDMeasurementCorrectionSerializer,
)
class GLDMeasurementCorrectionView(BaseGLDCorrectionView):
    serializer_class = GLDMeasurementCorrectionSerializer
    changed_key = "measurements_changed"

    def apply_correction(
        self,
        parsed: ParsedGLD,
        observation: ParsedObservation,
        data: dict[str, Any],
        request: Request | None,
    ) -> tuple[list[Any], dict[str, Any], tuple[str, str, str | None], int, list[str]]:
        incoming = [
            measurement_from_payload(payload) for payload in data["measurements"]
        ]

        merged, changed, log = merge_measurements(observation.measurements, incoming)

        period = (
            observation.begin_position or "",
            observation.end_position or "",
            observation.result_time,
        )

        # Rule 5: only consult the other observations when a measurement falls
        # outside the current period of this observation.
        outside = timespan.times_outside_period(observation, merged)
        if outside:
            summaries = client.fetch_observation_summaries(parsed.bro_id or "")
            for measurement in outside:
                timespan.assert_best_fitting_observation(
                    observation, summaries, measurement
                )

            period = timespan.recalculate_period(merged)
            log.append(
                f"Observatieperiode bijgewerkt naar {period[0]} t/m {period[1]} "
                f"(resultTime {period[2]})."
            )

        return merged, observation.procedure(), period, changed, log


@extend_schema(
    summary="Corrigeer de procedure van een bestaande GLD-observatie",
    description=(
        "Valideert en accepteert de correctie asynchroon met HTTP 202. De "
        "WorkflowRun-status-URL en aparte result-URL staan in de response; de "
        "worker haalt de observatie op en maakt de GLD_Addition (replace) "
        "UploadTask aan."
    ),
    request=GLDProcedureCorrectionSerializer,
)
class GLDProcedureCorrectionView(BaseGLDCorrectionView):
    serializer_class = GLDProcedureCorrectionSerializer
    changed_key = "variables_changed"

    def apply_correction(
        self,
        parsed: ParsedGLD,
        observation: ParsedObservation,
        data: dict[str, Any],
        request: Request | None,
    ) -> tuple[list[Any], dict[str, Any], tuple[str, str, str | None], int, list[str]]:
        if observation.repeat_procedure:
            # CHECK: the BRO only delivers a reference (xlink:href) here, so the
            # original procedure values are unknown within this observation.
            raise CorrectionValidationError(
                f"Observatie {observation.observation_id} verwijst naar de procedure "
                f"van {observation.observation_process_id} en kan daarom niet los "
                "gecorrigeerd worden. Corrigeer de observatie waarin de procedure "
                "is vastgelegd."
            )

        merged, changed, log = merge_procedure(
            observation.procedure(), data["procedure"]
        )

        period = (
            observation.begin_position or "",
            observation.end_position or "",
            observation.result_time,
        )

        return observation.measurements, merged, period, changed, log
