# TASK 6.4.3 Stage 3 — Complete Backup Set Implementation

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 3 implementation. No restore, retention, scheduling, CLI, UI, RBAC, audit actions, online backup, or DB migrations.

## 1. Status

PASS for Stage 3 implementation and focused validation.

Full-suite validation is limited by intermittent pre-existing hangs in browser/renderer tests. The exact commands and timeouts are recorded in Section 10. No test failure was reported before the harness terminated the stalled full-suite runs.

## 2. Research Findings

- `DatabaseSnapshotService` already creates and verifies a DB-only snapshot directory with strict v2 metadata, real SQLite schema checks, safe component handling, and atomic publication. Stage 3 reuses it unchanged.
- `settings.upload_dir` defaults to `data/uploads`; `settings.export_dir` defaults to `data/exports`; `settings.standards_dir` exists but is excluded from Backup Sets.
- There is no `backup_dir`/`backup_root` setting. `BackupSetService.create()` receives an explicit destination.
- Uploaded documents are stored by `DocumentService` under `upload_dir` with a generated safe basename. `Document.stored_path` is stored as an absolute path string.
- Report exports are stored by `AssessmentReportExportService` under `export_dir`. `AssessmentReportExport.storage_path` is also stored as an absolute path string.
- Database references are therefore not assumed to be relative. The inventory accepts absolute or relative references but requires resolution inside the configured root.
- Existing RBAC/UserContext and audit logging were not changed. Stage 3 does not add permissions or audit actions.

## 3. Architecture

New module: `src/iso_assistant/services/backup_set_service.py`.

Components:

- `BackupSetInventoryService` — validates roots, walks regular non-symlink files, resolves DB references, and builds the inventory.
- `BackupSetService` — orchestrates preflight, inventory, temp directory creation, embedded DB snapshot, file copy, manifest/sidecar write, pre-publication verification, atomic publication, and post-publication verification.
- `BackupSetVerificationService` — read-only full Backup Set verification.
- DTOs — strict Pydantic manifest, file entry, missing-reference, embedded snapshot, result, and verification-result models.
- `DatabaseSnapshotService` — reused unchanged for the embedded `database/` snapshot.

No SQLite snapshot implementation is duplicated.

## 4. Backup Set Structure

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

The temporary directory is created in the destination parent so publication is a same-filesystem directory rename. The destination is never overwritten.

## 5. Manifest

`BackupSetManifest` is format version 1, strict (`extra="forbid"`), and timezone-aware. It contains:

- `format_version`
- `backup_set_id`
- `created_at`
- `app_version`
- `database_type`
- `database_snapshot` (embedded snapshot directory, artifact/metadata/sidecar names, size, SHA-256, schema fingerprint, status)
- `schema_fingerprint`
- `status`
- `offline_confirmed`
- `file_count`
- `total_size_bytes`
- `files[]`
- `missing_referenced[]`

Each file entry contains:

- `relative_path`
- `category` (`uploads` or `exports`)
- `source_role`
- `size_bytes`
- `sha256`
- `referenced`
- `inventory_status` (`referenced` or `orphan`)
- `verification_status`

The manifest checksum is stored externally in `manifest.json.sha256`; there is no self-referential checksum.

Statuses:

- `backup_set_verified` — complete and verified.
- `backup_set_incomplete` — reserved for incomplete inventory; creation refuses to publish.
- `backup_set_invalid` — verification failure.

## 6. Inventory Rules

- Include regular, non-symlink files under `upload_dir` and `export_dir`.
- Exclude `.part`, `.tmp`, `.temp`, `.swp`, `.swx`, and names ending in `~`.
- Reject symlinks and non-regular files instead of following them.
- Resolve `documents.stored_path` and `assessment_report_exports.storage_path` as absolute or root-relative paths.
- Reject absolute, UNC, drive, `..`, symlink, outside-root, missing, or non-inventoried references.
- A missing/unsafe DB reference adds a safe `missing_referenced` record and prevents publication.
- Orphan files are copied and marked `orphan`; they are never deleted.
- Relative paths use `/`, are unique, and never contain source absolute paths.

## 7. Creation and Verification Protocol

Creation:

1. Require `offline_confirmed=True`.
2. Validate file-backed SQLite source and destination.
3. Validate roots and inventory files/references.
4. Reject missing references before creating a temp directory.
5. Create temp directory in destination parent.
6. Create embedded DB snapshot with `DatabaseSnapshotService`.
7. Copy each file with size/SHA-256 checks before and after copy.
8. Recheck source hashes after copying.
9. Write strict manifest and sidecar.
10. Run pre-publication verification.
11. Atomically rename temp directory to destination.
12. Run post-publication verification.
13. On failure, remove only the current temp directory or a newly published directory with matching manifest ID.

