import json
import logging
from typing import Any

from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.reverse import reverse

from api.models import Organisation, WorkflowRun
from api.tasks import execute_workflow_run

logger = logging.getLogger("general")


def json_compatible(data: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


def workflow_urls(request: Request, run: WorkflowRun) -> dict[str, str]:
    kwargs = {"uuid": str(run.uuid)}
    return {
        "status_url": reverse("api:workflowrun-status", kwargs=kwargs, request=request),
        "result_url": reverse("api:workflowrun-result", kwargs=kwargs, request=request),
    }


def _dispatch(run: WorkflowRun) -> bool:
    try:
        execute_workflow_run.apply_async(
            args=[str(run.uuid)], queue="workflow", retry=False
        )
    except Exception:
        logger.exception("Could not dispatch workflow run %s", run.uuid)
        run.state = "FAILED"
        run.stage = "dispatch_failed"
        run.error = "The workflow could not be queued. Please try again."
        run.log = run.error
        run.finished_at = timezone.now()
        run.save(
            update_fields=[
                "state",
                "stage",
                "error",
                "log",
                "finished_at",
                "updated",
            ]
        )
        return False
    return True


def create_and_dispatch_workflow(
    request: Request,
    data_owner: Organisation,
    workflow_type: str,
    input_data: dict[str, Any],
) -> Response:
    with transaction.atomic():
        run = WorkflowRun.objects.create(
            data_owner=data_owner,
            workflow_type=workflow_type,
            stage="queued",
            log="Workflow queued.",
            input_data=json_compatible(input_data),
        )

    dispatched = _dispatch(run)
    body = {
        "uuid": str(run.uuid),
        "status": run.state,
        **workflow_urls(request, run),
    }
    if not dispatched:
        body["detail"] = run.error
        return Response(body, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response(body, status=status.HTTP_202_ACCEPTED)
