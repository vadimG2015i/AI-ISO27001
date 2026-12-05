# TASK 6.4.2 Stage 2 — End-to-End Correlation

## Status

PASS

## Objective

Propagate one correlation identifier through the application workflow launch path, Automation Core execution context, persistence observer, operational logs, and AI provider calls without changing workflow semantics, authorization, database schema, or dependencies.

## Scope Delivered

- Added a `contextvars`-based correlation context utility.
- Added `correlation_id` to text and JSON operational log output.
- Attached the active correlation id to log records for downstream handlers.
- Resolved a correlation id at the application workflow launch point.
- Passed the resolved id into `ExecutionContext` and the persistence observer.
- Wrapped executor and findings persistence in the correlation context.
- Added workflow lifecycle logs for start, node start, node success/failure, and finish.
- Added safe Ollama adapter start/success logs.
- Kept AI `request_id` separate from workflow `correlation_id`.
- Added focused unit and workflow correlation tests.

## Correlation Semantics

- `use_correlation_id(value)` sets a context-local value and restores the previous value on exit.
- Empty or whitespace-only values are treated as absent.
- Nested contexts restore the outer value.
- Sequential operations do not inherit a previous operation's id.
- `AutomationService.execute_workflow` uses the caller-provided id when present, otherwise generates a UUID.
- The resolved id is stored on `WorkflowRun.correlation_id` and passed to `ExecutionContext.correlation_id`.
- AI request ids remain provider-generated per-call identifiers and are not reused as workflow correlation ids.

## Files Changed

### Source

- `src/iso_assistant/utils/correlation.py` — new correlation context utility.
- `src/iso_assistant/utils/logger.py` — correlation-aware formatters and record filter.
- `src/iso_assistant/services/automation_service.py` — resolve and wrap workflow execution in correlation context.
- `src/iso_assistant/services/workflow_persistence_observer.py` — lifecycle logs.
- `src/iso_assistant/llm/ollama_adapter.py` — safe request lifecycle logs.

### Tests

- `tests/unit/test_correlation.py` — context variable behavior.
- `tests/unit/test_logging.py` — text/JSON correlation fields and no-context safety.
- `tests/unit/test_workflow_correlation.py` — workflow and AI correlation integration.

## Validation

- Focused correlation/logging/workflow/LLM tests: `76 passed in 4.33s`.
- Full suite: `1529 passed, 7 skipped, 1 warning in 271.63s`.
- Ruff check on all Stage 2 changed files: clean.
- Ruff format check on all Stage 2 changed files: clean.

## Safety Review

- No database schema or migration changes.
- No dependency changes.
- No authentication, RBAC, or `UserContext` changes.
- No Automation Core workflow semantics changed.
- No new provider or external service calls.
- No secrets or document content added to logs.
- Existing text/JSON formatters still omit exception bodies and tracebacks.
- No commit, push, reset, checkout, clean, stash, or restore performed.

## Remaining Limitations

- Live Ollama behavior remains unverified; tests use a mocked HTTP transport.
- Repository-wide Ruff still reports pre-existing findings outside Stage 2 changed files; Stage 2 changed files are clean.

## Full Sources

See `docs/reports/task_6_4_2/TASK_6_4_2_STAGE_2_CORRELATION_FULL_SOURCES.md`.