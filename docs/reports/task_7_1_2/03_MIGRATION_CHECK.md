# Migration Check — Task 7.1.2

## Version

`SCHEMA_VERSION = 2`

```python
MIGRATIONS = (
    Migration(version=1, name="baseline", func=_baseline),
    Migration(version=2, name="document_intelligence", func=_document_intelligence),
)
```

## Migration 2 behavior

Creates, if absent:

* `document_classifications`
  * unique index `uq_document_classification_document(document_id)`
  * index `ix_document_classifications_project(project_id)`
* `document_sections`
  * unique index `uq_document_section_key(document_id, section_key)`
  * indexes on `(document_id, order_index)` and `project_id`
* `document_passages`
  * unique index `uq_document_passage_key(document_id, passage_key)`
  * indexes on `(document_id, order_index)`, `(project_id, order_index)`,
    and `section_key`

All statements are additive and idempotent. No `DROP`, no data rewrite.

## Verification

* Fresh database: migrations 1 and 2 applied; schema version 2.
* Reapply: no pending migrations; schema version remains 2.
* Pre-versioning database with model tables already present: migration 2 is a
  no-op for existing tables and records version 2.
* `PRAGMA integrity_check` and `foreign_key_check` pass via
  `verify_integrity()`.
* Integration test `test_migration_is_idempotent_and_retrieval_works` applies
  migration 2 twice and then processes/retrieves a document successfully.