# Changed Files — Task 7.1.2

## Source

* `src/iso_assistant/db/models.py` — added `DocumentClassification`,
  `DocumentSection`, `DocumentPassage`.
* `src/iso_assistant/db/migrations.py` — `SCHEMA_VERSION = 2`; additive
  `document_intelligence` migration.
* `src/iso_assistant/db/repository.py` — added
  `DocumentIntelligenceRepository`.
* `src/iso_assistant/services/document_taxonomy.py` — closed taxonomy and
  deterministic keyword classifier.
* `src/iso_assistant/services/document_intelligence_service.py` — classification,
  processing, correction, section/passage reads, lexical retrieval.
* `src/iso_assistant/constants.py` — added `DOCUMENT_CLASSIFIED`,
  `DOCUMENT_CLASSIFICATION_CORRECTED`, `DOCUMENT_INDEXED`.
* `ui/document_workspace.py` — classification/retrieval/correction UI.

## Tests

* `tests/unit/test_document_intelligence_service.py` — 10 tests.
* `tests/integration/services/test_document_intelligence_service.py` — 1 test.
* `tests/unit/test_migrations.py` — version expectations made schema-version
  agnostic.
* `tests/unit/test_readiness_service.py` — newer-schema simulation uses
  `SCHEMA_VERSION + 1`.
* `tests/unit/test_upgrade_service.py` — expected version uses `SCHEMA_VERSION`;
  downgrade simulation uses `SCHEMA_VERSION + 1`.
* `tests/integration/test_deployment_upgrade.py` — expected applied versions use
  `MIGRATIONS`; schema version uses `SCHEMA_VERSION`.
* `tests/integration/test_operational_acceptance.py` — schema version uses
  `SCHEMA_VERSION`.

## Documentation

* `docs/architecture/DOCUMENT_CLASSIFICATION.md`
* `docs/architecture/PASSAGE_RETRIEVAL.md`
* `docs/reports/TASK_7_1_2_DOCUMENT_CLASSIFICATION_RETRIEVAL.md`
* `docs/reports/task_7_1_2/*`