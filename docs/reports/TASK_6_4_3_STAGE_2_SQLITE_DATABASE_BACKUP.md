# TASK 6.4.3 Stage 2 — Safe SQLite Database Backup

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 2 implementation. No restore, file backup, retention, CLI, or RBAC.

## 1. Status

PASS

## 2. Architectural Decisions

- Added `DatabaseSnapshotService` in `src/iso_assistant/services/database_backup_service.py`.
- Reused the existing `backup_sqlite_database()` online-backup helper instead of duplicating the SQLite API.
- The snapshot is DB-only. Its status is `database_snapshot_verified`, never `completed` or full-Backup-Set `verified`.
- Creation is offline-only. `offline_confirmed=True` is an operator confirmation, not proof that no writers exist.
- The final artifact is published with a no-overwrite hard link from a temporary file in the same directory. Metadata and checksum sidecar use the same publication rule.
- The source database is opened read-only by the existing helper and is never modified.
- Verification is read-only and does not run `init_db()`, migrations, or repairs.

## 3. Files Changed or Created

### Source

- `src/iso_assistant/services/database_backup_service.py` — new DB snapshot service and metadata/verification contracts.

### Tests

- `tests/unit/test_database_backup_service.py` — 18 focused tests on temporary SQLite databases.

### Documentation

- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` — Stage 2 implementation status and boundaries.
- `docs/deployment/BACKUP_RESTORE_POLICY.md` — offline precondition.
- `docs/reports/TASK_6_4_3_STAGE_2_SQLITE_DATABASE_BACKUP.md` — this report.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_FULL_SOURCES.md` — full source/test appendix.

## 4. Public Contracts

### `DatabaseSnapshotService.create(engine, destination, offline_confirmed)`

Returns `DatabaseSnapshotResult` with artifact ID, artifact name, metadata name, size, SHA-256, integrity result, status, checks, and warnings. It never returns the absolute source path or connection string.

Errors:

- `UnsupportedDatabaseError` for non-SQLite or `:memory:`.
- `OfflineConfirmationRequiredError` without operator confirmation.
- `BackupPathError` for missing parent or same source/destination.
- `BackupPublishError` for existing destination or publish/fsync failure.
- `BackupIntegrityError` for failed integrity/checksum/post-publication verification.

### `DatabaseSnapshotService.verify(artifact_path, metadata_path=None)`

Returns `DatabaseSnapshotVerificationResult` with structured checks and status `database_snapshot_verified` or `database_snapshot_invalid`. It performs no writes.

### Metadata

`DatabaseSnapshotMetadata` is versioned (`format_version: 1`) and contains artifact ID, UTC creation time, app version, database type, schema fingerprint, WAL mode, relative artifact name, size, SHA-256, integrity result, status, offline confirmation, and checks. The JSON checksum is stored in a separate `manifest.sha256` sidecar.

## 5. Backup Protocol

1. Require operator offline confirmation.
2. Resolve and validate the SQLite source.
3. Reject memory databases and same source/destination.
4. Require an existing destination parent and a non-existing destination.
5. Create a temporary file in the destination directory.
6. Run the existing SQLite online backup helper.
7. fsync the temporary DB.
8. Run `PRAGMA integrity_check` on the temporary copy.
9. Compute SHA-256 and size.
10. Write versioned metadata and sidecar checksum.
11. Publish DB, metadata, and sidecar with no-overwrite hard links.
12. Run post-publication verification.
13. On any failure, remove only newly published artifacts and the temporary file; never modify the source.

A crash during creation can leave a hidden temporary file. It is never published and is not a valid artifact. Inventory/verification ignore temporary names.

## 6. Verification Protocol

Checks:

- metadata readable and supported;
- metadata sidecar checksum matches exact JSON bytes;
- metadata status is `database_snapshot_verified`;
- artifact is a regular, non-empty, non-temporary file;
- artifact size and SHA-256 match metadata;
- SQLite opens read-only;
- `PRAGMA integrity_check` matches metadata;
- schema fingerprint matches the current application schema.

