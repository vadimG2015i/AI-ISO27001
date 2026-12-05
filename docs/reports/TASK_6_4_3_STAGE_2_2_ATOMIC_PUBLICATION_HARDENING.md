# TASK 6.4.3 Stage 2.2 — Atomic Publication Hardening

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 2.2 implementation. No restore, file backup, retention, CLI, or RBAC.

## 1. Status

PASS

## 2. Scope

Stage 2.2 hardens the existing DB-only SQLite snapshot service. It does not add a full Backup Set, filesystem backup, restore, retention, CLI, RBAC, or a technical quiesce mechanism.

The source database is never modified. Verification is read-only and never runs `init_db()`, migrations, repairs, or schema creation.

## 3. Architectural Decisions

- Metadata format is version 2.
- `DatabaseSnapshotMetadata` uses `extra="forbid"`, strict Pydantic field types, and a timezone-aware `created_at`.
- Schema verification compares deterministic ORM and SQLite table/column/type/nullability/primary-key/foreign-key payloads.
- SQLite implicit foreign-key actions (`NO ACTION`) are normalized to the ORM representation so equivalent schemas produce the same fingerprint.
- Snapshot components must be regular non-symlink files or directories. Symlinks and directories in file positions are rejected before contents are read.
- The temporary snapshot is finalized with `PRAGMA wal_checkpoint(TRUNCATE)` and `PRAGMA journal_mode=DELETE`. A busy checkpoint, a non-`delete` journal mode, or remaining `-wal`/`-shm` files fail closed.
- Publication remains directory-atomic. Pre-publication and post-publication verification are mandatory.
- Failure cleanup removes only the newly created temporary or published snapshot directory.
- Public results and logs contain no absolute paths, connection strings, secrets, or document contents.

## 4. Files Changed or Created

### Source

- `src/iso_assistant/services/database_backup_service.py` — strict metadata, real SQLite schema verification, safe component checks, SQLite finalization, and publication cleanup hardening.

### Tests

- `tests/unit/test_database_backup_service.py` — focused Stage 2.2 tests using temporary SQLite databases and the real application schema.

### Documentation

- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` — Stage 2.2 implementation status.
- `docs/deployment/BACKUP_RESTORE_POLICY.md` — Stage 2.2 verification and offline policy.
- `docs/reports/TASK_6_4_3_STAGE_2_2_ATOMIC_PUBLICATION_HARDENING.md` — this report.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_2_FULL_SOURCES.md` — full source/test appendix.

## 5. Public Contracts

### `DatabaseSnapshotService.create(engine, destination, offline_confirmed)`

Returns `DatabaseSnapshotResult` with artifact ID, snapshot name, artifact name, metadata name, size, SHA-256, integrity result, status, checks, and warnings.

Errors:

- `UnsupportedDatabaseError` for non-SQLite or `:memory:`.
- `OfflineConfirmationRequiredError` without operator confirmation.
- `BackupPathError` for missing parent or same source/destination.
- `BackupPublishError` for existing destination, temporary-directory creation failure, or publish/fsync failure.
- `BackupIntegrityError` for failed finalization, integrity, checksum, schema, or verification.

### `DatabaseSnapshotService.verify(snapshot_dir)`

Returns `DatabaseSnapshotVerificationResult` with structured checks and status `database_snapshot_verified` or `database_snapshot_invalid`. It performs no writes.

### Metadata

`DatabaseSnapshotMetadata` is versioned (`format_version: 2`) and contains artifact ID, UTC creation time, app version, database type, schema fingerprint, WAL mode, relative artifact name, size, SHA-256, integrity result, status, offline confirmation, and checks. The exact JSON bytes are protected by `manifest.json.sha256`.

## 6. Creation Protocol

1. Require operator offline confirmation.
2. Resolve and validate the SQLite source.
3. Reject memory databases and same source/destination.
4. Require an existing destination parent and a non-existing destination.
5. Create a temporary directory in the destination parent.
6. Run the existing SQLite online backup helper.
7. Finalize the snapshot with a truncating WAL checkpoint and `journal_mode=DELETE`.
8. fsync the snapshot file.
9. Run `PRAGMA integrity_check`.
10. Compute SHA-256 and size.
11. Build strict versioned metadata and sidecar checksum.
12. fsync metadata, sidecar, and the temporary directory.
13. Run pre-publication verification.
14. Publish the complete directory with a no-overwrite directory rename.
15. fsync the destination parent.
16. Run post-publication verification.
17. On any failure, remove only the new temporary or published directory and never modify the source.

A crash before publication leaves no valid final snapshot. A crash after publication leaves the complete directory. Cleanup is limited to the newly created snapshot; existing data is never overwritten or deleted.

## 7. Verification Protocol

Checks include:

