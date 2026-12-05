# TASK 6.4.3 Stage 3.1 — Backup Set Path Safety and Snapshot Consistency Hardening

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 3.1 targeted hardening. No restore, retention, scheduling, CLI, UI, RBAC, audit actions, online backup, or DB migrations.

## 1. Status

PASS for Stage 3.1 implementation and focused/related validation.

The full suite is not clean in this environment. One full-suite attempt reported an early failure and then timed out; a verbose attempt stalled in the pre-existing browser suite. These runs are not reported as PASS. Exact commands and observations are in Section 8.

## 2. Initial Findings

- `_resolve_root()` called `Path.resolve()` before checking the root type, so a configured root symlink could be resolved to its target before rejection.
- `BackupSetService.create()` resolved the destination and created a temporary directory without checking whether the destination overlapped `upload_dir` or `export_dir`.
- The initial file inventory used database references from the live source engine, but the embedded SQLite snapshot was not checked for reference changes between inventory and snapshot creation.
- Source hashing/copying used ordinary `Path.open()` after `lstat`; Windows does not expose `O_NOFOLLOW`, so final-symlink protection depends on pre-open checks.
- Existing Stage 3 tests covered source symlinks and destination existence but not root symlinks, destination overlap, snapshot-reference drift, or safe descriptor opening.

## 3. Files Changed

### Source

- `src/iso_assistant/services/backup_set_service.py`
  - Added safe root resolution with symlink/junction/reparse-point checks before resolution.
  - Added parent-component symlink/reparse-point rejection.
  - Added canonical, case-insensitive destination/source-root overlap checks before temp creation.
  - Added `InventoriedReference` and inventory reference tracking.
  - Added read-only embedded-snapshot reference extraction and exact comparison with inventory references.
  - Added safe `os.open`/`fstat` file opening with `O_NOFOLLOW` where available.
  - Kept hashing and copying streaming.

### Tests

- `tests/unit/test_backup_set_service.py`
  - Added upload/export root symlink, parent symlink, missing/regular root, overlap, sibling destination, directory-hash, and `O_NOFOLLOW` tests.
- `tests/integration/test_backup_set_service.py`
  - Added snapshot reference added/removed/changed rejection tests.

### Documentation

- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md`
- `docs/deployment/BACKUP_RESTORE_POLICY.md`
- `docs/reports/TASK_6_4_3_STAGE_3_1_BACKUP_SET_HARDENING.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_1_FULL_SOURCES.md`

## 4. Technical Decisions

### Source-root symlink policy

The configured root itself is checked with `lstat` and `os.path.isjunction` before any `resolve()`. Existing parent components are also checked. Missing, non-directory, inaccessible, symlink, junction, and reparse-point roots are rejected. Ordinary Windows paths are preserved.

Policy limitation: this is not race-free. A parent or root can be substituted after the check on a filesystem that permits concurrent modification.

### Destination/source-root separation

The destination is converted to an absolute path and checked for symlink/reparse-point components. It is compared with both roots using `os.path.normcase` and `os.path.commonpath`, so Windows case differences and `..` traversal are handled. Equal, nested, or otherwise overlapping destinations are rejected before temporary-directory creation. Sibling destinations remain valid.

### Snapshot-reference consistency

After the embedded snapshot is created, `documents.stored_path` and `assessment_report_exports.storage_path` are read from the snapshot through a read-only SQLite connection. The reference tuples must exactly match the initial inventory references. Every snapshot reference must also resolve to an inventoried file. Any mismatch raises `BackupSetIntegrityError` and the temporary directory is removed.

The original DB and embedded snapshot are not modified.

### File-operation safety

Where available, files are opened with `O_NOFOLLOW | O_BINARY`, and the descriptor is validated with `fstat` before use. Destination files use `O_CREAT | O_EXCL`. Hashing and copying remain streaming.

Windows does not expose `O_NOFOLLOW` in this runtime. Final-symlink protection therefore relies on `lstat` before open. Parent-directory substitution and concurrent file replacement remain residual risks. No universal race-free guarantee is claimed.

## 5. Regression Behavior Preserved

- SQLite snapshot reuse and embedded snapshot verification.
- Upload/export inventory and orphan classification.
- Missing-reference rejection.
- Temporary-file exclusion.
- SHA-256 and source-integrity checks.
- Strict manifest and sidecar verification.
- Atomic publication and existing-destination protection.
- Post-publication verification and read-only verification.
- Cleanup limited to current-operation artifacts.

## 6. Tests Added

Unit:

- Upload root symlink rejected.
- Export root symlink rejected.
- Source-root parent symlink rejected.
- Destination equal to/inside upload/export root rejected.
- Sibling destination accepted.
- Directory is not treated as a regular file.
- Final-symlink hash rejection where `O_NOFOLLOW` exists.

Integration:

- Snapshot-added reference rejected.
- Snapshot-removed reference rejected.
- Snapshot-changed reference rejected.
- No partial publication after each rejection.

Symlink tests that require OS privileges are skipped with a reason. The `O_NOFOLLOW` test is skipped on Windows because the constant is unavailable.

## 7. Exact Commands and Results

Focused:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py -q
82 passed, 10 skipped in 134.53s
```

