# TASK 6.4.3 Stage 4.2 — Controlled Restore Activation and Rollback

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 4.2 controlled activation of a Stage 4.1 verified restore candidate. No retention, scheduling, CLI, UI, online backup, migration, or dependency change.

## 1. Status

PASS for Stage 4.2 implementation and focused/related validation.

The full suite is not clean in this environment. One attempt timed out after 600000 ms with two failures printed near 4% before termination; a `-x` re-run timed out at 180000 ms inside the browser smoke test. It is not reported as PASS.

## 2. Discovery Findings

- Stage 4.1 `RestoreStagingService` already produces a verified, isolated candidate with `restore-plan.json`, `verification.json`, a staged DB, and staged files.
- `BackupSetVerificationService` provides the required read-only full Backup Set verification and exact `backup_set_verified` status.
- `BackupSetService.create()` produces a verified Backup Set and is reused for the pre-activation safety copy.
- `Permission` had no restore permission; `RESTORE_EXECUTE` was added.
- `require_trusted_context` and `UserContext.require_permission` provide session revalidation and RBAC; `UserRole.ADMINISTRATOR` is the required role.
- `documents.stored_path` and `assessment_report_exports.storage_path` are absolute paths; activation must relocate staged references to live target paths before replacement.
- The application engine is a module-level SQLAlchemy engine; activation disposes it and requires zero checked-out connections before replacement.
- No existing Stage 4.2 service or tests were present.

## 3. Files Changed

### Source

- `src/iso_assistant/services/restore_activation_service.py` — new controlled activation, safety copy, journal, and rollback service.
- `src/iso_assistant/constants.py` — added `Permission.RESTORE_EXECUTE`; scoped Ruff formatting.

### Tests

- `tests/unit/test_restore_activation_service.py` — authorization, confirmation, preflight rejection, result contract, and rollback-status tests.
- `tests/integration/test_restore_activation_service.py` — full activation, post-activation failure rollback, upload-phase failure rollback, rollback-failure artifact preservation, and journal tests.

### Documentation

- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` — Stage 4.2 status.
- `docs/deployment/BACKUP_RESTORE_POLICY.md` — Stage 4.2 policy.
- `docs/reports/TASK_6_4_3_STAGE_4_2_CONTROLLED_ACTIVATION.md` — this report.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_FULL_SOURCES.md` — full source appendix.

## 4. Service and API Design

`RestoreActivationRequest` fields:

- `source_backup_set`
- `staged_restore_path`
- `database_target`
- `upload_target`
- `export_target`
- `staging_parent`
- `safety_backup_parent`
- `journal_path`
- `user_context`
- `maintenance_confirmed`
- `confirmation_text`
- `backup_set_id`
- `correlation_id`

`RestoreActivationResult` fields:

- `operation_id`
- `backup_set_id`
- `status`
- `database_status`
- `upload_status`
- `export_status`
- `safety_backup_set_id`
- `safety_backup_status`
- `pre_activation_checks`
- `post_activation_checks`
- `rollback_status`
- `warnings`
- `error_code`
- `correlation_id`

Statuses:

- `restore_activation_rejected`
- `restore_safety_backup_failed`
- `restore_activation_failed`
- `restore_rollback_completed`
- `restore_rollback_failed`
- `restore_completed`

`RestoreActivationService.activate()` is the only public operation. It returns structured results and does not raise for normal safety failures.

## 5. Activation Preflight

Preflight is read-only with respect to live data. It:

1. Requires a trusted, revalidated administrator context with `RESTORE_EXECUTE`.
2. Requires typed `RESTORE <backup_set_id>` confirmation and `maintenance_confirmed`.
3. Validates source, staged, target, staging, safety, and journal paths; rejects symlink/reparse-point and unsafe-parent components.
4. Runs `BackupSetVerificationService.verify()` and requires `backup_set_verified`.
5. Reads the manifest and requires the Backup Set ID to match.
6. Requires the staged `restore-plan.json` status to be `restore_staged_verified`.
7. Re-runs `_verify_staged` and requires valid database, file, and reference status.
8. Verifies the staged DB SHA-256 and schema fingerprint against the manifest.
9. Rejects target/protected overlap, target/target overlap, and safety/journal overlap.
10. Requires staging, safety, and targets to share a volume.
11. Plans deterministic relocations and fails closed if a referenced file cannot be mapped.
12. Requires zero checked-out application engine connections.

## 6. Activation Sequence

