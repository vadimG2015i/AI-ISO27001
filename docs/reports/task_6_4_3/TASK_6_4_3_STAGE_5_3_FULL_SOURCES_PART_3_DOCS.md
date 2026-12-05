# Stage 5.3 Full Sources — Part 3 (Docs)

## `docs/operations/BACKUP_RESTORE_RUNBOOK.md`

```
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
```

## `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md`

```
# Backup, Restore & Recovery Architecture

Status: design specification plus Stage 2/2.1/2.2/3/3.1 Backup Set 
implementation, Stage 4.1 restore staging, and Stage 4.2 controlled activation with 
safety copy and rollback. No retention, scheduling, CLI, or UI is implemented.

## 1. Scope

This document defines the target architecture for a local Backup Set that can restore both the SQLite database and the filesystem data required by AI-ISO27001. It is based on the Stage 0 discovery and the currently implemented code.

Implemented baseline:

- SQLite is the only supported database backend.
- `backup_sqlite_database()` and `restore_sqlite_database_backup()` are low-level building blocks.
- `get_database_diagnostics()` provides read-only SQLite integrity checks.
- `UserContext`, `ROLE_PERMISSIONS`, `AuditLogger`, and interactive CLI administrator authentication exist.

Historical Stage 0 note (not current status): at Stage 0 discovery no backup/restore permission, audit action, service, manifest, retention, or CLI command existed. Since then the Backup Set services (Stages 2–3.1), restore staging (Stage 4.1), and controlled activation (Stage 4.2/4.2.1) have been implemented; `Permission.RESTORE_EXECUTE` now exists. Section 4 distinguishes implemented services from future design contracts.

Future PostgreSQL or other backends are out of scope until a real implementation exists.

### Stage 2.1 implementation status

`DatabaseSnapshotService` creates a DB-only SQLite snapshot as one directory:

```text
<snapshot-name>/
  database.sqlite3
  manifest.json
  manifest.json.sha256
```

The service creates a unique temporary directory in the destination parent, writes and verifies all three components there, and publishes the complete directory with a same-volume directory rename. The destination is never overwritten. A crash before publication leaves no valid final snapshot; a crash after publication leaves the complete directory. Post-publication verification failure removes only the newly published directory.

The result status is `database_snapshot_verified`; it is not a full Backup Set and must not be treated as one.

The service is offline-only. `offline_confirmed=True` is an operator assertion, not technical proof that no writers exist. An open SQLAlchemy connection does not establish quiescence. No file backup, restore, retention, CLI, or RBAC is implemented.

Atomic rename is atomic at the directory boundary on the current platform. It is not a universal durability guarantee across every filesystem or power-loss scenario. On Windows, an existing destination causes rename to fail and is never overwritten. On POSIX, the pre-check plus rename is not a race-free no-replace primitive; a future production hardening may need a platform-specific no-replace operation.

### Stage 2.2 implementation status

Stage 2.2 hardens the DB-only snapshot without changing its scope:

- Metadata format is version 2 with `extra="forbid"`, strict field types, and a timezone-aware `created_at`.
- The schema fingerprint is derived from deterministic ORM and snapshot SQLite table/column/type/nullability/primary-key/foreign-key payloads. SQLite's implicit `NO ACTION` foreign-key actions are normalized to the ORM representation.
- Verification reads the snapshot schema read-only and compares it with both the current application schema and the metadata fingerprint. It never calls `init_db()`, migrations, or repairs.
- Snapshot components must be regular non-symlink files or directories. Symlinks, directories in file positions, missing components, and unexpected components are rejected before file contents are read.
- The temporary snapshot is finalized with `PRAGMA wal_checkpoint(TRUNCATE)` and `PRAGMA journal_mode=DELETE`; checkpoint failure, a non-`delete` journal mode, or remaining `-wal`/`-shm` files fail closed.
- Publication remains directory-atomic with pre-publication and post-publication verification. Any failure removes only the newly created temporary or published directory and never modifies the source.
- Public results and logs contain no absolute paths, connection strings, secrets, or document contents.

Stage 2.2 still does not implement a full Backup Set, file backup, restore, retention, CLI, RBAC, or a technical quiesce gate.

### Stage 3 implementation status

Stage 3 adds `BackupSetService`, `BackupSetInventoryService`, and `BackupSetVerificationService` in `src/iso_assistant/services/backup_set_service.py`. A Backup Set is one directory:

```text
backup-set-<id>/
  database/
    database.sqlite3
    manifest.json
    manifest.json.sha256
  files/
    uploads/
      ...
    exports/
      ...
  manifest.json
  manifest.json.sha256
```

The embedded `database/` directory is a Stage 2.2 DB snapshot and is verified with the existing `DatabaseSnapshotService`. The service does not duplicate SQLite snapshot logic.

Inventory covers regular, non-symlink files under `upload_dir` and `export_dir`. Temporary suffixes (`.part`, `.tmp`, `.temp`, `.swp`, `.swx`, `~`) are excluded. Database references are read from `documents.stored_path` and `assessment_report_exports.storage_path`; absolute and relative references are accepted only when they resolve inside the corresponding root without symlink or traversal. Missing, unsafe, or non-inventoried references make the Backup Set incomplete and prevent publication.

The manifest is version 1, strict, timezone-aware, and includes the embedded DB snapshot metadata, schema fingerprint, file inventory with SHA-256/size/reference status, counts, and total size. Its checksum is stored in `manifest.json.sha256`; there is no self-referential checksum.

Publication is directory-atomic inside the destination parent. Pre-publication and post-publication verification are mandatory. Failure cleanup removes only the current temporary directory or a newly published directory whose manifest ID matches the current operation.

Verification is read-only. It checks top-level and file-category structure, manifest and sidecar checksums, strict manifest fields, embedded DB snapshot verification, file inventory consistency, regular-file types, sizes, SHA-256, statistics, and the absence of missing/extra/unsafe components. It never follows symlinks or repairs content.

Stage 3 still does not implement restore, retention, scheduling, CLI, RBAC, audit actions, online backup, or a technical quiesce gate.

### Stage 3.1 hardening status

Stage 3.1 adds targeted hardening without changing the Backup Set format:

- Configured upload/export roots are checked for symlinks, junctions/reparse points, missing/non-directory/inaccessible state before resolution. Existing symlink or reparse-point parent components are rejected. Ordinary Windows paths remain valid.
- The destination is canonicalized and checked against both source roots with case-insensitive path comparison on Windows. Equal, nested, or otherwise overlapping destinations are rejected before any temporary directory is created. Existing symlink/reparse-point destination components are rejected.
- After the embedded SQLite snapshot is created, document and report-export references are read from that snapshot through a read-only SQLite connection. They must exactly match the references used for the initial inventory and must all resolve to inventoried files. Any added, removed, or changed reference aborts publication.
- Source and Backup Set files are opened with `O_NOFOLLOW` where the platform exposes it, and the opened descriptor is validated with `fstat`. Hashing and copying remain streaming.
- On Windows, `O_NOFOLLOW` is unavailable. Final-symlink protection therefore relies on the pre-open `lstat` checks; parent-directory substitution and concurrent filesystem races remain residual risks. The implementation does not claim race-free protection.
- Verification remains read-only and continues to reject symlinks, unsafe paths, missing/extra components, hash mismatches, and manifest/sidecar inconsistency.

Stage 3.1 remains offline-only. `offline_confirmed` is an operator assertion, not proof that all writers are stopped.

### Stage 4.1 restore staging status

Stage 4.1 adds `RestoreStagingService` in `src/iso_assistant/services/restore_staging_service.py`. It performs read-only preflight and creates an isolated restore candidate. It does not replace, delete, rename, or overwrite the live database, upload directory, or export directory.

Preflight:

- requires typed operator confirmation;
- runs the existing `BackupSetVerificationService` and requires `backup_set_verified`;
- validates manifest format and relative paths;
- validates database target as a file path and upload/export targets as directory paths;
- rejects target overlap, source overlap, staging overlap, unsafe symlink/reparse-point components, and insufficient reliably detected free space;
- uses canonical, case-insensitive path comparison on Windows.

Staging layout:

```text
restore-staging-<operation-id>-<random>/
  database/
    database.sqlite3
  files/
    uploads/...
    exports/...
  restore-plan.json
  verification.json
