# Milestone 7 — AI Document Intelligence Pipeline

**Project:** AI-ISO27001
**Milestone:** 7.0
**Task:** 7.0.0
**Status:** Planning only — no source changes
**Date:** 2026-11-28

This document defines a staged, observable AI pipeline. It deliberately avoids a
single giant prompt that analyzes a whole document and declares compliance.
Each stage is small, verifiable and independently testable.

---

## 1. Current baseline

* Extraction: `services/document_service.py:73` + `extractors/*` (PDF/DOCX/XLSX).
* Normalization/chunking: `utils/text.py:19`, automation chunk task; workflow uses
  `chunk_size=2000`, `chunk_overlap=200` (`automation/workflows/iso27001.py:91`).
* Analysis: `analysis/engine.py:123` — per-chunk LLM call, JSON parse, offset/quote
  validation, requirement-ref filtering; skips chunks > 8000 chars (`:182`).
* Provider: `llm/contracts.py` + `llm/ollama_adapter.py` / `openai_adapter.py`;
  composition rejects `mock` for real analysis (`runtime/composition.py:182`).
* Persistence: `SemanticAnalysisRun` (`db/models.py:359`), `Finding` (`:422`),
  `Evidence` (`:486`), `EvidenceSourceLocation` (`:529`).
* Gaps: no classification, no section model, no retrieval, no prompt/strategy
  version, no document version, no passage→control link.

---

## 2. Stage overview

| # | Stage | Input | Output | Owner | AI? | Persisted |
|---|---|---|---|---|---|---|
| 1 | Extraction & normalization | File bytes + filename | `ExtractedDocument` (text + segments) | `DocumentService` + extractors | No | `Document.raw_text`, metadata |
| 2 | Document classification | Extracted text + metadata | `DocumentClass` + confidence | `DocumentIntelligenceService` | Yes (structured) | `document_classes` |
| 3 | Section identification | Normalized text + segments | `DocumentSection[]` with offsets | `DocumentIntelligenceService` | Optional | `document_sections` |
| 4 | Passage retrieval | Sections + control/query | Ranked `Passage[]` | `DocumentIntelligenceService` | No (deterministic first) | `document_passages` / chunks |
| 5 | Control-aware context | Passages + control catalog | Bounded context bundle | `DocumentIntelligenceService` | No | `analysis_contexts` |
| 6 | Structured analysis | Context bundle + strategy | Validated `SemanticAnalysisResult` | `SemanticAnalysisEngine` | Yes | `SemanticAnalysisRun` |
| 7 | Evidence candidate extraction | Analysis result | `Evidence` candidates | `FindingsService` | Derived | `evidence` (pending) |
| 8 | Evidence validation | Candidate + source | Verified/Rejected evidence | `EvidenceIntelligenceService` | No | `evidence` + verification |
| 9 | Finding candidate generation | Verified evidence | `Finding` candidates | `FindingsService` | Derived | `findings` (NEW) |
| 10 | Human review | Candidates | Decisions | `FindingsService`/`GapAnalysisService` | No | status + `AuditLog` |

---

## 3. Stage details

### Stage 1 — Extraction & normalization
* **Input:** uploaded file, filename.
* **Output:** `ExtractedDocument` with `TextSegment[]` (page/paragraph/cell/table).
* **Owner:** `DocumentService` + `ExtractorFactory`.
* **Persistence:** `Document` (`raw_text`, `extracted_metadata`, `file_hash`).
* **AI:** none.
* **Validation:** file validator, magic bytes, size/type allowlist, hash dedup.
* **Errors:** `DocumentExtractionError` (cleanup + failure status),
  `DocumentPersistenceError` (rollback).
* **Acceptance:** PDF/DOCX/XLSX produce ordered segments with source coordinates;
  failures never leave orphan files.

### Stage 2 — Document classification
* **Input:** normalized text, metadata, filename.
* **Output:** class ∈ {policy, procedure, standard, evidence, report, other} +
  confidence + rationale refs.
