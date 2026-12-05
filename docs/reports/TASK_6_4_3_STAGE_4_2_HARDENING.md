# TASK 6.4.3 Stage 4.2 Hardening — Restore Activation & Rollback

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 4.2 hardening only. No next milestone, retention, scheduling, CLI, UI, online backup, migration, or dependency change.

## 1. Status

PASS for Stage 4.2 hardening implementation and focused/related validation.

The full suite is not clean in this environment. See section 7 for the exact command, duration, and last test.

## 2. Changed Files

### Source

- `src/iso_assistant/services/restore_activation_service.py` — rewritten activation/rollback core.

### Tests

- `tests/unit/test_restore_activation_service.py` — added DB-set move, sidecar rollback, journal, and recovery-inspection mechanism tests.
- `tests/integration/test_restore_activation_service.py` — rewritten for per-rename injection; added sidecar, partial-failure, partial-rollback, and simulated-crash tests.

### Documentation

- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` — Stage 4.2 section aligned with the hardened implementation.
- `docs/deployment/BACKUP_RESTORE_POLICY.md` — Stage 4.2 rules aligned with the hardened implementation.
- `docs/reports/TASK_6_4_3_STAGE_4_2_HARDENING.md` — this report.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_1_SOURCE.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_2_TESTS.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_3_DOCS.md`

## 3. Fixed Defects

1. **Database set not treated as a unit.** The previous code moved the database and its `-wal`/`-shm` sidecars with separate, partially untracked renames and never verified the sidecar set. Now the database and its sidecars are parked, installed, and restored as one set (`_DB_SUFFIXES`), and post-activation verification asserts the live sidecar set equals the staged sidecar set (`live_database_sidecar_set`).

2. **Partially executed operation could be skipped.** Rollback previously depended on resource status strings (`database_status`/`upload_status`/`export_status`) that were only set after a resource fully completed. A failure between parking the old directory and installing the new one left the status at `not_started`, so rollback skipped that resource. Rollback now reverses an ordered list of individually journaled renames (`_FileMove`), independent of status strings.

3. **No per-rename journaling.** The journal previously recorded only per-resource completion. Now every individual `os.rename` is recorded as `rename_started` before the call and `rename_completed` after it (`_journaled_rename`), with `step`, `kind`, `src`, and `dst`.

4. **Artifacts not preserved on rollback failure.** On rollback failure the service now records `rollback_failed`, preserves the rollback directory and safety Backup Set, and reports `recovery_state` plus `next_safe_step` in the result.

5. **Silent empty live paths after a failed recovery.** The result now carries `recovery_state` and `next_safe_step` from `inspect_recovery()`, and the journal distinguishes an incomplete activation from an incomplete rollback, so the next safe step is determinable.

6. **Untracked sidecars created by verification.** The post-activation smoke query opened the live database read-write, creating `-wal`/`-shm` that rollback did not track, which broke rollback verification. The smoke query now uses a read-only SQLite connection (`mode=ro`), so it cannot create sidecars.

## 4. Recovery Journal

- Located at `request.journal_path`, validated in preflight to be outside the source Backup Set, staged candidate, staging parent, safety parent, rollback directory, and live targets.
- Append-only (`O_APPEND`), one `fsync` per record.
- Records `phase` (`activation` or `rollback`) on every entry, so an incomplete activation is distinguishable from an incomplete rollback.
- Terminal events: `activation_completed`, `rollback_verified`, `rollback_failed`.
- `inspect_recovery()` is a read-only analysis that returns `completed`, `rollback_completed`, `rollback_failed`, `incomplete_activation`, `incomplete_rollback`, or `no_journal`, plus a suggested next safe manual step. It does not perform recovery.

## 5. Concurrency and Quiescence

- Preflight requires zero checked-out engine connections and disposes the engine before replacement.
- There is no application write gate. A new connection may be opened after the checked-out check and before replacement completes. The service does not claim the application is technically stopped; this is stated in the result warnings and in the policy.

## 6. Tests and Exact Results

Focused unit:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py -q
12 passed in 8.24s
```

Focused integration:

```text
.\.venv\Scripts\python.exe -m pytest tests\integration\test_restore_activation_service.py -q
11 passed in 92.80s
```

Related (ordered):

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py tests\unit\test_security.py tests\unit\test_security_regression.py tests\unit\test_authentication.py tests\unit\test_user_management.py tests\unit\test_logging.py tests\unit\test_correlation.py tests\unit\test_workflow_correlation.py -q
275 passed, 10 skipped in 291.68s
```

