# Async Correction and Comparison Workflows

Implementation record for the accepted asynchronous workflow design. The checkboxes below track implementation and validation progress.

## Current progress

- Implemented the persisted WorkflowRun, dedicated Celery queue/worker, acceptance-only GLD/GMW/GMN POST routes, organization-scoped status/result/resume routes, retry/checkpoint behavior, child UploadTask linking, and scheduled 30-day cleanup.
- Added API, worker-resume, access-control, cleanup, and retry-exhaustion tests; retained the existing comparison/correction result assertions through the asynchronous result resource.
- Validation completed: Django system check, API migration consistency, Ruff, Python compilation, and 116 isolated correction/comparison behavior tests.
- Validation pending: database-backed API/worker tests and full suite. PostgreSQL rejects the configured `brostar` credentials on localhost; Docker Desktop is not accessible in this environment, so Compose and live broker/database end-to-end checks could not run.

## Context

GLD correction and GMW/GMN comparison views currently fetch BRO data and perform parsing/comparison before returning an HTTP response. The reported SIGKILL was Gunicorn killing a request worker at its configured 180-second timeout. This is not evidence of an OOM. Moving that work out of the request should address the observed timeout; it does not prove the workload will fit in a Celery worker's memory.

See [ADR 0001](docs/adr/0001-asynchronous-correction-and-comparison-workflows.md) for the accepted decision and [GLOSSARY.md](GLOSSARY.md) for terms.

## Agreed design

- Keep the existing POST routes, but make them acceptance-only. Create a durable `WorkflowRun`, enqueue processing, and return `202 Accepted` with the run UUID and status URL.
- Add `WorkflowRun` as a persisted parent operation, separate from both Celery execution and delivery `UploadTask`s. Store its data owner, stable business type (`GLD_CORRECTION`, `GMW_COMPARISON`, `GMN_COMPARISON`), state, stage, user-readable log/error, compact JSON result, timestamps, and links to all child UploadTasks.
- States: `QUEUED`, `RUNNING`, `RETRYING`, `COMPLETED`, `PARTIALLY_FAILED`, `FAILED`. `COMPLETED` means preparation/result generation is finished; child upload/delivery status remains independent.
- Scope status, result, and child-task data to the authenticated user's organization. Do not treat a UUID as authorization.
- Use a dedicated queue and Docker Compose worker in the same codebase, with bounded concurrency. Start conservatively (one worker process) and only increase concurrency after operational evidence supports it. Keep normal upload-delivery workers isolated from this work.
- Divide execution into durable, meaningful checkpoints. Do not send large XML through Celery messages or persist raw XML. Read-only retrieval/computation may be safely repeated; child UploadTask creation must checkpoint each created child so resume never recreates it.
- Preserve current semantics: GLD correction still initiates its existing upload work; comparison creates uploads only when confirmed. Persist comparison actions so an unconfirmed preview can be fetched after completion.
- Complete the parent when preparation is complete, not when child BRO delivery finishes. Expose all already-created UploadTask UUIDs even if a later stage fails.
- Retry transient BRO/network failures with bounded exponential backoff for at most two hours. Permanent failures become terminal. After exhaustion, allow explicit resume of the same run from a safe checkpoint.
- Provide polling only: status response includes state, stage, log, and every child UploadTask UUID. Keep comparison/correction result data on a separate result URL. Include `Retry-After` guidance where applicable.
- Retain WorkflowRun and result data for 30 days. Do not add server-side submission idempotency in this release; retries of a lost POST response can create duplicate runs/tasks. No phase-level memory instrumentation is in scope.
- The TypeScript frontend is not in this repository and is out of scope for this implementation; its consumer will need to adopt the new 202/status/result contract separately.

## Existing code landmarks

- GLD correction view: `api/corrections/gld/views.py`; helpers include `client.py`, `xml_reader.py`, `merging.py`, `matching.py`, and `builder.py`.
- GMW comparison: `api/comparisons/gmw/views.py`; GMN comparison: `api/comparisons/gmn/views.py`.
- Shared BRO fetch client: `api/corrections/client.py`.
- UploadTask model, serializer, viewset, and status actions: `api/models.py`, `api/serializers.py`, `api/views.py`.
- Organization scoping pattern: `api/mixins.py`. Check custom UUID actions carefully; some existing UploadTask actions query by UUID without organization filtering.
- Upload creation and Celery chain: `api/signals.py`, `api/tasks.py`.
- Celery and Compose worker configuration: `brostar_api/settings.py`, `docker-compose.yml`.
- Existing UploadTask cleanup policy: `api/management/commands/uploadtasks_cleanup.py`.

## Implementation sequence

### Phase 1 — Lock current behavior and add WorkflowRun persistence

- [x] Add regression tests for GLD correction and GMW/GMN comparison output, including comparison preview versus confirmed upload creation.
- [x] Add `WorkflowRun` model, state/type choices, migration, organization ownership, result JSON, stage/log/error/timestamps, and child UploadTask relationship. Keep the relationship nullable for pre-existing UploadTasks; deleting a WorkflowRun must not delete its child UploadTasks.
- [x] Add organization-scoped WorkflowRun serializer/queryset and tests proving users cannot read another organization's run, results, or child references.
- [x] Define and test the 30-day cleanup behavior for WorkflowRun/results. Preserve child UploadTasks if their parent run expires.

