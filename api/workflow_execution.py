import json
import logging
from types import SimpleNamespace
from typing import Any

from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from api import models as api_models
from api.comparisons.gmn import client as gmn_client
from api.comparisons.gmn.compare import compare as compare_gmn
from api.comparisons.gmn.serializers import GMNComparisonSerializer, today_nl
from api.comparisons.gmn.views import build_metadata as build_gmn_metadata
from api.comparisons.gmn.xml_reader import parse_gmn_response
from api.comparisons.gmw import client as gmw_client
from api.comparisons.gmw.compare import compare as compare_gmw
from api.comparisons.gmw.serializers import GMWComparisonSerializer
from api.comparisons.gmw.views import build_metadata as build_gmw_metadata
from api.comparisons.gmw.xml_reader import parse_gmw_response
from api.corrections.exceptions import BROUnavailable
from api.corrections.gld.builder import build_addition, build_metadata
from api.corrections.gld.serializers import (
    GLDMeasurementCorrectionSerializer,
    GLDProcedureCorrectionSerializer,
)
from api.corrections.gld.views import (
    GLDMeasurementCorrectionView,
    GLDProcedureCorrectionView,
)
from api.corrections.kvk import resolve_investigator_kvk

logger = logging.getLogger("general")

RETRY_WINDOW_SECONDS = 2 * 60 * 60
RETRY_BASE_SECONDS = 60
RETRY_MAX_SECONDS = 60 * 60


class PermanentWorkflowError(Exception):
    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("\n".join(errors))


