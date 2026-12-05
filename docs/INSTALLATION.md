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