### Phase 2 — Build checkpointed worker execution

- [x] Add a Celery entry point that accepts only a WorkflowRun UUID, loads persisted inputs, updates run state/stage, and invokes the proper GLD/GMW/GMN workflow.
- [x] Move existing BRO retrieval, XML parsing, comparison/correction computation, and result generation behind worker-callable functions; preserve business behavior and avoid putting large XML in task arguments/results.
- [x] Persist compact comparison results and each child UploadTask relationship as it is created. Make retries/resume idempotent with respect to child creation, even though submission-level idempotency is deferred.
- [x] Classify transient network/BRO failures versus permanent validation/business failures. Implement bounded backoff with a two-hour retry budget; preserve checkpoint and child links after exhaustion.
- [x] Implement explicit resume of the same run from its last safe checkpoint and correct terminal state (`FAILED` versus `PARTIALLY_FAILED`).
- [x] Add coverage for retry state/exhaustion, manual resume, partial failure, and previously created UploadTask preservation without duplication. Database-backed execution remains pending.

### Phase 3 — Convert existing POST views to acceptance-only

- [x] Refactor GLD correction and GMW/GMN comparison POST handlers to validate the request, create a WorkflowRun for the requester's organization, enqueue it after the database transaction commits, and promptly return `202 Accepted` with UUID and status URL.
- [x] Keep route paths and request payloads unchanged where possible. Do not do BRO calls, large parsing, or comparison/correction work in the HTTP request.
- [x] Preserve confirmation behavior: preview comparisons queue computation and persist actions without making uploads; confirmed comparisons create child UploadTasks in the worker.
- [x] Ensure dispatch failure is surfaced and does not leave a run silently stuck in `QUEUED`; add a broker-dispatch failure test.

### Phase 4 — Add status and result resources

- [x] Add organization-scoped status retrieval with run UUID, type, state, stage, log/error, timestamps, and all child UploadTask UUIDs.
- [x] Add a separate organization-scoped result resource returning the existing eventual comparison/correction result shape.
- [x] Return useful polling semantics (`Retry-After` while queued/running/retrying) and clear behavior for unknown, unauthorized, incomplete-result, failed, and expired runs.
- [x] Add tests for scoped status/results, child references, pending-result behavior, preview output, and partial failure visibility.

### Phase 5 — Deploy safely and verify end-to-end

- [x] Add a dedicated Compose service consuming only the new workflow queue, with bounded initial concurrency and appropriate health checks. Do not route this queue to the normal upload worker.
- [x] Configure late acknowledgment/requeue on worker loss and document how to resume an exhausted run.
- [x] Schedule the 30-day cleanup command daily through Celery Beat.
- [ ] Run focused Django tests, relevant existing correction/comparison and task tests, lint/type checks configured by the project, and the full relevant suite when dependencies/services are available.
- [ ] Exercise the API contract end-to-end: POST returns promptly with `202`; polling reports state; result retrieval returns the computed data; child UploadTasks continue through the existing delivery flow.
- [ ] Deploy the backend and coordinate frontend adoption separately. Observe worker queue health, task completion, and container memory after rollout; investigate any actual Celery OOM using Docker/container and Linux host evidence rather than attributing it to the earlier Gunicorn timeout.

## Acceptance criteria

1. No BRO fetch, XML parsing, or comparison/correction computation runs inside the existing HTTP POST request.
2. The existing POST routes return a durable WorkflowRun UUID promptly with HTTP 202.
3. Authorized callers can poll status and separately fetch results; cross-organization reads are denied.
4. Comparison preview does not create UploadTasks; confirmation preserves its current upload behavior.
5. Every created UploadTask remains linked and visible through later partial failure, retry exhaustion, and resume; resume does not create duplicates.
6. Retryable failures use the bounded two-hour policy; permanent errors and partial failures are represented accurately.
7. Raw XML is neither sent through Celery messages nor stored as a WorkflowRun result.
8. The workflow queue is isolated from upload delivery and has bounded concurrency.
9. Workflow runs/results expire after 30 days without deleting child UploadTasks.

## Validation commands

Run from the `brostar-api` directory (use the project's configured environment):

```powershell
pytest -c pyproject.toml api/tests/test_tasks.py -q
pytest -c pyproject.toml api/tests/test_views.py -q
ruff check api
```

Add targeted test selectors/files for new WorkflowRun, correction, comparison, retry/resume, and access-control tests. Some existing tests require the configured PostgreSQL service; when unavailable, record that limitation and still run isolated tests.

## Prior work from the previous session

Before changing related behavior, verify these fixes remain present and covered:

- Missing BRO delivery status information now follows the existing Celery retry path instead of dereferencing `None`.
- BRO token `invalid_grant` is mapped to the user-facing credential error in `bro_errors`; that expected credential rejection is not emitted at error level to Sentry.
