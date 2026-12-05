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