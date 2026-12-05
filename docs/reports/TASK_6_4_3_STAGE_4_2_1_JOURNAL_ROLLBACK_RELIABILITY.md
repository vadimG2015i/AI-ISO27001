# TASK 6.4.3 Stage 4.2.1 — Restore Activation Journal & Rollback Reliability

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Branch: current working branch (no branch switch).  
Scope: focused reliability correction of Stage 4.2. No CLI, UI, retention, scheduling, migrations, new dependencies, new backup format, or unrelated refactoring.

## 1. Summary of Changes

- Reworked `RestoreActivationService` so a successful physical rename is tracked in memory before any journal completion write, and journal failures degrade evidence without blocking best-effort rollback.
- Made the recovery journal operation-specific and exclusively created, with the operation ID on every record.
- Redesigned `inspect_recovery()` to validate operation isolation, detect unresolved `rename_started` intents, and report malformed/truncated evidence as `invalid_evidence` (read-only).
- Strengthened rollback verification to include database integrity/foreign keys/schema/tables, file sizes and hashes, and live reference consistency against the safety Backup Set.
- Closed path-safety gaps: same-volume now includes the database target and rollback/safety destinations; a full protected-path overlap matrix; independent sidecar validation; controlled result on rollback-directory creation failure.
- Updated architecture and policy documentation and added full-source appendices.

## 2. Root Cause for Each Corrected Defect

1. **Successful rename followed by failed journal completion.** `_journaled_rename()` wrote `rename_completed` before returning the `_FileMove`; a completion failure raised before the caller appended the move, so rollback could omit a completed physical move. Fixed by appending the move to the in-memory list immediately after `os.rename` succeeds, before the completion record, and by raising a controlled failure only after the move is tracked.
2. **Journal failure prevented best-effort rollback.** Journal writes were fatal. Fixed by routing all journal writes through `_safe_record()`, which degrades the journal and records a warning instead of aborting. `activation_failed` and `rollback_started` failures no longer block rollback; rollback uses in-memory moves.
3. **Journal ownership / operation isolation.** The journal was opened append-only and `inspect_recovery()` could read another operation's terminal records. Fixed with `O_EXCL` creation, an operation ID generated before creation, the operation ID on every record, and `inspect_recovery()` rejecting mixed-operation or malformed journals.
4. **Incomplete rename records.** `inspect_recovery()` ignored `rename_started` without completion. Fixed by pairing start/complete records and inspecting source/destination paths (`not_applied`, `applied`, `ambiguous`, `unknown`, `unsafe_path`), with ambiguous states requiring manual investigation.
5. **Rollback verification gaps.** Rollback verified only DB integrity/schema and file hashes. Fixed by adding foreign-key, required-table, file size/hash, and live reference-consistency checks against the safety manifest.
6. **Path-safety gaps.** Same-volume omitted the database target; overlap checks omitted journal/rollback/staging/safety/source/candidate; sidecars were not validated. Fixed with the expanded same-volume set, a full overlap matrix with documented allowed relationships, and `_validate_sidecar`.
7. **Uncontrolled pre-replacement failures.** Rollback-directory creation was outside the result-producing block. Fixed by moving it inside the controlled path; cleanup never removes foreign directories or the safety Backup Set.

## 3. Design Decisions and Resulting Behavior

- The `_journaled_rename()` contract now takes the in-memory `completed` list and a `raise_on_journal_failure` flag. Activation passes `True` (a completion failure after a successful rename triggers rollback); rollback passes `False` (journal failure never blocks physical rollback).
- `_RunState` carries `journal_degraded` and warnings; the result reports `journal_status` (`ok`/`degraded`) separately from `rollback_status`.
- `inspect_recovery()` is a pure read-only function returning a `RecoveryInspection` with `state`, `journal_status`, `operation_id`, `last_event`, `completed_renames`, `unresolved_renames`, `filesystem_observations`, `rollback_dir_exists`, `safety_backup_exists`, and `next_safe_step`.

## 4. Journal Event Format and Operation Isolation

- Path: `request.journal_path`, validated in preflight to be outside protected paths.
- Created with `O_WRONLY|O_CREAT|O_APPEND|O_EXCL`; an existing path raises `RestoreJournalError` and the activation is rejected.
- Every record: `{"event", "phase", "operation_id", "timestamp", ...}` plus event fields (`step`, `kind`, `src`, `dst`, `error_code`, etc.).
- Phases: `activation` and `rollback`.
- Terminal events: `activation_completed`, `rollback_verified`, `rollback_failed`.
- `operation_id` is a UUID generated before journal creation and included in every record.

## 5. Rollback Behavior When Journal Persistence Fails

- `activation_failed` append failure: rollback still attempted.
- `rollback_started` append failure: rollback still attempted.
- Journal failure during rollback renames: physical rollback continues; `journal_status` becomes `degraded`.
- Final `rollback_verified` append failure: physical verification still determines `rollback_status`; `journal_status` reports `degraded` and the record is absent.
- On physical rollback failure: `rollback_failed` is recorded (best-effort), and the safety Backup Set, rollback directory, journal, and intermediate artifacts are preserved.
- Journal errors are never swallowed silently; degradation is surfaced in `journal_status` and warnings.

## 6. Recovery Inspection Behavior for Incomplete/Malformed Records

