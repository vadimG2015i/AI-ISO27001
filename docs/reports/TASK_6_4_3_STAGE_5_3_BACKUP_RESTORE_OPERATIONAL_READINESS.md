# TASK 6.4.3 — Stage 5.3: Backup & Restore Operational Readiness

**Project:** AI-ISO27001
**Stage:** 5.3
**Status:** PASS WITH LIMITATIONS
**Date:** 2026-11-28

## 1. Executive Summary

Stage 5.3 turns the accepted Backup Set, Restore Staging, and Restore Activation
services into a safe operational subsystem. It adds automatic Backup scheduling
integrated with the existing Automation Engine, retention planning with
quarantine-based safe deletion, an operational monitoring read model, internal
de-duplicated notifications, isolated Restore Drills that prove real
restorability, a hash-chained durable operations/audit log, and new tabs in the
existing **Administration -> Backup & Restore** workspace.

All automation is disabled by default. Automatic Backup and scheduled Restore
Drills require explicit administrative enablement, and retention deletion is
forbidden unless a retention policy is explicitly enabled. No new database
tables, no parallel task queue, no new frontend framework, and no new
dependencies were introduced.

Validation: 1471 unit tests passed, 291 integration tests passed (excluding
browser/llm_live), 2 browser E2E tests passed, and Ruff is clean on all changed
files.

## 2. Architecture Discovery

Verified in code (not only prior reports):

* Automation Core: `automation/contracts.py`, `registry/task_registry.py`,
  `execution/sequential_executor.py`, `workflow/models.py`,
  `bootstrap.py` (`create_default_registry`).
* Application RBAC: `domain_config.py` (`require_admin_permission`,
  `require_trusted_context`), `constants.py`
  (`UserRole.ADMINISTRATOR`, `Permission.RESTORE_EXECUTE`,
  `ROLE_PERMISSIONS[ADMINISTRATOR] = set(Permission)`).
* Backup services: `backup_set_service.py`,
  `restore_staging_service.py`, `restore_activation_service.py`.
* Web workspace: `ui/backup_restore.py`,
  `services/backup_restore_app_service.py`, `ui/auth.py`.
* Audit/logging: `security/audit_logger.py` (DB-backed, project-scoped),
  `utils/logger.py` (operational logging), and the external recovery journal in
  `restore_activation_service.py`.
* Config: `config.py` (Pydantic Settings), `.env.example`.

Conclusion: a single Automation Engine exists and was reused; there was no
existing notification framework or scheduler, so a minimal internal notification
store and a tick-based scheduler were added without a parallel queue.

## 3. Automation Engine Integration

* New registered task `iso27001.backup_create` v1.0.0
  (`automation/tasks/iso27001/backup.py`), `required_permissions=["RESTORE_EXECUTE"]`.
* Registered in `create_default_registry()` (`automation/bootstrap.py`).
* `BackupSchedulerService._execute_backup_task()` builds a single-node
  `WorkflowDefinition` and executes it through `SequentialWorkflowExecutor`; the
  handler delegates to `BackupSetService`. No business logic lives in the
  scheduler and no parallel queue is created.
* The scheduler uses server-side configuration and a system `ExecutionContext`;
  no `UserContext` is passed through untrusted workflow/UI data.

## 4. Scheduling

* `schedule_due_slot()` / `schedule_next_run()` are pure, timezone-aware
  (`zoneinfo`) helpers supporting daily and weekly schedules.
* `BackupSchedulerService.tick(now)`:
  * returns `disabled` unless both `BACKUP_SCHEDULER_ENABLED` and
    `BACKUP_SCHEDULER_ADMIN_ENABLED` are true;
  * runs each scheduled slot at most once (`last_slot_key` in
    `scheduler_state.json`);
  * handles missed slots by running the latest slot once on the next tick (no
    infinite retry);
  * acquires an inter-process `backup` lock (reports `busy` if held);
  * records an `operation_id`, then verifies the created Backup Set — success is
    claimed only after verification passes.
* State (last/next run, status, counts, duration) is persisted in
  `BACKUP_OPERATIONS_DIR/scheduler_state.json`.

## 5. Retention

* `RetentionPolicy.from_settings()`; `RetentionService.plan()` produces a
  `RetentionPlan` (candidates, reasons, retained IDs, freed bytes, warnings).
* Safety rules: disabled policy -> no candidates; newest verified set always
  protected; newest `MIN_COUNT` protected; in-use and unfinished-recovery sets
  excluded; candidates outside the backup root rejected.
* `RetentionService.execute()` requires administrator RBAC, an exact
  `DELETE <n> BACKUP SETS` confirmation, re-validates every candidate, acquires
  per-set locks, then moves sets to `BACKUP_ROOT/.quarantine` and deletes them.
  On any failure, already-moved sets are rolled back and no data is removed.
  Global filesystem atomicity is not claimed.
* Audited via the operations log (`retention_started`, `retention_completed`,
  `retention_failed`) and notifications.

