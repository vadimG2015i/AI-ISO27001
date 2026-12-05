# TASK 6.2.4 — Document Provenance, Source Coordinates & Evidence Navigation — Implementation Report

Status: **IMPLEMENTED (offline tests green; no live LLM run)**
Date: 2026-11-26
Scope: script/source implementation and tests only.

## 1. Objective

Give every extracted document a lossless provenance trail so that a finding's
evidence quote can be traced back to its **original source location** (PDF page,
DOCX paragraph/heading/table cell, XLSX sheet/cell) and displayed in the Findings
Review UI. Legacy records without provenance keep working (no fabricated
coordinates).

## 2. Architecture

```
Extractor (PDF/DOCX/XLSX)
  -> ExtractedDocument.text  (normalized "prepared" text)
  -> ExtractedDocument.segments: list[TextSegment]   (raw offsets + element coords)
        -> prepare handler: _normalize_with_anchors + _remap_segments (bisect)
        -> chunk handler: segments carried through unchanged (TextSegmentBatch)
        -> analyze handler: use_segments(...) ContextVar
              -> SemanticDocumentAnalyzer -> AnalysisRecord.segments
        -> FindingsService.persist_from_analysis
              -> Evidence (quote, absolute offsets)
              -> EvidenceSourceLocation (per overlapping segment, clipped)
        -> FindingsService.list_source_locations -> EvidenceSourceLocationView
        -> ui.findings_review.evidence_rows(view, locations)
```

Design boundaries respected: no second findings/evidence/RBAC system; provenance
is additive; the generic Automation Core stays ISO-agnostic (segments are plain
data); no new dependencies.

## 3. Provenance model

`TextSegment` (dataclass in `extractors/base.py`) fields:
`segment_index`, `element_type` (`PAGE`/`PARAGRAPH`/`HEADING`/`TABLE`/`TABLE_CELL`/
`WORKSHEET`/`CELL`), `text`, `raw_start`, `raw_end`, and optional coordinates
(`page_number`, `paragraph_index`, `sheet_name`, `cell_address`, `table_index`,
`row_index`, `column_index`).

Guarantee enforced by tests: for every segment,
`raw_text[raw_start:raw_end] == segment.text`.

## 4. Files created

| File | Purpose |
|---|---|
| `tests/unit/test_provenance_extraction.py` | Real PDF/DOCX/XLSX provenance extraction tests |
| `tests/integration/services/test_source_locations.py` | Source-location resolution, legacy, isolation tests |
| `docs/reports/TASK_6.2.4_DOCUMENT_PROVENANCE_REPORT.md` | This report |

## 5. Files modified

| File | Change |
|---|---|
| `src/iso_assistant/extractors/base.py` | Added `TextSegment` dataclass + `ExtractedDocument.segments` |
| `src/iso_assistant/extractors/pdf_extractor.py` | Emit one `PAGE` segment per page |
| `src/iso_assistant/extractors/docx_extractor.py` | Emit `PARAGRAPH`/`HEADING`/`TABLE_CELL` segments (table/row/column) |
| `src/iso_assistant/extractors/xlsx_extractor.py` | Emit `WORKSHEET`/`CELL` segments with `cell_address` |
| `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` | Added `TextSegmentBatch` (Pydantic, `extra="forbid"`) and `TextSegmentModel` |
| `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` | Output `segments` as `TextSegmentBatch` |
| `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` | `_normalize_with_anchors` + `_remap_segments` (raw→prepared offsets) |
| `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` | Carry `TextSegmentBatch` through unchanged |
| `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` | Publish segments via `use_segments` (lazy import avoids circular import) |
| `src/iso_assistant/analysis/collector.py` | `use_segments`/`get_current_segments`; `AnalysisRecord.segments` |
| `src/iso_assistant/analysis/analyzer_adapter.py` | Pass segments into `AnalysisRecord` |
| `src/iso_assistant/db/models.py` | Added `EvidenceSourceLocation` |
| `src/iso_assistant/db/connection.py` | Additive `evidence_source_locations` table creation |
| `src/iso_assistant/services/findings_service.py` | `_build_source_locations`, `list_source_locations`, `_source_location_view` |
| `src/iso_assistant/analysis/findings.py` | `EvidenceSourceLocationView` DTO |
| `ui/findings_review.py` | Evidence table merges source-location coordinates |

## 6. Offset mapping

Extraction records **raw** offsets into `raw_text`. Preparation normalizes text
and records an anchor index (`_normalize_with_anchors`). `_remap_segments` maps
each raw `(start, end)` to prepared offsets with `bisect_left`, drops empty
ranges, and preserves all element coordinates. Chunking carries the batch
unchanged; analysis publishes it through a `ContextVar` so the analyzer adapter
can attach it to `AnalysisRecord`.

## 7. Persistence & service

`EvidenceSourceLocation` is project-scoped (FK to evidence/document) and stores
element type, coordinates, raw and prepared ranges. `_build_source_locations`
clips each overlapping segment to the evidence quote range and sorts by
`prepared_start`. `list_source_locations` revalidates the trusted context and
project scope, returning `EvidenceSourceLocationView` DTOs. Legacy records with
no segments return an empty list (no fabricated coordinates). A missing document
yields `document_id=None` without crashing.

## 8. UI evidence navigation

`evidence_rows(view, locations)` groups source locations by `evidence_id` and
renders page/sheet/cell/table/paragraph coordinates, falling back to the
evidence's own page/section and finally to "fragment only". `_render_details`
loads locations best-effort; failure never blocks the review screen.

## 9. Security

* All source-location reads go through `FindingsService` with
  `require_trusted_context` + `VIEW_PROJECT` + `require_project_access`.
* Cross-project access (including forged finding IDs) raises
  `UnauthorizedActionError` (covered by `test_source_locations_project_isolation`).
* No secrets or full document text are logged.

## 10. Testing

New tests:
* `tests/unit/test_provenance_extraction.py` (3) — real generated PDF (2 pages),
  DOCX (heading/paragraph/table cells), XLSX (sheets/cells); asserts
  `raw_text` slice equality and coordinates.
* `tests/integration/services/test_source_locations.py` (5) — single/multiple
  ordered locations, legacy record, missing document, project isolation.
* `tests/integration/test_findings_review_ui.py` (3) — list, details with
  coordinates, applying a decision.

Command:
`pytest tests/unit/test_provenance_extraction.py tests/integration/services/test_source_locations.py tests/integration/test_findings_review_ui.py`
-> 11 passed.

Regression (analysis, services, automation tasks, extractors, E2E workflow, UI):
307 passed.

Static checks: `ruff check` clean on all new/changed files; `py_compile` OK.

Full-suite note: the repository working tree already contains unrelated failing
tests (strict session revalidation, invalid PDF fixtures, helper bugs). These are
pre-existing and unrelated; no new failures were introduced.

## 11. Live provider verification

Not performed. No Ollama/OpenAI server was contacted.

## 12. Limitations

* Provenance is only as good as the extractor; scanned/image-only PDFs produce no
  text segments.
* `DocumentChunk` still has no page/section fields; coordinates are resolved via
  `EvidenceSourceLocation`, not the chunk.
* Automatic persistence of the full analysis result from inside the workflow node
  remains a service-layer follow-up (see TASK 6.2.1 §9).
* Live LLM quality unverified.