```

The staging directory is created exclusively under an approved staging parent. The embedded DB is copied, files are copied with preserved relative paths, sizes and SHA-256 are verified, SQLite `integrity_check` is run read-only, the staged schema fingerprint is compared with the manifest, and staged DB file references are checked against the staged inventory.

Manifest v1 does not store original absolute source paths. Staged references are therefore matched by category and unique basename, and the referenced content hash must match the manifest SHA-256. Ambiguous or missing references fail closed.

`restore_staged_verified` means only that a restore candidate is ready for Stage 4.2. It is not a completed restore. Activation, live replacement, safety copies, and rollback are deferred.

Stage 4.1 remains offline-only and does not prove quiescence. No universal filesystem or power-loss guarantee is claimed.

### Stage 4.2 controlled activation status

Stage 4.2 adds `RestoreActivationService` in `src/iso_assistant/services/restore_activation_service.py`. It activates a Stage 4.1 verified candidate with a verified safety Backup Set, an external append-only recovery journal, per-rename journaling, and best-effort rollback of already-replaced resources.

Activation preflight:

- requires a trusted, revalidated administrator session with the `RESTORE_EXECUTE` permission;
- requires typed `RESTORE <backup_set_id>` confirmation and maintenance/offline confirmation;
- re-verifies the source Backup Set and the staged candidate (`restore-plan.json`, staged DB checksum, schema fingerprint, staged integrity/foreign-key/file/reference checks);
- rejects target overlap with protected paths, target overlap with each other, unsafe symlink/reparse-point components, and cross-volume staging/safety/targets;
- requires no checked-out application engine connections.

Activation sequence:

1. Append `activation_started` to the external journal.
2. Create and verify a safety Backup Set of the current live state.
3. Relocate staged DB references to the live target paths and re-verify the staged candidate.
4. Dispose the application engine.
5. Park the live database together with its `-wal`/`-shm` sidecars into the rollback directory, then install the staged database set into place. Each individual rename is journaled (`rename_started` before, `rename_completed` after).
6. Park the live upload and export directories into the rollback directory and install the staged directories. Each rename is journaled.
7. Run post-activation verification (live DB integrity/foreign-key/schema/tables, live sidecar-set match, live file hashes, live reference consistency, minimal read-only service smoke).

The database and its sidecars are treated as one set for parking, installation, and rollback. The post-activation smoke query uses a read-only SQLite connection so it cannot create untracked sidecars.

Rollback:

- on any activation or post-verification failure, the service appends `activation_failed` and then reverses every journaled rename in reverse order (export, upload, database with sidecars);
- the restored live state is verified against the safety Backup Set manifest;
- `restore_rollback_completed` means rollback verified; `restore_rollback_failed` means the previous state could not be restored, all original and intermediate artifacts are preserved, and the result reports the recovery state and next safe step.

Recovery inspection:

- `inspect_recovery()` performs a read-only analysis of an operation-specific journal and reports `completed`, `rollback_completed`, `rollback_failed`, `incomplete_activation`, `incomplete_rollback`, `no_journal`, or `invalid_evidence`, together with a suggested next safe operator action.
- It validates that every record carries the requested operation ID; mixed-operation, malformed, or truncated journals are reported as `invalid_evidence`, never as `completed`.
- It detects `rename_started` events without a matching `rename_completed` and inspects the recorded source/destination paths to classify the rename as `not_applied`, `applied`, `ambiguous`, `unknown`, or `unsafe_path`.
- It does not perform recovery and does not claim that journal events alone determine a safe recovery action. Ambiguous filesystem states require manual operator investigation.

### Stage 4.2.1 journal and rollback reliability

Stage 4.2.1 hardens the activation/rollback mechanism without changing the Backup Set or restore architecture:

- Each activation generates the operation ID before journal creation and creates a new, exclusively created, operation-specific journal (`O_EXCL`). An existing journal path is rejected; two operations cannot share a journal.
- Every journal record carries the operation ID.
- A successful physical rename is tracked in memory immediately after `os.rename` returns, before the `rename_completed` record is written. A journal completion failure after a successful rename therefore cannot hide the move from rollback.
- Journal writes are best-effort. A failure to append `activation_failed` or `rollback_started`, or a failure during rollback, degrades the recovery evidence but never prevents a best-effort rollback from in-memory move information.
- Physical rollback verification and journal persistence are reported separately. `rollback_status` reflects the physical verification outcome; `journal_status` reports whether the recovery evidence is `ok` or `degraded`.
- Rollback verification checks the restored database (integrity, foreign keys, schema, required tables), restored upload/export file sizes and SHA-256, and live database reference consistency against the safety Backup Set.
- Path safety now includes the database target and rollback/safety destinations in same-volume validation, a full protected-path overlap matrix (source, staged candidate, staging, targets, safety, rollback, journal), and independent validation of existing `-wal`/`-shm` sidecars.
- Rollback-directory creation and all pre-replacement filesystem operations are inside the controlled result path; an exception cannot escape without a structured result, and cleanup never removes a pre-existing or foreign directory or the safety Backup Set.

Concurrency and quiescence:

- preflight requires zero checked-out engine connections and disposes the engine before replacement;
- there is no application write gate. A new connection may be opened after the checked-out check and before replacement completes. The service does not claim the application is technically stopped.

Stage 4.2 does not claim cross-resource atomicity or power-loss durability. The journal, safety Backup Set, and rollback directory are the recovery evidence. `restore_completed` is not a claim of power-loss durability.

## 2. Backup Set Boundaries

A Backup Set is one logical, versioned copy of all data required to recover the application.

Included:

- The SQLite database file.
- Original uploaded documents under `settings.upload_dir`.
- Generated report exports under `settings.export_dir`.

Excluded by default:

- `settings.standards_dir`: static reference material that can be restored from the application package. It is not tenant data. It may be included only as an optional explicit policy setting.
- The backup root itself and any directory nested under it.
- Temporary files ending in `.part`, `.tmp`, or editor/temp artifacts.
- Symlinks and any path that resolves outside the configured roots.
- Database `-wal` and `-shm` sidecars as independent files; they are handled through the SQLite online backup API.

Rules:

- Store files by relative path under `files/upload/...` and `files/export/...`.
- Never store absolute paths in the manifest.
- A file referenced by the DB but missing on disk is recorded as `missing_referenced`; the Backup Set is `incomplete` for restore purposes.
- A regular file present on disk but not referenced by the DB is included and marked `orphan`; it is not silently discarded.
- A symlink is skipped and recorded as `unsafe_entry`; it is never followed.
- A file that changes during an online copy is detected by comparing pre/post SHA-256; the Backup Set is marked `incomplete` and must be retried.

### Consistency problem

SQLite and the filesystem cannot be committed as one atomic transaction. A DB snapshot from time T1 and files copied at T2 are not guaranteed to describe the same application state.

Supported protocol until an application maintenance gate exists:

1. Stop the application and all writers.
2. Wait for active SQLite connections to close.
3. Verify that no process holds the DB.
4. Create the DB backup.
5. Copy files.
6. Verify hashes and manifest.
7. Publish.

Online backup while writers are active is not supported by this architecture. A future maintenance mode may add a write-quiesce gate; until then, offline backup is the only supported mode.

## 3. Storage Format Decision

Compare options:

| Option | Portability | Atomic publish | Partial-file risk | Per-file restore | Verdict |
| --- | --- | --- | --- | --- | --- |
| Directory Backup Set | High on local FS | Directory rename on same FS | Low if temp dir is used | Easy | Recommended |
| Single archive (tar/zip) | High | Hard; archive must be complete | High if interrupted | Requires extraction | Not recommended as primary |
| DB-only copy | High | File copy | High | Not applicable | Insufficient |

Recommendation: use a directory-based Backup Set with a manifest and SHA-256 sidecar. It supports atomic publication by renaming a fully written temporary directory, per-file verification, and selective file recovery without archive extraction. Archive export can be a later optional copy format, not the source of truth.

## 4. Components and Contracts

The names below are design contracts, not existing classes.

### 4.1 `BackupService`

Purpose: create a complete Backup Set.

Inputs:

- `BackupRequest(operator: UserContext, backup_root: Path, label: str | None)`
- Trusted DB session for authorization and audit.

Outputs:

- `BackupResult(backup_set_id, status, manifest_path, warnings)`

State changes: creates a temporary directory, DB snapshot, file copies, manifest, final directory, and audit rows. Never modifies source data.

Errors: `BackupPreflightError`, `QuiesceRequiredError`, `BackupIntegrityError`, `BackupPublishError`, `AuthorizationError`. On failure, the final Backup Set is never published; the temporary directory is retained for diagnosis or removed by retention policy.

### 4.2 `BackupManifest`

Purpose: describe and verify the Backup Set.

Inputs: canonical manifest data.

Outputs: versioned manifest plus `manifest.sha256`.

State changes: none at runtime; it is data.

Required fields:

- `format_version`
- `backup_set_id`
- `created_at` with timezone
- `app_version`
- `db_type`
- `db_schema_fingerprint`
- `wal_mode`
- `db_checksum_sha256`
- `db_integrity_result`
- `files[]` with relative path, size, SHA-256, role (`upload`/`export`), and `referenced`/`orphan`/`missing_referenced`
- `file_count`
- `record_counts` only when safe and available
- `status`
- `operator_user_id`
- `manifest_checksum_sha256`

The manifest checksum detects accidental modification. It does not prove authenticity. Authenticity requires protected filesystem permissions and, optionally, a future digital signature. A matching checksum alone must not be described as “trusted”.

### 4.3 `BackupVerificationService`

Purpose: verify a Backup Set without restoring it.

Inputs: `backup_set_id` or path, read-only DB engine if needed.

Outputs: `VerificationResult(status, checks, warnings)`.

State changes: none.

Checks: manifest checksum, file hashes, DB checksum, SQLite `integrity_check`, schema fingerprint compatibility, required-file presence.

### 4.4 `BackupInventoryService`

Purpose: list Backup Sets and statuses.

Inputs: backup root, optional status filter.

Outputs: `BackupSummary(backup_set_id, created_at, status, size, warnings)`.

State changes: none.

### 4.5 `RestoreValidationService`

Purpose: decide whether a restore can proceed.

Inputs: Backup Set, target paths, trusted context.

Outputs: `RestoreValidationResult(can_restore, blockers, warnings)`.

State changes: none.

Checks: manifest, hashes, DB integrity, schema compatibility, target path, active connections, free space, required directories.

### 4.6 `RestoreService`

Purpose: controlled restore.

Inputs: `RestoreRequest(backup_set_id, target_root, operator, confirmation)`.

Outputs: `RestoreResult(status, safety_copy_id, warnings)`.

State changes: replaces target DB and files, creates safety copy, writes audit rows. It must never delete the source Backup Set.

Errors: `RestoreValidationError`, `RestorePreflightError`, `RestoreReplaceError`, `RestoreSmokeError`. Rollback uses the safety copy.

### 4.7 `RetentionService`

Purpose: rotate old Backup Sets.

Inputs: retention policy, trusted context.

Outputs: `RetentionResult(deleted, retained, warnings)`.

State changes: deletes only Backup Sets that are not the last verified copy and pass verification. Every deletion is audited.

## 5. Backup Protocol

| Step | Action | On error | Disk residue | Retry |
| --- | --- | --- | --- | --- |
| 1 | Validate config, paths, free space | Fail before writes | None | Yes |
| 2 | Authorize trusted operator | Fail before writes | None | Yes |
| 3 | Quiesce writers and verify no active DB connections | Fail; do not proceed | None | Yes, after stopping writers |
| 4 | Create temp Backup Set directory | Fail | Temp dir | Yes, new temp dir |
| 5 | SQLite online backup to temp DB | Fail | Temp dir | Yes |
| 6 | Verify DB integrity and checksum | Fail; mark temp incomplete | Temp dir | Yes |
| 7 | Copy files and hash them | Fail; mark temp incomplete | Temp dir | Yes |
| 8 | Write and verify manifest | Fail; mark temp incomplete | Temp dir | Yes |
| 9 | Flush/fsync files and directory | Fail; mark temp incomplete | Temp dir | Yes |
| 10 | Atomically rename temp dir to final ID | Fail; keep temp | Temp dir | Yes, new ID |
| 11 | Audit completion | Fail does not invalidate published set; report warning | Final set | Manual audit follow-up |

A partial temporary directory is never visible as a completed Backup Set. `BackupInventoryService` may report it separately as `incomplete` only if the policy explicitly includes temp-directory scanning; default inventory ignores temp dirs.

WAL and open connections: offline mode requires no active connections. Online mode is unsupported until a quiesce gate exists. Concurrent writes during file copy cause hash mismatch and `incomplete`.

Disk exhaustion: preflight checks free space; OS errors during copy mark the temp set incomplete and stop publication.

Process interruption: temp dir remains; final set is absent. Retry creates a new temp dir. Cleanup is a retention task, never part of restore.

## 6. Restore Protocol

Preconditions:

- Backup Set is complete and `verified`.
- Manifest and all hashes match.
- DB integrity and schema fingerprint are compatible.
- Target paths are explicit and allowed.
- No application process or other connection holds the target DB.
- Enough free space exists for restore and safety copy.
- Required directories exist or can be created.

Sequence:

1. Validate Backup Set.
2. Validate target environment.
3. Require typed operator confirmation.
4. Stop/quiesce application and close connections.
5. Create safety copy of current DB and files.
6. Prepare restored DB and files in temporary target directories.
7. Verify restored DB integrity and file references.
8. Replace target DB and directories in a controlled order.
9. Run post-restore smoke checks.
10. Keep safety copy until smoke checks pass.
11. Audit the result.

Rollback:

| Failure point | Rollback |
| --- | --- |
| Before replacement | Discard temp target; keep original untouched |
| During DB replacement | Restore DB from safety copy |
| During file replacement | Restore affected directory from safety copy |
| Post-restore smoke failure | Restore all from safety copy and mark restore failed |
| Audit failure after successful restore | Keep restore result; report audit gap for manual follow-up |

Atomicity limit: the DB and multiple directories cannot be swapped as one atomic operation on a normal filesystem. The protocol provides verification and rollback, not a single atomic transaction. The safety copy is retained until the operator confirms success.

## 7. Retention, RPO and RTO

Retention parameters are configuration, not business rules invented by the backup service:

- `max_backup_sets`: unset means no automatic count-based deletion.
- `max_age_days`: unset means no age-based deletion.
- `min_keep`: unset means keep at least the last verified copy; deletion is still blocked if it would remove the only verified copy.
- `min_free_bytes`: unset means no preflight threshold; OS errors still fail safely.
- `schedule`: unset means manual only.
- `storage_root`: required; no default inside the source tree.
- `excluded_from_rotation`: Backup Sets pinned by policy are never deleted.

Safe behavior when a value is missing is conservative: do not delete, do not schedule, and report the missing policy in the inventory.

Proposed RPO/RTO for a local installation, not approved requirements:

- RPO: 24 hours.
- RTO: 4 hours.

Product owner must confirm acceptable data loss, downtime, backup frequency, retention, storage location, encryption, offsite copy, and restore-test cadence.

Deletion is a separate operation. It verifies the remaining copies and never deletes the last known verified copy.

## 8. RBAC and Audit

Existing roles: `ISMS_ANALYST`, `RISK_OWNER`, `ISMS_AUDITOR`, `ADMINISTRATOR`. Existing permissions do not include backup/restore. Proposed new permissions, not yet implemented:

- `BACKUP_CREATE`
- `BACKUP_VIEW`
- `BACKUP_VERIFY`
- `RESTORE_EXECUTE`
- `RETENTION_MANAGE`

Initial mapping: `ADMINISTRATOR` only. No analyst, risk owner, or auditor access to backup contents.

Re-authentication:

- Backup, inventory, verification: interactive administrator authentication through the existing CLI pattern.
- Restore: interactive administrator authentication plus typed confirmation containing the Backup Set ID.
- Retention/delete: interactive administrator authentication plus typed confirmation.

No `--admin` flag is accepted as proof of authority. The CLI must use the existing trusted-session mechanism; it must not bypass RBAC.

Proposed audit actions, not yet implemented:

- `BACKUP_STARTED`
- `BACKUP_COMPLETED`
- `BACKUP_FAILED`
- `BACKUP_VERIFIED`
- `BACKUP_VERIFICATION_FAILED`
- `RESTORE_STARTED`
- `RESTORE_COMPLETED`
- `RESTORE_FAILED`
- `RETENTION_DELETED`
- `RETENTION_FAILED`

Audit fields: operator user ID, Backup Set ID, operation, result, UTC time, safe error type. Never store document contents, secrets, passwords, connection strings, or tracebacks.

## 9. CLI and Operator Scenarios

Future commands:

| Command | Arguments | Permission | Confirmation | Exit codes |
| --- | --- | --- | --- | --- |
| `backup create` | optional label | `BACKUP_CREATE` | none beyond auth | 0 success, 1 failure, 2 usage, 130 cancel |
| `backup verify` | backup set ID | `BACKUP_VERIFY` | none | 0 verified, 1 invalid, 2 usage |
| `backup list` | optional status | `BACKUP_VIEW` | none | 0 success, 1 failure, 2 usage |
| `restore validate` | backup set ID | `RESTORE_EXECUTE` | none | 0 can restore, 1 blocked, 2 usage |
| `restore execute` | backup set ID, target root | `RESTORE_EXECUTE` | typed `RESTORE <id>` | 0 success, 1 failure, 2 usage, 130 cancel |
| `backup retention` | policy action | `RETENTION_MANAGE` | typed `DELETE <id>` | 0 success, 1 failure, 2 usage, 130 cancel |

Output must be safe: Backup Set ID, status, counts, and safe error codes only. No absolute source paths, secrets, or document content.

Service-only operations: manifest creation, checksum calculation, DB online backup, file hashing, safety-copy creation, and rollback. CLI is an adapter and must not implement recovery logic.

## 10. Test Strategy

| Test | Expected result | Must remain unchanged |
| --- | --- | --- |
| Backup with active WAL | Offline backup succeeds only after quiesce; online attempt is rejected | Source DB and files |
| Backup with open connections | `QuiesceRequiredError`; no final set | Source DB and files |
| Backup integrity | `verified` only after DB and file hashes pass | Backup Set |
| Corrupt manifest | `corrupt`; restore blocked | Backup Set |
| Changed file/checksum mismatch | `incomplete` or `corrupt`; restore blocked | Backup Set |
| Interrupted backup | No final set; temp remains | Source data |
| Disk full | No final set; safe error | Source data |
| Repeated backup | New unique ID; no overwrite | Existing sets |
| Restore with active connections | Blocked before replacement | Target DB and files |
| Invalid/incompatible schema | Blocked | Target DB and files |
| Restore failure | Original target restored from safety copy | Target data |
| Rollback after replace error | Safety copy used; original state restored | Target data |
| Restore documents/exports | Files and DB references match | Backup Set |
| Missing/orphan files | Reported; required missing blocks restore | Source data |
| RBAC | Non-admin denied | Data |
| Audit | Safe fields only | Data |
| CLI without trusted context | Denied; no `--admin` bypass | Data |
| Retention | Last verified copy never deleted | Remaining sets |

## 11. Sequence Diagrams

Backup:

```mermaid
sequenceDiagram
    participant Operator
    participant CLI
    participant BackupService
    participant DB
    participant Files
    participant Audit
    Operator->>CLI: backup create
    CLI->>DB: authenticate admin
    CLI->>BackupService: create(request, trusted context)
    BackupService->>BackupService: preflight and quiesce
    BackupService->>DB: online backup to temp
    BackupService->>Files: copy and hash
    BackupService->>BackupService: write and verify manifest
    BackupService->>Files: atomic publish
    BackupService->>Audit: BACKUP_COMPLETED
    BackupService-->>CLI: result
