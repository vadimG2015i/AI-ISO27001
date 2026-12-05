# Backup & Restore Operations Runbook (Stage 5.3)

This runbook describes the implemented operational behaviour of the Backup &
Restore subsystem. It matches the code in this repository; where a capability is
intentionally limited, the limitation is stated explicitly.

## 1. Operational architecture

```
Scheduler / Automation Engine  ->  iso27001.backup_create task  ->  BackupSetService  ->  Backup Set
                                                                         |
Administration -> Backup & Restore (UI) -> backup_restore_app_service (fail-closed RBAC)
                                                                         |
        +--> BackupSetService (create/verify)
        +--> RestoreStagingService (isolated staging)
        +--> RestoreActivationService (controlled activation + rollback)
        +--> backup_operations_service (scheduler, retention, monitoring,
                                        notifications, restore drills, ops log)
```

* The UI never touches SQLite or the filesystem directly.
* All automation is disabled by default.
* The append-only, hash-chained operations log
  (`BACKUP_OPERATIONS_DIR/operations.jsonl`) is the durable operational and
  audit evidence that survives a live SQLite replacement. It is *operational*
  evidence and does not replace the database-backed application `AuditLogger`.

## 2. Configuring the backup root

Set `BACKUP_ROOT` (default `data/backups`). The root must be a regular
directory that is not a symlink or reparse point. Backup Sets are published
atomically as `backup-<timestamp>` directories.

## 3. Configuring the schedule

Automatic Backup is controlled by:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BACKUP_SCHEDULER_ENABLED` | `False` | Enables the scheduler tick. |
| `BACKUP_SCHEDULER_ADMIN_ENABLED` | `False` | Explicit administrative approval to actually run. |
| `BACKUP_SCHEDULE` | `daily` | `daily` or `weekly`. |
| `BACKUP_SCHEDULE_TIME` | `02:00` | HH:MM (24h). |
| `BACKUP_SCHEDULE_WEEKDAY` | `0` | 0=Monday .. 6=Sunday (weekly only). |
| `BACKUP_TIMEZONE` | `UTC` | IANA timezone for schedule evaluation. |

Both `BACKUP_SCHEDULER_ENABLED` and `BACKUP_SCHEDULER_ADMIN_ENABLED` must be
`True` before any automatic Backup runs. Enabling the schedule is an operator
assertion, **not** a technical write/quiescence gate (see §17).

The scheduler is evaluated by calling `BackupSchedulerService.tick(now)`. Each
scheduled slot runs at most once (duplicate-safe), missed slots run once on the
next tick (no infinite retry), and a per-slot `operation_id` is recorded.

## 4. Manual backup

Use **Administration -> Backup & Restore -> Backup Management**, or the CLI
(`iso-assistant backup create`). Manual creation always requires the operator
offline confirmation checkbox.

## 5. Verifying a Backup Set

Use **Verify selected Backup Set** in the UI, or `iso-assistant backup verify`.
Verification is read-only and checks the manifest, sidecar checksum, embedded
database snapshot, file hashes, and reference consistency.

## 6. Retention policy

Retention is controlled by:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BACKUP_RETENTION_ENABLED` | `False` | Enables retention evaluation. |
| `BACKUP_RETENTION_MIN_COUNT` | `3` | Minimum Backup Sets always retained. |
| `BACKUP_RETENTION_MAX_AGE_DAYS` | unset | Optional maximum age. |
| `BACKUP_RETENTION_MAX_STORAGE_BYTES` | unset | Optional total size cap. |

**If `BACKUP_RETENTION_ENABLED` is `False`, automatic deletion is forbidden.**
The newest verified Backup Set and the newest `MIN_COUNT` sets are always
retained. `MIN_COUNT` is a floor; deletion is triggered only by the age or
storage limits.

## 7. Retention preview and safe deletion

1. Open **Retention** in the workspace to preview the plan (candidates, reasons,
   retained sets, freed bytes, warnings).
2. Type the exact confirmation phrase `DELETE <n> BACKUP SETS` and tick the
   review checkbox.
3. Deletion runs only through `RetentionService`, which re-validates every
   candidate (identity, verified status, not the last verified set, not in use,
   no unfinished recovery, inside the backup root) and acquires per-set locks.
