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