```

Restore:

```mermaid
sequenceDiagram
    participant Operator
    participant CLI
    participant RestoreService
    participant Safety
    participant Target
    participant Audit
    Operator->>CLI: restore execute <id>
    CLI->>Target: authenticate admin
    CLI->>RestoreService: validate and confirm
    RestoreService->>Target: preflight and quiesce
    RestoreService->>Safety: create safety copy
    RestoreService->>Target: prepare temp restore
    RestoreService->>Target: verify and replace
    RestoreService->>Target: smoke checks
    RestoreService->>Audit: RESTORE_COMPLETED
    RestoreService-->>CLI: result
```

## 12. Open Questions

- Is offline-only backup acceptable for the production operating model?
- Where is the backup root stored, and what are its permissions?
- Are file-storage backups required for every backup or only on demand?
- What retention values and RPO/RTO are approved?
- Is a digital signature required for manifest authenticity?
- Should `standards_dir` ever be part of a Backup Set?
- How will restore audit be completed if the restored DB replaces the session used for authentication?

## Stage 5.3 — Operational Readiness (implemented)

Operational capabilities are layered on the accepted Backup Set, Restore
Staging, and Restore Activation services without changing their guarantees:

* **Automation Engine integration.** The scheduled Backup is a registered task
  `iso27001.backup_create` (v1.0.0, requires `RESTORE_EXECUTE`). The
  `BackupSchedulerService` builds a single-node workflow and executes it via the
  existing `SequentialWorkflowExecutor`; the task delegates to
  `BackupSetService`. No parallel task queue is introduced.
* **Operations log.** `backup_operations_service.OperationsLog` is an
  append-only, SHA-256 hash-chained JSONL log
  (`BACKUP_OPERATIONS_DIR/operations.jsonl`). It is the durable operational and
  audit evidence that survives a live SQLite replacement. It is distinct from
  the application `AuditLogger` and from operational logs.
* **Locks.** `OperationLockRegistry` coordinates backup, retention,
  verification, staging, activation, and drills across threads and processes
  using atomic lock directories (best-effort, not distributed).
* **Retention.** `RetentionService` plans and performs quarantine-based safe
  deletion. Deletion is forbidden unless a retention policy is enabled; the last
  verified Backup Set is never deleted.
* **Monitoring.** `MonitoringService` derives a read model from real service
  results and the operations log, distinguishing created/verified/available/
  restorable.
* **Notifications.** `NotificationStore` is an internal, de-duplicated
  notification store; no external channels are configured.
* **Restore Drills.** `RestoreDrillService` performs a real isolated restore via
  `RestoreStagingService`; manual (administrator) drills additionally run the
  full `RestoreActivationService` against isolated targets. Live paths are never
  used as drill targets. Automatic drills run staging verification only, because
  activation requires an authenticated administrator.
* **Web Workspace.** The single `Administration -> Backup & Restore` page gains
  Scheduling, Retention, Monitoring, Restore Drills, and Notifications tabs, all
  via the fail-closed `backup_restore_app_service`.
```

