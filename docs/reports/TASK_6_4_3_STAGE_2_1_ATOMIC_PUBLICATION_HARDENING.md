# TASK 6.4.3 Stage 2.1 — Atomic Snapshot Publication and Verification Hardening

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 2.1 focused hardening. No restore, file backup, retention, CLI, UI, RBAC, or audit integration.

## 1. Status

PASS WITH LIMITATIONS

The publication and metadata gaps are closed on the current Windows development platform. Remaining limitations are platform-specific no-replace semantics on POSIX and a skipped symlink test where the platform does not permit symlink creation.

## 2. Root Cause

Stage 2 published three independent paths sequentially: the DB file, `manifest.json`, and `manifest.json.sha256`. A crash between those operations could leave a visible DB file without complete metadata. The previous report's claim that a crash leaves only a hidden temporary file was inaccurate.

## 3. Final Publication Design

The destination is now one DB-only snapshot directory. The service:

1. Creates a unique temporary directory in the destination parent.
2. Creates `database.sqlite3` through the existing SQLite online backup helper.
3. Checkpoints the temporary DB and switches it to rollback journal mode so it is standalone.
4. Writes `manifest.json` and `manifest.json.sha256` in the same temporary directory.
5. Verifies the complete temporary directory with the same verifier used for published snapshots.
6. Publishes the directory with a same-volume `os.rename` after rejecting an existing destination.
7. Runs post-publication verification.
8. Removes only newly created artifacts if post-publication verification fails.

Atomicity is at the directory boundary. It is not claimed to be durable across every filesystem or power-loss event.

## 4. Final Snapshot Directory Structure

```text
<snapshot-name>/
  database.sqlite3
  manifest.json
  manifest.json.sha256
```

Exactly these three entries are required. Extra or missing entries make verification fail.

## 5. Metadata Validation Rules

The verifier rejects:

- unsupported `format_version` (current version is 2);
- non-SQLite `database_type`;
- status other than `database_snapshot_verified`;
- `offline_confirmed` not true;
- artifact name mismatch, absolute path, traversal, or non-basename;
- non-positive or mismatched artifact size;
- malformed SHA-256 representation or checksum mismatch;
- integrity result other than exactly `["ok"]`;
- metadata sidecar mismatch;
- symbolic-link or non-regular components;
- malformed metadata;
- missing or unexpected snapshot components.

Verification is read-only. It does not repair, migrate, initialize, rewrite, or delete.

## 6. Failure and Interruption Behavior

| Event | Result |
| --- | --- |
| Exception before publication | Temporary directory removed; no final snapshot |
| Existing destination | `BackupPublishError`; existing destination untouched |
| Rename failure | Temporary directory removed; no final snapshot |
| Post-publication verification failure | Newly published directory removed; no verified snapshot remains |
| Process crash before rename | No valid final snapshot; hidden temp directory may remain |
| Process crash after rename | Complete snapshot directory remains |
| Unknown exception | Wrapped as `BackupPublishError`; no source modification |

Cleanup never targets a pre-existing destination.

## 7. Platform-Specific Limitations

- Current development/test platform is Windows. Directory rename over an existing destination fails and the existing destination is preserved.
- POSIX `rename` can replace an empty destination directory; the pre-check is not a race-free no-replace primitive. A future production version may need a platform-specific no-replace operation.
- Directory fsync is best-effort and may be unsupported.
- Symlink creation is platform/privilege dependent; the symlink rejection test is skipped when creation is unavailable.
- Atomic rename is not a universal power-loss durability guarantee.

## 8. Tests Added

`tests/unit/test_database_backup_service.py` now covers:

- complete directory publication and row preservation;
- WAL mode;
- open source connection under offline confirmation;
- memory DB rejection;
- same source/destination rejection;
- existing destination preservation;
- offline confirmation requirement;
- checksum/integrity verification;
- corrupted and changed artifact detection;
- corrupted/missing metadata sidecar;
- interruption before publication;
- publication failure;
- unsupported format version;
- artifact-name mismatch and unsafe/absolute names;
- invalid database type, status, and offline flag;
- invalid SHA-256 and integrity metadata;
- symlink artifact rejection where supported;
- verification immutability;
- malformed metadata structured result;
- extra/missing component rejection;
- path/secret non-leakage;
- missing parent rejection;
- no `init_db()` call.

Exact focused result: `39 passed, 1 skipped in 5.01s` for snapshot plus existing DB integrity tests. Snapshot-only result: `31 passed, 1 skipped in 4.14s`.

The skipped test is the symlink case because the current Windows environment does not permit symlink creation without additional privilege.

## 9. Full Regression

`1591 passed, 8 skipped, 1 warning in 288.68s`.

The warning is a pre-existing Pydantic deprecation in `tests/integration/automation/test_iso_workflow.py`.

## 10. Runtime Smoke

A dedicated temporary SQLite DB and temporary destination directory were used. Final result:

```text
status: database_snapshot_verified
snapshot_name: snapshot
components: ['database.sqlite3', 'manifest.json', 'manifest.json.sha256']
metadata_status: database_snapshot_verified
verification: database_snapshot_verified
source_rows: [('snapshot-smoke',)]
snapshot_rows: [('snapshot-smoke',)]
existing_destination: BackupPublishError
```

No production/user database was used. No restore was executed.

## 11. Ruff

- `ruff check` on changed Python files: clean.
- `ruff format --check` on changed Python files: clean.

## 12. Files Created or Modified

- `src/iso_assistant/services/database_backup_service.py` — directory publication and hardened verification.
- `tests/unit/test_database_backup_service.py` — expanded isolated tests.
- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` — corrected Stage 2.1 design and crash behavior.
- `docs/deployment/BACKUP_RESTORE_POLICY.md` — directory and offline precondition.
- `docs/reports/TASK_6_4_3_STAGE_2_1_ATOMIC_PUBLICATION_HARDENING.md` — this report.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_1_FULL_SOURCES.md` — full source/test appendix.

## 13. Git Status Summary

`git status --short` was captured before and after. The only new entries are the Stage 2.1 documentation/report/appendix and the already-untracked Stage 2 source/test paths. No tracked file was changed, no existing uncommitted change was cleaned or reverted, and no commit or push was performed.

## 14. Safety Confirmation

- No production/user DB was used.
- No restore was executed.
- No existing user data was overwritten or deleted.
- No dependency or schema change.
- No CLI/UI/RBAC/audit change.
- No destructive Git operation.
- No commit or push.

## 15. Remaining Limitations

- DB-only snapshot, not a full Backup Set.
- Offline operator assertion only; no quiesce proof.
- POSIX no-replace race limitation.
- Symlink test platform-dependent.
- No file backup, restore, retention, CLI, RBAC, or audit yet.

## 16. Full Sources

See `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_1_FULL_SOURCES.md`.