Scoped Ruff:

```text
.\.venv\Scripts\python.exe -m ruff check src\iso_assistant\services\restore_activation_service.py src\iso_assistant\services\restore_staging_service.py src\iso_assistant\constants.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check src\iso_assistant\services\restore_activation_service.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py
3 files already formatted
```

New test coverage maps to the required scenarios:

- missing and present `-wal`/`-shm`: `test_missing_sidecars_activation_and_rollback`, `test_db_set_move_relocates_sidecars_as_a_unit`.
- new database sidecars during rollback: `test_new_db_sidecars_are_rolled_back`.
- failure after old DB moved but before new DB: `test_failure_after_old_db_moved_before_new_db`.
- failure after old directory moved but before new directory: `test_failure_during_upload_install_rolls_back`.
- error on each individual rename for database, uploads, exports: `test_error_on_each_individual_rename` (loops over every rename index).
- partially executed rollback: `test_partial_rollback_preserves_artifacts_and_reports`.
- safety Backup Set and rollback artifacts preserved after error: `test_rollback_failure_preserves_artifacts`, `test_partial_rollback_preserves_artifacts_and_reports`.
- journal correctness after each partial scenario: asserted in `test_error_on_each_individual_rename` (`rename_started` count equals completions plus failures) and in the partial/crash tests.
- read-only recovery inspection after a simulated crash: `test_recovery_inspection_after_simulated_crash`, `test_crash_during_activation_is_incomplete_activation`, `test_inspect_recovery_states`.

Tests assert actual file and directory contents (bytes, sidecar presence, rollback directory contents), not only the final status.

## 7. Full Suite

```text
.\.venv\Scripts\python.exe -m pytest -q
timed out after 600000 ms; two failures printed near 4%; last output before termination was in tests/integration/browser
```

Excluding the browser directory:

```text
.\.venv\Scripts\python.exe -m pytest -q --ignore=tests/integration/browser
reached 93% with no failures before the 600000 ms timeout
```

The two failures and the hang are both inside `tests/integration/browser` (the earlier `-x` run hung in `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey`). They are pre-existing and unrelated to Stage 4.2. The full suite is not reported as passing.

## 8. Limitations

- No cross-resource atomicity. A crash between renames can leave a mixed state recoverable only from the journal, safety Backup Set, and rollback directory.
- No power-loss durability. `fsync` is per journal record and per copy where the platform supports it, but no filesystem/power-loss guarantee is claimed.
- No automatic crash recovery. `inspect_recovery()` only analyzes; an operator must reverse journaled renames or restore from the safety Backup Set.
- No application write gate; quiescence is not proven.
- Free-space checks are advisory.
- Windows lacks `O_NOFOLLOW`; filesystem race protection remains residual risk.

## 9. Known Residual Risks

- A crash after the last rename but before `activation_completed` leaves the journal in `incomplete_activation` even though the live state may already be the new state; the operator must compare live content with the safety Backup Set before acting.
- A crash during rollback leaves `incomplete_rollback`; some resources may be new and some old. The journal's per-rename records are the source of truth for the next safe step.
- External actors opening the live database during the replacement window can create untracked sidecars; the sidecar-set check will fail post-activation and trigger rollback.

## 10. Git Status

Before (HEAD `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`): the pre-existing modified/deleted/untracked project state, including `M src/iso_assistant/constants.py` and the untracked Stage 4.2 files.

After: identical pre-existing state plus the Stage 4.2 hardening changes to `src/iso_assistant/services/restore_activation_service.py`, `tests/unit/test_restore_activation_service.py`, `tests/integration/test_restore_activation_service.py`, and the docs listed in section 2. No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted work was not overwritten or reverted.

## 11. Full Sources

- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_1_SOURCE.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_2_TESTS.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_3_DOCS.md`

## 12. Final Recommendation

Stage 4.2 hardening is ready for review. Activation and rollback now treat the database set as a unit, journal every rename, roll back by reversing journaled renames rather than status flags, preserve artifacts on rollback failure, and expose read-only recovery inspection. No cross-resource atomicity or power-loss durability is claimed. The full-suite browser failures and hang remain an environment-level limitation and are not a PASS claim.