4. Deletion is quarantine-based: sets are moved to `BACKUP_ROOT/.quarantine`
   and then removed. If any move fails, already-moved sets are rolled back and
   no data is removed. Global filesystem atomicity is **not** claimed.

## 8. Monitoring

The **Monitoring** tab shows: scheduler status, next/last run, success/failure
counts, total/verified Backup Sets, last backup, last verified Backup Set, last
Restore Drill, total size, free storage (advisory), retention candidate count,
and warnings. Statuses distinguish *created*, *verified*, *available*, and
*restorable* (a successful Restore Drill).

## 9. Notifications

Internal notifications are written to
`BACKUP_OPERATIONS_DIR/notifications.jsonl` for: backup completed/failed,
verification failure, retention completed/failed, Restore Drill completed/failed,
and storage warnings. Identical notifications are de-duplicated within
`OPERATIONAL_NOTIFICATION_DEDUP_SECONDS`. No external channels are configured.

## 10. Restore Drill

A Restore Drill proves a Backup Set is restorable:

* It always performs a real isolated restore via `RestoreStagingService`
  (files copied, database opened, `integrity_check`, `foreign_key_check`,
  schema fingerprint, file hashes, reference consistency) into temporary
  targets under `RESTORE_DRILL_ROOT`.
* A **manual** drill (administrator) additionally runs the full
  `RestoreActivationService` against the isolated targets, exercising the
  complete move path.
* An **automatic** (system) drill runs the staging verification only, because
  activation requires an authenticated administrator. This limitation is
  documented and does not weaken live-data safety.
* On success, temporary artifacts are removed. On failure, artifacts are kept
  for investigation, a notification is raised, and the Backup Set is **not**
  marked restorable.

Automatic drills are disabled until `RESTORE_DRILL_ENABLED=True` and are
governed by `RESTORE_DRILL_INTERVAL_HOURS`.

## 11. Restore Activation

Use **Restore Workspace** to stage and then activate a restore. Activation
requires the typed confirmation `RESTORE <backup_set_id>`, maintenance
confirmation, a verified staged candidate, a safety Backup Set, and a
per-Backup-Set lock. It is not cross-resource atomic.

## 12. Recovery Journal Inspection

Use **Recovery Status** to inspect an operation's external recovery journal
read-only. Inspection never performs recovery and reports
`completed`, `rollback_completed`, `incomplete_activation`,
`incomplete_rollback`, `rollback_failed`, or `invalid_evidence`.

## 13. Incomplete Activation

If inspection reports `incomplete_activation`, do not start the application.
Reverse the journaled renames from the rollback directory or restore from the
safety Backup Set after manual review.

## 14. Incomplete Rollback

If inspection reports `incomplete_rollback` or `rollback_failed`, restore from
the safety Backup Set manually. Do not run destructive commands before review.

## 15. Invalid Evidence

`invalid_evidence` means the journal is malformed, truncated, or mixes
operations. Treat the live state as unknown and investigate manually.

## 16. Audit evidence

The operations log is hash-chained (`prev_hash`/`record_hash`); `verify_chain()`
detects tampering. It records operation IDs, actor, Backup Set IDs, timestamps,
results, and rollback/journal status without secrets. It is the durable evidence
that survives a SQLite replacement and is distinct from the application
`AuditLogger` and from operational logs.

## 17. Maintenance / offline limitations

There is **no technical write gate**. Operator maintenance confirmation and
scheduler configuration are assertions, not proof that all writers are stopped.
Automatic Backup therefore stays disabled by default and requires explicit
administrative enablement.

## 18. Troubleshooting

* **Scheduler did not run** -> check both enable flags, timezone, and the
  Monitoring tab; a busy lock reports `busy`.
* **Backup failed** -> check the operations log and notifications; verify free
  space and that upload/export roots are readable.
* **Retention blocked** -> the candidate may be the last verified set, in use,
  or have an unfinished recovery.
* **Drill failed** -> inspect the retained artifact path and the operations log.
* **Chain broken** -> treat the operations log as suspect and preserve it.

## 19. Disaster Recovery Checklist

1. Stop the application and confirm no writers.
2. Inspect the recovery journal for the last operation.
3. If activation is incomplete, reverse journaled renames or restore the safety
   Backup Set.
4. Verify the restored database (`integrity_check`, `foreign_key_check`,
   schema) and file references.
5. Record a new operations-log entry describing the recovery.
6. Resume the application only after verification passes.