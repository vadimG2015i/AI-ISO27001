# ADR 0008 — Safe handling of observer errors

**Status:** Accepted (confirmed in code)

## Context
Persistence is important but must never change the outcome of the workflow itself. A DB error in the
observer should not turn a successful workflow into a failed one, nor mask the real error.

## Decision
The executor invokes each observer callback inside an isolated `try/except`. Any exception is captured
as an immutable `ObserverError` (event name, node id, exception type, message) and appended to
`ExecutionResult.observer_errors`. It never propagates and never replaces the workflow error/status.
For `on_workflow_finish`, errors are appended after the result is built without altering status.

## Consequences
- Workflow status reflects the workflow, not the persistence layer.
- Persistence problems are observable via `observer_errors` (and logged), not silent.
- A failing primary observer skips the secondary for that event (chained observer).

## Current implementation status
Implemented in `SequentialWorkflowExecutor._notify` and `_ChainedObserver`.

## Related code / tests
- `src/iso_assistant/automation/execution/sequential_executor.py` (`_notify`)
- `src/iso_assistant/automation/execution/observer.py` (`ObserverError`)
- `src/iso_assistant/services/automation_service.py` (`_ChainedObserver`)
- `tests/unit/automation/execution/test_observer_contracts.py`,
  `tests/unit/test_workflow_history_and_concurrency.py::test_concurrent_observer_failure_isolated`