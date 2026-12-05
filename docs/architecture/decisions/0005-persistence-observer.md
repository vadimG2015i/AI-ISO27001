# ADR 0005 — PersistenceObserver write-through

**Status:** Accepted (confirmed in code)

## Context
Workflow state must be durable for history and recovery, but the generic Core must not depend on a
database. The persistence concern should be pluggable and optional.

## Decision
Define a `PersistenceObserver` protocol with five lifecycle callbacks (`on_workflow_start`,
`on_node_start`, `on_node_success`, `on_node_failure`, `on_workflow_finish`). The executor invokes the
observer (if any) at each transition. The concrete `DatabasePersistenceObserver` writes
`workflow_runs` / `workflow_node_runs` write-through and audits lifecycle actions.

## Consequences
- Core stays persistence-agnostic; persistence is an opt-in observer.
- Persistence is synchronous and transactional (see ADR 0007).
- Observer failures are isolated (see ADR 0008) and never change workflow status.

## Current implementation status
Implemented. `observer.py` defines the protocol; `workflow_persistence_observer.py` implements it;
`AutomationService` attaches it by default (`persist=True`).

## Related code / tests
- `src/iso_assistant/automation/execution/observer.py`
- `src/iso_assistant/services/workflow_persistence_observer.py`
- `tests/unit/automation/execution/test_observer_contracts.py`,
  `tests/unit/test_workflow_persistence.py`