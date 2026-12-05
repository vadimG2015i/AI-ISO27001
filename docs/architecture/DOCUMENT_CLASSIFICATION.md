# Document Classification

**Project:** AI-ISO27001
**Milestone:** 7.1
**Task:** 7.1.2
**Status:** Implemented
**Date:** 2026-11-28

## 1. Purpose

Classify stored documents into a closed, application-owned taxonomy and persist
the result as a reviewable recommendation. Classification is additive: it does
not change ingestion, extraction, RBAC, or existing analysis behavior.

## 2. Taxonomy

`src/iso_assistant/services/document_taxonomy.py` defines 17 categories plus
`OTHER`. Each category has a stable `code`, a human label, and indicative
keywords. The taxonomy is the only accepted category source:

* `validate_category()` rejects unknown codes.
* AI output is validated against the taxonomy before persistence.
* Adding a category is a local taxonomy change; no schema migration is required
  unless a backfill is desired.

## 3. Data model

Migration `2` (`document_intelligence`) adds three additive tables:

| Table | Purpose | Key constraints |
|---|---|---|
| `document_classifications` | One current classification per document | unique `document_id`; project/document FKs |
| `document_sections` | Detected logical sections | unique `(document_id, section_key)` |
| `document_passages` | Traceable, section-aware passages | unique `(document_id, passage_key)` |

`section_key` and `passage_key` are deterministic
`sha256(prefix + stable offsets + version)[:16]` values. Reprocessing unchanged
content therefore updates rows instead of creating uncontrolled duplicates.

`page_number` is only populated when the extractor actually supplied it. The
current ingestion path does not persist page metadata on `Document`, so page
numbers remain `NULL` rather than being fabricated.

## 4. Classification methods

| Method | Trigger | Behavior |
|---|---|---|
| `RULE` | Default, or AI unavailable/failed | Deterministic keyword scoring; no randomness |
| `AI` | `use_ai=True` with a valid `LLMClient` and model | JSON response validated against taxonomy |
| `MANUAL` | Authorized reviewer correction | Reviewer identity and timestamp recorded |

Status values:

* `CLASSIFIED` — confidence at or above the threshold.
* `NEEDS_REVIEW` — low confidence or no keyword match.
* `FAILED` — no extractable text.
* `PENDING` — reserved for future asynchronous processing.

Review status starts as `PROPOSED`. A classification is a recommendation until
an authorized reviewer accepts it. Manual correction sets `ACCEPTED`.

AI failure never deletes the document and never blocks retrieval: the service
falls back to deterministic keyword classification and records the fallback in
the explanation.

## 5. Service boundary

`DocumentIntelligenceService` (`src/iso_assistant/services/document_intelligence_service.py`)
reuses `DocumentService.get_document()` for access control and the stored
`Document.raw_text` for content. It does not re-implement ingestion or RBAC.

Permissions:

| Operation | Permission |
|---|---|
| Process/classify/index | `RUN_ANALYSIS` |
| Read classification/sections/passages | `VIEW_PROJECT` |
| Retrieve passages | `VIEW_PROJECT` |
| Correct classification | `REVIEW_GAP_ASSESSMENT` |

Project membership is enforced on every entry point. Cross-project access fails
closed.

## 6. Audit

Processing writes `DOCUMENT_CLASSIFIED` and `DOCUMENT_INDEXED`. Manual
correction writes `DOCUMENT_CLASSIFICATION_CORRECTED` with previous and new
category. Audit rows share the caller's transaction.

## 7. Processing semantics

`process_document()` is lazy and explicit; ingestion is unchanged. It:

1. Loads the document through the existing access-controlled service.
2. Builds or reuses the classification.
3. Detects sections from `raw_text` using deterministic Markdown/numbered/roman
   heading heuristics.
4. Segments sections into overlapping passages (target 1000 chars, max 2000,
   100-char overlap).
5. Upserts the classification and atomically replaces derived structure.
6. Commits the business change and audit rows together.

Reprocessing is idempotent for unchanged content.

## 8. UI

`ui/document_workspace.py` exposes classification status, sections, passages,
lexical retrieval, and an authorized correction form. The UI never constructs
SQL or bypasses the service boundary.