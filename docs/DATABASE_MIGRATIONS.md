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