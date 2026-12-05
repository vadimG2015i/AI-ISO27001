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