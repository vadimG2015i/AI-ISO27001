# TASK 7.8.1-R1 — Migration Appendix

Full raw output: `r1_appendices/D1_migration_index.txt`.

## Schema version

`SCHEMA_VERSION = 15`; migration 15 `project_index_dedup` added. Migration 14
`project_uniqueness` is unchanged.

## Fresh database (migrations 1–15)

```
PRAGMA seq=0 name='sqlite_autoindex_projects_2' unique=1 origin=u
PRAGMA seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk
```

Exactly one unique index on `(name, organization_name)`, from the table
constraint (`origin=u`). The explicit migration index is dropped by migration 15.

## Legacy clean database (1–13, table without constraint, no duplicates)

```
applied -> from=13 to=15 last=(14, 15)
PRAGMA seq=0 name='uq_projects_name_org' unique=1 origin=c
PRAGMA seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk
```

Exactly one unique index, explicit (`origin=c`), because no constraint index
exists.

## Legacy database with duplicates

```
MigrationError: Migration 14 (project_uniqueness) failed: MigrationError.
  caused by: Cannot add projects(name, organization_name) uniqueness:
  1 duplicate group(s) exist: 'Dup'/'Org' (x2).
  Resolve duplicates manually (merge or rename) and re-run the migration.
row count preserved = 3
applied versions = [1..13]   (14 not recorded)
```

## Idempotency

Second `apply_migrations()` on a fresh database applies nothing and leaves one
unique index.

## Downgrade (unchanged, F-AUD-6 accepted)

```
IncompatibleSchemaError: Database schema version 15 is newer than the supported
version 14. Downgrade is not supported; restore a matching Backup Set or upgrade
the application.
```

## Missing projects table

`applied_count=15 to_version=15` — the `has_table` guards keep minimal databases
convergent.