* **Owner:** `DocumentIntelligenceService`.
* **Persistence:** `document_classes` (document_version_id, class, confidence,
  model, prompt_version, created_at).
* **AI:** yes, structured JSON, schema-validated.
* **Validation:** closed enum; low confidence → `other`/needs review; never blocks
  ingestion.
* **Errors:** provider failure → `UNCLASSIFIED`, pipeline continues.
* **Acceptance:** classification is advisory, reproducible with a fixed seed/temp,
  and visible in the workspace.

### Stage 3 — Section identification
* **Input:** normalized text + segments.
* **Output:** `DocumentSection` (heading, level, start/end offsets, parent).
* **Owner:** `DocumentIntelligenceService`.
* **Persistence:** `document_sections`.
* **AI:** optional; deterministic heading/segment heuristics first.
* **Validation:** offsets within document; no fabricated headings.
* **Errors:** no sections → single synthetic section.
* **Acceptance:** section offsets map back to source segments.

### Stage 4 — Passage retrieval
* **Input:** sections, control/query.
* **Output:** ranked `Passage` (section, offsets, quote, score).
* **Owner:** `DocumentIntelligenceService`.
* **Persistence:** `document_passages` or reuse persisted chunks.
* **AI:** no (BM25/keyword + section filter first; embeddings deferred).
* **Validation:** quote is verbatim substring; offsets valid.
* **Errors:** no match → explicit `NO_PASSAGE` (not non-compliance).
* **Acceptance:** retrieval returns passages that contain the query terms and are
  traceable; large documents are processed section-by-section.

### Stage 5 — Control-aware context construction
* **Input:** passages + `ISOControl` (summary/guidance, non-copyrighted).
* **Output:** bounded context bundle (control, passages, document class, limits).
* **Owner:** `DocumentIntelligenceService`.
* **Persistence:** `analysis_contexts` (context_id, inputs, limits).
* **AI:** no.
* **Validation:** max chars, no secrets, no raw provider output.
* **Errors:** context too large → split by section; never silently truncate
  without a warning.
* **Acceptance:** context is reproducible from stored ids; every passage has a
  source reference.

### Stage 6 — Structured analysis
* **Input:** context bundle + strategy.
* **Output:** `SemanticAnalysisResult` (findings with source refs, themes,
  summary, warnings, limitations).
* **Owner:** `SemanticAnalysisEngine`.
* **Persistence:** `SemanticAnalysisRun` (+ prompt/strategy version).
* **AI:** yes, one call per context (not per document).
* **Validation:** Pydantic closed schema; quote/offset verification; requirement
  refs filtered to catalog; unsupported claims dropped with warnings.
* **Errors:** provider timeout/retry; malformed JSON → `COMPLETED_WITH_WARNINGS`
  or `INSUFFICIENT_CONTEXT`; never fabricate.
* **Acceptance:** no finding without ≥1 verified source ref; mock provider cannot
  produce real analysis.

### Stage 7 — Evidence candidate extraction
* **Input:** validated analysis result.
* **Output:** `Evidence` rows (status `PENDING`).
* **Owner:** `FindingsService`.
* **Persistence:** `evidence`.
* **AI:** derived, not a new call.
* **Validation:** quote/offset re-check against stored source.
* **Errors:** invalid candidate dropped with warning.
* **Acceptance:** every candidate has document, offsets, quote.

### Stage 8 — Evidence validation
* **Input:** candidate + source.
* **Output:** `VERIFIED` / `REJECTED` / `CONTRADICTED` + actor.
* **Owner:** `EvidenceIntelligenceService`.
* **Persistence:** evidence verification fields.
* **AI:** no.
* **Validation:** verbatim match, coordinates, duplicate detection, contradiction
  check.
* **Errors:** unverifiable → `REJECTED` with reason.
* **Acceptance:** only verified evidence can support an approved finding.

