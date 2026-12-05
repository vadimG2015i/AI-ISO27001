# TASK 6.4.3 Stage 4.2.2 — Fail-Closed Activation Rename Intent

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Branch: current working branch (no switch).  
Scope: narrow correction of the journal write → fsync → physical rename order for activation. No CLI/UI, crash recovery, write gate, retention/scheduling, migrations, new dependencies, new Backup Set formats, PostgreSQL, or unrelated refactoring.

## 1. Real Defect Found

Yes. In the Stage 4.2.1 implementation, `_journaled_rename()` wrote `rename_started` through best-effort `_safe_record()`, ignored its result, and then called `os.rename()` unconditionally. A failed `rename_started` write or fsync therefore did **not** prevent a new activation rename. This violated the required guarantee.

Rollback already used best-effort journaling and was correct; the fail-closed rule was missing only for activation.

## 2. Original vs Final Operation Sequence

Original (defective) activation rename:

1. `_safe_record(rename_started)` — result ignored.
2. `os.rename(src, dst)` — always executed.
3. append `_FileMove` to in-memory list.
4. `_safe_record(rename_completed)`.

Final activation rename (`raise_on_journal_failure=True`):

1. `_safe_record(rename_started)` (write + `fsync` inside `_RecoveryJournal.record`).
2. If the intent record failed → raise `RestoreActivationFailedError` **before** any `os.rename`.
3. `os.rename(src, dst)`.
4. append `_FileMove` to the in-memory list immediately.
5. `_safe_record(rename_completed)`; a failure after a successful rename raises a controlled error and triggers rollback (Stage 4.2.1 guarantee preserved).

Rollback rename (`raise_on_journal_failure=False`) is unchanged: intent/completion journaling is best-effort and never blocks the physical rollback.

## 3. Activation Guarantee

A new activation `os.rename()` is physically impossible without a successfully written and fsynced `rename_started`:

- `_RecoveryJournal.record()` performs `os.write` then `os.fsync`; a failure in either raises, `_safe_record()` returns `False`, and `_journaled_rename()` raises before `os.rename`.
- A successful `write()` alone is not accepted: if `fsync` fails, the record is treated as failed and the rename is blocked.
- `os.rename()` exceptions are not suppressed or mixed with journal errors; they propagate to the controlled result path.

## 4. Rollback Behavior When the Journal Is Unavailable

Rollback keeps the Stage 4.2.1 best-effort strategy:

- `rename_started` is written/fsynced when possible, but a write or fsync failure does not block the physical rollback.
- The reverse moves proceed from the in-memory list.
- `journal_status` is reported as `degraded`.
- The physical rollback result is determined by independent data verification (`rollback_status`), not by journal completeness.
- A degraded journal is not treated as a failed physical rollback, and a successful physical rollback is not treated as a complete journal.

## 5. Test Scenarios and Results

Activation:
1. First `rename_started` write failure → no `rename_started` persisted, no rename, controlled `RestoreActivationFailedError`, `journal_status=degraded`, live bytes unchanged. PASS.
2. Second `rename_started` write failure → first rename done, second blocked, first rolled back, original bytes/dirs restored. PASS.
3. First `rename_started` fsync failure → write persisted but fsync failed, no `rename_completed`, no rename, live unchanged, degraded. PASS.
4. Subsequent `rename_started` fsync failure → current rename blocked, previous rolled back. PASS.
5. `rename_completed` failure after a successful physical rename → move tracked in memory, rollback restores original bytes (covered by the Stage 4.2.1 test `test_journal_completion_failure_after_rename_rolls_back`, retained).

Rollback:
6. Rollback `rename_started` write failure → physical rollback still runs, data-verified `rollback_status=verified`, `journal_status=degraded`. PASS.
7. Rollback `rename_started` fsync failure → best-effort physical rollback continues, degraded reported. PASS.

Regressions (no duplicates added; existing tests retained):
8. Successful activation — `test_successful_activation_replaces_live_state_and_keeps_safety`. PASS.
9. Successful rollback after activation error — `test_post_activation_failure_rolls_back`. PASS.
10. Rollback failure preserves safety Backup Set and artifacts — `test_rollback_failure_preserves_artifacts`, `test_partial_rollback_preserves_artifacts_and_reports`. PASS.
11. `inspect_recovery()` reports available evidence without unfounded physical conclusions — `test_recovery_inspection_after_simulated_crash`, `test_crash_during_activation_is_incomplete_activation`, and the unit `test_inspect_recovery_*` tests. PASS.

## 6. Validation Commands and Results

New/updated activation tests (unit + integration):

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py -q
48 passed in 192.66s
```

Related staging and Backup Set tests:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py -q
101 passed, 10 skipped in 175.65s
```

Ruff and formatting:

```text
.\.venv\Scripts\python.exe -m ruff check src\iso_assistant\services\restore_activation_service.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check src\iso_assistant\services\restore_activation_service.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py
3 files already formatted
```

Full suite:

```text
.\.venv\Scripts\python.exe -m pytest -q
timed out after 600000 ms; not reported as PASS
```

## 7. Remaining Limitations

- No cross-resource atomicity or power-loss durability.
- No automatic crash recovery; `inspect_recovery()` is read-only analysis.
- No application write gate; operator maintenance confirmation is not technical quiescence.
- Rollback journaling remains best-effort; a degraded journal does not fully describe physical moves.
- The full suite times out in this environment (pre-existing browser tests are a separate environment issue and were not modified).

## 8. Changed Files

- `src/iso_assistant/services/restore_activation_service.py` (modified)
- `tests/integration/test_restore_activation_service.py` (modified)
- `tests/unit/test_restore_activation_service.py` (unchanged this stage; included in the appendix for completeness)
- `docs/reports/TASK_6_4_3_STAGE_4_2_2_FAIL_CLOSED_RENAME_INTENT.md` (this report)
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_1_SOURCE.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_2_TESTS.md`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted work was preserved.

## 9. Appendix Index

- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_1_SOURCE.md` — complete `restore_activation_service.py`.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_2_TESTS.md` — complete unit and integration test files.