## `docs/deployment/BACKUP_RESTORE_POLICY.md`

```
# Backup & Recovery Policy

Status: proposed policy for TASK 6.4.3 Stage 4.2. No values are approved 
production requirements.

## 1. Scope

This policy applies to the local AI-ISO27001 installation and its SQLite database plus filesystem data. It does not cover PostgreSQL or other backends until they are implemented.

## 2. Backup Set Contents

### Stage 2 offline precondition

The implemented DB snapshot is offline-only and is published as one directory containing `database.sqlite3`, `manifest.json`, and `manifest.json.sha256`. Before creating a snapshot, the application and every process that can write to the database or modify document/export files must be stopped. The operator confirmation required by the service is not technical proof that no writers remain, and an open SQLAlchemy connection does not establish quiescence.

A snapshot is eligible for use only when verification returns `database_snapshot_verified`. Verification requires strict versioned metadata, matching metadata checksum, regular non-symlink components, matching artifact size and SHA-256, SQLite `integrity_check` returning `ok`, and an actual snapshot schema that matches both the current application schema and the metadata fingerprint. A snapshot with a missing or unexpected component, unsafe component type, schema mismatch, stale fingerprint, failed checkpoint/finalization, or failed post-publication check is invalid and must not be treated as recoverable.

### Stage 3 Backup Set policy

A complete Backup Set contains the embedded verified DB snapshot, all regular non-symlink files under `upload_dir` and `export_dir`, and a versioned manifest with SHA-256 sidecar. The operator must confirm offline mode before creation. The service does not claim to detect every active process or to guarantee quiescence. Online backup with active writers is unsupported.

Rules:

- A database reference to a missing, unsafe, outside-root, or non-inventoried file makes the Backup Set incomplete; it is never published as complete.
- Orphan files are copied and marked `orphan`; they are never deleted.
- Temporary `.part`, `.tmp`, `.temp`, `.swp`, `.swx`, and `~` artifacts are excluded.
- Symlinks and non-regular files are rejected, never followed.
- Absolute paths, `..`, drive/UNC paths, and paths outside the configured roots are rejected.
- Every copied file is hashed and size-checked before and after copying; a source change aborts publication.
- An existing destination is never overwritten.
- Verification is read-only and rejects missing, extra, tampered, or unsafe components.
- Restore, retention, scheduling, online consistency, CLI, UI, and RBAC remain out of scope for this stage.

### Stage 3.1 hardening rules

- A configured upload/export root that is a symlink, junction, reparse point, missing path, non-directory, or inaccessible directory is rejected.
- Existing symlink or reparse-point parent components of a source root or destination are rejected. Ordinary Windows paths are not rejected.
- The destination must not equal, contain, or be contained by either source root. Overlap is checked with canonical, case-insensitive paths on Windows before temporary-directory creation.
- After the embedded DB snapshot is created, its document/export references must exactly match the initial inventory references and resolve to inventoried files. A changed, added, or removed reference aborts publication.
- Files are opened with `O_NOFOLLOW` where supported and validated with `fstat`. Hashing and copying remain streaming.
- Windows does not expose `O_NOFOLLOW`; final-symlink protection relies on pre-open `lstat` checks. Concurrent filesystem substitution and parent-directory races are residual risks on trusted local storage.
- No universal filesystem, race-free, or power-loss guarantee is claimed. Backup creation remains offline-only and does not prove quiescence.

### Stage 4.1 restore staging rules

- Stage 4.1 is preparation only. It never replaces the live database, upload directory, or export directory.
- Restore requires typed operator confirmation, a verified Backup Set, safe target paths, and a staging parent outside the Backup Set and live targets.
- Database targets must be file paths; upload/export targets must be directory paths. Targets must not overlap each other or the Backup Set.
- Staging uses an exclusive unique directory. Existing staging content is never reused or deleted.
- The staged DB is checked read-only for `integrity_check` and schema fingerprint. Staged files are size/hash checked. Staged DB references must resolve to staged files with matching content hashes.
- Manifest v1 lacks original absolute paths; reference matching uses category plus unique basename and fails closed on ambiguity.
- `restore_staged_verified` is not a completed restore. Activation, live replacement, safety copies, and rollback belong to Stage 4.2.
- Cleanup removes only the current operation's staging directory. Live data and the source Backup Set remain unchanged.
- Offline/quiescence limitations remain; free-space checks are advisory.

### Stage 4.2 activation rules

- Activation requires a trusted, revalidated administrator session with the `RESTORE_EXECUTE` permission, typed `RESTORE <backup_set_id>` confirmation, and maintenance/offline confirmation.
- Activation re-verifies the source Backup Set and the staged candidate before touching live data, and requires no checked-out application engine connections.
- A verified safety Backup Set of the current live state is created before any replacement.
- The live database and its `-wal`/`-shm` sidecars are parked and installed as one set; upload and export directories are parked and installed as whole directories.
- Every individual filesystem rename is recorded in an external append-only journal (`rename_started` before, `rename_completed` after) and synchronized with `fsync`. A successful physical rename is tracked in memory immediately after the rename, before the completion record, so a journal failure cannot hide the move from rollback.
- Each activation uses a new, exclusively created, operation-specific journal. An existing journal path is rejected and two operations cannot share a journal. Every record carries the operation ID.
- Post-activation verification covers live DB integrity, foreign keys, schema, required tables, sidecar-set match, file hashes, reference consistency, and a minimal read-only service smoke query. The smoke query is read-only so it cannot create untracked sidecars.
- Automatic rollback on a normal exception: the service reverses every journaled rename in reverse order and verifies the restored state against the safety manifest (database integrity/foreign keys/schema/tables, file sizes and hashes, and reference consistency).
- Journal degradation: a failure to append `activation_failed` or `rollback_started`, or a journal failure during rollback, does not prevent best-effort rollback. Physical rollback verification (`rollback_status`) and recovery-evidence persistence (`journal_status`) are reported separately. A normal-exception rollback is not guaranteed if the journal is unavailable or the filesystem operation itself fails.
- Failed rollback: if the previous state cannot be restored, all original and intermediate artifacts are preserved, the result reports `restore_rollback_failed` with the recovery state and next safe step, and the journal records `rollback_failed`.
- Crash detection: `inspect_recovery()` is a read-only analysis that validates operation isolation, detects unresolved `rename_started` intents, and reports malformed or inconsistent evidence as `invalid_evidence`. It distinguishes `incomplete_activation` from `incomplete_rollback` and suggests the next safe operator action. It does not perform recovery and does not claim that journal events alone determine a safe action; ambiguous states require manual investigation.
- Manual recovery after a crash: an operator reverses the journaled renames from the rollback directory or restores from the safety Backup Set. No automatic crash recovery is claimed.
- Path safety: same-volume validation includes the database target and rollback/safety destinations; a full protected-path overlap matrix covers the source, staged candidate, staging, targets, safety copy, rollback directory, and journal; existing `-wal`/`-shm` sidecars are validated independently.
- There is no application write gate. A new connection may be opened after the checked-out check and before replacement completes; the procedure does not claim the application is technically stopped.
- Activation is not cross-resource atomic and not power-loss durable. The external journal, safety Backup Set, and rollback directory are the recovery evidence.
- `restore_completed` is not a claim of power-loss durability. Retention, scheduling, CLI, and UI remain out of scope.

Mandatory:

- SQLite database.
- `upload_dir` original documents.
- `export_dir` generated report exports.

Optional:

- `standards_dir` only if explicitly enabled; it is normally restored from the application package.

Excluded:

- The backup root and nested backup directories.
- Temporary files and symlinks.
- Paths outside the configured roots.

## 3. Configuration Parameters

| Parameter | Meaning | Safe behavior when unset |
| --- | --- | --- |
| `backup_root` | Required storage root outside source data | Backup creation fails; no default inside the source tree |
| `max_backup_sets` | Maximum retained sets | No count-based deletion |
| `max_age_days` | Maximum age | No age-based deletion |
| `min_keep` | Minimum retained sets | Keep at least the last verified copy; never delete the only verified copy |
| `min_free_bytes` | Minimum free space for backup | No preflight threshold; OS failures still abort safely |
| `schedule` | Automatic creation schedule | Manual only |
| `retention_enabled` | Enable automatic rotation | Disabled |
| `pinned_backup_sets` | Sets excluded from rotation | None |
| `include_standards` | Include `standards_dir` | Disabled |
| `restore_safety_copy_retention` | How long to keep safety copies | Keep until operator confirms success |

Missing values must be reported by inventory and must not be silently replaced with permissive defaults.

## 4. Retention and Rotation

- Deletion is a separate, audited operation.
- Verify a Backup Set before deleting it.
- Never delete the last known verified Backup Set.
- Verify remaining sets after deletion.
- Never delete a pinned set.
- Temporary incomplete directories are not Backup Sets and are cleaned only by a separate retention task after the retention interval.

## 5. RPO and RTO Proposals

These are proposals only:

- Local single-installation RPO: 24 hours.
- Local single-installation RTO: 4 hours.

The product owner must approve or replace these values. Required inputs:

- Acceptable data loss window.
- Acceptable downtime.
- Backup frequency and schedule.
- Retention duration.
- Backup storage location and capacity.
- Offsite or offline copy requirement.
- Encryption and access-control requirements.
- Restore-test frequency.
- Whether `standards_dir` must be recoverable with the application.

## 6. Storage and Protection

- Store Backup Sets outside the source tree and outside the configured data roots.
- Restrict backup-root permissions to the service account and administrators.
- Protect backup contents as sensitive data; they include document text and audit history.
- Do not store passwords, tokens, connection strings, or document contents in the manifest.
- Record only relative paths and hashes.
- Treat manifest checksum as corruption detection, not authenticity.
- Authenticity requires protected permissions and, optionally, a future digital signature.

## 7. Restore Policy

- Restore only from a `verified` Backup Set.
- Require typed confirmation with the Backup Set ID.
- Require administrator authentication.
- Stop the application and close DB connections before replacement.
- Create a safety copy before any replacement.
- Keep the safety copy until post-restore smoke checks pass.
- If audit cannot be written after restore, report an audit gap for manual follow-up.

## 8. Open Decisions

1. Approve RPO/RTO.
2. Approve retention count and age.
3. Approve backup storage location and capacity.
4. Decide whether backups must be encrypted.
5. Decide whether an offsite/offline copy is required.
6. Decide whether restore drills are scheduled and by whom.
7. Decide whether `standards_dir` is part of recovery.
8. Decide whether manifest authenticity requires a digital signature.

## Stage 5.3 — Operational Policy (implemented defaults)

* Automatic Backup is **disabled by default**. It requires both
  `BACKUP_SCHEDULER_ENABLED=True` and `BACKUP_SCHEDULER_ADMIN_ENABLED=True`.
  The admin flag is an operator assertion, not a technical write/quiescence
  gate; there is no application write gate.
* Retention deletion is **forbidden** unless `BACKUP_RETENTION_ENABLED=True`.
  The newest verified Backup Set and the newest `BACKUP_RETENTION_MIN_COUNT`
  sets are always retained. Deletion is triggered only by the configured age or
  storage limits.
* Automatic Restore Drills are **disabled by default**
  (`RESTORE_DRILL_ENABLED=False`). Manual administrator drills remain available.
* Proposed (not approved) RPO/RTO values are represented only as configurable
  retention parameters; no RPO/RTO is asserted as an approved requirement.
* Internal notifications are enabled by default; no external providers are
  configured. Secrets, tokens, document contents, and full tracebacks are never
  written to notifications or the operations log.
```

