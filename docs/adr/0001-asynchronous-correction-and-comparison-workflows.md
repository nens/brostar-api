---
status: accepted
---

# Run correction and comparison preparation asynchronously

GLD correction and comparison requests perform slow BRO retrieval and processing inside Gunicorn requests; the observed 180-second worker kill is a Gunicorn timeout, not evidence of an OOM. Existing POST routes will accept work by creating an organization-scoped `WorkflowRun` and returning HTTP 202 with its UUID and status URL, while a dedicated, bounded Celery worker runs checkpointed preparation and creates linked `UploadTask`s without conflating preparation status with delivery status.

The run exposes queued, running, retrying, completed, partially failed, and failed states, plus its current stage and log. It retains compact comparison results (not raw XML) and all created UploadTask links for 30 days. It completes when preparation finishes; child delivery statuses remain independent. Transient BRO/network failures retry with a bounded two-hour window and can be explicitly resumed from a safe checkpoint; partial failures retain created children. Comparison confirmation behavior is unchanged, and clients poll status and fetch results separately.

Server-side submission idempotency is deferred; a client retry after a lost response may create a duplicate run or upload. Phase-level memory instrumentation is also deferred because the observed SIGKILL was caused by the Gunicorn request timeout; the worker remains bounded to limit resource contention.
