# ADR 0007 — Transactional persistence observer

**Status:** Accepted (confirmed in code)

## Context
A workflow run and its node rows, plus the audit entry, must be consistent. Partial writes (run
without nodes, or change without audit) would corrupt history and recovery.

## Decision
`DatabasePersistenceObserver` performs **one commit per lifecycle event** via a short transaction
helper that rolls back and re-raises on error. The audit row is written in the **same transaction** as
the business change (the audit logger does not commit). `task_run_id` is never fabricated for
resolution-stage failures.

## Consequences
- Run/node/audit rows commit or roll back together.
- A persistence failure surfaces as an isolated `ObserverError`, not a workflow failure (ADR 0008).
- Callers must supply a live `Session`; the observer does not own the connection.

## Current implementation status
Implemented in `workflow_persistence_observer.py` (`_transaction`, `AuditLogger.log_action`).

## Related code / tests
- `src/iso_assistant/services/workflow_persistence_observer.py`
- `src/iso_assistant/security/audit_logger.py`
- `tests/unit/test_workflow_persistence.py`, `tests/unit/test_security.py`