## `docs/USER_GUIDE_BACKUP_RESTORE.md`

```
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
```

## `README.md`

```
# AI ISO 27001 Compliance Assistant

A Python/SQLite/Streamlit application intended to support ISO/IEC 27001:2022 readiness work. The supplied source snapshot contains the Phase 1 document-ingestion baseline and supporting project, gap-analysis, risk and SoA modules; the advanced Phase 2 semantic-analysis pipeline remains a design specification.

---

## 1. Project Overview

Achieving and maintaining ISO/IEC 27001:2022 compliance requires analyzing extensive organizational policies, procedures, and evidence against the standard's mandatory management system clauses (Clauses 4â€“10) and 93 Annex A information security controls.

The **AI ISO 27001 Compliance Assistant** streamlines this process:
1. Accepts and extracts text/tables from supported compliance artifacts (PDF, DOCX, XLSX).
2. Provides project, gap-assessment, risk-register and Statement of Applicability workflows present in the current application.
3. Provides a Streamlit interface for interacting with those workflows.
4. Persists application data in SQLite through SQLAlchemy.
5. Specifies (but does not yet implement) the planned Phase 2 evidence-oriented semantic analysis pipeline.

---

## Documentation map

Start here for the current, code-verified state:

- [Implementation status](docs/IMPLEMENTATION_STATUS.md) — what is actually built
- [Master roadmap](docs/MASTER_ROADMAP.md) — unified plan and task-number cross-reference
- [Documentation index](docs/DOCUMENTATION_INDEX.md) — full map of docs & evidence
- [Requirements traceability](docs/REQUIREMENTS_TRACEABILITY.md)

Architecture & specifications (under `docs/architecture/`):

- [Architecture overview](docs/architecture/ARCHITECTURE.md) (canonical)
- [Phase 6 overview](docs/architecture/PHASE6_OVERVIEW.md)
- [Automation Engine Specification](docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md) (target)
- [Phase 1 — Secure Document Ingestion](docs/architecture/PHASE1_SPECIFICATION.md)
- [Phase 2 — specification](docs/architecture/PHASE2_SPECIFICATION.md)
- [Phase 3 — specification](docs/architecture/PHASE3_SPECIFICATION.md)
- [AI pipeline](docs/architecture/AI_PIPELINE.md)
- [Database design](docs/architecture/DATABASE.md)
- [Security](docs/architecture/SECURITY.md)
- [Testing strategy](docs/architecture/TESTING.md)

User guides (under `docs/guides/`):

- [Automation Center guide](docs/guides/AUTOMATION_CENTER_GUIDE.md)
- [Workflow execution](docs/guides/WORKFLOW_EXECUTION.md)
- [Workflow history & recovery](docs/guides/WORKFLOW_HISTORY_AND_RECOVERY.md)

Phase 1 documentation describes the implementation visible in the source tree. Phase 2/3 and the
Automation Engine worker/scheduler milestones are design specifications unless a feature is
separately marked as implemented in `docs/IMPLEMENTATION_STATUS.md`.

---

## 2. System Architecture

The project follows a modular, layered architecture ensuring clean separation of concerns between presentation, business services, AI orchestration, data extraction, and persistence.

```
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚                        Streamlit Presentation                          â”‚
â”‚   (Upload Dashboard | Gap Analysis Matrix | Risk Register | Reports)   â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                   â”‚
                                   â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚                           Service Layer                                â”‚
