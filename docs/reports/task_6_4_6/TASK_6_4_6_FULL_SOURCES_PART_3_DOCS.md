# Source appendix: TASK_6_4_6_FULL_SOURCES_PART_3_DOCS.md


## `docs/INSTALLATION.md`

````markdown
# Installation Guide

AI-ISO27001 is a local, single-host Python application (Streamlit UI, SQLite
storage, Service Layer). This guide covers a reproducible installation on a
fresh machine.

## 1. Prerequisites

* Python **3.11 or newer** (the project targets 3.11+; `pyproject.toml`
  declares `requires-python = ">=3.11"`).
* A writable working directory for the application, SQLite database, uploads,
  exports, backups and standards.
* No external database server is required (SQLite is embedded).
* An LLM provider is optional for local use; set `LLM_PROVIDER=mock` to run
  without any external AI service.

## 2. Create an isolated environment

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

### Linux

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Dependencies are installed from the existing `pyproject.toml` manifest. No
package versions are changed by this guide.

## 3. Configure the environment

Copy `.env.example` to `.env` and adjust local paths. Do not commit `.env` and
do not place secrets in source files.

```powershell
Copy-Item .env.example .env
```

Key settings (all optional; safe defaults exist):

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLite URL, default `sqlite:///data/iso_assistant.db` |
| `UPLOAD_DIR` | Original document storage root |
| `EXPORT_DIR` | Assessment report export root |
| `BACKUP_OPERATIONS_DIR` | Backup Sets and upgrade reports |
| `STANDARDS_DIR` | ISO standards catalog |
| `LLM_PROVIDER` | `mock` (default), `openai` or `ollama` |
| `OPENAI_API_KEY` | Only for the OpenAI provider; never commit |

## 4. Create storage directories

The application creates missing storage roots on demand, but creating them up
front makes permissions explicit.

```powershell
New-Item -ItemType Directory -Force -Path data\uploads, data\exports, data\backups, data\standards | Out-Null
```

```bash
mkdir -p data/uploads data/exports data/backups data/standards
```

The account running the application must have read/write access to these
directories and to the SQLite database file.

## 5. Initialize the database

The schema is created from the SQLAlchemy models and versioned migrations are
recorded on first start. To initialize explicitly:

```powershell
iso-assistant migrate
```

`migrate` is idempotent: completed migrations are never re-applied. A database
whose recorded schema version is newer than the code is rejected with an
explicit error (downgrade is not supported).

## 6. Bootstrap the first administrator

No default credentials exist. Create the first administrator interactively:

```powershell
iso-assistant bootstrap-admin
```

The password is read with `getpass` (no echo) and must satisfy the configured
password policy. The account must change its password on first login.

## 7. Run the application

```powershell
streamlit run ui/app.py
```

Then open the printed local URL. For a headless host, add
`--server.headless true`.

## 8. Verify the installation

```powershell
iso-assistant readiness
iso-assistant diagnostics
```

`readiness` reports `READY`, `READY_WITH_WARNINGS`, `NOT_READY` or `FAILED`.
Exit code `0` means ready (possibly with warnings); `2` means not ready.

## Troubleshooting

* **`DatabaseSchemaError`** — the existing database is incompatible. Restore a
  matching Backup Set or migrate a copy; see `docs/RECOVERY.md`.
* **`IncompatibleSchemaError`** — the database is newer than the code. Upgrade
  the application or restore a matching Backup Set.
* **Readiness `NOT_READY` on storage** — the configured directory is missing or
  not writable by the service account.
* **Readiness `FAILED` on components** — a required package is missing; reinstall
  dependencies from `pyproject.toml`.
````


## `docs/DEPLOYMENT.md`

````markdown
# Deployment Guide

## Supported profiles

Only the following profiles are supported. The architecture is a single-process
Streamlit application with an embedded SQLite database; distributed or
multi-worker SQLite deployments are **not** supported.

### Local Development

* One developer workstation.
* SQLite file under `data/`.
* `LLM_PROVIDER=mock` or a local Ollama server.
* Start with `streamlit run ui/app.py`.
* Backups are optional but recommended before upgrades.

### Local / Single-Host Operational Deployment

* One host, one application process, one SQLite file.
* A dedicated service account owns the storage roots and database file.
* Start headless: `streamlit run ui/app.py --server.headless true`.
* Schedule backups with the existing Backup & Restore CLI.
* Monitor with `iso-assistant readiness` and `iso-assistant diagnostics`.

Docker is **not** required and is not provided as a supported deployment unit.
Kubernetes, distributed deployment and multi-worker SQLite are explicitly out of
scope.

## Configuration

Configuration is read from `.env` / environment variables via
`iso_assistant.config.Settings`. Secrets are never stored in source or logs.
`LLM_PROVIDER=mock` disables external AI calls.

## Storage layout