1. Append `activation_started` to the external journal (append-only, `fsync` per record).
2. Create a safety Backup Set of the current live state and verify it.
3. Apply relocations to the staged DB and re-verify the staged candidate.
4. Dispose the application engine.
5. Rename the live database (with `-wal`/`-shm` sidecars) into the rollback directory and rename the staged database into place.
6. Rename the live upload and export directories into the rollback directory and rename the staged directories into place.
7. Run post-activation verification: live DB integrity, foreign keys, schema, required tables, live file hashes, live reference consistency, and a minimal read-only service smoke query.
8. Append `activation_completed` and return `restore_completed`.

## 7. Rollback

On any activation or post-verification failure:

1. Append `activation_failed` with the failing phase.
2. Restore already-replaced resources in reverse order: export, upload, then database with sidecars.
3. Verify the restored live state against the safety Backup Set manifest.
4. Append `rollback_verified` and return `restore_rollback_completed`, or append `rollback_failed` and return `restore_rollback_failed` with artifacts preserved.

## 8. Safety Guarantees and Limitations

Guaranteed by this stage:

- No activation without trusted administrator RBAC and typed confirmation.
- No activation without a verified safety Backup Set.
- No activation with checked-out engine connections.
- External append-only journal with per-record `fsync`.
- Best-effort rollback of already-replaced resources with post-rollback verification.
- Rollback failure preserves the rollback directory and journal for manual recovery.

Limitations:

- Not cross-resource atomic; a crash between renames can leave a mixed state recoverable only from the journal, safety Backup Set, and rollback directory.
- Offline/maintenance confirmation is an operator assertion, not proof of quiescence.
- Free-space checks are advisory.
- Windows lacks `O_NOFOLLOW`; filesystem race protection remains residual risk.
- `restore_completed` is not a claim of power-loss durability.
- Retention, scheduling, CLI, and UI are later stages.

## 9. Tests and Exact Results

Focused:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py -q
30 passed in 70.27s
```

Related (ordered):

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py tests\unit\test_security.py tests\unit\test_security_regression.py tests\unit\test_authentication.py tests\unit\test_user_management.py tests\unit\test_logging.py tests\unit\test_correlation.py tests\unit\test_workflow_correlation.py -q
263 passed, 10 skipped in 296.78s
```

Scoped Ruff:

```text
.\.venv\Scripts\python.exe -m ruff check src\iso_assistant\services\restore_activation_service.py src\iso_assistant\services\restore_staging_service.py src\iso_assistant\constants.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py tests\unit\test_restore_staging_service.py
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check src\iso_assistant\services\restore_activation_service.py src\iso_assistant\services\restore_staging_service.py src\iso_assistant\constants.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py tests\unit\test_restore_staging_service.py
6 files already formatted
```

Full suite:

```text
.\.venv\Scripts\python.exe -m pytest -q
timed out after 600000 ms; two failures printed near 4% before termination

.\.venv\Scripts\python.exe -m pytest -x -vv --tb=short
timed out after 180000 ms inside tests/integration/browser/test_task_6_3_5_browser_journeys.py
```

The full suite is not reported as passing.

## 10. Runtime Smoke

Temporary SQLite DB, temporary upload/export directories, a Stage 3 Backup Set, and a Stage 4.1 staged candidate only.

Observed:

```text
SUCCESS restore_completed not_required b'new'
ROLLBACK restore_rollback_completed verified b'old'
JOURNAL_OK True True
```

The success drill replaced live data with staged content; the forced post-activation failure drill rolled back to the original bytes and wrote journals in both runs.

## 11. Git Status Comparison

Initial and final `git status --short` contained the same pre-existing modified/deleted/untracked project state. Stage 4.2 added only:

- `?? src/iso_assistant/services/restore_activation_service.py`
- `?? tests/unit/test_restore_activation_service.py`
- `?? tests/integration/test_restore_activation_service.py`
- `M src/iso_assistant/constants.py`
- Stage 4.2 updates under `?? docs/architecture/`, `?? docs/deployment/`, and `?? docs/reports/`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted work was not overwritten or reverted.

## 12. Final Recommendation

Stage 4.2 is ready for review. It activates a verified restore candidate with a safety Backup Set, an external journal, and best-effort rollback, without claiming cross-resource atomicity. The full-suite timeout and browser-smoke hang remain environment-level validation limitations and are not a PASS claim.

## 13. Full Sources

See `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_FULL_SOURCES.md`.