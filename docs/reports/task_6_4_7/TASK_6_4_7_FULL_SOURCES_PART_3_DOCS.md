# TASK 6.4.7 — Full Sources Part 3 (Docs)

## Operations runbook
`C:/projects/backup/1511/AI-ISO27001/docs/OPERATIONS_RUNBOOK.md`

```text
# Operations Runbook

**Project:** AI-ISO27001
**Milestone:** 6.4.7
**Status:** PASS WITH LIMITATIONS
**Date:** 2026-11-28

This runbook is the operator-facing procedure for installing, running,
diagnosing, maintaining, upgrading and recovering AI-ISO27001 on a single
host. It only references commands and services that exist in this repository.
It does not add a parallel backup, retention or upgrade subsystem.

> All commands below are safe to read. Commands that change state
> (`backup create`, `restore activate`, `upgrade`, `migrate`) are explicitly
> marked **destructive** or **state-changing** and require operator
> confirmation. No production deployment is described or performed.

---

## B1 — Installation

### B1.1 Prerequisites

* Python **3.11+** (`pyproject.toml` declares `requires-python >=3.11`).
* A writable working directory for the SQLite database, uploads, exports,
  backups and standards.
* No external database server (SQLite is embedded).
* An LLM provider is optional; `AI_PROVIDER=mock` runs fully offline.

### B1.2 Install

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Linux:

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

### B1.3 Configure

Copy `.env.example` to `.env` and adjust local paths. Never commit `.env` and
never place secrets in source files.

```powershell
Copy-Item .env.example .env
```

Key variables: `DATABASE_URL`, `UPLOAD_DIR`, `EXPORT_DIR`,
`BACKUP_OPERATIONS_DIR`, `STANDARDS_DIR`, `AI_PROVIDER`. All have safe
defaults. Automatic backup, retention deletion and restore drills are
**disabled by default** and require explicit administrative enablement.

### B1.4 Initialize schema and bootstrap administrator

```powershell
iso-assistant migrate --dry-run   # report pending migrations only
iso-assistant migrate             # state-changing: apply pending migrations
iso-assistant bootstrap-admin     # interactive; creates the first administrator
iso-assistant readiness           # read-only readiness status
```

`bootstrap-admin` has **no default credentials**; the operator sets the
password interactively.

### B1.5 Verify installation

```powershell
iso-assistant readiness
```

Exit code `0` = ready (or ready with warnings), `2` = not ready. A fresh
database without a bootstrap administrator reports `READY_WITH_WARNINGS`, not
`FAILED`.

---

## B2 — Daily operations

### B2.1 Start the application

```powershell
streamlit run ui\app.py
```

The UI is a local, single-process Streamlit app. It is not a multi-worker or
distributed deployment.

### B2.2 Read-only health and diagnostics

```powershell
iso-assistant readiness
iso-assistant diagnostics
iso-assistant diagnostics --check-ai-connectivity   # explicit Ollama probe
```

`diagnostics` is read-only. `readiness` never runs migrations, never repairs
and never exposes secrets.

### B2.3 Logs and correlation

* Logs are written to the process console (stdout). Capture them with the
  host's service manager or redirect to a file.
* Every log line carries `correlation_id`. Use the same id when tracing a
  request across backup, restore, upgrade and diagnostics.
* Never log secrets, tokens or document content.

### B2.4 Routine checks

| Cadence | Check |
|---|---|
| Daily | `iso-assistant readiness`, review console errors |
| Weekly | `iso-assistant backup create` + `backup verify` (offline window) |
| Monthly | `iso-assistant restore stage` drill into a temp directory |
| Per change | `iso-assistant upgrade --dry-run --backup-verified` |

---

## B3 — Backup and restore

### B3.1 Create a verified Backup Set (state-changing)

Run while the application is offline/quiescent:

```powershell
iso-assistant backup create --destination data\operations\pre-upgrade --offline-confirmed
```

The command creates a Backup Set directory containing the SQLite snapshot,
`uploads/`, `exports/`, a manifest and a sidecar, and verifies it. The printed
`Backup Set ID` is the identity used by restore and upgrade.

### B3.2 Verify a Backup Set (read-only)

```powershell
iso-assistant backup verify --backup-set data\operations\pre-upgrade
```

Verification recomputes file digests and the schema fingerprint. A tampered or
incomplete set reports a non-verified status and must not be used.

### B3.3 Stage a restore (read-only preflight, isolated candidate)

```powershell
iso-assistant restore stage `
  --backup-set data\operations\pre-upgrade `
  --database-target data\app.db `
  --upload-target data\uploads `
  --export-target data\exports `
  --staging-parent data\restore-staging `
  --operator-confirmed
```

Staging never touches the live database. It produces an isolated candidate
under the staging parent and a `restore-plan.json`.

### B3.4 Inspect a recovery journal (read-only)

```powershell
iso-assistant restore inspect `
  --journal-path data\operations\restore-journal.json `
  --operation-id <operation-id> `
  --backup-set-id <backup-set-id> `
  --staging-parent data\restore-staging `
  --safety-backup-parent data\operations\safety
```

### B3.5 Activate a restore (**destructive**)

Activation replaces live state and requires typed confirmation:

```powershell
iso-assistant restore activate `
  --backup-set data\operations\pre-upgrade `
  --backup-set-id <backup-set-id> `
  --staged-restore-path <staged-candidate> `
  --database-target data\app.db `
  --upload-target data\uploads `
  --export-target data\exports `
  --staging-parent data\restore-staging `
  --safety-backup-parent data\operations\safety `
  --journal-path data\operations\restore-journal.json `
  --maintenance-confirmed `
  --confirmation "RESTORE <backup-set-id>"
