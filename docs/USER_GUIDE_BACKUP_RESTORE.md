# User Guide — Backup & Restore

## Purpose

The Backup & Restore workspace lets administrators create and verify Backup
Sets, stage and activate restores, and inspect recovery journals through the web
interface. Every operation is executed by the existing Backup & Restore services;
the UI never touches SQLite or the filesystem directly.

## Required rights

- Role: `ADMINISTRATOR`.
- Permission: `RESTORE_EXECUTE`.
- A valid, non-revoked server-side session. The UI builds the `UserContext` from
  the authenticated session only; it is never read from forms or query
  parameters.

Non-administrators cannot see or invoke these operations, and the service layer
rejects them fail-closed.

## Creating a Backup Set

1. Open **Administration → Backup & Restore → Backup Management**.
2. Enter the destination directory (within the configured backup root).
3. Confirm the application is offline/quiescent.
4. Select **Create Backup Set**.

The maintenance confirmation is an operator statement. The application does not
detect all writers and there is no technical write gate.

The result shows the Backup Set ID, status, file count, and size. Success is
shown only after the service reports verified completion.

## Verifying a Backup Set

Select a Backup Set and choose **Verify**. The page shows manifest validation,
database integrity, file inventory, checksum results, missing/orphan files, and
warnings. A failed mandatory verification blocks restore.

## Preparing a restore

1. Open **Restore Workspace**.
2. Select a Backup Set.
3. Enter the target database, uploads, and exports paths.
4. Confirm the restore intent and run **Preflight and stage**.

Staging is isolated and does not modify live data. If staging is not
`restore_staged_verified`, activation is unavailable.

## Restore preview and activation

The preview shows the Backup Set ID, staging operation ID, targets, safety
backup parent, journal location, and warnings. Activation requires:

- maintenance/offline confirmation;
- exact typed confirmation `RESTORE <backup-set-id>`;
- successful staging and server-side RBAC.

Activation is guarded against double and concurrent runs per Backup Set.

## Interpreting the result

Activation, rollback, and journal statuses are shown separately. Do not treat a
successful physical rollback as a complete journal, or a degraded journal as a
failed rollback.

## Recovery inspection

**Recovery Status** runs the read-only `inspect_recovery()`. It never performs
recovery, rollback, deletion, or journal modification, and it is not an
authorization for destructive action.

- `incomplete_activation`: do not start the application; reverse the journaled
  renames from the rollback directory or restore from the safety Backup Set.
- `incomplete_rollback`: some resources may be new and some old; use the journal
  per-rename records to determine the next safe step.
- `invalid_evidence`: malformed, truncated, or mixed-operation journal; manual
  investigation is required. Do not run destructive commands.

## Limitations

- Maintenance confirmation is an operator assertion; there is no write gate.
- Restore is not globally atomic across SQLite and the filesystem.
- No automatic crash recovery.
- Recovery inspection does not perform recovery.
- Retention and automatic scheduling are not part of this module.
- Audit uses the existing service log and the external recovery journal; the
  project-scoped `AuditLogger` is not used for global backup operations, and no
  guarantee is made that audit survives replacement of the database.

## Stage 5.3 — Operational Readiness

The **Administration -> Backup & Restore** page now includes:

* **Scheduling** — scheduler status, next/last run, success/failure counts, and
  a manual "Run scheduler tick now" action. Automatic Backup stays off until an
  administrator enables both scheduler flags.
* **Retention** — preview the retention plan (candidates, retained sets, freed
  bytes), then confirm with `DELETE <n> BACKUP SETS` to delete approved sets.
  Deletion is forbidden while retention is disabled, and the last verified
  Backup Set is never deleted.
* **Monitoring** — Backup health, scheduler/verification status, storage, last
  Restore Drill, and warnings.
* **Restore Drills** — run a manual isolated Restore Drill that performs a real
  restore into temporary targets and verifies database integrity, foreign keys,
  schema, and file references. Live data is never a drill target.
* **Notifications** — internal, de-duplicated operational notifications.

New configuration variables (all safe defaults; see `.env.example`):
`BACKUP_OPERATIONS_DIR`, `BACKUP_SCHEDULER_ENABLED`,
`BACKUP_SCHEDULER_ADMIN_ENABLED`, `BACKUP_SCHEDULE`, `BACKUP_SCHEDULE_TIME`,
`BACKUP_SCHEDULE_WEEKDAY`, `BACKUP_TIMEZONE`, `BACKUP_RETENTION_ENABLED`,
`BACKUP_RETENTION_MIN_COUNT`, `BACKUP_RETENTION_MAX_AGE_DAYS`,
`BACKUP_RETENTION_MAX_STORAGE_BYTES`, `RESTORE_DRILL_ENABLED`,
`RESTORE_DRILL_INTERVAL_HOURS`, `RESTORE_DRILL_ROOT`,
`OPERATIONAL_NOTIFICATION_ENABLED`, `OPERATIONAL_NOTIFICATION_DEDUP_SECONDS`.

Operational guidance is in `docs/operations/BACKUP_RESTORE_RUNBOOK.md`.