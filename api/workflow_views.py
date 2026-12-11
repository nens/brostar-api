from uuid import UUID

from django.db import transaction
from django.http import Http404
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import WorkflowRun
from api.workflow_dispatch import _dispatch, workflow_urls


class WorkflowRunStatusSerializer(serializers.ModelSerializer):
    type = serializers.CharField(source="workflow_type", read_only=True)
    upload_task_uuids = serializers.SerializerMethodField()

    class Meta:
        model = WorkflowRun
        fields = [
            "uuid",
            "type",
            "state",
            "stage",
            "log",
            "error",
            "created",
            "updated",
            "started_at",
            "finished_at",
            "upload_task_uuids",
        ]
        read_only_fields = fields

    def get_upload_task_uuids(self, instance: WorkflowRun) -> list[str]:
        return [
            str(uuid)
            for uuid in instance.upload_tasks.order_by("created", "uuid").values_list(
                "uuid", flat=True
            )
        ]


def get_owned_run(request: Request, run_uuid: UUID) -> WorkflowRun:
    organisation = getattr(
        getattr(request.user, "userprofile", None), "organisation", None
    )
    if organisation is None:
        raise Http404
    try:
        return WorkflowRun.objects.get(uuid=run_uuid, data_owner=organisation)
    except WorkflowRun.DoesNotExist as exc:
        raise Http404 from exc


class WorkflowRunStatusView(APIView):
    def get(self, request: Request, uuid: UUID) -> Response:
        run = get_owned_run(request, uuid)
        response = Response(WorkflowRunStatusSerializer(run).data)
        if run.state in {"QUEUED", "RUNNING", "RETRYING"}:
            response["Retry-After"] = "5"
        return response


class WorkflowRunResultView(APIView):
    def get(self, request: Request, uuid: UUID) -> Response:
        run = get_owned_run(request, uuid)
        if run.state == "COMPLETED" and run.result_data:
            return Response(run.result_data)

        body = {
            "state": run.state,
            "detail": "The workflow result is not available.",
        }
        if run.error:
            body["error"] = run.error
        if run.state in {"FAILED", "PARTIALLY_FAILED"} and run.result_data:
            body["result"] = run.result_data
        response = Response(body, status=status.HTTP_409_CONFLICT)
        if run.state in {"QUEUED", "RUNNING", "RETRYING"}:
            response["Retry-After"] = "5"
        return response


class WorkflowRunResumeView(APIView):
    def post(self, request: Request, uuid: UUID) -> Response:
        with transaction.atomic():
            run = get_owned_run(request, uuid)
            run = WorkflowRun.objects.select_for_update().get(uuid=run.uuid)
            if run.state not in {"FAILED", "PARTIALLY_FAILED"}:
                return Response(
                    {
                        "state": run.state,
                        "detail": "Only failed workflow runs can be resumed.",
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            run.state = "QUEUED"
            run.stage = "queued"
            run.error = ""
            run.log = "Workflow resume queued."
            run.retry_started_at = None
            run.started_at = None
            run.finished_at = None
            run.save(
                update_fields=[
                    "state",
                    "stage",
                    "error",
                    "log",
                    "retry_started_at",
                    "started_at",
                    "finished_at",
                    "updated",
                ]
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
