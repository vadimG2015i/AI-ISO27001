# TASK 7.8.1-R1-RECONCILIATION — Migration Appendix

Full raw output: `reconciliation_appendices/REC_D3_migration_index.txt`.
Migration source: `reconciliation_appendices/REC_A2_db_migrations.py`
(SHA-256 `91409A99…A2347DD`).

## Schema version

`SCHEMA_VERSION = 15` (`migrations.py:53`). Migrations 14 and 15 registered at
`migrations.py:1561-1568`.

## Fresh database (1–15)

```
PRAGMA seq=0 name='sqlite_autoindex_projects_2' unique=1 origin=u
PRAGMA seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk
```

One unique index on `(name, organization_name)`, constraint autoindex.

## Legacy clean database (1–13, no constraint, no duplicates)

```
applied -> from=13 to=15 last=(14, 15)
PRAGMA seq=0 name='uq_projects_name_org' unique=1 origin=c
PRAGMA seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk
```

One unique index, explicit migration index.

## Legacy duplicates

```
MigrationError: Migration 14 (project_uniqueness) failed: MigrationError.
  caused by: Cannot add projects(name, organization_name) uniqueness:
  1 duplicate group(s) exist: 'Dup'/'Org' (x2).
  Resolve duplicates manually (merge or rename) and re-run the migration.
row count preserved = 3
applied versions = [1..13]
```

## Idempotency / already at 15 / missing table

- Second apply: no pending migrations, one index.
- Already at 15: no-op.
- Missing `projects`: `applied_count=15 to_version=15`.

## Downgrade (F-AUD-6, accepted)

```
IncompatibleSchemaError: Database schema version 15 is newer than the supported
version 14. Downgrade is not supported; restore a matching Backup Set or upgrade
the application.
```