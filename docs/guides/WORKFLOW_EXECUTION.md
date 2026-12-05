# Workflow Execution — Guide

How workflow execution actually works in this codebase (Automation Core + Service Layer). This guide
describes implemented behaviour only.

## Concepts
- **Task** — a registered unit of work (`TaskMetadata` with input/output Pydantic schemas and a
  handler). Registered in `TaskRegistry` via `create_default_registry()`.
- **Workflow definition** — a DAG of nodes referencing tasks, with typed input mappings
  (`LiteralInput` or `NodeOutputReference`).
- **Compiled plan** — immutable, topologically ordered plan produced by `WorkflowCompiler`.
- **Execution** — `SequentialWorkflowExecutor` runs nodes one by one, resolving inputs and invoking
  handlers.

## The shipped workflow: ISO Document Processing
`iso27001.document_processing` (`src/iso_assistant/automation/workflows/iso27001.py`) runs:

1. **extract** — `iso27001.document_extraction`: base64 document → `raw_text` (PDF/DOCX/XLSX).
2. **prepare** — `iso27001.document_text_preparation`: deterministic normalization → `prepared_text`.
3. **chunk** — `iso27001.document_text_chunking`: overlapping character chunks with offsets.

Semantic analysis is intentionally **not** in this workflow until a `DocumentAnalyzer` is registered.

## Running a workflow (programmatic)
```python
from iso_assistant.services.automation_service import AutomationService
from iso_assistant.automation.workflows.iso27001 import ISO_DOCUMENT_PROCESSING_WORKFLOW

service = AutomationService()  # builds default runtime lazily
result = service.execute_workflow(
    db,                      # live SQLAlchemy Session
    ISO_DOCUMENT_PROCESSING_WORKFLOW,
    project_id,              # caller must be a member
    user_context,            # revalidated against db
    external_inputs={"filename": {"filename": "policy.pdf"},
                     "content_b64": {"content_b64": "<base64>"}},
    correlation_id=None,     # optional UUID
)
```

`execute_workflow` enforces, in order: definition type → trusted context → project access →
per-task permission union. Only then does it compile and execute.

## Input contract for the ISO workflow
- `filename` (str) and `content_b64` (str, base64). Size is bounded by `settings.max_file_size_bytes`
  (pre- and post-decode checks).

## Result
`ExecutionResult` carries `state`, `node_outputs`, optional `error`, and `observer_errors`.
- **Success:** `error is None`; every node output present.
- **Failure:** structured `ExecutionErrorInfo` (exception type, message, node id); workflow `FAILED`.
- Runtime errors are **captured, not raised**. Authorization/validation failures raise **before** any
  handler runs.

## Persistence
By default (`persist=True`) a `DatabasePersistenceObserver` writes the run and node rows and audits
lifecycle actions. Persistence failures are isolated in `observer_errors` and never change status.

## Concurrency
Each call uses an **isolated** executor; the shared runtime is never mutated. Concurrent runs are safe.

## Limitations
- Sequential only; no retry execution (`RetryPolicy` declared, not acted on).
- No worker/queue/scheduler; execution is synchronous and in-process.
- No checkpoint/resume.

## Related
- [Automation Center guide](AUTOMATION_CENTER_GUIDE.md)
- [History & recovery](WORKFLOW_HISTORY_AND_RECOVERY.md)
- ADRs `decisions/0004`, `0005`, `0006`, `0008`