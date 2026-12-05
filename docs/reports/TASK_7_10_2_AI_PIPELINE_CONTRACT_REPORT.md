# TASK 7.10.2 — Versioned AI Pipeline Contract Completion Report

**Status:** IMPLEMENTED — focused verification passed
**Contract version:** `1.0`
**Database/schema:** unchanged

## 1. Changes

Added:
- `src/iso_assistant/ai/pipeline/contracts.py`
- `src/iso_assistant/ai/pipeline/service.py`
- `src/iso_assistant/ai/pipeline/__init__.py`
- `tests/unit/ai/test_document_pipeline_contract.py`

## 2. Public contract

`DOCUMENT_PIPELINE_CONTRACT_VERSION` is `1.0`. The public API includes `DocumentPipelineRequest`, `DocumentIndexRequest`, `PassageEvidenceRequest`, `PipelineStageError`, `PipelineStageResult`, `DocumentPipelineResult` and `DocumentPipelineService`.

Stages map to existing services:

- INGESTION → `DocumentService.ingest_document`.
- INDEXING → `DocumentIntelligenceService.process_document`; this existing operation performs classification, section detection and passage segmentation/indexing.
- EVIDENCE → `PassageEvidenceService.create_from_passage`; optional control IDs are associated through the existing passage-evidence behavior.

## 3. Partial completion and retry

Ingestion and indexing retain their existing transaction boundaries. If ingestion succeeds and indexing fails, the result is PARTIAL and contains the persisted document ID. The caller can retry indexing with `DocumentIndexRequest` and does not need to re-upload the file. A post-commit ingestion refresh failure also preserves the known document ID and reports PARTIAL.

The adapter does not automatically retry ingestion. Duplicate detection remains authoritative in `DocumentService`. Evidence creation is explicit; the existing service continues to validate stored passage provenance and project scope.

## 4. Error handling

Structured errors use stable categories and safe generic messages. Exception text, absolute paths, document contents and provider payloads are not returned. Provider failures are marked retryable; no automatic retry is performed.

## 5. Tests

New tests cover contract version, validation, excluded content serialization, successful ingestion/indexing, partial result after indexing failure, failed ingestion, safe error messages and evidence/control-link delegation.

Expanded focused suite: **193 passed, 11 skipped, exit 0**. Python compilation: PASS.

## 6. Limitations

The contract adapter is synchronous and uses existing stage-level commits. It does not persist a separate pipeline-run record, add a chunking engine or run live AI provider calls. Streamlit/browser acceptance and Ruff were unavailable. No DB migration or reprocessing of existing documents is included.