â”‚   â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”   â”‚
â”‚   â”‚   Document Service    â”‚ Gap Analysis Service â”‚  Risk Service   â”‚   â”‚
â”‚   â”‚ (Ingestion & Storage) â”‚  (Audit Evaluation)  â”‚ (Matrix & SoA)  â”‚   â”‚
â”‚   â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”´â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”´â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”˜   â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                â”‚                      â”‚                    â”‚
                â–¼                      â–¼                    â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”  â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”  â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚    Extractor Engine     â”‚  â”‚  AI Orchestrator â”‚  â”‚ Persistence (SQLite)â”‚
â”‚ â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”‚  â”‚ â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”‚  â”‚ â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”‚
â”‚ â”‚ PDF (pdfplumber)    â”‚ â”‚  â”‚ â”‚ Ollama / Mockâ”‚ â”‚  â”‚ â”‚ SQLAlchemy 2.0  â”‚ â”‚
â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ Client Layer â”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚
â”‚ â”‚ DOCX (python-docx)  â”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ SQLite DB Engineâ”‚ â”‚
â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ Prompt Engineâ”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚
â”‚ â”‚ XLSX (openpyxl)     â”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ Data Models &   â”‚ â”‚
â”‚ â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜ â”‚  â”‚ â”‚ Pydantic v2  â”‚ â”‚  â”‚ â”‚ Audit Logs      â”‚ â”‚
â”‚                         â”‚  â”‚ â”‚ Schemas      â”‚ â”‚  â”‚ â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜ â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜  â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜  â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                       â”‚
                                       â–¼
                             â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
                             â”‚ ISO 27001:2022 KB â”‚
                             â”‚ 93 Annex A + Cls  â”‚
                             â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
```

---

## 3. Technology Stack & Rationale

| Category | Technology | Rationale |
| :--- | :--- | :--- |
| **Language** | Python 3.12 / 3.13 | Optimal balance of modern language features, ecosystem stability, and library compatibility on Windows. |
| **Web Interface** | Streamlit | Rapid interactive dashboard development, built-in state management, native support for data tables, metrics, and file upload components. |
| **Database & ORM** | SQLite + SQLAlchemy 2.0 | Zero-configuration, file-based relational storage with full ACID compliance; SQLAlchemy 2.0 provides type-safe, declarative models and additive schema compatibility checks. |
| **Document Parsing** | pdfplumber, python-docx, openpyxl | Robust extraction for enterprise document formats: text, hierarchy, tables, and multi-sheet workbooks without requiring external non-Python binaries. |
| **Data Validation** | Pydantic v2 | High-performance schema validation, settings management, and structured output parsing for AI responses. |
| **AI Orchestration** | Custom fail-closed provider client | Explicit provider selection. **Supported real provider:** ollama (HTTP API). **Explicit mock mode:** mock for tests/local deterministic runs only. Unsupported providers (openai, gemini, nthropic, zure, unknown) fail with UnsupportedProviderError; there is no silent fallback to mock. |
| **HTTP Client** | httpx | Used for remote Ollama requests with enforced connect/read timeouts and isolated request handling. |
| **Quality & Testing** | Ruff, Pytest | Linting and comprehensive unit/integration test coverage. |

---

## 4. Proposed Project Structure

```
AI-ISO27001/
â”œâ”€â”€ .env.example                     # Sample environment variables (API keys, settings)
â”œâ”€â”€ .gitignore                       # Git ignore configuration
â”œâ”€â”€ pyproject.toml                   # Project metadata, dependencies, and tool settings
â”œâ”€â”€ README.md                        # Project documentation and roadmap
â”œâ”€â”€ requirements.txt                 # Application dependencies
â”œâ”€â”€ requirements-dev.txt             # Development and testing dependencies
â”‚
â”œâ”€â”€ data/                            # Local application data storage (gitignored)
â”‚   â”œâ”€â”€ app.db                       # SQLite database
â”‚   â”œâ”€â”€ standards/
â”‚   â”‚   â””â”€â”€ iso27001_2022.json       # ISO 27001:2022 reference catalog (Clauses + Annex A)
â”‚   â””â”€â”€ uploads/                     # Secure local store for uploaded compliance docs
â”‚
â”œâ”€â”€ src/
â”‚   â””â”€â”€ iso_assistant/
â”‚       â”œâ”€â”€ __init__.py
â”‚       â”œâ”€â”€ config.py                # Pydantic BaseSettings for application configuration
â”‚       â”œâ”€â”€ constants.py             # ISO control definitions, status enums, risk matrices
â”‚       â”‚
â”‚       â”œâ”€â”€ db/                      # Persistence layer
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ connection.py        # SQLite engine, sessionmaker, database initialization
â”‚       â”‚   â”œâ”€â”€ models.py            # SQLAlchemy declarative database entities
â”‚       â”‚   â””â”€â”€ repository.py        # Data access objects (CRUD operations)
â”‚       â”‚
â”‚       â”œâ”€â”€ security/                # File validation & audit logging
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ file_validator.py    # Strict MIME/magic byte validation & sanitization
â”‚       â”‚   â””â”€â”€ audit_logger.py      # Tamper-evident change history & approval logs
â”‚       â”‚
â”‚       â”œâ”€â”€ extractors/              # Document extraction module
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ base.py              # AbstractBaseExtractor interface
â”‚       â”‚   â”œâ”€â”€ factory.py           # File-type detection and extractor factory
â”‚       â”‚   â”œâ”€â”€ pdf_extractor.py     # PDF text and table extraction (pdfplumber)
â”‚       â”‚   â”œâ”€â”€ docx_extractor.py    # DOCX paragraph and table extraction (python-docx)
â”‚       â”‚   â””â”€â”€ xlsx_extractor.py    # Spreadsheet sheets and data parsing (openpyxl)
â”‚       â”‚
â”‚       â”œâ”€â”€ ai/                      # AI orchestration and prompt management
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ provider_base.py     # Abstract base provider interface
â”‚       â”‚   â”œâ”€â”€ client.py            # Unified LLM provider client wrapper & Mock fallback
â”‚       â”‚   â”œâ”€â”€ prompts.py           # Domain prompts for Gap Analysis and Risk Register
â”‚       â”‚   â””â”€â”€ schemas.py           # Pydantic schemas for LLM structured outputs
â”‚       â”‚
â”‚       â”œâ”€â”€ soa/                     # Dedicated Statement of Applicability module
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ models.py            # SoA entry schemas and justification enums
â”‚       â”‚   â””â”€â”€ service.py           # 93-control applicability lifecycle & auditor sign-off
â”‚       â”‚
â”‚       â”œâ”€â”€ services/                # Core business logic
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ document_service.py  # Ingestion workflow, hashing, chunking, storage
â”‚       â”‚   â”œâ”€â”€ gap_analysis.py      # Clause & Annex A evaluation (AI draft vs Human review)
â”‚       â”‚   â”œâ”€â”€ risk_service.py      # Risk calculation (5x5 matrix), treatment, SoA mapping
â”‚       â”‚   â””â”€â”€ report_service.py    # Excel / PDF export generators
â”‚       â”‚
â”‚       â””â”€â”€ utils/                   # Shared utility functions
â”‚           â”œâ”€â”€ __init__.py
â”‚           â”œâ”€â”€ logger.py            # Structured logging setup
â”‚           â””â”€â”€ text.py              # Text cleaning, normalization, chunking
â”‚
â”œâ”€â”€ ui/                              # Streamlit Frontend
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ app.py                       # Main application entry point & dashboard overview
â”‚   â”œâ”€â”€ state.py                     # Session state management
â”‚   â”œâ”€â”€ components/                  # Reusable UI widgets
â”‚   â”‚   â”œâ”€â”€ __init__.py
â”‚   â”‚   â”œâ”€â”€ charts.py                # Plotly compliance gauges and risk heatmaps
â”‚   â”‚   â”œâ”€â”€ metrics.py               # Key metric cards
â”‚   â”‚   â””â”€â”€ tables.py                # Interactive styled data tables
â”‚   â”‚
â”‚   â””â”€â”€ pages/                       # Multi-page application structure
â”‚       â”œâ”€â”€ 1_ðŸ“_Document_Upload.py  # File upload, parsing status, text preview
â”‚       â”œâ”€â”€ 2_ðŸ“Š_Gap_Analysis.py     # Clause & control gap matrix with AI audit
â”‚       â”œâ”€â”€ 3_ðŸ›¡ï¸_Risk_Register.py    # Risk identification, 5x5 heatmap, treatment plans
â”‚       â”œâ”€â”€ 4_ðŸ“‹_Statement_of_Applicability.py # SoA management (93 Annex A controls)
â”‚       â”œâ”€â”€ 5_ðŸ“‘_Reports_Export.py   # Executive summary, XLSX/PDF report downloads
â”‚       â””â”€â”€ 6_âš™ï¸_Settings.py         # API keys, model configuration, standards browser
â”‚
â””â”€â”€ tests/                           # Automated testing suite
    â”œâ”€â”€ __init__.py
    â”œâ”€â”€ conftest.py                  # Pytest fixtures (in-memory SQLite, sample docs)
    â”œâ”€â”€ unit/
    â”‚   â”œâ”€â”€ __init__.py
    â”‚   â”œâ”€â”€ test_security.py         # File validation and audit logging unit tests
    â”‚   â”œâ”€â”€ test_extractors.py       # Unit tests for PDF, DOCX, XLSX parsers
    â”‚   â”œâ”€â”€ test_db.py               # Unit tests for models and repository CRUD
    â”‚   â”œâ”€â”€ test_gap_analysis.py     # Unit tests for AI draft vs human review separation
    â”‚   â”œâ”€â”€ test_risk_service.py     # Unit tests for risk scoring and matrix
    â”‚   â””â”€â”€ test_soa.py              # Unit tests for Statement of Applicability models
    â””â”€â”€ integration/
        â”œâ”€â”€ __init__.py
        â””â”€â”€ test_pipeline.py         # End-to-end ingestion and analysis flow
