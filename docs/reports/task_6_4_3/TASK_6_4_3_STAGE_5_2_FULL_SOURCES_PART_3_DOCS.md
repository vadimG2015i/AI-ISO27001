# TASK 6.4.3 Stage 5.2 Full Sources — PART_3_DOCS

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`

Complete documentation contents for Stage 5.2. No abbreviations or ellipses.

## Documentation 1: `docs/USER_GUIDE_BACKUP_RESTORE.md`

```text
# User Guide — Backup & Restore

## Purpose

The Backup & Restore workspace lets administrators create and verify Backup
Sets, stage and activate restores, and inspect recovery journals through the web
interface. Every operation is executed by the existing Backup & Restore services;
the UI never touches SQLite or the filesystem directly.

## Required rights

- Role: `ADMINISTRATOR`.
- Permission: `RESTORE_EXECUTE`.
- A valid, non-revoked server-side session. The UI builds the `UserContext` from
  the authenticated session only; it is never read from forms or query
  parameters.

Non-administrators cannot see or invoke these operations, and the service layer
rejects them fail-closed.

## Creating a Backup Set

1. Open **Administration → Backup & Restore → Backup Management**.
2. Enter the destination directory (within the configured backup root).
3. Confirm the application is offline/quiescent.
4. Select **Create Backup Set**.

The maintenance confirmation is an operator statement. The application does not
detect all writers and there is no technical write gate.

The result shows the Backup Set ID, status, file count, and size. Success is
shown only after the service reports verified completion.

## Verifying a Backup Set

Select a Backup Set and choose **Verify**. The page shows manifest validation,
database integrity, file inventory, checksum results, missing/orphan files, and
warnings. A failed mandatory verification blocks restore.

## Preparing a restore

1. Open **Restore Workspace**.
2. Select a Backup Set.
3. Enter the target database, uploads, and exports paths.
4. Confirm the restore intent and run **Preflight and stage**.

Staging is isolated and does not modify live data. If staging is not
`restore_staged_verified`, activation is unavailable.

## Restore preview and activation

The preview shows the Backup Set ID, staging operation ID, targets, safety
backup parent, journal location, and warnings. Activation requires:

- maintenance/offline confirmation;
- exact typed confirmation `RESTORE <backup-set-id>`;
- successful staging and server-side RBAC.

Activation is guarded against double and concurrent runs per Backup Set.

## Interpreting the result

Activation, rollback, and journal statuses are shown separately. Do not treat a
successful physical rollback as a complete journal, or a degraded journal as a
failed rollback.

## Recovery inspection

**Recovery Status** runs the read-only `inspect_recovery()`. It never performs
recovery, rollback, deletion, or journal modification, and it is not an
authorization for destructive action.

- `incomplete_activation`: do not start the application; reverse the journaled
  renames from the rollback directory or restore from the safety Backup Set.
- `incomplete_rollback`: some resources may be new and some old; use the journal
  per-rename records to determine the next safe step.
- `invalid_evidence`: malformed, truncated, or mixed-operation journal; manual
  investigation is required. Do not run destructive commands.

## Limitations

- Maintenance confirmation is an operator assertion; there is no write gate.
- Restore is not globally atomic across SQLite and the filesystem.
- No automatic crash recovery.
- Recovery inspection does not perform recovery.
- Retention and automatic scheduling are not part of this module.
- Audit uses the existing service log and the external recovery journal; the
  project-scoped `AuditLogger` is not used for global backup operations, and no
  guarantee is made that audit survives replacement of the database.
```

## Documentation 2: `docs/CLI_BACKUP_RESTORE.md`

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
