# BRO Workflow Context

This context prepares BRO corrections and comparisons and tracks the resulting upload work.

## Language

**WorkflowRun**:
A data-owner-owned correction or comparison operation whose state describes preparation and result generation.
_Avoid_: Celery task, UploadTask

**UploadTask**:
A BRO delivery operation created from prepared correction data or a confirmed comparison; its status describes delivery, not preparation.
_Avoid_: WorkflowRun

**Data Owner**:
The organization responsible for the BRO data and associated with the workflow and its resulting uploads.
_Avoid_: Client organization
