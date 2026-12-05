# TASK 6.4.7 — Operational Runbooks & End-to-End Acceptance

**Project:** AI-ISO27001
**Milestone:** 6.4.7
**Status:** PASS WITH LIMITATIONS
**Date:** 2026-11-28
**Scope:** Verify that an operator can install, run, diagnose, maintain,
upgrade and recover AI-ISO27001 using existing documentation and tools; produce
an operations runbook, acceptance scenarios, an acceptance matrix and this
report.

> No production deployment was performed, no real user data was touched, and no
> dependency was added or changed by this task. All verification used isolated
> temporary SQLite databases and directories. No commit, push, reset, checkout,
> clean, restore or stash was performed; all pre-existing uncommitted work is
> preserved.

---

## 1. Initial state (discovery)

| Area | Finding |
|---|---|
| Entry point | Streamlit UI (`ui/app.py`); CLI `iso-assistant` (`src/iso_assistant/cli.py`) |
| Backup & Restore | Mature subsystem: Backup Sets, verification, staging, activation, journals, `backup`/`restore` CLI |
| Upgrade | `UpgradeService` with preflight/postflight, schema fingerprint, Backup Set linkage |
| Migrations | Versioned `schema_migrations`, additive only, `migrate` CLI |
| Readiness / diagnostics | `ReadinessService`, `OperationalDiagnosticsService`, read-only |
| Data integrity / lifecycle | `DataIntegrityService`, `DataLifecycleService` (admin-only, service/UI level) |
| Retention | `RetentionService` (admin-only, disabled by default, quarantine + rollback) |
| RBAC | `ANALYST`, `RISK_OWNER`, `AUDITOR`, `ADMINISTRATOR`; forged/revoked contexts rejected |
| Docs | Install/deploy/upgrade/recovery/CLI guides existed; **no operations runbook, no acceptance matrix** |

**What already worked:** install, migrate, bootstrap, backup/verify, restore
stage/inspect/activate, upgrade with verified Backup Set, readiness, diagnostics,
RBAC, audit, retention and integrity services.

**What was missing:** a single operator runbook (B1–B7), end-to-end acceptance
scenarios, and an acceptance matrix.

---

## 2. Constraints honoured

* Reused existing Backup & Restore, Diagnostics, Data Integrity, Upgrade
  Manager, CLI and UI; no parallel subsystem was introduced.
* No production deploy, no dependency change, no destructive Git.
* RBAC, `UserContext`, service boundaries and audit logging were not weakened.
* Only confirmed defects affecting safety or a mandatory scenario were fixed.
* All scenarios used isolated temporary databases/directories.

---

## 3. Defect found and fixed

**Defect:** the database snapshot schema fingerprint included the
`schema_migrations` bookkeeping table, while the ORM-based fingerprint used by
Backup Set verification did not. A freshly created Backup Set could therefore
fail the upgrade-time schema-fingerprint comparison, blocking a legitimate
upgrade.

**Fix:** `src/iso_assistant/services/database_backup_service.py` now excludes
`schema_migrations` from the snapshot fingerprint:

```sql
... AND name != 'schema_migrations' ORDER BY name
```

This aligns the snapshot fingerprint with the manifest/ORM fingerprint. No new
backup subsystem was added. Regression coverage:
`tests/unit/test_database_backup_service.py` and the upgrade/backup-set tests in
`tests/unit/test_upgrade_service.py`.

---

## 4. Acceptance scenarios (evidence)

All scenarios live in `tests/integration/test_operational_acceptance.py`
(14 tests) and exercise real services.

| Scenario | Test(s) | Result |
|---|---|---|
| AC01 clean installation | `test_ac01_clean_installation` | PASS |
| AC02 normal operations + audit | `test_ac02_normal_operations_and_audit` | PASS |
| AC03 backup + verification + tamper + unsafe components | `test_ac03_backup_and_verification`, `test_ac03_backup_rejects_unsafe_components` | PASS |
| AC04 restore drill (stage only, live DB unchanged) | `test_ac04_restore_drill` | PASS |
| AC05 retention + quarantine + newest-set protection | `test_ac05_retention_and_quarantine` | PASS |
| AC06 data integrity + lifecycle RBAC | `test_ac06_data_integrity_and_rbac` | PASS |
| AC07 upgrade with verified Backup Set; incompatible version blocked | `test_ac07_upgrade_with_verified_backup`, `test_ac07_upgrade_blocks_incompatible_version` | PASS |
| AC08 failed upgrade / recovery required | `test_ac08_failed_upgrade_and_recovery`, `test_ac08_recovery_required_on_integrity_failure` | PASS |
| AC09 RBAC + forged context + revoked membership | `test_ac09_rbac_and_forged_context`, `test_ac09_revoked_membership_denied` | PASS |
| AC10 single-host readiness is read-only | `test_ac10_single_host_readiness_is_read_only` | PASS |

