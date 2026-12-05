# TASK 6.4.3 Stage 1 — Backup & Recovery Contracts and Architecture

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 1 design only. No application code, tests, configuration, dependencies, database schema, or Git history changed.

## 1. Status

PASS — design specification complete. Implementation is not started.

## 2. Scope

Stage 1 defines the target Backup, Restore & Recovery architecture based on the accepted Stage 0 discovery. It does not implement any component and does not execute backup or restore.

## 3. Existing Baseline Confirmed

- SQLite is the only implemented database backend.
- `backup_sqlite_database()` uses the SQLite online backup API.
- `restore_sqlite_database_backup()` is a file-copy helper with limited safety.
- `get_database_diagnostics()` provides read-only integrity and FK checks.
- `UserContext` is session-bound and revalidated through `require_trusted_context()`.
- Existing roles are `ISMS_ANALYST`, `RISK_OWNER`, `ISMS_AUDITOR`, and `ADMINISTRATOR`.
- Existing permissions do not include backup or restore.
- Existing audit actions do not include backup or restore.
- The CLI has interactive administrator authentication through `_with_temp_admin_session()`, but no backup/restore command.
- No manifest, retention, file backup, RBAC, audit, or runbook exists.

## 4. Key Design Decisions

### Backup Set

A Backup Set includes the SQLite DB, `upload_dir`, and `export_dir`. `standards_dir` is excluded by default and may be included only explicitly. The backup root is excluded to prevent recursion.

### Format

A directory-based Backup Set with a manifest and SHA-256 sidecar is recommended. It supports atomic publication by directory rename, per-file verification, and selective recovery. A single archive is not recommended as the source of truth.

### Consistency

The DB and filesystem cannot be one atomic transaction. The supported protocol is offline quiesce: stop writers, close DB connections, back up the DB, copy files, verify, then publish. Online backup with active writers is not supported until a maintenance gate exists.

### Manifest

The manifest is versioned and contains Backup Set ID, timestamps, app/DB/schema fingerprints, WAL mode, DB checksum and integrity result, relative file inventory with sizes and SHA-256, counts, status, operator, and manifest checksum. The manifest checksum detects corruption, not authenticity.

### Statuses

`creating`, `completed`, `verified`, `corrupt`, `incomplete`, `incompatible`, `unavailable`.

### Service Layer

Proposed contracts: `BackupService`, `BackupManifest`, `BackupVerificationService`, `BackupInventoryService`, `RestoreValidationService`, `RestoreService`, and `RetentionService`. Existing SQLite helpers remain low-level building blocks.

### Restore

Restore requires a verified Backup Set, schema compatibility, no active target connections, enough free space, typed confirmation, a safety copy, temporary preparation, post-restore smoke checks, and audited completion. Rollback uses the safety copy. The operation is not globally atomic across DB and multiple directories.

### RBAC and Audit

Proposed new permissions: `BACKUP_CREATE`, `BACKUP_VIEW`, `BACKUP_VERIFY`, `RESTORE_EXECUTE`, `RETENTION_MANAGE`, initially administrator-only. Proposed audit actions cover backup, verification, restore, and retention. No `--admin` bypass is allowed.

### Retention and RPO/RTO

Missing retention values are conservative: no automatic deletion. Proposed local RPO/RTO are 24 hours / 4 hours, explicitly unapproved. The last verified Backup Set must never be deleted.

## 5. Documents Created

- `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md`
- `docs/deployment/BACKUP_RESTORE_POLICY.md`
- `docs/reports/TASK_6_4_3_STAGE_1_BACKUP_RESTORE_DESIGN.md`

No source, test, `.env`, dependency, or schema file was created or changed.

## 6. Git Status

`git status --short` before work was captured and matched the existing uncommitted working tree. After work, the status was unchanged because all new documents are under the already-untracked `docs/` tree. No commit, push, reset, checkout, clean, restore, or stash was performed.

## 7. Safety Confirmation

- No backup, restore, overwrite, delete, or migration was executed.
- No restore was attempted on a test copy or user DB.
- No application code, tests, configuration, dependencies, or schema changed.
- No package installation or update.
- No destructive Git operation.
- No commit or push.
- Working tree preserved.

## 8. Open Decisions Before Stage 2

1. Approve offline-only backup or require a maintenance gate.
2. Approve backup storage root and permissions.
3. Approve retention values and RPO/RTO.
4. Decide whether `standards_dir` is included.
5. Decide whether manifest authenticity requires a digital signature.
6. Define how post-restore audit is completed when the restored DB replaces the authenticated session.
7. Approve the proposed permission and audit action names.

Stage 2 implementation should not begin until this design is reviewed.