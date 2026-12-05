# ADR 0006 — A separate executor instance per run

**Status:** Accepted (confirmed in code)

## Context
The executor holds an observer reference. If a single shared executor were reused across concurrent
runs, one run's observer (and its error list / DB session) could leak into another run.

## Decision
`AutomationService` builds a **fresh `SequentialWorkflowExecutor` per invocation** from the shared,
immutable registry and resolver. The shared runtime executor is **never mutated**. Lazy runtime init
is guarded by a `threading.Lock` (double-checked).

## Consequences
- Concurrent executions cannot exchange lifecycle events or persistence state.
- Small per-call allocation cost (acceptable).
- The shared runtime remains safe to reuse after concurrent use.

## Current implementation status
Implemented in `AutomationService.execute_workflow` (isolated executor) and `_get_runtime`
(lock-guarded lazy init).

## Related code / tests
- `src/iso_assistant/services/automation_service.py`
- `tests/unit/test_workflow_history_and_concurrency.py::test_concurrent_executions_isolated`,
  `test_concurrent_observer_failure_isolated`