```

The confirmation must be exactly `RESTORE <backup-set-id>`. A safety Backup Set
is created before activation. If activation fails, the journal is rolled back
and the previous state is restored.

---

## B4 — Retention and data integrity

### B4.1 Retention (service-level; disabled by default)

Retention deletion is **not** exposed as a CLI command. It is an
administrator-only service (`RetentionService`) and is forbidden unless
`BACKUP_RETENTION_ENABLED=True`. The service:

* builds a plan with `min_count`, optional `max_age_days` and
  `max_storage_bytes`;
* re-validates every candidate against the filesystem before deletion;
* refuses to delete the newest verified Backup Set, a set in use, or a set with
  an unfinished recovery;
* moves candidates to a quarantine directory, deletes, and rolls back on any
  error;
* requires a typed confirmation phrase matching the plan count.

Operator rule: keep at least `BACKUP_RETENTION_MIN_COUNT` (default `3`) verified
sets and never enable retention without an offline window.

### B4.2 Data integrity (read-only inventory)

`DataIntegrityService` (administrator-only) inventories the database and
storage roots and reports issues such as `MISSING_FILE` and `ORPHAN_FILE`.
`DataLifecycleService` plans and executes deletion/reconciliation with typed
confirmation. Both are service/UI operations, not CLI commands.

### B4.3 Integrity failure handling

If integrity checks fail, treat the database as suspect: stop writes, create a
new verified Backup Set if possible, and follow B7. Do not run an upgrade.

---

## B5 — Upgrade and migration

### B5.1 Preflight (read-only)

```powershell
iso-assistant upgrade --dry-run --backup-verified
```

Preflight checks: configuration, database integrity, schema version, pending
migrations, active workflow runs (warning), and the backup directory. When
migrations are pending, a **verified** Backup Set is mandatory; a bare
`--backup-verified` boolean without `--backup-set` is blocked.

### B5.2 Apply (state-changing)

```powershell
iso-assistant upgrade --backup-set data\operations\pre-upgrade --backup-verified
```

Status values: `upgrade_ready`, `upgrade_started`, `upgrade_completed`,
`upgrade_completed_with_warnings`, `upgrade_blocked`, `upgrade_failed`,
`upgrade_recovery_required`.

A structured report is written to
`<BACKUP_OPERATIONS_DIR>\upgrades\upgrade-<hex>.json` and includes the
`backup_set_id` that was verified.

### B5.3 Postflight and recovery

Postflight re-runs integrity and readiness. If postflight integrity fails the
status is `upgrade_recovery_required`: stop, do not continue, and restore the
pre-upgrade Backup Set (B3.5). Automatic rollback is **not** provided;
recovery is Backup Set restore. Downgrade on a newer schema is blocked.

### B5.4 Migration rules

Migrations are additive only, applied once and recorded in `schema_migrations`.
No automatic table/column drops and no destructive transforms.

---

## B6 — Security and access

* Roles: `ANALYST`, `RISK_OWNER`, `AUDITOR`, `ADMINISTRATOR`.
* Administrative operations require a session-bound, database-revalidated
  administrator context (`require_admin_permission`). Forged contexts and
  revoked memberships are rejected.
* Project access is enforced per project; cross-project access is denied.
* Audit logs record security-relevant actions with actor and correlation id.
* Secrets (`OPENAI_API_KEY`, Ollama endpoints, tokens) are never logged and
  never written to reports.
* The application is single-host; it is not hardened for multi-tenant or
  internet exposure.

---

## B7 — Incident response table

| Symptom | Check | Action |
|---|---|---|
| App will not start | `iso-assistant readiness`, console log | Fix config/storage roots; do not force-migrate |
| `NOT_READY` on fresh DB | `readiness` detail | Run `bootstrap-admin` if administrator missing |
| Upgrade blocked | upgrade report `checks` | Provide `--backup-set` + `--backup-verified`; resolve failed check |
| `upgrade_recovery_required` | upgrade report | Stop; restore pre-upgrade Backup Set (B3.5) |
| Backup verify fails | `backup verify` output | Do not use the set; create a new verified set |
| Restore rejected | `restore stage` error | Fix target overlap/unsafe path/confirmation; re-stage |
| Restore activation failed | recovery journal | `restore inspect`; journal rollback restores prior state |
| Integrity issue (`MISSING_FILE`/`ORPHAN_FILE`) | integrity inventory | Stop writes; reconcile via lifecycle service; restore if needed |
| Suspected data corruption | `PRAGMA integrity_check` via diagnostics | Restore last verified Backup Set |
| Locked-out administrator | `list-users`, `show-user` | Use `reset-user-password` / `activate-user` |
| High memory/disk | storage roots, backup count | Apply retention (B4.1) with offline window |

---

## Related documents

* `docs/INSTALLATION.md`, `docs/DEPLOYMENT.md`, `docs/UPGRADE.md`
* `docs/DATABASE_MIGRATIONS.md`, `docs/RECOVERY.md`
* `docs/CLI_BACKUP_RESTORE.md`, `docs/USER_GUIDE_BACKUP_RESTORE.md`
* `docs/ACCEPTANCE_MATRIX.md`
* `docs/reports/TASK_6_4_7_OPERATIONAL_RUNBOOKS_ACCEPTANCE.md`
```

## Acceptance matrix
`C:/projects/backup/1511/AI-ISO27001/docs/ACCEPTANCE_MATRIX.md`

```text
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
```
