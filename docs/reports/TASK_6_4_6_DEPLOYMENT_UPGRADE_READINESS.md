# TASK 6.4.6 — Deployment & Upgrade Readiness

**Project:** AI-ISO27001
**Milestone:** 6.4.6
**Status:** PASS WITH LIMITATIONS
**Date:** 2026-11-28
**Scope:** Reproducible installation, versioned schema migrations, controlled upgrade, rollback/recovery, readiness/health checks, deployment profiles, CLI, documentation.

> No production deployment was performed, no real user data was touched, and no
> dependency versions were changed. All verification used isolated temporary
> directories and temporary SQLite databases.

---

## 1. Initial state (discovery)

| Area | Finding |
|---|---|
| Entry point | `ui/app.py` (Streamlit); CLI `iso-assistant` (`src/iso_assistant/cli.py`) |
| Dependency manifest | `pyproject.toml` (setuptools, `requires-python >=3.11`); no lock file |
| Configuration | `config.py` (pydantic-settings) + `.env.example`; no secrets in repo |
| Schema creation | `Base.metadata.create_all` + ad-hoc additive columns in `db/connection.py` |
| Versioned migrations | **Absent** — no `schema_migrations`, no version constant |
| Schema version detection | Only column-presence checks (`_check_schema_compatibility`) |
| Bootstrap admin | `BootstrapService` via `bootstrap-admin`; **no default credentials** |
| Backup & Restore | Mature subsystem (`backup`/`restore` CLI, Backup Sets, journals) |
| Readiness/health | `diagnostics` existed; no deployment readiness status |
| Upgrade manager | **Absent** |
| Docs | README + scattered reports; no install/deploy/upgrade/recovery guides |

**What already worked:** installation from `pyproject.toml`, SQLite creation,
bootstrap, Backup & Restore, diagnostics, RBAC, audit.

**What was missing:** schema versioning, repeatable migrations, upgrade
preflight/postflight, explicit readiness statuses, deployment/upgrade/recovery
documentation.

**What cannot be safely automated:** destructive rollback, irreversible
migrations, production deployment.

---

## 2. Supported deployment profiles

Only two profiles are supported (see `docs/SUPPORTED_ENVIRONMENTS.md`):

1. **Local Development** — single workstation, SQLite file, `LLM_PROVIDER=mock`
   or local Ollama.
2. **Local / Single-Host Operational** — one host, one process, one SQLite file,
   dedicated service account, headless Streamlit.

Docker is not required and is not a supported deployment unit. Kubernetes,
distributed deployment and multi-worker SQLite are explicitly out of scope.

---

## 3. Migration architecture

Implemented in `src/iso_assistant/db/migrations.py` (no external framework):

* `schema_migrations(version, name, applied_at, checksum)` records each applied
  migration exactly once.
* `SCHEMA_VERSION` (currently `1`) is the code schema version.
* `MIGRATIONS` is an ordered tuple; `apply_migrations()` applies pending steps
  in ascending order and skips completed ones.
* Each migration + bookkeeping row share one transaction → no half-applied step.
* `IncompatibleSchemaError` blocks a database newer than the code (no downgrade).
* `verify_integrity()` runs `PRAGMA integrity_check` and `foreign_key_check`.
* `init_db()` now applies migrations idempotently after `create_all`.

Rules: additive only, no automatic table/column drops, no destructive transforms,
explicit failure, repeatable.

---

## 4. Upgrade procedure

`UpgradeService` (`src/iso_assistant/services/upgrade_service.py`) implements:

`upgrade_ready → upgrade_started → upgrade_completed |
upgrade_completed_with_warnings`, with `upgrade_blocked`, `upgrade_failed`,
`upgrade_recovery_required`.

Preflight checks: config, database integrity, schema version, pending migrations,
**verified backup required when migrations pending**, active workflow runs
(warning), backup directory. Postflight: integrity + readiness. A structured
report is written under `data/backups/upgrades/`.

CLI:

```powershell
iso-assistant upgrade --dry-run --backup-verified
iso-assistant upgrade --backup-set data\backups\pre-upgrade --backup-verified
```

An upgrade is not successful merely because no exception was raised.

---

## 5. Rollback / recovery limitations

* Automatic rollback is **not** provided by the architecture.
* Recovery uses the existing **Backup & Restore** (`backup verify`,
  `restore stage/inspect/activate`); no second backup system was added.
* Irreversible migrations require restoring a pre-upgrade Backup Set.
* Downgrade on a newer schema is blocked with `IncompatibleSchemaError`.
* Restore activation is destructive and operator-confirmed.

See `docs/RECOVERY.md`.

---

## 6. Readiness / health checks

`ReadinessService` (`src/iso_assistant/services/readiness_service.py`) is
read-only and reports `READY`, `READY_WITH_WARNINGS`, `NOT_READY`, `FAILED`.
Checks: config, database, schema version, storage roots (create + write probe),
core component imports, bootstrap administrator. It never runs migrations or
repairs and never exposes secrets.