Any failed check produces `database_snapshot_invalid`. Verification does not repair or write to the artifact.

## 7. Error and Interruption Handling

| Failure | Result | Residue |
| --- | --- | --- |
| Unsupported DB / memory | Error before writes | None |
| Missing parent / existing destination | Error before writes | None |
| Backup helper failure | Error; no final artifact | Temporary file removed |
| fsync/integrity/checksum failure | Error; no final artifact | Temporary file removed |
| Metadata publish failure | Error; published DB removed | Temporary metadata removed |
| Post-publication verification failure | Error; all new artifacts removed | Temporary files removed |
| Process crash | No final artifact | Hidden temp file may remain |

The source DB is never modified.

## 8. Test Matrix

| Test | Expected |
| --- | --- |
| Successful snapshot | Rows preserved; status verified |
| WAL mode | Metadata records `wal`; verification passes |
| Open source connection | Snapshot succeeds under offline confirmation |
| `:memory:` | `UnsupportedDatabaseError` |
| Same source/destination | `BackupPathError` |
| Existing artifact | `BackupPublishError`; no overwrite |
| Offline confirmation missing | `OfflineConfirmationRequiredError` |
| Checksum/integrity | Verified fields and checks |
| Corrupted artifact | Verification invalid |
| Changed artifact | Checksum check fails |
| Corrupted metadata sidecar | Metadata checksum fails |
| Interrupted creation | No final artifact; temp removed |
| Publish/link error | No final artifact |
| fsync error | No final artifact |
| Path/secret leakage | Canary and absolute paths absent from result/logs |
| Verification mutation | Artifact bytes unchanged |
| Missing parent | `BackupPathError` |
| No `init_db()` | Snapshot succeeds without schema initialization |

## 9. Results

- Focused snapshot tests: `18 passed in 8.89s`.
- Existing DB integrity plus snapshot, security, and logging tests: `52 passed in 3.39s`.
- Full suite: `1578 passed, 7 skipped, 1 warning in 275.44s`.
- Ruff check on changed files: clean.
- Ruff format check on changed files: clean.

The warning is a pre-existing Pydantic deprecation in `tests/integration/automation/test_iso_workflow.py`.

## 10. Runtime Smoke

Command used a temporary directory and a temporary SQLite DB only:

```text
$env:PYTHONPATH="src"; python - <<'PY'
... create temp source DB, insert row, create snapshot, verify, compare rows ...
PY
```

Final result:

```text
status: database_snapshot_verified
artifact: snapshot.sqlite3
metadata_status: database_snapshot_verified
sha256: 07a97882a43aeb9b634aa23daa8446997019a0d56fd77941cb3c026126f2bade
verification: database_snapshot_verified
source_rows: [('snapshot-smoke',)]
snapshot_rows: [('snapshot-smoke',)]
```

No production/user database was used. No restore was executed.

## 11. Limitations and Known Risks

- DB-only snapshot; original documents and exports are not included.
- Offline-only; no technical quiesce or process detection.
- `offline_confirmed` is an operator assertion, not proof.
- Manifest checksum detects accidental change, not malicious authenticity.
- Temporary files from a hard crash may remain and require external cleanup.
- No retention, CLI, RBAC, file backup, or restore yet.

## 12. Safety Confirmation

- Only temporary SQLite databases were created and modified.
- No user data, documents, exports, or working DB were read or changed.
- No restore, overwrite, or deletion of existing data.
- No dependency or schema change.
- No authentication/RBAC change.
- No CLI/UI command.
- No commit, push, reset, checkout, clean, restore, or stash.
- `git status --short` was captured before and after. The only new entries are the Stage 2 source file, test file, and documentation/appendix; no tracked file was changed and no existing uncommitted change was cleaned or reverted.

## 13. Full Sources

See `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_FULL_SOURCES.md`.