Scenario 7 verifies the full chain **Backup Set ID → real verification result →
database/upgrade context → allow/block**. A bare `--backup-verified` boolean
without a Backup Set is blocked when migrations are pending
(`test_boolean_without_backup_set_is_blocked`).

---

## 5. Test results

Environment: `.venv`, `pytest`, `ruff`, `mypy`.

| Command | Result |
|---|---|
| `pytest -q tests/integration/test_operational_acceptance.py` | **14 passed** |
| `pytest -q tests/unit` | **1524 passed, 11 skipped** |
| `pytest -q tests/integration` | **329 passed, 6 skipped** |
| `ruff check` changed files | **All checks passed** |
| `mypy` changed source file | **No new errors** (project-wide pre-existing errors remain) |
| CLI help / import smoke | **OK** (`iso-assistant --help`, all operational subcommands) |

Browser E2E and live-LLM suites were not executed (external dependencies) and
are not claimed as PASS.

---

## 6. Documentation produced

* `docs/OPERATIONS_RUNBOOK.md` — B1 install, B2 daily operations, B3
  backup/restore, B4 retention/integrity, B5 upgrade/migration, B6
  security/access, B7 incident table.
* `docs/ACCEPTANCE_MATRIX.md` — AC-01…AC-13 with status and evidence.
* This report and appendices.

The runbook only references commands that exist in the repository. Retention
and data-integrity operations are explicitly documented as service/UI-level
(not CLI), and automatic backup/retention/drills are documented as disabled by
default.

---

## 7. Changed files

### Created
* `tests/integration/test_operational_acceptance.py`
* `docs/OPERATIONS_RUNBOOK.md`
* `docs/ACCEPTANCE_MATRIX.md`
* `docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_1_SOURCE.md`
* `docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_2_TESTS.md`
* `docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_3_DOCS.md`

### Modified
* `src/iso_assistant/services/database_backup_service.py` (exclude
  `schema_migrations` from the snapshot fingerprint)
* `tests/unit/test_upgrade_service.py` (Backup Set linkage regression tests)

Earlier (pre-existing, uncommitted) 6.4.7 source files remain untracked and are
unchanged by this final pass: `src/iso_assistant/backup_cli.py`,
`src/iso_assistant/services/upgrade_service.py`,
`src/iso_assistant/cli.py` (modified), and the backup/database test modules.

No dependency was added or changed by this task. The pre-existing uncommitted
`pyproject.toml` diff (OpenAI lower bound, `llm_live` marker) was left untouched.

---

## 8. Known limitations

1. No production deployment; single-host profile only.
2. Browser E2E and live-LLM suites were not executed.
3. Retention and data-integrity operations are service/UI-level, not CLI.
4. Project-wide `mypy` remains non-clean (pre-existing SQLAlchemy typing); the
   changed source file introduces no new error.
5. Automatic rollback is not provided; recovery is Backup Set restore.
6. No dependency lock file; installation uses `pyproject.toml` ranges.

---

## 9. Appendices (full source)

* `docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_1_SOURCE.md` — CLI,
  backup CLI, database backup service, upgrade service.
* `docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_2_TESTS.md` — all new
  and related tests.
* `docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_3_DOCS.md` — runbook and
  acceptance matrix.

---

## 10. Final git status

`git status --porcelain` before this final pass: **185 entries** (baseline
captured at task start). After: **188 entries**. The additional entries are the
new runbook, acceptance matrix, appendix directory and acceptance test module
listed in §7; all other entries are pre-existing uncommitted work.

**Overall status: PASS WITH LIMITATIONS.**