- snapshot path is a regular non-symlink directory;
- exactly the required components are present;
- artifact, metadata, and sidecar are regular non-symlink files;
- metadata is readable and supported;
- metadata sidecar checksum matches the exact JSON bytes;
- metadata uses a supported format version and safe artifact name;
- metadata status is `database_snapshot_verified`;
- offline confirmation is recorded;
- artifact size and SHA-256 match metadata;
- SQLite `integrity_check` matches metadata;
- actual snapshot schema matches the current application schema;
- metadata schema fingerprint matches the current application schema.

Any failed check produces `database_snapshot_invalid`. Verification does not repair or write to the snapshot.

## 8. Error and Interruption Handling

| Failure | Result | Residue |
| --- | --- | --- |
| Unsupported DB / memory | Error before writes | None |
| Missing parent / existing destination | Error before writes | None |
| Temporary directory creation failure | `BackupPublishError` | None |
| Backup helper failure | Error; no final snapshot | Temporary directory removed |
| Checkpoint/finalization failure | Error; no final snapshot | Temporary directory removed |
| fsync/integrity/checksum/schema failure | Error; no final snapshot | Temporary directory removed |
| Metadata write failure | Error; no final snapshot | Temporary directory removed |
| Pre-publication verification failure | Error; no final snapshot | Temporary directory removed |
| Publish failure | Error; no final snapshot | Temporary directory removed |
| Post-publication verification failure | Error; new snapshot removed | New directory removed |
| Process crash | No valid final snapshot | Hidden temporary directory may remain |

The source database is never modified.

## 9. Test Matrix

| Test | Expected |
| --- | --- |
| Successful snapshot | Required components published; status verified |
| WAL mode | Metadata records `wal`; verification passes |
| Open source connection | Snapshot succeeds under offline confirmation; no quiesce claim |
| `:memory:` | `UnsupportedDatabaseError` |
| Same source/destination | `BackupPathError` |
| Existing destination | `BackupPublishError`; no overwrite |
| Offline confirmation missing | `OfflineConfirmationRequiredError` |
| Checksum/integrity | Verified fields and checks |
| Corrupted artifact | Verification invalid |
| Changed artifact | Artifact checksum check fails |
| Corrupted metadata sidecar | Metadata checksum check fails |
| Missing sidecar/component | Snapshot components check fails |
| Unexpected component | Verification invalid |
| Schema mismatch | Snapshot schema check fails |
| Extra metadata field | Metadata unsupported |
| Strict metadata types | Metadata unsupported |
| Naive timestamp | Metadata unsupported |
| Symlink artifact/metadata/sidecar/directory | Rejected where supported; skipped on Windows |
| Directory in component position | Rejected |
| Temp directory creation failure | Safe error; no snapshot |
| Checkpoint failure | Safe error; no snapshot |
| Metadata write failure | Safe error; no snapshot |
| Post-publication verification failure | New snapshot removed |
| Path/secret leakage | Canary and absolute paths absent from result/logs |
| Verification mutation | Snapshot bytes unchanged |
| Missing parent | `BackupPathError` |
| No `init_db()` or schema creation | Snapshot and verification succeed without initialization |

## 10. Results

- Focused snapshot tests: `46 passed, 4 skipped in 37.14s`.
- Related DB, security, logging, and correlation tests: `123 passed, 4 skipped in 46.18s`.
- Full suite: `1606 passed, 11 skipped, 1 warning in 329.16s`.
- Scoped Ruff check: clean.
- Scoped Ruff format check: clean.

The warning is a pre-existing Pydantic deprecation in `tests/integration/automation/test_iso_workflow.py`. The four focused skips are symlink tests that require platform support; the Windows run does not create symbolic links.

## 11. Runtime Smoke

Command used a temporary directory and temporary SQLite database only:

```text
$env:PYTHONPATH="src"; python - <<'PY'
... create temp source DB, create snapshot, verify, tamper schema, verify invalid ...
PY
```

Final result:

```text
CREATE database_snapshot_verified
VERIFY database_snapshot_verified
TAMPER database_snapshot_invalid
CLEANUP ok
```

No production/user database was used. No restore was executed.

## 12. Limitations and Known Risks

- DB-only snapshot; original documents and exports are not included.
- Offline-only; no technical quiesce or process detection.
- `offline_confirmed` is an operator assertion, not proof.
- Manifest checksum detects accidental change, not malicious authenticity.
- Temporary directories from a hard crash may remain and require external cleanup.
- No retention, CLI, RBAC, file backup, or restore yet.
- Atomic rename is directory-boundary atomic on the current platform, not a universal power-loss durability guarantee.

## 13. Safety Confirmation

- Only temporary SQLite databases and temporary snapshot directories were created and modified.
- No user data, documents, exports, or working database was read or changed.
- No restore, overwrite, or deletion of existing data.
- No dependency or production schema change.
- No authentication/RBAC change.
- No Automation Core or workflow semantic change.
- No CLI/UI command.
- No commit, push, reset, checkout, clean, restore, or stash.
- `git status --short` was captured after implementation. Existing uncommitted changes remain untouched.

## 14. Full Sources

See `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_2_FULL_SOURCES.md`.