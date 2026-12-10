# Acceptance Matrix — general model (DOC-03) + historical Milestone 6.4.7 matrix

> **DOC-03 update (2026-12-10):** this file is now the general acceptance model for the project. The original Milestone 6.4.7 matrix (2026-11-28, overall PASS WITH LIMITATIONS) is preserved verbatim below the model. Per-phase/milestone acceptance evidence stays in `docs/reports/`; status words follow `IMPLEMENTATION_STATUS.md`.

## General acceptance model

| Phase | Acceptance authority / evidence | Gate |
|---|---|---|
| 1 | Ingestion test suites + SEC-01 reports | Residual risks (F05/F06) owner-accepted |
| 2 | ARCH-01 reconciliation + §9.3 closure decision | Spec-vs-as-built gaps closed or formally accepted |
| 3 | M7.3–7.5 reports + assessment suites | Methodological decisions recorded by owner |
| 4 | M7.10/M7.16 matrices + real Streamlit/browser runs | Skipped/BLOCKED checks re-run to PASS; POST-01/02 decided |
| 5 | M7.11/7.13/7.14 + staging evidence (G4–G6) | Signed owner GO (G7) — **not granted** |
| 6 | Phase 6 suites + AUTO-02 closure verification | Operational acceptance G4–G7 signed by owner |
| 7 | Per-milestone matrices (7.7 sign-off, 7.8/7.9 matrices, …) | Limitations/owner actions per milestone closed |
| 8 | M7.12 closure audit + Phase 8 spec §7 items | P0–P4 reconciled items individually verified |
| 9 | Cross-domain test evidence (future) | Second domain on unchanged Core + ISO regression |

Universal rules: completion report ≠ production acceptance; skipped tests ≠ PASS; engineering closure (AUTO-02) ≠ operational acceptance; production GO only by signed owner decision.

---

## Historical matrix — Milestone 6.4.7 (preserved verbatim below)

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

---

## Current continuation acceptance addendum — 2026-12-05

The preceding Milestone 6.4.7 matrix is historical and remains unchanged.

| ID | Acceptance criterion | Status | Evidence / notes |
|---|---|---|---|
| CONT-01 | Phase 2/3 architecture ownership reconciled | PASS WITH LIMITATIONS | `reports/ARCH_01/ARCH_01_RECONCILIATION_REPORT.md`; live checkout review remains pending |
| CONT-02 | First-level docs reflect current source snapshot | PASS WITH LIMITATIONS | `reports/DOC_02/DOC_02_COMPLETION_REPORT.md`; root README separately supplied; live relative-link check pending |
| CONT-03 | DOCX/XLSX ZIP entry-count, expanded-size and ratio bounds | PASS IN PREPARATION ENVIRONMENT | `FileValidator`; `tests/unit/test_security.py`; part of 90 passed focused tests; Kilo must repeat in Windows `.venv` |
| CONT-04 | DB duplicate-race outcome maps to duplicate error | PASS IN PREPARATION ENVIRONMENT | Existing `uq_document_project_hash`; service translation and test in `tests/unit/test_document_pipeline.py`; part of 90 passed focused tests |
| CONT-05 | Orphan files are reconciled without automatic destruction | PASS (existing capability) | `DataIntegrityService` + `DataLifecycleService`; report-only/quarantine with admin confirmation |
| CONT-06 | Worker runtime decision documented | PROPOSED | ADR-0010 recommends retaining synchronous runtime pending workload evidence and owner approval |

### Limitations

1. SEC-01 focused tests passed in the isolated preparation environment (90 passed); a full unit-suite attempt timed out without summary. Kilo must re-run in the user's Windows `.venv`.
2. No external antivirus integration is included; built-in malware hook remains heuristic.
3. Storage ACL, encryption-at-rest, retention/legal-hold and physical deletion policy remain deployment/owner decisions.
4. AUTO-01 is a proposal, not an approved decision; no worker/queue/scheduler code was added.
5. UI-03.A browser evidence is one smoke test, not full browser E2E.