## 6. Monitoring

`MonitoringService.snapshot()` returns a `MonitoringSnapshot` derived from real
service results and the operations log: scheduler status/next/last run,
success/failure counts, total/verified Backup Sets, last backup, last verified
Backup Set, last Restore Drill, total size, free storage (advisory), retention
candidate count, and warnings. It distinguishes created / verified / available /
restorable and never infers success from directory presence alone.

## 7. Notifications

`NotificationStore` writes internal notifications to
`BACKUP_OPERATIONS_DIR/notifications.jsonl` for backup completed/failed,
retention completed/failed, Restore Drill completed/failed, and storage
warnings. De-duplication uses `OPERATIONAL_NOTIFICATION_DEDUP_SECONDS`. Records
contain event type, timestamp, operation ID, Backup Set ID, status, a safe
message, and an admin-area link. No secrets, tokens, document contents, or
tracebacks are stored. No external channels are configured.

## 8. Restore Drills

`RestoreDrillService.run()`:

* selects the given or latest verified Backup Set;
* always performs a real isolated restore via `RestoreStagingService` into
  temporary targets under `RESTORE_DRILL_ROOT` (files copied, DB opened,
  `integrity_check`, `foreign_key_check`, schema fingerprint, file hashes,
  reference consistency);
* manual (administrator) drills additionally run the full
  `RestoreActivationService` against the isolated targets using an isolated
  engine bound to the drill database (never the live application DB);
* automatic (system) drills run staging verification only, because activation
  requires an authenticated administrator (documented limitation);
* on success removes temporary artifacts; on failure keeps artifacts, raises a
  notification, and does not mark the set restorable;
* uses a global `restore_drill` lock; automatic drills are disabled until
  `RESTORE_DRILL_ENABLED=True` and governed by `RESTORE_DRILL_INTERVAL_HOURS`.

## 9. Audit Durability

The hash-chained `OperationsLog` (`operations.jsonl`) is the durable external
evidence that survives a live SQLite replacement. Each record embeds
`prev_hash`/`record_hash`; `verify_chain()` detects modification/truncation.
The integration test writes an event, replaces a test database, writes another
event, and verifies chain continuity and operation-ID continuity. The log is
explicitly *operational* evidence and not a replacement for the DB-backed
`AuditLogger`; no cryptographic protection against an administrator is claimed.

## 10. RBAC / Security

* Reused `UserRole.ADMINISTRATOR` + `Permission.RESTORE_EXECUTE`; no duplicate
  permissions were added.
* All mutating operations call `require_admin` (session-bound, administrator,
  `RESTORE_EXECUTE`) at the service boundary; read-only UI wrappers also gate on
  `require_admin`.
* Fail-closed coverage: missing context, untrusted context, non-administrator,
  and missing permission are rejected (unit + integration tests).
* No new external permissions or roles were introduced.

## 11. Reliability / Concurrency

`OperationLockRegistry` provides thread + inter-process locks (atomic lock
directories with stale reclaim) for `backup`, `restore_drill`, and
`backup_set:<id>`. The scheduler, retention, and drills all acquire the relevant
locks; retention re-checks in-use/unfinished state before deletion. After a
restart, unfinished operations remain recorded as `running` in the operations
log and are never auto-resumed (verified by test).

## 12. Configuration

Added to `config.py` and `.env.example` (safe defaults; no filesystem side
effects at import; no secrets logged):

`BACKUP_OPERATIONS_DIR`, `BACKUP_SCHEDULER_ENABLED` (False),
`BACKUP_SCHEDULER_ADMIN_ENABLED` (False), `BACKUP_SCHEDULE` (daily),
`BACKUP_SCHEDULE_TIME` (02:00), `BACKUP_SCHEDULE_WEEKDAY` (0),
`BACKUP_TIMEZONE` (UTC), `BACKUP_RETENTION_ENABLED` (False),
`BACKUP_RETENTION_MIN_COUNT` (3), `BACKUP_RETENTION_MAX_AGE_DAYS` (None),
`BACKUP_RETENTION_MAX_STORAGE_BYTES` (None), `RESTORE_DRILL_ENABLED` (False),
`RESTORE_DRILL_INTERVAL_HOURS` (168), `RESTORE_DRILL_ROOT`,
`OPERATIONAL_NOTIFICATION_ENABLED` (True),
`OPERATIONAL_NOTIFICATION_DEDUP_SECONDS` (3600). Validators reject invalid
schedule/time/timezone values.

## 13. Unit Tests

`tests/unit/test_backup_operations_service.py` — 16 tests: schedule
computation (daily/weekly/timezone), operations-log chain + tamper detection,
notification de-duplication, lock mutual exclusion, retention plan safety
(disabled, min_count, last-verified protection, in-use/unfinished), and RBAC.

Command: `.venv\Scripts\python.exe -m pytest tests/unit/test_backup_operations_service.py -q`
Result: 16 passed.

## 14. Integration Tests