```

---

## 5. ISO/IEC 27001:2022 Domain Model

The assistant incorporates the complete 2022 standard specification:

### Mandatory Management System Clauses
- **Clause 4**: Context of the organization (4.1â€“4.4)
- **Clause 5**: Leadership (5.1â€“5.3)
- **Clause 6**: Planning & Risk Assessment (6.1â€“6.3)
- **Clause 7**: Support & Competence (7.1â€“7.5)
- **Clause 8**: Operation (8.1â€“8.3)
- **Clause 9**: Performance Evaluation (9.1â€“9.3)
- **Clause 10**: Improvement (10.1â€“10.2)

### Annex A Controls (93 controls across 4 domains)
1. **Organizational Controls** (A.5.1 â€“ A.5.37) â€” Policies, governance, asset management, supplier relationships.
2. **People Controls** (A.6.1 â€“ A.6.8) â€” Screening, awareness, remote working, disciplinary process.
3. **Physical Controls** (A.7.1 â€“ A.7.14) â€” Physical security perimeter, equipment protection, clear desk/screen.
4. **Technological Controls** (A.8.1 â€“ A.8.34) â€” Access control, cryptography, secure coding, network security, vulnerability management.

---

## 6. Database Schema Design (SQLite)

```sql
-- Organization / Compliance Project
CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    organization_name TEXT NOT NULL,
    scope_description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Ingested Documents
CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL, -- PDF, DOCX, XLSX
    file_hash TEXT NOT NULL, -- SHA-256 for deduplication
    file_size_bytes INTEGER NOT NULL,
    raw_text TEXT,
    extracted_metadata JSON,
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

-- ISO 27001:2022 Control Baseline Reference
CREATE TABLE iso_controls (
    id TEXT PRIMARY KEY,       -- e.g., "A.5.1" or "Clause.6.1.2"
    category TEXT NOT NULL,    -- "Clause" or "Annex A"
    theme TEXT NOT NULL,       -- "Organizational", "People", "Physical", "Technological"
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    guidance TEXT
);

-- Gap Analysis Assessment Records (AI Draft vs Human Approved Separation)
CREATE TABLE gap_assessments (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    control_id TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'AI Draft', -- "AI Draft", "Under Review", "Human Approved", "Human Rejected"
    -- AI Generated Evaluation
    ai_status TEXT, -- "Compliant", "Partially Compliant", "Non-Compliant", "Not Applicable"
    ai_compliance_score REAL,
    ai_evidence_found TEXT,
    ai_identified_gaps TEXT,
    ai_remediation_plan TEXT,
    ai_confidence_score REAL,
    ai_model_name TEXT,
    ai_assessed_at TIMESTAMP,
    -- Human Auditor Review & Override
    human_status TEXT,
    human_compliance_score REAL,
    human_notes TEXT,
    approved_by TEXT,
    approved_at TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (control_id) REFERENCES iso_controls(id)
);

-- Statement of Applicability (SoA)
CREATE TABLE soa_items (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    control_id TEXT NOT NULL,
    is_applicable BOOLEAN NOT NULL DEFAULT 1,
    justification TEXT NOT NULL, -- Mandatory justification for inclusion or exclusion
    implementation_status TEXT NOT NULL DEFAULT 'Planned', -- "Implemented", "In Progress", "Planned", "Not Implemented"
    responsible_role TEXT,
    target_date TEXT,
    auditor_verified BOOLEAN NOT NULL DEFAULT 0,
    verified_by TEXT,
    verified_at TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (control_id) REFERENCES iso_controls(id)
);

