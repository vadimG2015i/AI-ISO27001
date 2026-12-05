# TASK 7.10.2 — Versioned AI Document Pipeline Contract

## Objective

Formalize the existing synchronous document processing stages behind a versioned, typed API without changing document persistence or human-review semantics.

## Version

`DOCUMENT_PIPELINE_CONTRACT_VERSION = "1.0"`.

## Contract models

- `DocumentPipelineRequest`: project, filename, bytes, AI option and force-reindex option. Raw bytes are excluded from `model_dump()` and repr.
- `DocumentIndexRequest`: existing document identifier and indexing options; supports retry without re-upload.
- `PassageEvidenceRequest`: project, stored passage identifier, optional control IDs, origin and mapping reason.
- `PipelineStageError`: stable category/code, retryable flag and safe generic message.
- `PipelineStageResult`: version, stage, status, document ID, output metadata and optional error.
- `DocumentPipelineResult`: overall COMPLETED/PARTIAL/FAILED status, ordered stage results, completed stages and failed stage.

## Stage mapping

| Contract stage | Existing implementation | Output |
|---|---|---|
| INGESTION | `DocumentService.ingest_document` | document ID, filename, extraction status |
| INDEXING | `DocumentIntelligenceService.process_document` | category, section count, passage count |
| EVIDENCE | `PassageEvidenceService.create_from_passage` | evidence ID, source status, control-link count |

The indexing stage includes existing section detection and passage segmentation. The evidence stage optionally associates supplied control IDs through the existing passage-evidence service. The contract does not infer or approve compliance.

## Failure semantics

- Ingestion failure before persistence → FAILED.
- Ingestion committed but post-commit refresh failed → PARTIAL with the known document ID.
- Ingestion succeeded and indexing failed → PARTIAL with the document ID; retry through `index_document`.
- Evidence-stage failure → failed stage result; the caller decides whether to retry or continue.
- No automatic retry of ingestion; duplicate prevention remains authoritative.
- Errors never expose document text, absolute paths or provider payloads.

## Non-goals

No new DB table, pipeline run store, migration, background worker, provider integration, reprocessing job or change to existing chunking/control-mapping rules.
