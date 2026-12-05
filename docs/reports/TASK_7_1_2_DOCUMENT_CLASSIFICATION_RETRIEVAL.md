# Task 7.1.2 — Document Classification and Passage Retrieval

**Project:** AI-ISO27001
**Milestone:** 7.1
**Task:** 7.1.2
**Status:** Complete
**Date:** 2026-11-28

## 1. Objective

Implement deterministic document classification and section/passage retrieval
with a versioned additive schema, a closed taxonomy, RBAC-safe service methods,
UI wiring, tests, and documentation. Existing ingestion and analysis behavior
must remain unchanged.

## 2. Delivered

| Area | File |
|---|---|
| Models | `src/iso_assistant/db/models.py` (`DocumentClassification`, `DocumentSection`, `DocumentPassage`) |
| Migration | `src/iso_assistant/db/migrations.py` (`SCHEMA_VERSION = 2`, `document_intelligence`) |
| Repository | `src/iso_assistant/db/repository.py` (`DocumentIntelligenceRepository`) |
| Taxonomy | `src/iso_assistant/services/document_taxonomy.py` |
| Service | `src/iso_assistant/services/document_intelligence_service.py` |
| Audit actions | `src/iso_assistant/constants.py` |
| UI | `ui/document_workspace.py` |
| Unit tests | `tests/unit/test_document_intelligence_service.py` |
| Integration test | `tests/integration/services/test_document_intelligence_service.py` |
| Docs | `docs/architecture/DOCUMENT_CLASSIFICATION.md`, `docs/architecture/PASSAGE_RETRIEVAL.md` |

## 3. Design decisions

* One classification row per document, upserted on reprocessing.
* Deterministic `section_key` / `passage_key` derived from stable offsets and
  version; unchanged content is idempotent.
* Page numbers remain `NULL`; they are never fabricated.
* Rule-based keyword classification is the deterministic default and the
  fallback when AI is unavailable or returns invalid output.
* AI classification is optional, model/provider metadata is recorded, and output
  is validated against the closed taxonomy.
* Manual correction requires `REVIEW_GAP_ASSESSMENT`; processing requires
  `RUN_ANALYSIS`; reads require `VIEW_PROJECT`.
* Retrieval is lexical only, project-scoped, and explainable; no vector DB or new
  dependency.
* Ingestion is untouched; processing is lazy and explicit.
* Migration is additive and idempotent (`CREATE TABLE IF NOT EXISTS`).

## 4. Migration

`SCHEMA_VERSION` moves from `1` to `2`. Migration `2` creates:

* `document_classifications`
* `document_sections`
* `document_passages`

and their unique indexes. It never drops or rewrites existing data. Fresh and
pre-versioning databases converge on version 2. Reapplication is a no-op.

## 5. Verification

Environment: Windows, project `.venv`, `PYTHONPATH=src;.`.

| Check | Result |
|---|---|
| `ruff check` on changed source/tests | PASS |
| Unit suite | **1534 passed, 11 skipped** |
| Integration suite | **330 passed, 6 skipped** |
| New unit tests | 10 passed |
| New integration test | 1 passed |
| Migration tests | PASS |
| Browser RBAC scenario (rerun) | PASS |

Runtime smoke: classification, section/passage listing, lexical retrieval, and
manual correction were exercised through the service in unit and integration
tests using isolated in-memory databases. No production data was touched.

## 6. Acceptance mapping

| Requirement | Evidence |
|---|---|
| Deterministic classification | `test_keyword_classifier_is_deterministic`, `test_process_document_classifies_and_indexes` |
| Idempotent reprocessing | `test_reprocessing_is_idempotent` |
| AI validated / fallback | `test_ai_classification_is_validated`, `test_ai_failure_falls_back_to_rules` |
| RBAC and project isolation | `test_manual_correction_requires_review_permission`, `test_retrieve_enforces_project_isolation` |
| Traceable retrieval | `test_retrieve_is_lexical_and_filtered`, integration retrieval offsets |
| Additive migration | `test_migration_is_idempotent_and_retrieval_works`, migration tests |
| Ingestion unchanged | Full unit/integration suites pass without ingestion changes |

## 7. Residual limitations

* Page-level citation requires extractor page metadata that is not persisted on
  `Document` in this release.
* Retrieval is lexical; semantic ranking is a future additive layer.
* Section detection is heuristic over `raw_text`; rich extractor segment
  metadata is not yet persisted.
* No automatic evidence creation from retrieval.

## 8. Git

No commit, push, or destructive Git operation was performed. Working-tree
changes remain uncommitted for review.

`git status --porcelain` entry count: **188 before → 193 after** (baseline file:
`C:\Users\home\AppData\Local\Temp\kilo\gitstatus_700_before.txt`). The increase
reflects the new service, tests, architecture documents, report, and appendix
directory; no existing tracked file was deleted by this task.

## Appendix

* `task_7_1_2/01_CHANGED_FILES.md`
* `task_7_1_2/02_TEST_EVIDENCE.md`
* `task_7_1_2/03_MIGRATION_CHECK.md`