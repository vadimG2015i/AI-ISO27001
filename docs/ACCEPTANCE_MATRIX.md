# Acceptance Matrix — Milestone 6.4.7

**Project:** AI-ISO27001
**Milestone:** 6.4.7 — Operational runbooks and end-to-end acceptance
**Date:** 2026-11-28
**Overall:** PASS WITH LIMITATIONS

Status legend: **PASS**, **PASS WITH LIMITATIONS**, **FAIL**, **NOT TESTED**,
**NOT APPLICABLE**.

Evidence: `tests/integration/test_operational_acceptance.py` (14 tests),
`tests/unit/test_upgrade_service.py`, `tests/unit/test_database_backup_service.py`,
`tests/unit/test_backup_cli.py`, `tests/integration/test_backup_cli.py`, and the
full unit/integration suites. All scenarios use isolated temporary SQLite
databases and directories; no production or user data was touched.

| ID | Acceptance criterion | Status | Evidence / notes |
|---|---|---|---|
| AC-01 | Clean installation on a fresh machine (venv, install, configure, migrate, bootstrap, readiness) | PASS | `test_ac01_clean_installation`; `docs/INSTALLATION.md` B1 |
| AC-02 | Normal daily operation produces audit records and no errors | PASS | `test_ac02_normal_operations_and_audit` |
| AC-03 | Backup Set creation and independent verification succeed; tampering is detected; unsafe components rejected | PASS | `test_ac03_backup_and_verification`, `test_ac03_backup_rejects_unsafe_components` |
| AC-04 | Restore drill stages an isolated candidate and never activates or mutates the live DB | PASS | `test_ac04_restore_drill` (staged `*.sqlite3` read back; source unchanged) |
| AC-05 | Retention respects min_count, protects newest verified set, quarantines then deletes, rolls back on error | PASS | `test_ac05_retention_and_quarantine`; retention is service-level, disabled by default |
| AC-06 | Data integrity inventory detects missing/orphan files; lifecycle deletion is admin-only | PASS | `test_ac06_data_integrity_and_rbac` |
| AC-07 | Upgrade requires a verified Backup Set; report links Backup Set ID → verification → schema fingerprint; incompatible version blocked | PASS | `test_ac07_upgrade_with_verified_backup`, `test_ac07_upgrade_blocks_incompatible_version`; unit tests in `test_upgrade_service.py` |
| AC-08 | Failed postflight integrity yields `upgrade_recovery_required` (not success); failed migration yields `upgrade_failed` | PASS | `test_ac08_failed_upgrade_and_recovery`, `test_ac08_recovery_required_on_integrity_failure` |
| AC-09 | RBAC enforced; forged context and revoked membership denied; cross-project access denied | PASS | `test_ac09_rbac_and_forged_context`, `test_ac09_revoked_membership_denied` |
| AC-10 | Readiness is read-only and reports a safe status on a single host | PASS | `test_ac10_single_host_readiness_is_read_only` |
| AC-11 | Bare `--backup-verified` without a Backup Set is blocked when migrations are pending | PASS | `test_boolean_without_backup_set_is_blocked` (`test_upgrade_service.py`); `test_ac07_*` |
| AC-12 | Operator documentation exists for install, daily ops, backup/restore, retention/integrity, upgrade, security, incidents | PASS | `docs/OPERATIONS_RUNBOOK.md` B1–B7 |
| AC-13 | No destructive Git, no production deploy, no dependency changes, pre-existing work preserved | PASS | Final `git status`; no commit/push/reset/checkout/clean/restore/stash; `pyproject.toml` unchanged |

## Limitations

1. No production deployment was performed; single-host profile only.
2. Browser E2E and live-LLM suites were not executed (external dependencies).
3. Retention and data-integrity operations are service/UI-level, not CLI
   commands; the runbook states this explicitly.
4. Project-wide `mypy` remains non-clean due to pre-existing SQLAlchemy typing;
   the changed source file introduces no new error.
5. Automatic rollback is not provided; recovery is Backup Set restore.

## Test execution summary

| Command | Result |
|---|---|
| `pytest -q tests/integration/test_operational_acceptance.py` | **14 passed** |
| `pytest -q tests/unit` | **1524 passed, 11 skipped** |
| `pytest -q tests/integration` | **329 passed, 6 skipped** |
| `ruff check` changed files | **All checks passed** |
| `mypy` changed source file | **No new errors** (pre-existing repo errors remain) |
| CLI help / import smoke | **OK** |