-- Information Security Risk Register
CREATE TABLE risk_items (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    risk_title TEXT NOT NULL,
    asset_or_process TEXT NOT NULL,
    threat TEXT NOT NULL,
    vulnerability TEXT NOT NULL,
    impacted_cia TEXT NOT NULL, -- "Confidentiality", "Integrity", "Availability" or combination
    inherent_likelihood INTEGER CHECK(inherent_likelihood BETWEEN 1 AND 5),
    inherent_impact INTEGER CHECK(inherent_impact BETWEEN 1 AND 5),
    inherent_risk_score INTEGER, -- Likelihood * Impact (1-25)
    inherent_risk_level TEXT NOT NULL,
    treatment_strategy TEXT NOT NULL, -- "Mitigate", "Avoid", "Transfer", "Accept"
    mapped_controls TEXT, -- JSON array of ISO control IDs (e.g. ["A.8.2", "A.8.24"])
    treatment_details TEXT,
    residual_likelihood INTEGER CHECK(residual_likelihood BETWEEN 1 AND 5),
    residual_impact INTEGER CHECK(residual_impact BETWEEN 1 AND 5),
    residual_risk_score INTEGER,
    residual_risk_level TEXT,
    risk_owner TEXT,
    status TEXT NOT NULL DEFAULT 'Open', -- "Open", "In Progress", "Mitigated", "Accepted"
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

-- Tamper-Evident Audit Trail
CREATE TABLE audit_logs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    performed_by TEXT NOT NULL,
    previous_state TEXT, -- JSON snapshot
    new_state TEXT,      -- JSON snapshot
    comment TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

---

## 7. Development Roadmap

### Phase 1: Foundation, Data Models & Document Ingestion (implemented baseline)
- [x] Initialize repository structure, configurations (`pyproject.toml`, `.env.example`).
- [x] Create SQLite database schema and SQLAlchemy ORM models (`Project`, `Document`, `ISOControl`, `AuditLog`).
- [x] Build file parsers (`pdfplumber` for PDF, `python-docx` for DOCX, `openpyxl` for XLSX).
- [x] Implement multi-layer file security (magic bytes, size limits, path traversal and symlink guards, atomic `xb` storage).
- [x] Implement document deduplication (SHA-256) per project.
- [x] Unit test suite for parsers, security guards, and database repository (38 passed, 2 skipped on Windows).

### Phase 2: Document Understanding & Content Analysis (specified; not implemented)
- [ ] Implement hierarchical document chunking preserving page, sheet, section, and table metadata.
- [ ] Build deterministic pre-filtering ruleset (`rules-v1`) with canonical composite hashing.
- [ ] Implement `MockLLMProvider` and structured Pydantic schema generation (offline, zero-cost default).
- [ ] Implement multi-dimensional semantic modality analysis (Obligation, Prohibition, Recommendation, Permission, Fact).
- [ ] Enforce audit-grade evidence taxonomy (`EVIDENCE_OF_DESIGN` vs `EVIDENCE_OF_CLAIM` vs `EVIDENCE_OF_OPERATION`).
- [ ] Implement historical analysis retention on document deletion (`ondelete="SET NULL"` with snapshot fields).
- [ ] Implement race-condition safe analysis versioning with `SQLITE_BUSY` backoff retries.
- [ ] Unit and integration tests for chunking, rules pre-filtering, and evidence extraction.

### Phase 3: Control Mapping, Gap Analysis, Risk Assessment & SoA (SPECIFIED; implementation pending)
- [ ] Implement versioned mapping from Phase 2 evidence to Clauses 4â€“10 and Annex A controls.
- [ ] Implement Gap Assessment drafts with explicit INFORMATION_ABSENT / INSUFFICIENT_EVIDENCE handling and human approval separation.
- [ ] Implement risk identification, organization-approved 5x5 likelihood/impact scoring, treatment and residual-risk review.
- [ ] Implement normalized risk-to-control links and evidence provenance.
- [ ] Implement the 93-control SoA baseline, applicability justifications and auditor sign-off.
- [ ] Make domain changes and audit events atomic; preserve approved history.
- [ ] Add unit, integration, migration, authorization and concurrency tests.

Detailed target behavior: [`docs/architecture/PHASE3_SPECIFICATION.md`](docs/architecture/PHASE3_SPECIFICATION.md). The current service methods are scaffolds; this phase is not represented as implemented.

### Phase 4: Streamlit Interactive Interface (after Phase 3 domain services)
- [ ] Build Streamlit core application shell and navigation state.
- [ ] Implement **Document Upload page**: multi-file dropzone, parsing feedback, and extracted text inspector.
- [ ] Implement **Gap Analysis page**: interactive matrix filtering by theme, compliance status filters, and detailed finding modals.
- [ ] Implement **Risk Register page**: editable risk table, 5x5 Plotly risk heatmap, and treatment management.
- [ ] Implement **Settings & Knowledge Base page**: API key management and control reference explorer.

### Phase 5: Reporting, Export & Production Readiness
- [ ] Implement XLSX and PDF export generators (Gap Analysis Report, Statement of Applicability - SoA, and Risk Register).
- [ ] End-to-end integration testing with realistic compliance documents.
- [ ] Performance optimization (caching extracted texts, batched database operations).
- [ ] Final documentation and user guide.

> **Note on Phase 4 / Phase 5:** the repository contains **no approved Phase 4 or Phase 5
> specification**. The items above are aspirational and are tracked as an open question in
> [`docs/MASTER_ROADMAP.md`](docs/MASTER_ROADMAP.md) §6. Parts of "Phase 4" (the Streamlit shell and
> pages) exist de-facto; see `docs/IMPLEMENTATION_STATUS.md` for the verified state. Do not treat
> Phase 4/5 as specified work.

---

## 8. Getting Started & Setup Guide

### Prerequisites
- **Python:** Python 3.12 or 3.13 recommended (64-bit).
- **Git:** Git 2.40+ installed.

### 1. Clone & Setup Virtual Environment
```bash
git clone https://github.com/your-org/AI-ISO27001.git
cd AI-ISO27001

# Create and activate Python 3.13 virtual environment
py -3.13 -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

# Linux / macOS:
source .venv/bin/activate
```

### 2. Install Dependencies
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
```

### 3. Environment Configuration
```powershell
# Copy example environment configuration
Copy-Item .env.example .env
```
*Note: By default, `AI_PROVIDER="mock"` is enabled. Mock mode supports local/offline legacy AI paths only; real semantic analysis requires `AI_PROVIDER="ollama"` with `OLLAMA_BASE_URL` and `OLLAMA_MODEL`. See `docs/deployment/CONFIGURATION.md`.*

### 4. Initialize Local Access (TASK 05.6A shell)
- The Streamlit UI is a **presentation layer**: authentication, session validation, authorization, project access, and dashboard metrics are handled by existing backend services.
- **First run (no active administrator):** the app shows a secure initial administrator bootstrap form backed by `BootstrapService` (explicit local setup only; no automatic bootstrap). Passwords are never stored/displayed in UI state, logs, or URLs.
- **Sign in:** credentials are authenticated via `AuthenticationService`; an opaque session token is retained **server-side only** and revalidated on every protected render/action.
- **Mandatory password change:** if the authenticated account has `must_change_password=True`, access is restricted to the password-change flow until the backend service completes the change (non-bypassable UI gate; trusted session still revalidated).
- **Project selection:** accessible projects are derived from trusted active memberships and validated server-side on every request; the UI never trusts user-supplied/project URL IDs and does not silently fall back to another project.
- **Dashboard:** project-scoped metrics are sourced from authorized existing services where available; unavailable metrics are shown as **"Not available"** and AI draft assessments are not counted as approved.
- **Current module status:** Dashboard and protected shell are implemented. The **Automation Center** (workflow catalogue, execution, history, recovery view) is implemented — see `ui/automation_center.py` and `docs/guides/AUTOMATION_CENTER_GUIDE.md`. Evidence management is implemented (see §T5.6B below). For the authoritative per-module status of Evidence, ISO Controls, Gap Analysis, Risk Register and Reports, consult `docs/IMPLEMENTATION_STATUS.md` rather than this README. Settings does not expose sensitive runtime secrets/DB URI/tokens.

### 5. Run Test Suite & Linter
```bash
# From repository root (PowerShell)
$env:PYTHONPATH='src'
python -m pytest -q

# Code style/lint checks
python -m ruff check .
```

### 6. Launch Streamlit Application
```bash
# From repository root (PowerShell recommended)
$env:PYTHONPATH='src'
streamlit run ui/app.py
```
- Use temporary/test databases for automated verification; do not run tests against real user data.
- Full browser/manual runtime verification of the Streamlit UI is **not claimed by automated tests alone** (AppTest coverage does not replace a browser session). Manual verification status should be recorded as **NOT VERIFIED** unless explicitly performed and documented.

---

## 9. Security & Compliance Safeguards

- **Offline-by-Default:** Operates with a local deterministic `MockLLMProvider` for zero-leakage local compliance evaluation.
- **Document intake:** filename/path checks, configurable 25 MiB default upload limit, extension/signature checks, OpenXML ZIP integrity check, and project-scoped SHA-256 duplicate detection. This is not a substitute for antivirus scanning or ZIP-bomb resource limits.
- **Tamper-Evident Audit Trail:** Every assessment modification, risk rating, and auditor approval is timestamped and recorded in the SQLite audit log.
- **Copyright Compliance:** Adheres to ISO copyright protections by utilizing only structural clause numbers, standard control codes, and non-copyrighted metadata summaries.

### T5.6B Evidence Management UI (stabilized)

Protected, project-scoped Evidence management in the existing Streamlit shell uses existing backend services (DocumentService, FileValidator/extractors, ControlMappingService, repositories, RBAC, audit logging):
- Upload supported formats (configured allowlist, e.g. PDF/DOCX/XLSX) with server-side validation and synchronous ingestion.
- List/search/filter/sort/paginate evidence with safe metadata/status display (no stored_path, secrets, hashes, tokens, SQL, tracebacks, or absolute paths).
- View extraction details and bounded read-only text preview; missing extracted text is not treated as missing evidence.
- Map evidence to ISO controls with required reason via existing mapping backend (project-isolated, RBAC/audit enforced). Mapping supports assessments but does not change compliance status; AI/draft outputs are not auto-approved.
- Delete with confirmation: DB delete + audit are atomic, stored-file cleanup is best-effort after commit (UI states cleanup attempted, not guaranteed).

**Known limitations:** no backend unlink/unmap API and no CONTROL_UNMAPPED action (UI does not provide fake unmap; mappings removed by cascade on document delete per backend/schema behavior). Stabilization details: docs/reports/task_05_6b_stabilization_report.md. Browser E2E for this stabilization run: NOT VERIFIED (AppTest/integration, full pytest, and ruff passed).

## Backup & Restore Operational Readiness (Stage 5.3)

Automatic Backup (via the existing Automation Engine `iso27001.backup_create`
task), retention planning with quarantine-based safe deletion, operational
monitoring, internal notifications, and isolated Restore Drills are implemented
in `src/iso_assistant/services/backup_operations_service.py` and surfaced in the
existing **Administration -> Backup & Restore** workspace. All automation is
disabled by default; automatic Backup and scheduled Drills require explicit
administrative enablement, and retention deletion is forbidden unless a policy
is enabled. See `docs/operations/BACKUP_RESTORE_RUNBOOK.md` and
`docs/reports/TASK_6_4_3_STAGE_5_3_BACKUP_RESTORE_OPERATIONAL_READINESS.md`.
```