`tests/integration/test_backup_operations_service.py` — 13 tests: scheduler runs
once per slot / disabled / admin-required / busy; retention preview + safe
delete, reject last verified, require enabled policy; manual drill full
activation, system drill staging-only, drill failure keeps artifacts; audit
durability across DB replacement; unfinished operation not auto-resumed;
concurrent backup lock.

Command: `.venv\Scripts\python.exe -m pytest tests/integration/test_backup_operations_service.py -q`
Result: 13 passed.

## 15. UI Tests

`tests/integration/test_backup_restore_ui.py` — 3 tests: non-admin denied,
admin sees workspace + operational tabs, operational tabs render without errors.

Command: `.venv\Scripts\python.exe -m pytest tests/integration/test_backup_restore_ui.py -q`
Result: 3 passed.

## 16. Browser E2E

`tests/integration/browser/test_backup_restore_browser_journeys.py` — 2 tests:
admin navigates to Backup & Restore and sees Scheduling/Retention/Monitoring/
Restore Drills; auditor has no Backup & Restore control. Skips (not fails) when
Playwright's browser is unavailable.

Command: `.venv\Scripts\python.exe -m pytest tests/integration/browser/test_backup_restore_browser_journeys.py -q`
Result: 2 passed in 17.10s.

## 17. Full Regression

* Unit: `.venv\Scripts\python.exe -m pytest tests/unit -q` -> **1471 passed, 11
  skipped in 87.96s**.
* Integration (excluding browser/llm_live):
  `.venv\Scripts\python.exe -m pytest tests/integration --ignore=tests/integration/browser --ignore=tests/integration/llm_live -q`
  -> **291 passed, 2 skipped in 144.66s**.
* Browser E2E: 2 passed (see §16).
* `llm_live` excluded (requires external LLM endpoint).
* Ruff: `.venv\Scripts\python.exe -m ruff check <Stage 5.3 files>` -> all
  checks passed on the new and modified Stage 5.3 source/test files. A few
  pre-existing style findings remain in the legacy
  `tests/unit/automation/bootstrap/test_bootstrap.py` (UP009/I001/SIM118); they
  were not introduced by this stage and the file was only edited to add the new
  task to the expected set.

No test was reported as PASS after a timeout. The previously observed
full-suite timeout in `tests/integration/browser` was avoided by running browser
tests as a bounded, separate invocation.

## 18. Changed Files

Source:
* `src/iso_assistant/services/backup_operations_service.py` (new)
* `src/iso_assistant/automation/tasks/iso27001/backup.py` (new)
* `src/iso_assistant/automation/tasks/iso27001/__init__.py` (modified)
* `src/iso_assistant/automation/bootstrap.py` (modified)
* `src/iso_assistant/config.py` (modified)
* `src/iso_assistant/services/backup_restore_app_service.py` (modified)
* `ui/backup_restore.py` (modified)
* `.env.example` (modified)

Tests:
* `tests/unit/test_backup_operations_service.py` (new)
* `tests/integration/test_backup_operations_service.py` (new)
* `tests/integration/test_backup_restore_ui.py` (modified)
* `tests/integration/browser/test_backup_restore_browser_journeys.py` (new)
* `tests/unit/automation/bootstrap/test_bootstrap.py` (modified)

Docs:
* `docs/operations/BACKUP_RESTORE_RUNBOOK.md` (new)
* `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` (modified)
* `docs/deployment/BACKUP_RESTORE_POLICY.md` (modified)
* `docs/USER_GUIDE_BACKUP_RESTORE.md` (modified)
* `README.md` (modified)

## 19. Known Limitations

* The scheduler is tick-based (`BackupSchedulerService.tick`); there is no
  background daemon thread. A deployment must invoke the tick (e.g. from the
  app process or an external timer).
* Automatic (system) Restore Drills run isolated staging verification only;
  full activation is performed only for manual administrator drills because
  activation requires an authenticated administrator.
* There is no technical write/quiescence gate; automatic Backup stays disabled
  by default and requires explicit administrative enablement.
* Retention `MIN_COUNT` is a floor; deletion is triggered only by age/storage
  limits.
* Notifications are internal only; no external providers.
* Inter-process locks are best-effort (stale reclaim after 1h), not a
  distributed lock.
* Filesystem deletion is quarantine-based and not globally atomic.
* The operations log is operational evidence, not a tamper-proof audit store
  against an administrator.

## 20. Manual Verification Required

* Confirm the production `BACKUP_ROOT` permissions and capacity.
* Approve retention values (and any RPO/RTO) for the deployment.
* Decide whether automatic Backup and scheduled Drills should be enabled.
* Verify external log shipping/retention if required by policy.

## 21. Final Status

**PASS WITH LIMITATIONS** — all acceptance criteria are implemented and tested
within the documented limitations. Full sources, tests, and documentation are
provided in the appendices:

* `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_1_SOURCE.md`
* `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_2_TESTS.md`
* `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_3_DOCS.md`