| Component | Default | Notes |
|---|---|---|
| SQLite database | `data/iso_assistant.db` | WAL mode, foreign keys enforced |
| Uploads | `data/uploads` | Original documents |
| Exports | `data/exports` | Assessment report artifacts |
| Backups | `data/backups` | Backup Sets and upgrade reports |
| Standards | `data/standards` | ISO catalog |

## Startup sequence

1. Load configuration.
2. Create the SQLite engine and storage roots.
3. Create tables from model metadata (idempotent).
4. Apply versioned migrations (idempotent; blocks newer-than-code schemas).
5. Verify schema compatibility.
6. Serve the Streamlit UI.

Readiness and diagnostics are **read-only** and never trigger migrations or
repairs.

## Bootstrap

No default administrator exists. Run `iso-assistant bootstrap-admin` once on a
fresh installation.

## Backup

Use the existing Backup & Restore:

```powershell
iso-assistant backup create --destination data\backups\my-set --offline-confirmed
iso-assistant backup verify --backup-set data\backups\my-set
```

## Upgrade

See `docs/UPGRADE.md`. Always create and verify a backup before applying
migrations.

## Recovery

See `docs/RECOVERY.md`. Recovery uses the existing Backup & Restore; there is no
second backup system.

## Diagnostics and health

```powershell
iso-assistant readiness
iso-assistant diagnostics
```

`readiness` is the deployment health gate. `diagnostics` adds read-only
operational checks (optionally probing Ollama with `--check-ai-connectivity`).

## Logging

Structured logs go to stdout/stderr via the existing logger. Logs never contain
passwords, API keys, session tokens, prompts or document content.
````


## `docs/UPGRADE.md`

````markdown
# Upgrade Guide

The upgrade procedure is controlled, explicit and auditable. It never performs
an automatic rollback and never applies a destructive migration.

## 1. Preflight (read-only)

```powershell
iso-assistant upgrade --dry-run --backup-verified
```

The preflight checks:

* configuration completeness;
* database reachability and integrity;
* current vs supported schema version;
* pending migrations;
* backup availability (required when migrations are pending);
* active workflow runs (warning only);
* backup operations directory.

Possible statuses: `upgrade_ready`, `upgrade_blocked`.

## 2. Create and verify a backup

```powershell
iso-assistant backup create --destination data\backups\pre-upgrade --offline-confirmed
iso-assistant backup verify --backup-set data\backups\pre-upgrade
```

A verified backup is mandatory when migrations are pending.

## 3. Apply the upgrade

```powershell
iso-assistant upgrade --backup-set data\backups\pre-upgrade --backup-verified
```

The manager:

1. re-runs preflight;
2. applies pending migrations in order (each in its own transaction);
3. verifies schema version;
4. runs `PRAGMA integrity_check` and `foreign_key_check`;
5. runs readiness checks;
6. writes a structured report under `data/backups/upgrades/`.

## 4. Statuses

| Status | Meaning |
|---|---|
| `upgrade_ready` | Preflight passed; safe to proceed |
| `upgrade_blocked` | A required preflight check failed |
| `upgrade_started` | Upgrade in progress |
| `upgrade_completed` | All checks passed |
| `upgrade_completed_with_warnings` | Completed, but warnings exist |
| `upgrade_failed` | Migration failed; schema not partially changed |
| `upgrade_recovery_required` | Post-migration integrity/readiness failed |

An upgrade is **not** considered successful merely because the migration
function returned without an exception; integrity and readiness must pass.

## 5. Post-upgrade verification

```powershell
iso-assistant readiness
iso-assistant diagnostics
```

## 6. Downgrade policy

Downgrade to an older application version on a newer schema is **blocked**
(`IncompatibleSchemaError`). To roll back, restore a Backup Set created before
the upgrade (see `docs/RECOVERY.md`).

## 7. If the upgrade fails

* `upgrade_failed` — no migration was partially applied; fix the reported cause
  and re-run.
* `upgrade_recovery_required` — restore the pre-upgrade Backup Set; do not start
  the application against the partially upgraded schema.
````


## `docs/DATABASE_MIGRATIONS.md`

````markdown
# Database Migration Guide

## Mechanism

The project uses a minimal, versioned migration mechanism
(`src/iso_assistant/db/migrations.py`) instead of an external framework such as
Alembic. This keeps the architecture unchanged and the process auditable.

* `schema_migrations(version, name, applied_at, checksum)` records each applied
  migration exactly once.
* `SCHEMA_VERSION` is the current code schema version.
* `MIGRATIONS` is an ordered tuple of `Migration(version, name, func)`.
* `apply_migrations(engine)` applies pending migrations in ascending order,
  skipping completed ones.
* Each migration and its bookkeeping row share one transaction, so a failure
  leaves no half-applied step.
* A database newer than the code raises `IncompatibleSchemaError` (downgrade
  blocked).
* Integrity is verified with `PRAGMA integrity_check` and
  `PRAGMA foreign_key_check`.

## Commands

