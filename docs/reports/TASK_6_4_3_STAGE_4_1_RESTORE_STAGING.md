# TASK 6.4.3 Stage 4.1 — Restore Validation and Staging

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 4.1 preparation only. No live restore, replacement, deletion, renaming, safety copy, CLI, UI, RBAC, audit action, retention, online backup, migration, or dependency change.

## 1. Status

PASS for Stage 4.1 implementation and focused/related validation.

The full suite is not clean in this environment. One attempt timed out after 600000 ms with no failure printed before termination. It is not reported as PASS.

## 2. Discovery Findings

- `BackupSetVerificationService` already provides the required read-only full Backup Set verification and exact `backup_set_verified` status.
- Backup Set manifest v1 is strict, versioned, timezone-aware, and contains relative file paths, sizes, SHA-256, reference status, embedded DB snapshot metadata, schema fingerprint, counts, and total size.
- The embedded DB snapshot is a Stage 2.2 snapshot directory. `DatabaseSnapshotService` verifies it, but it verifies snapshot directories, not standalone staged DB files.
- `settings.database_url`, `settings.upload_dir`, and `settings.export_dir` define live targets. There is no restore-specific configuration.
- `documents.stored_path` and `assessment_report_exports.storage_path` are stored as absolute paths in the current implementation.
- Manifest v1 does not store original absolute paths or database record IDs. Stage 4.1 therefore maps staged DB references to manifest entries by category and unique basename, then requires the DB content hash to match the manifest SHA-256. Ambiguous or missing mappings fail closed.
- Existing restore helper `restore_sqlite_database_backup()` is a low-level file copy helper and is not used by Stage 4.1 because it can overwrite a destination.
- No existing Stage 4.1 service or tests were present.

## 3. Files Changed

### Source

- `src/iso_assistant/services/restore_staging_service.py` — new read-only preflight and isolated staging service.

### Tests

- `tests/unit/test_restore_staging_service.py` — preflight, rejection, staging-failure, and contract tests.
- `tests/integration/test_restore_staging_service.py` — full Backup Set staging, nested paths, read-only guarantees, failure injection, and reference mismatch tests.

### Documentation

- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` — Stage 4.1 status.
- `docs/deployment/BACKUP_RESTORE_POLICY.md` — Stage 4.1 policy.
- `docs/reports/TASK_6_4_3_STAGE_4_1_RESTORE_STAGING.md` — this report.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_1_FULL_SOURCES.md` — full source appendix.

## 4. Service and API Design

`RestoreRequest` fields:

- `source_backup_set`
- `database_target`
- `upload_target`
- `export_target`
- `staging_parent`
- `operator_confirmed`

`RestoreResult` fields:

- `operation_id`
- `backup_set_id`
- `manifest_version`
- `status`
- `staging_path`
- `file_count`
- `total_bytes`
- `database_status`
- `file_status`
- `reference_status`
- `checks`
- `warnings`
- `error_code`
- `target_fingerprints` (safe normalized-path hashes)

Statuses:

- `restore_rejected`
- `restore_staging_failed`
- `restore_staged_verified`
- `restore_staged_invalid`

`RestoreStagingService.stage()` is the only public operation. It returns structured results and does not raise for normal safety failures.

## 5. Preflight Behavior

Preflight is read-only with respect to the Backup Set and live targets. It:

1. Requires `operator_confirmed=True`.
2. Rejects missing, symlink, reparse-point, or unsafe-parent Backup Set sources.
3. Runs `BackupSetVerificationService.verify()` and requires `backup_set_verified`.
4. Reads and validates the strict manifest.
5. Validates database target as a file path and upload/export targets as directory paths.
6. Rejects target overlap, source overlap, staging overlap, and unsafe target/parent components.
7. Uses canonical, case-insensitive comparisons on Windows.
8. Validates manifest relative paths and categories.
9. Checks free space when `disk_usage` is reliable; failure to determine free space produces a warning and does not claim a guarantee.