CLI: `iso-assistant readiness` (exit `0` ready, `2` not ready).

---

## 7. Runtime smoke (isolated temporary environment)

Environment: temporary SQLite DB + temp storage roots, `LLM_PROVIDER=mock`.

| Check | Result |
|---|---|
| Headless Streamlit startup (`ui/app.py`, port 8599) | Started; log showed `Local URL` and no startup exception |
| `GET /_stcore/health` | **200 `ok`** |
| `GET /` | **200** |
| `iso-assistant migrate --dry-run` | `from=0 to=0 pending=[1]`, exit 0 |
| `iso-assistant migrate` | `from=0 to=1 applied=[1]`, exit 0 |
| `iso-assistant readiness` | `READY_WITH_WARNINGS` (bootstrap not initialized), exit 0 |
| `iso-assistant upgrade --dry-run --backup-verified` | `upgrade_ready`, exit 0 |

A readiness defect found during smoke (missing `local_users` table reported as
`FAILED`) was fixed to report `READY_WITH_WARNINGS` for an uninitialized DB.

---

## 8. Test results

Environment: `.venv`, `pytest`, `ruff 0.17.4`, `mypy 2.4.1`.

| Command | Result |
|---|---|
| `pytest -q tests/unit/test_migrations.py tests/unit/test_upgrade_service.py tests/unit/test_readiness_service.py tests/integration/test_deployment_upgrade.py` | **32 passed** |
| `pytest -q tests/unit` | **1522 passed, 11 skipped** (baseline 1501/11) |
| `pytest -q tests/integration --ignore=tests/integration/browser --ignore=tests/integration/llm_live` | **307 passed, 2 skipped** (baseline 296/2) |
| `ruff check` changed files | **All checks passed** |
| `mypy` new modules | **0 errors** |

Coverage includes: clean install, re-initialization, upgrade from pre-versioning
schema, current schema no-op, re-run, mid-migration failure, incompatible schema,
missing backup block, backup/restore roundtrip, startup after upgrade, old version
on new schema rejection, bad configuration.

### Baseline vs new failures

* Baseline: unit 1501 passed / 11 skipped; integration 296 passed / 2 skipped.
* New: 0 failures; no pre-existing failure reported as a regression.
* Browser E2E and live LLM suites were not run (external dependencies); not
  claimed as PASS.

---

## 9. Changed files

### Created
* `src/iso_assistant/db/migrations.py`
* `src/iso_assistant/services/readiness_service.py`
* `src/iso_assistant/services/upgrade_service.py`
* `tests/unit/test_migrations.py`
* `tests/unit/test_upgrade_service.py`
* `tests/unit/test_readiness_service.py`
* `tests/integration/test_deployment_upgrade.py`
* `docs/INSTALLATION.md`, `docs/DEPLOYMENT.md`, `docs/UPGRADE.md`,
  `docs/DATABASE_MIGRATIONS.md`, `docs/RECOVERY.md`,
  `docs/SUPPORTED_ENVIRONMENTS.md`

### Modified
* `src/iso_assistant/db/connection.py` (apply versioned migrations in `init_db`)
* `src/iso_assistant/cli.py` (`readiness`, `migrate`, `upgrade`)
* `README.md` (deployment section)

No dependency was added or changed. No commit/push/reset/checkout/clean/restore/
stash was performed; all pre-existing uncommitted work is preserved.

---

## 10. Known limitations

1. No dependency lock file; installation uses `pyproject.toml` ranges.
2. Docker/Kubernetes are not provided; single-host only.
3. Automatic rollback is not provided; recovery is Backup Set restore.
4. `migrate` applies versioned steps only; base tables are created by
   `init_db`/startup.
5. Browser E2E and live LLM suites were not executed.
6. Project-wide mypy remains non-clean (pre-existing SQLAlchemy typing).

---

## 11. Appendices (full source)

* `docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_1_SOURCE.md` — migrations, connection, readiness, upgrade, CLI.
* `docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_2_TESTS.md` — all new tests.
* `docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_3_DOCS.md` — all new docs.

---

## 12. Final git status

`git status --short` before: **172 entries**. After: **185 entries**. The 13 new
entries are the new source/test/doc files listed in §9. Modified files were
already tracked as modified before this stage.

```
?? docs/DATABASE_MIGRATIONS.md
?? docs/DEPLOYMENT.md
?? docs/INSTALLATION.md
?? docs/RECOVERY.md
?? docs/SUPPORTED_ENVIRONMENTS.md
?? docs/UPGRADE.md
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/services/readiness_service.py
?? src/iso_assistant/services/upgrade_service.py
?? tests/integration/test_deployment_upgrade.py
?? tests/unit/test_migrations.py
?? tests/unit/test_readiness_service.py
?? tests/unit/test_upgrade_service.py
```

**Overall status: PASS WITH LIMITATIONS.**