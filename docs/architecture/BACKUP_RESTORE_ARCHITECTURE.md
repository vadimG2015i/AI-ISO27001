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