def _json_compatible(value: Any) -> Any:
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def _prepare_gld(run: api_models.WorkflowRun) -> dict[str, Any]:
    request_data = run.input_data["payload"]
    correction_type = run.input_data["correction_type"]
    if correction_type == "measurements":
        serializer_class = GLDMeasurementCorrectionSerializer
        view = GLDMeasurementCorrectionView()
        changed_key = "measurements_changed"
    else:
        serializer_class = GLDProcedureCorrectionSerializer
        view = GLDProcedureCorrectionView()
        changed_key = "variables_changed"

    serializer = serializer_class(data=request_data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    run.stage = "fetching_bro_data"
    run.log = "BRO observatie ophalen."
    run.save(update_fields=["stage", "log", "updated"])

    parsed, observation = view._fetch_observation(
        run.input_data["gld_id"], run.input_data["observation_id"]
    )
    measurements, procedure, period, changed, log = view.apply_correction(
        parsed, observation, data, None
    )
    investigator_kvk, kvk_log = resolve_investigator_kvk(
        user=SimpleNamespace(userprofile=SimpleNamespace(organisation=run.data_owner)),
        explicit_kvk=data.get("investigator_kvk"),
        use_organisation_kvk=(
            run.input_data.get("use_organisation_kvk", False)
            or data.get("use_organisation_kvk", False)
        ),
        delivery_accountable_party=observation.investigator_kvk
        or parsed.delivery_accountable_party,
        fallback_label="principalInvestigator"
        if observation.investigator_kvk
        else "deliveryAccountableParty",
    )
    log.append(kvk_log)

    metadata = build_metadata(parsed, data["correction_reason"])
    addition = build_addition(
        observation=observation,
        procedure=procedure,
        measurements=measurements,
        investigator_kvk=investigator_kvk,
        begin_position=period[0],
        end_position=period[1],
        result_time=period[2],
    )
    return {
        "response": {changed_key: changed, "log": "\n".join(log)},
        "uploads": [
            {
                "bro_domain": "GLD",
                "project_number": data["project_number"],
                "registration_type": "GLD_Addition",
                "request_type": "replace",
                "metadata": metadata.model_dump(by_alias=True),
                "sourcedocument_data": addition.model_dump(mode="json", by_alias=True),
            }
        ],
    }


def _prepare_gmw(run: api_models.WorkflowRun) -> dict[str, Any]:
    serializer = GMWComparisonSerializer(data=run.input_data["payload"])
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    run.stage = "fetching_bro_data"
    run.log = "GMW ophalen bij BRO."
    run.save(update_fields=["stage", "log", "updated"])
    gmw = parse_gmw_response(
        gmw_client.fetch_gmw_xml(run.input_data["gmw_id"], full_history=False),
        gmw_client.fetch_gmw_xml(run.input_data["gmw_id"], full_history=True),
    )
    actions, errors = compare_gmw(gmw, data, today=today_nl())
    if errors:
        raise PermanentWorkflowError(errors)

    response_actions = [action.to_dict() for action in actions]
    uploads = []
    if data["confirm"]:
        for index, action in enumerate(actions):
            uploads.append(
                {
                    "action_index": index,
                    "bro_domain": "GMW",
                    "project_number": data["project_number"],
                    "registration_type": action.registration_type,
                    "request_type": action.request_type,
                    "metadata": build_gmw_metadata(
                        gmw, action, data["correction_reason"]
                    ),
                    "sourcedocument_data": action.sourcedocument,
                }
            )
    return {"response": {"actions": response_actions}, "uploads": uploads}


def _prepare_gmn(run: api_models.WorkflowRun) -> dict[str, Any]:
    serializer = GMNComparisonSerializer(data=run.input_data["payload"])
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    run.stage = "fetching_bro_data"
    run.log = "GMN ophalen bij BRO."
    run.save(update_fields=["stage", "log", "updated"])
    gmn = parse_gmn_response(gmn_client.fetch_gmn_xml(run.input_data["gmn_id"]))
    actions, errors = compare_gmn(
        gmn,
        data["measuring_points"],
        default_event_date=data["event_date"],
        today=today_nl(),
    )
    if errors:
        raise PermanentWorkflowError(errors)

    response_actions = [action.to_dict() for action in actions]
    uploads = []
    if data["confirm"]:
        for index, action in enumerate(actions):
            uploads.append(
                {
                    "action_index": index,
                    "bro_domain": "GMN",
                    "project_number": data["project_number"],
                    "registration_type": action.registration_type,
                    "request_type": "registration",
                    "metadata": build_gmn_metadata(gmn, action),
                    "sourcedocument_data": action.sourcedocument(),
                }
            )
    return {"response": {"actions": response_actions}, "uploads": uploads}


def _prepare(run: api_models.WorkflowRun) -> dict[str, Any]:
    if run.workflow_type == "GLD_CORRECTION":
        return _prepare_gld(run)
    if run.workflow_type == "GMW_COMPARISON":
        return _prepare_gmw(run)
    if run.workflow_type == "GMN_COMPARISON":
        return _prepare_gmn(run)
    raise ValueError(f"Unknown workflow type: {run.workflow_type}")


def _get_or_create_upload(
    run: api_models.WorkflowRun, upload_data: dict[str, Any], action_key: str
) -> api_models.UploadTask:
    defaults = {
        key: value for key, value in upload_data.items() if key != "action_index"
    }
    defaults.update({"data_owner": run.data_owner})
    try:
        with transaction.atomic():
            upload_task, _ = api_models.UploadTask.objects.get_or_create(
                workflow_run=run,
                workflow_action_key=action_key,
                defaults=defaults,
            )
    except IntegrityError:
        upload_task = api_models.UploadTask.objects.get(
            workflow_run=run, workflow_action_key=action_key
        )
    return upload_task


def _complete_prepared(run: api_models.WorkflowRun, prepared: dict[str, Any]) -> None:
    result = _json_compatible(prepared["response"])
    uploads = prepared["uploads"]
    for index, upload_data in enumerate(uploads):
        run.stage = f"creating_upload_task_{index + 1}_of_{len(uploads)}"
        run.log = f"UploadTask {index + 1} van {len(uploads)} aanmaken."
        run.save(update_fields=["stage", "log", "updated"])
        action_index = upload_data.get("action_index")
        key = str(action_index if action_index is not None else index)
        upload_task = _get_or_create_upload(run, upload_data, key)
        if run.workflow_type == "GLD_CORRECTION":
            result["uuid"] = str(upload_task.uuid)
        else:
            result["actions"][action_index]["uuid"] = str(upload_task.uuid)
        run.result_data = result
        run.save(update_fields=["result_data", "updated"])

    run.result_data = result
    run.checkpoint_data = {}
    run.state = "COMPLETED"
    run.stage = "completed"
    run.error = ""
    run.log = "Workflow completed."
    run.finished_at = timezone.now()
    run.save(
        update_fields=[
            "result_data",
            "checkpoint_data",
            "state",
            "stage",
            "error",
            "log",
            "finished_at",
            "updated",
        ]
    )


def _mark_failed(run: api_models.WorkflowRun, error: Exception) -> None:
    run.state = "PARTIALLY_FAILED" if run.upload_tasks.exists() else "FAILED"
    run.stage = "failed"
    run.error = str(error)
    run.log = f"Workflow failed: {error}"
    if isinstance(error, PermanentWorkflowError):
        run.result_data = {"errors": error.errors}
    elif not run.result_data and run.checkpoint_data.get("prepared"):
        run.result_data = _json_compatible(run.checkpoint_data["prepared"]["response"])
    run.finished_at = timezone.now()
    run.save(
        update_fields=[
            "state",
            "stage",
            "error",
            "log",
            "result_data",
            "finished_at",
            "updated",
        ]
    )


def execute_workflow_run(run_uuid: str, task: Any) -> None:
    run = api_models.WorkflowRun.objects.select_related("data_owner").get(uuid=run_uuid)
    run.state = "RUNNING"
    run.stage = "preparing"
    if run.started_at is None:
        run.started_at = timezone.now()
    run.save(update_fields=["state", "stage", "started_at", "updated"])

    try:
        prepared = run.checkpoint_data.get("prepared")
        if prepared is None:
            prepared = _json_compatible(_prepare(run))
            run.checkpoint_data = {"prepared": prepared}
            run.stage = "prepared"
            run.log = "Workflow preparation completed."
            run.save(update_fields=["checkpoint_data", "stage", "log", "updated"])
        _complete_prepared(run, prepared)
    except BROUnavailable as error:
        now = timezone.now()
        retry_started_at = run.retry_started_at or now
        elapsed = (now - retry_started_at).total_seconds()
        remaining = RETRY_WINDOW_SECONDS - elapsed
        if remaining <= 0:
            _mark_failed(run, error)
            return

        run.state = "RETRYING"
        run.stage = "waiting_for_bro_retry"
        run.error = str(error)
        run.log = "BRO tijdelijk niet beschikbaar; workflow wordt opnieuw geprobeerd."
        run.retry_started_at = retry_started_at
        run.save(
            update_fields=[
                "state",
                "stage",
                "error",
                "log",
                "retry_started_at",
                "updated",
            ]
        )
        delay = min(
            RETRY_BASE_SECONDS * (2**task.request.retries),
            RETRY_MAX_SECONDS,
            max(1, int(remaining)),
        )
        raise task.retry(exc=error, countdown=delay)
    except (PermanentWorkflowError, APIException) as error:
        _mark_failed(run, error)
    except Exception as error:
        logger.exception("Workflow run %s failed", run.uuid)
        _mark_failed(run, error)
        raise