Verification is read-only and checks:

- top-level structure and required `database/`, `files/uploads/`, `files/exports/`;
- no symlinks, unsafe paths, temporary files, or non-regular files;
- manifest and sidecar checksum;
- strict manifest fields, format version, status, and statistics;
- embedded DB snapshot through `DatabaseSnapshotService.verify`;
- manifest/snapshot schema and metadata consistency;
- file inventory uniqueness, categories, reference status, sizes, and SHA-256;
- missing/extra file detection.

## 8. Safety and Error Handling

- Existing destinations are never overwritten.
- Source documents, exports, and DB are never modified.
- Symlinks are never followed.
- Public results/logs contain no absolute paths, secrets, or document content.
- Cleanup is limited to the current temp directory or a newly published directory whose manifest ID matches.
- No universal power-loss durability claim is made. Windows rename and filesystem limitations remain.

## 9. Tests

New files:

- `tests/unit/test_backup_set_service.py`
- `tests/integration/test_backup_set_service.py`

Coverage includes:

- inventory uploads/exports/orphans/missing references/empty directories;
- temporary-file exclusion;
- symlink and unsafe-root rejection;
- path traversal/absolute/UNC rejection;
- duplicate relative paths;
- changed source during copy;
- manifest/sidecar/fsync/inventory/snapshot/copy/publication/verification/cleanup failure injection;
- full DB + uploads + exports creation;
- DB reference resolution;
- orphan preservation;
- hash verification;
- manifest checksum;
- tampered file/manifest/missing/extra component detection;
- symlink target not read;
- read-only verification;
- source DB/files unchanged;
- existing destination unchanged;
- failed operation cleanup.

## 10. Results and Exact Commands

Focused Backup Set + snapshot tests:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py -q
73 passed, 6 skipped in 48.42s
```

Related DB/security/logging/correlation tests:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py tests\unit\test_security.py tests\unit\test_security_regression.py tests\unit\test_logging.py tests\unit\test_correlation.py tests\unit\test_workflow_correlation.py -q
150 passed, 6 skipped in 70.77s
```

Scoped Ruff:

```text
.\.venv\Scripts\python.exe -m ruff check src\iso_assistant\services\backup_set_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check src\iso_assistant\services\backup_set_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py
3 files already formatted
```

Full suite attempts:

```text
.\.venv\Scripts\python.exe -m pytest -q
timed out at 92% after 1200000 ms; no test failure reported before termination

.\.venv\Scripts\python.exe -m pytest -q --ignore=tests\integration\browser --ignore=tests\unit\reports\test_export_renderers.py
timed out at 92% after 600000 ms; no test failure reported before termination

.\.venv\Scripts\python.exe -m pytest -vv --tb=short --ignore=tests\integration\browser
stalled at tests/unit/reports/test_export_renderers.py::test_snapshot_unchanged_by_renderers
```

The stalled renderer test passes alone:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\reports\test_export_renderers.py::test_snapshot_unchanged_by_renderers -q
1 passed in 8.26s
```

The full-suite hangs are intermittent and occur in pre-existing browser/renderer areas outside Stage 3. They are not masked as a pass.

## 11. Runtime Smoke

Temporary SQLite DB and temporary upload/export directories only:

```text
CREATE backup_set_verified 2
VERIFY backup_set_verified
TAMPER backup_set_invalid
CLEANUP ok
```

No production/user database or documents were used. No restore was executed.

## 12. Known Limitations

- Offline-only; `offline_confirmed` is an operator assertion, not technical quiesce.
- No restore, retention, scheduling, CLI, UI, RBAC, audit actions, or online backup.
- DB snapshot remains DB-only; documents/exports are included at the Backup Set layer.
- Manifest checksum detects accidental change, not authenticity.
- Temporary directories from a hard crash may require external cleanup.
- Atomic rename is directory-boundary atomic on the current platform, not a universal power-loss guarantee.
- Full-suite validation is affected by intermittent pre-existing browser/renderer hangs.

## 13. Git Status

Before Stage 3, `git status --short` showed the pre-existing modified/deleted/untracked project state, including the Stage 2.2 files.

After Stage 3, `git status --short` additionally showed:

- `?? src/iso_assistant/services/backup_set_service.py`
- `?? tests/unit/test_backup_set_service.py`
- `?? tests/integration/test_backup_set_service.py`
- Stage 3 updates under `?? docs/architecture/`, `?? docs/deployment/`, and `?? docs/reports/`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted changes were not overwritten or reverted.

## 14. Full Sources

See `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_FULL_SOURCES.md`.