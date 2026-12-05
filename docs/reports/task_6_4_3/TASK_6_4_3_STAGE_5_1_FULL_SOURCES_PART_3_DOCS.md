# TASK 6.4.3 Stage 5.1 Full Sources — PART_3_DOCS

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`

Complete documentation contents for the Stage 5.1 admin CLI. No abbreviations or ellipses.

## Documentation 1: `docs/CLI_BACKUP_RESTORE.md`

```text
# Backup & Restore CLI

Administrative CLI for the already-implemented Backup Set, Restore Staging, and
Restore Activation services. The CLI is a thin adapter: all verification,
path-safety, RBAC, and journaling rules live in the services.

## Requirements

- Local administrator account (`ADMINISTRATOR` role).
- The `RESTORE_EXECUTE` permission (granted to administrators).
- Interactive authentication; passwords are read with `getpass` and never
  accepted as command-line arguments.
- The application must be offline/quiescent for backup snapshots and restore
  activation. The operator confirms this explicitly; it is not technical
  quiescence and there is no application write gate.

## Commands

### Backup

Create a verified Backup Set in an explicit directory (never overwrites an
existing Backup Set):

```
iso-assistant backup create --destination /backups/set-1 --offline-confirmed
```

Verify a Backup Set and print a safe summary:

```
iso-assistant backup verify --backup-set /backups/set-1
```

### Restore

Stage a restore candidate (read-only preflight, no live changes):

```
iso-assistant restore stage \
  --backup-set /backups/set-1 \
  --database-target /data/live.db \
  --upload-target /data/uploads \
  --export-target /data/exports \
  --staging-parent /data/staging \
  --operator-confirmed
```

Activate a staged restore (destructive; requires typed confirmation and
maintenance confirmation):

```
iso-assistant restore activate \
  --backup-set /backups/set-1 \
  --backup-set-id <backup-set-id> \
  --staged-restore-path /data/staging/restore-staging-<id> \
  --database-target /data/live.db \
  --upload-target /data/uploads \
  --export-target /data/exports \
  --staging-parent /data/staging \
  --safety-backup-parent /data/safety \
  --journal-path /data/journal.jsonl \
  --maintenance-confirmed \
  --confirmation "RESTORE <backup-set-id>"
```

The confirmation must be exactly `RESTORE <backup-set-id>`.

Inspect an external recovery journal (read-only, never authorizes recovery):

```
iso-assistant restore inspect \
  --journal-path /data/journal.jsonl \
  --operation-id <operation-id> \
  --backup-set-id <backup-set-id> \
  --staging-parent /data/staging \
  --safety-backup-parent /data/safety
```

## Order of operations

1. `backup create` (offline confirmed).
2. `backup verify`.
3. `restore stage` (operator confirmed).
4. Review the staging result; do not activate if staging failed.
5. `restore activate` with exact confirmation and maintenance confirmation.
6. If activation is incomplete, use `restore inspect` and follow the printed
   next safe step.

## Exit codes

- `0` success (or, for `inspect`, a completed read-only analysis).
- `1` operation failure, verification failure, or unsafe input.
- `130` cancelled.

## Warnings and limitations

- Maintenance/offline confirmation is an operator assertion, not technical
  quiescence. There is no application write gate.
- Activation is not cross-resource atomic and not power-loss durable.
- No automatic crash recovery. `restore inspect` only analyzes the journal; a
  successful inspection is never an authorization to recover.
- On `incomplete_activation`, `incomplete_rollback`, or ambiguous filesystem
  evidence, an operator must investigate manually and either reverse the
  journaled renames from the rollback directory or restore from the safety
  Backup Set. Do not run destructive commands on ambiguous evidence.
- The CLI never prints passwords, secrets, document contents, or personal data.
  Absolute paths are printed only where the operator supplied them.
```
