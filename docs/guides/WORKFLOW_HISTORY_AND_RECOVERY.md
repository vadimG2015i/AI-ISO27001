# Workflow History & Recovery — Guide

Describes the implemented history read API and the recovery/reconciliation model
(`services/workflow_history_service.py`, `services/workflow_recovery_service.py`).

## History (read-only)
`WorkflowHistoryService` provides authorized, project-scoped reads:
- `get_workflow_run(db, ctx, project_id, run_id)` → run + node history.
- `list_workflow_runs(db, ctx, project_id, status=, correlation_id=, recovery_state=, started_from=,
  started_to=, limit=, offset=)` → summaries (no node output content).
- `get_workflow_node_runs(db, ctx, project_id, run_id)` → node summaries.

Every call revalidates the trusted context, requires `VIEW_PROJECT`, and enforces project access. A
run id from another project is reported as **not found**. DTOs never expose `external_inputs`, raw
output, `stored_path`, hashes or tokens — only availability/truncation flags.

Summary fields include: `status`, `is_terminal`, `recovery_state`, `is_active`, `last_activity`,
`lease_expires_at`.

## Recovery model
A run left `pending`/`running` after a crash is classified by a **persistence-level**
`recovery_state`:

| recovery_state | Meaning |
|---|---|
| `none` | Terminal run (`succeeded`/`failed`) — nothing to recover. |
| `active` | Non-terminal **and** lease not expired — owner is still heartbeating. |
| `interrupted` | Non-terminal **and** lease expired — owner presumed gone. |
| `unknown` | Non-terminal **and** no activity metadata (legacy run). |

`recovery_state` **never** rewrites the core `status` and recovery **never** re-executes handlers.

### Activity metadata
The persistence observer records `owner_id`, `heartbeat_at`, `lease_expires_at` on each lifecycle
event (`_touch`). The lease default window is ~30s.

### Reconciliation
- `reconcile_run(...)` classifies one run and persists the state.
- `reconcile_all(...)` reconciles every unfinished run in a project.
- Persistence uses an **idempotent conditional `UPDATE`** (`WHERE recovery_state <> :new`), so
  concurrent reconcilers converge and only a real change writes an audit row
  (`AuditAction.WORKFLOW_RECOVERED`).

## What recovery does NOT do
- It does **not** re-run tasks or re-send external calls.
- It does **not** change `status` to success/failed.
- It does **not** run on a schedule (no scheduler/queue exists). Reconciliation is invoked
  explicitly (e.g. by an operator or a future worker runtime).

## Using it
```python
from iso_assistant.services.workflow_recovery_service import WorkflowRecoveryService

# Inspect
diag = WorkflowRecoveryService.get_run_diagnostics(db, ctx, project_id, run_id)
unfinished = WorkflowRecoveryService.find_unfinished_runs(db, ctx, project_id)
active = WorkflowRecoveryService.check_active(db, ctx, project_id, run_id)

# Reconcile (idempotent)
WorkflowRecoveryService.reconcile_run(db, ctx, project_id, run_id)
WorkflowRecoveryService.reconcile_all(db, ctx, project_id)
```

## Limitations
- No automatic retry/re-execution (deferred to the worker runtime, spec milestone 6.3).
- `unknown` means legacy runs without metadata; they are surfaced, not guessed.
- Browser E2E of the recovery view is NOT VERIFIED.

## Related
- [Automation Center guide](AUTOMATION_CENTER_GUIDE.md)
- ADR `decisions/0009`
- `../IMPLEMENTATION_STATUS.md` §3.3