No temporary directory is created before preflight completes.

## 6. Staging Behavior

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

The service:

1. Creates an exclusive unique staging directory under the approved staging parent.
2. Copies the embedded DB snapshot.
3. Verifies the staged DB SHA-256 against the manifest.
4. Copies every manifest file with preserved relative paths.
5. Verifies each staged file size and SHA-256.
6. Runs staged SQLite `PRAGMA integrity_check` read-only.
7. Verifies the staged schema fingerprint against the manifest.
8. Reads staged DB document/export references read-only.
9. Maps references by category and unique basename and requires matching content hashes.
10. Compares mapped references with manifest `referenced` files.
11. Writes `restore-plan.json` and `verification.json`.
12. Returns `restore_staged_verified` only when all checks pass.

The source Backup Set and live targets are never modified.

## 7. Failure and Cleanup

On rejection, no staging directory is created.

On staging or verification failure, only the current operation's staging directory is removed. The service never recursively deletes a caller-supplied arbitrary path. Cleanup failures do not replace the original error. The result retains safe checks and error type.

## 8. Safety Guarantees and Limitations

Guaranteed by this stage:

- No live database replacement.
- No live upload/export replacement.
- No source Backup Set modification.
- No target deletion or renaming.
- No migration or ORM write.
- Read-only SQLite verification.
- Exclusive staging creation.
- Cleanup limited to current-operation staging.

Limitations:

- Offline-only; `offline_confirmed` is not proof of quiescence.
- Manifest v1 lacks original absolute paths; reference matching uses unique basename plus content hash and fails closed on ambiguity.
- Free-space detection is advisory.
- Windows lacks `O_NOFOLLOW`; filesystem race protection remains residual risk.
- `restore_staged_verified` is not a completed restore.
- Activation, live replacement, safety copies, rollback, CLI/UI, RBAC, and audit actions are Stage 4.2 or later.

## 9. Tests and Exact Results

Focused:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py -q
100 passed, 10 skipped in 171.84s
```

Related:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py tests\unit\test_security.py tests\unit\test_security_regression.py tests\unit\test_logging.py tests\unit\test_correlation.py tests\unit\test_workflow_correlation.py -q
177 passed, 10 skipped in 189.09s
```

Scoped Ruff:

```text
.\.venv\Scripts\python.exe -m ruff check src\iso_assistant\services\restore_staging_service.py tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check src\iso_assistant\services\restore_staging_service.py tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py
3 files already formatted
```

Full suite:

```text
.\.venv\Scripts\python.exe -m pytest -q
timed out after 600000 ms; no failure printed before termination
```

The full suite is not reported as passing.

## 10. Runtime Smoke

Temporary SQLite DB, temporary upload/export directories, and a Stage 3 Backup Set only.

Observed:

```text
STAGE restore_staged_verified valid valid valid
LIVE_UNCHANGED True
SOURCE_UNCHANGED True BACKUP_UNCHANGED True
FAILURE restore_staging_failed RestoreStagingFailedError NO_PARTIAL True
SUCCESS restore_staged_verified
TAMPER restore_rejected
CLEANUP ok
```

No real restore or live replacement was performed.

## 11. Git Status Comparison

Initial and final `git status --short` contained the same pre-existing modified/deleted/untracked project state. Stage 4.1 added only:

- `?? src/iso_assistant/services/restore_staging_service.py`
- `?? tests/unit/test_restore_staging_service.py`
- `?? tests/integration/test_restore_staging_service.py`
- Stage 4.1 updates under `?? docs/architecture/`, `?? docs/deployment/`, and `?? docs/reports/`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted work was not overwritten or reverted.

## 12. Final Recommendation

Stage 4.1 is ready for review. It prepares and verifies an isolated restore candidate without touching live data. The full-suite timeout remains an environment-level validation limitation and is not a PASS claim.

## 13. Full Sources

See `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_1_FULL_SOURCES.md`.