- `no_journal`: journal file missing.
- `invalid_evidence`: unreadable journal, malformed JSON line, or records from another operation.
- `incomplete_activation` / `incomplete_rollback`: no terminal event; rollback phase presence distinguishes them.
- Unresolved `rename_started` without `rename_completed`: source/destination inspected and classified; `ambiguous`/`unknown`/`unsafe_path` require manual investigation and never suggest a destructive automatic action.
- `completed` / `rollback_completed` / `rollback_failed`: terminal event present.
- Inspection never writes and never executes recovery.

## 7. Path-Safety Changes

- Same-volume validation now includes `database_target`, `rollback_dir`, and `safety_destination` in addition to staging/safety/targets.
- Protected-path overlap matrix covers source, staged candidate, staging parent, database/uploads/exports targets, safety parent and destination, rollback directory, and journal. Allowed relationships: staged candidate and rollback directory inside staging parent; safety destination inside safety parent.
- Existing `-wal`/`-shm` sidecars are validated independently in preflight (reject symlink/reparse, non-regular files).
- Rollback-directory creation is inside the controlled result path; a failure returns a structured result and leaves live data untouched.

## 8. Test Coverage Added

Unit (`tests/unit/test_restore_activation_service.py`, 17 tests): exclusive journal creation, operation ID on records, physical-move-before-completion, rename-before-move failure, DB-set sidecar move, new-DB sidecar rollback, recovery states, mixed-operation rejection, malformed trailing record, unresolved rename detection, ambiguous rename, read-only inspection, plus the authorization/preflight tests.

Integration (`tests/integration/test_restore_activation_service.py`, 25 tests): success, safety failure, missing sidecars, post-activation rollback, upload-install failure, old-DB-moved failure, every-individual-rename loop (with original restored each iteration), journal completion failure after rename, `activation_failed` append failure, `rollback_started` append failure, journal failure during rollback, final rollback record failure, rollback failure artifact preservation, partial rollback, simulated crash (incomplete rollback and incomplete activation), existing journal rejection, two operations sharing a journal, rollback verification failures (DB/files/references), database target on another volume, journal inside staging, unexpected sidecar type, rollback-directory creation failure.

Tests assert actual bytes, directory contents, and journal records, not only final status.

## 9. Exact Validation Commands and Results

Focused unit:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py -q
17 passed in 49.56s
```

Focused integration:

```text
.\.venv\Scripts\python.exe -m pytest tests\integration\test_restore_activation_service.py -q
25 passed in 148.60s
```

Related (ordered):

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_database_backup_service.py tests\unit\test_security.py tests\unit\test_security_regression.py tests\unit\test_authentication.py tests\unit\test_user_management.py tests\unit\test_logging.py tests\unit\test_correlation.py tests\unit\test_workflow_correlation.py -q
294 passed, 10 skipped in 444.61s
```

Scoped Ruff and formatting:

```text
.\.venv\Scripts\python.exe -m ruff check src\iso_assistant\services\restore_activation_service.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check src\iso_assistant\services\restore_activation_service.py tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py
3 files already formatted
```

Full suite:

```text
.\.venv\Scripts\python.exe -m pytest -q
timed out after 600000 ms (no failures printed before termination in the captured tail)

.\.venv\Scripts\python.exe -m pytest -q --ignore=tests/integration/browser
reached 67% with no failures before the 600000 ms timeout
```

## 10. Known Limitations and Unresolved Risks

- No cross-resource atomicity; a crash between renames can leave a mixed state recoverable only from the journal, safety Backup Set, and rollback directory.
- No power-loss durability; `fsync` is per journal record and per copy where supported, but no filesystem/power-loss guarantee is claimed.
- No automatic crash recovery; `inspect_recovery()` only analyzes and an operator must reverse journaled renames or restore from the safety Backup Set.
- No application write gate; quiescence is not proven, and operator maintenance confirmation is not technical quiescence.
- A crash after the last rename but before `activation_completed` leaves `incomplete_activation` even if live state is already new; the operator must compare against the safety Backup Set.
- External actors opening the live database during replacement can create untracked sidecars; the sidecar-set check fails post-activation and triggers rollback.
- `inspect_recovery()` does not claim that journal events alone determine a safe recovery action; ambiguous states require manual investigation.

## 11. Full Suite Status

The full suite **timed out** at 600000 ms. It did not pass. Excluding the pre-existing browser tests, the run reached 67% with no failures before the same timeout. The browser tests are a pre-existing environment issue and were not modified.

## 12. Created/Modified Files

Source:
- `src/iso_assistant/services/restore_activation_service.py` (modified)

Tests:
- `tests/unit/test_restore_activation_service.py` (modified)
- `tests/integration/test_restore_activation_service.py` (modified)

Docs:
- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md` (modified)
- `docs/deployment/BACKUP_RESTORE_POLICY.md` (modified)
- `docs/reports/TASK_6_4_3_STAGE_4_2_1_JOURNAL_ROLLBACK_RELIABILITY.md` (this report)
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_1_SOURCE.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_2_TESTS.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_3_DOCS.md`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted work was not overwritten or reverted.

## 13. Appendix Index

- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_1_SOURCE.md` — complete `restore_activation_service.py`.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_2_TESTS.md` — complete unit and integration test files.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_3_DOCS.md` — complete updated architecture and policy documents.