```powershell
iso-assistant migrate --dry-run   # preview
iso-assistant migrate             # apply
```

`init_db()` (application startup) also applies migrations idempotently.

## Adding a migration

1. Add a function `def _migration(conn): ...` that uses the provided
   `Connection` (do not commit or close it).
2. Append `Migration(version=<n>, name="<slug>", func=_migration)` to
   `MIGRATIONS` with the next integer version.
3. Bump `SCHEMA_VERSION` to `<n>`.
4. Add unit and integration tests (fresh apply, re-apply, failure).

## Rules

* Migrations are additive and backward compatible; never drop tables or columns
  automatically.
* No destructive data transformations without an explicit pre-check.
* Re-running is safe: completed migrations are never re-applied.
* A failed migration aborts with an explicit error and does not leave a partial
  version record.

## SQLite limitations

SQLite has limited transactional DDL and no `ALTER COLUMN`. For operations that
cannot be expressed safely (for example changing a column type), document the
limitation and require a Backup Set restore rather than an in-place rewrite.

## Detecting an incompatible schema

* Missing required columns → `DatabaseSchemaError` at startup.
* Database newer than code → `IncompatibleSchemaError` from `migrate`/startup.
* Readiness reports `NOT_READY` for schema problems.
````


## `docs/RECOVERY.md`

````markdown
# Recovery Guide

Recovery uses the existing **Backup & Restore** subsystem. There is no second
backup mechanism.

## When to recover

* An upgrade ended in `upgrade_recovery_required`.
* The schema is incompatible and the application refuses to start.
* A migration or restore left the database in an unknown state.

## Preconditions

* The application must be stopped/quiescent.
* A verified Backup Set created **before** the change must exist.
* The operator must have local administrative access.

## Procedure

1. Confirm the Backup Set is intact:

   ```powershell
   iso-assistant backup verify --backup-set data\backups\pre-upgrade
   ```

2. Stage a restore candidate (non-destructive):

   ```powershell
   iso-assistant restore stage --backup-set data\backups\pre-upgrade `
     --database-target data\iso_assistant.db `
     --upload-target data\uploads `
     --export-target data\exports `
     --staging-parent data\staging `
     --operator-confirmed
   ```

3. Inspect the recovery journal (read-only):

   ```powershell
   iso-assistant restore inspect --journal-path data\staging\<operation>\journal.json `
     --operation-id <operation-id> --backup-set-id <backup-set-id> `
     --staging-parent data\staging --safety-backup-parent data\backups\safety
   ```

4. Activate the staged restore (destructive; requires typed confirmation
   `RESTORE <backup-set-id>` and maintenance confirmation):

   ```powershell
   iso-assistant restore activate --backup-set data\backups\pre-upgrade `
     --backup-set-id <backup-set-id> `
     --staged-restore-path data\staging\<candidate> `
     --database-target data\iso_assistant.db `
     --upload-target data\uploads `
     --export-target data\exports `
     --staging-parent data\staging `
     --safety-backup-parent data\backups\safety `
     --journal-path data\staging\<operation>\journal.json `
     --maintenance-confirmed `
     --confirmation "RESTORE <backup-set-id>"
   ```

5. Verify the restored database:

   ```powershell
   iso-assistant readiness
   iso-assistant diagnostics
   ```

## Compatibility

* A Backup Set can only be restored to a compatible application/schema version.
* If the Backup Set schema is older than the code, run `iso-assistant migrate`
  after restore (with a fresh backup).
* Downgrade of an application on a newer schema is not supported; restore the
  matching Backup Set instead.

## Limitations

* Automatic rollback is **not** provided by the architecture.
* Irreversible migrations require a Backup Set restore.
* The restore activation path is destructive and must be run only by an
  authorized operator during maintenance.
````


## `docs/SUPPORTED_ENVIRONMENTS.md`

````markdown
# Supported Environment Matrix

| Component | Supported | Notes |
|---|---|---|
| Python | 3.11+ | `requires-python = ">=3.11"` |
| Operating system | Windows, Linux | Single-host only |
| Database | SQLite (embedded) | WAL mode, foreign keys enforced |
| Application server | Streamlit single process | `--server.headless true` for hosts |
| LLM provider | `mock`, `openai`, `ollama` | `mock` requires no external service |
| Deployment profile | Local Development, Local/Single-Host | See `docs/DEPLOYMENT.md` |
| Containerization | Not required / not provided | Docker is optional and unsupported as a deployment unit |
| Kubernetes / distributed | Not supported | Single-process SQLite architecture |
| Multi-worker SQLite | Not supported | Would require a different database architecture |

## Explicitly out of scope

* Kubernetes, service mesh, distributed tracing backends.
* Multi-node or multi-tenant SaaS deployment.
* Automatic zero-downtime upgrades.
* Cloud-managed database backends.

## Change control

Changing the Python version, dependency versions or the database engine requires
a new deployment/upgrade review; this milestone does not authorize those changes.
````
