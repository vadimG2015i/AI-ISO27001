# TASK 05.5 — Migration assessment, backup/restore & PostgreSQL readiness

## 1. Migration mechanism assessment (Alembic)

### Current state
- No Alembic configuration (`alembic.ini`), no migration environment, no versioned revision history in the repository.
- Schema evolution is handled by `Base.metadata.create_all(...)` plus bespoke additive compatibility in `db.connection`:
  - `_add_missing_columns` for whitelisted nullable/default-safe `gap_assessments` AI provenance columns.
  - Best-effort `AIRiskDraftRun.__table__.create(checkfirst=True)`.
  - Strict compatibility checks only for `documents` and `gap_assessments` column presence; `DatabaseSchemaError` on unsupported drift.
- `init_db()` is safe for repeated invocation on compatible schemas but does **not** provide versioned, reversible, or cross-table constraint migrations.

### Alembic feasibility for existing installs
- **Feasible in principle, but not safe to introduce ad hoc in 05.5.** Existing user databases may have unknown historical states (including legacy FK actions such as `audit_logs.project_id ON DELETE CASCADE`) and no recorded schema revision.
- Safe adoption would require: (a) full schema introspection and baseline revision generation per install class, (b) `alembic stamp` strategy for already-initialized DBs, (c) explicit handling of SQLite limitations (table rebuilds needed for FK/constraint/type/nullability changes), (d) backup/verification gates, and (e) migration tests against representative legacy snapshots. None of these can be assumed complete now.
- **Decision:** do **not** introduce Alembic in 05.5. For existing installs, prefer **additive, non-destructive compatibility + read-only diagnostics + operator-managed backup/recovery**. Alembic should be a separate, planned change with baselining/stamping and SQLite table-rebuild-safe revisions.

### Schema states (must be distinguished before upgrade/migration)
- **Fresh installation:** empty or newly initialized database created by current `init_db()` / `create_all` with current model expectations. Safe to initialize and apply future additive, compatible changes.
- **Known existing schema:** database whose structure, compatibility checks, and diagnostics are understood and match (or are safely additive-compatible with) the running application version. Upgrades must still be backup-first and diagnostics-verified.
- **Partially migrated schema:** database missing expected additive elements or containing known historical drift that can be identified and remediated only through explicit, reviewed, non-destructive steps. Do not assume success; require backup, diagnostics, targeted remediation, and verification.
- **Unknown or incompatible schema:** schema version/history cannot be determined confidently, or diagnostics/compatibility checks show unsupported drift (including unsafe legacy constraints). **Unknown or incompatible schemas must not be silently upgraded, auto-repaired, or stamped as current.** Stop, back up, inspect offline, and use a managed migration/recovery plan.

### Recommended migration path (without Alembic, 05.5-safe)
1. Always back up the SQLite file (and verify backup) before any upgrade.
2. Classify the database state (fresh / known / partially migrated / unknown or incompatible) using read-only diagnostics: `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, table/column/FK inspection, and audit-durability check for `audit_logs.project_id` ON DELETE action.
3. Apply only additive, nullable/default-safe changes through controlled code paths on known/compatible schemas; never recreate/drop user tables automatically.
4. If unsafe legacy constraints exist (e.g. audit FK cascade) or the schema is partially migrated/unknown/incompatible, do not auto-repair destructively and do not stamp current: block risky operations, export/backup, and perform a managed offline migration (create new schema, copy data in dependency order, preserve IDs/timestamps/audit rows, rebuild FKs/indexes, verify counts/checks, swap atomically with backup retained).
5. Add Alembic later only after establishing a trusted baseline and tested revision chain; existing databases must be explicitly baselined/stamped only when their state is known and verified (never for unknown or incompatible schemas).

## 2. Backup and restore (SQLite)

### Safe backup procedure (file-backed SQLite)
- **Preferred:** use the SQLite online backup API (implemented as `backup_sqlite_database(...)` in `iso_assistant.db.connection` / exported from `iso_assistant.db`) which is WAL-aware and reads from a consistent snapshot without mutating source data.
- Preconditions: source is a file-backed SQLite DB (not `:memory:`), destination differs from source, sufficient disk space, and process has read access to source / write access to destination.
- Operational guidance: for highest assurance, quiesce writes (stop app/services) before backup; if backing up live, use the online backup API and also retain/copy WAL context as appropriate for your environment. Store backups with restricted permissions (DB may contain sensitive evidence metadata and security records).
- Verify backup: open read-only and run `PRAGMA integrity_check` and `PRAGMA foreign_key_check`; confirm expected critical tables/row counts as needed.

### Safe restore procedure
- **Never restore over a running database.** Stop the application and all writers first.
- Restore using `restore_sqlite_database_backup(...)` or a controlled file copy to the target path only with explicit operator intent and `overwrite=True` where appropriate.
- Remove or invalidate stale `-wal`/`-shm` sidecars when replacing the main DB file (helper removes destination sidecars before copy) to avoid WAL mismatch/corruption.
- After restore: run diagnostics/integrity checks, confirm schema compatibility, and validate application startup against a non-production environment first when possible.
- Keep the pre-restore database and backup artifacts until post-restore verification is complete.

### Limitations
- In-memory databases are unsupported for file backup/restore helpers.
- Backups protect the DB file; uploaded document binaries in storage paths must be backed up separately for full recoverability.
- No automatic scheduled backup, encryption-at-rest, or off-host replication is provided by application code.

## 3. PostgreSQL readiness assessment

### SQLite-specific behaviors in current implementation
- PRAGMA management on connect: `foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout` (SQLite-only semantics).
- Concurrency/locking patterns assume SQLite writer behavior: explicit `BEGIN IMMEDIATE` in bootstrap, user management, and authentication flows for serialized write transactions.
- Schema evolution relies on SQLite-tolerant `create_all` + `ALTER TABLE ADD COLUMN` additive path and runtime inspection via `PRAGMA foreign_key_list` / `PRAGMA integrity_check` / `PRAGMA foreign_key_check`.
- Type affinities and datetime behavior differ (SQLite stores dynamic types; naive/aware datetime handling normalized in code where needed).
- URL/path assumptions (`sqlite:///...`, file path resolution) and file backup/restore tooling are SQLite-specific.

### Gaps/blockers for PostgreSQL
- No dialect-abstracted migration framework/versioning; table rebuilds/constraint changes are the hard case on SQLite but PostgreSQL would need proper migrations.
- `BEGIN IMMEDIATE` and PRAGMA-based diagnostics/backup helpers are not portable as-is (diagnostics helper reports `skipped_non_sqlite` for some checks).
- Connection pooling, transaction isolation, locking semantics, and concurrent admin/bootstrap serialization must be redesigned/validated for PostgreSQL.
- Index/constraint naming, boolean/datetime/text types, and JSON storage/query patterns should be reviewed for PostgreSQL compatibility and performance.
- Deployment would require DSN/config validation, TLS/auth, role/privilege setup, and operational backup tooling (pg_dump/base backups) separate from SQLite helpers.

### Readiness recommendation
- Treat PostgreSQL as **not yet production-ready**. Before adoption: introduce versioned migrations (Alembic with dialect-aware revisions), remove SQLite-only transaction assumptions, add PostgreSQL CI/integration tests, and document operational runbooks for backup/restore, migrations, and concurrency.
