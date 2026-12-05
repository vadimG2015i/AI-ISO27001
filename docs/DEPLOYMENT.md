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