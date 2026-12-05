# ADR 0009 — Workflow recovery without automatic re-execution

**Status:** Accepted (confirmed in code)

## Context
A run can be left `pending`/`running` if its process dies. The team needed to detect and classify
such runs without risking duplicate side effects (re-running handlers, re-sending external calls).

## Decision
Recovery is a **persistence-level classification only**. A `recovery_state`
(`none`/`active`/`interrupted`/`unknown`) is derived from activity metadata (`owner_id`,
`heartbeat_at`, `lease_expires_at`). `reconcile_run` / `reconcile_all` persist the classification via
an **idempotent conditional `UPDATE`** (`WHERE recovery_state <> :new`). Recovery **never** rewrites
the core `status` and **never** re-executes handlers. No scheduler/queue triggers recovery.

## Consequences
- No duplicate execution / side effects from recovery.
- Operators can see which runs are interrupted/unknown, but a human/next milestone must decide to
  re-run.
- Classification is concurrency-safe: racing reconcilers converge; `rowcount` gates the audit entry.
- Automatic re-execution is deferred (requires the worker runtime, spec 6.3).

## Current implementation status
Implemented in `workflow_recovery_service.py`; schema in `db/models.py` + additive migration in
`db/connection.py`; activity metadata written by the persistence observer.

## Related code / tests
- `src/iso_assistant/services/workflow_recovery_service.py`
- `src/iso_assistant/services/workflow_persistence_observer.py` (`_touch`)
- `src/iso_assistant/db/models.py`, `db/connection.py`
- `tests/unit/test_workflow_recovery_service.py` (16 tests incl. concurrency + migration)