### Stage 9 — Finding candidate generation
* **Input:** verified evidence.
* **Output:** `Finding` (status `NEW`).
* **Owner:** `FindingsService`.
* **Persistence:** `findings`, `finding_controls`.
* **AI:** derived.
* **Validation:** category closed set; severity only by justified rule; control
  refs valid.
* **Errors:** no verified evidence → no finding.
* **Acceptance:** finding is traceable and never auto-approved.

### Stage 10 — Human review
* **Input:** candidates.
* **Output:** accept/reject/needs-more-evidence + reason.
* **Owner:** `FindingsService` / `GapAnalysisService`.
* **Persistence:** status + `AuditLog` (+ `ReviewDecision` read model).
* **AI:** none.
* **Validation:** permission + allowed transition + project access.
* **Errors:** unauthorized/forbidden transition rejected.
* **Acceptance:** AI cannot set ACCEPTED/REJECTED; every decision is audited.

---

## 4. AI quality and governance

* **Prompt versioning:** `strategy_version` + `prompt_version` in profile and run.
* **Structured outputs:** Pydantic closed schemas (`ai/schemas.py`,
  `analysis/contracts.py`).
* **Validation:** schema, offsets, quotes, requirement refs, allowlist.
* **Hallucination prevention:** no finding without source; unsupported claims
  dropped; `INSUFFICIENT_CONTEXT` is a first-class outcome.
* **Citation requirement:** every finding carries ≥1 `SourceChunkReference`.
* **Confidence:** optional 0–1; never used to auto-approve.
* **Provider failures:** retry/timeout; status `FAILED`/`COMPLETED_WITH_WARNINGS`;
  no fabricated success.
* **Traceability:** provider, model, profile, strategy, prompt version, context id.
* **Human boundary:** AI proposes; humans approve.
* **Reproducibility:** fixed temperature 0.0, stored context/strategy versions.

---

## 5. Compliance status model (Phase F)

Use the existing `ComplianceStatus` (`constants.py:32`) without equating missing
evidence with non-compliance:

| Status | Meaning | Evidence rule |
|---|---|---|
| `NOT_ASSESSED` | No assessment run | No evidence considered |
| `INFORMATION_ABSENT` | Document lacks the information | Explicit absence, not proof of failure |
| `INSUFFICIENT_EVIDENCE` | Evidence insufficient/unverified | Pending or rejected evidence |
| `NOT_APPLICABLE` | Control excluded with justification | SoA justification required |
| `OUT_OF_SCOPE` | Outside project scope | Scope record |
| `PARTIALLY_COMPLIANT` | Some verified evidence, gaps remain | ≥1 verified + open gaps |
| `COMPLIANT` | Verified evidence supports the control | All material requirements verified |
| `NON_COMPLIANT` | Verified evidence contradicts the requirement | Verified contradiction |

Rules:
* AI writes `ai_status` only; human approval writes `human_status`.
* Conflicting evidence → `UNDER_REVIEW`, never auto-resolved.
* Final status approver: `APPROVE_GAP_ASSESSMENT` (auditor/admin).
* Assessment versions preserved via snapshots; new documents trigger
  reassessment and a new snapshot.
* Previous findings/reports are never rewritten; they are superseded.

---

## 6. Error handling and observability

* Every stage emits structured logs with `correlation_id`.
* Per-stage status and warnings are stored (run/result JSON).
* Provider errors are typed (`ai/errors.py`, `llm/exceptions.py`).
* Pipeline failures never delete source documents or evidence.
* `INSUFFICIENT_CONTEXT` and `NO_PASSAGE` are normal outcomes, not errors.

---

## 7. Acceptance criteria for the pipeline

1. No finding exists without a verified source passage.
2. No control status is `COMPLIANT`/`NON_COMPLIANT` without verified evidence.
3. Missing evidence yields `INFORMATION_ABSENT`/`INSUFFICIENT_EVIDENCE`.
4. Every AI run records provider/model/profile/strategy/prompt versions.
5. Re-running with the same inputs and strategy is reproducible.
6. A document update marks affected assessments stale and creates a new snapshot
   on reassessment.
7. The report can render the full chain for any finding.