Related:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py tests\unit\test_security.py tests\unit\test_security_regression.py tests\unit\test_logging.py tests\unit\test_correlation.py tests\unit\test_workflow_correlation.py tests\unit\test_document_pipeline.py -q
180 passed, 10 skipped in 150.63s
```

Scoped Ruff:

```text
.\.venv\Scripts\python.exe -m ruff check src\iso_assistant\services\backup_set_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check src\iso_assistant\services\backup_set_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py
3 files already formatted
```

Full suite:

```text
.\.venv\Scripts\python.exe -m pytest -q
reported an early F and then timed out after 600000 ms

.\.venv\Scripts\python.exe -m pytest -vv --tb=short
stalled at tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey after 300000 ms
```

The full suite is therefore not reported as passing. The stall is in the pre-existing browser suite; the earlier `F` was not identified before the timeout and is not attributed to Stage 3.1 without evidence.

## 8. Runtime Smoke

Temporary SQLite DB and temporary upload/export directories only.

Observed:

```text
CREATE backup_set_verified 2
VERIFY backup_set_verified
OVERLAP BackupSetPathError
SNAPSHOT_REF BackupSetIntegrityError
NO_PARTIAL True True
TAMPER backup_set_invalid
CLEANUP ok
```

Root symlink smoke was skipped because symlink creation is not permitted in the Windows runtime. The original DB and source files remained unchanged.

## 9. Known Limitations

- Offline-only; `offline_confirmed` is not proof of quiescence.
- Windows lacks `O_NOFOLLOW`; final-symlink and concurrent substitution protection is not race-free.
- Parent-directory symlink/reparse-point checks are point-in-time.
- No restore, retention, scheduling, CLI, UI, RBAC, audit actions, or online backup.
- Full-suite validation is blocked by intermittent pre-existing browser/renderer hangs and one unidentified early failure.
- No universal filesystem or power-loss guarantee.

## 10. Git Status

Initial and final `git status --short` both contained the pre-existing modified/deleted/untracked project state. Stage 3.1 changed only:

- `src/iso_assistant/services/backup_set_service.py`
- `tests/unit/test_backup_set_service.py`
- `tests/integration/test_backup_set_service.py`
- Stage 3.1 sections in `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md`
- Stage 3.1 section in `docs/deployment/BACKUP_RESTORE_POLICY.md`
- new Stage 3.1 report and appendix under `docs/reports/`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted work was not overwritten or reverted.

## 11. Final Recommendation

Stage 3.1 is ready for review. The targeted defects are addressed and focused/related tests pass. The full-suite hang/failure is an environment-level validation limitation and must remain visible; it is not a Stage 3.1 PASS claim.

## 12. Full Sources

See `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_1_FULL_SOURCES.md`.