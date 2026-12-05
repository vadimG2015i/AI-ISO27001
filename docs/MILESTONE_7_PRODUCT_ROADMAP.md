# Milestone 7 — Product Roadmap

**Project:** AI-ISO27001
**Milestone:** 7.0
**Task:** 7.0.0
**Status:** Planning only — no source changes
**Date:** 2026-11-28

Milestone 6.4 closed the infrastructure work. Milestone 7 evolves the product
from "secure, operable platform" to "intelligent ISO 27001 compliance
assistant". This roadmap is dependency-aware and reuses existing services.

---

## 1. Capability assessment (Phase B)

Legend: **I** implemented · **P** partial · **T** prototype/placeholder ·
**N** planned/missing.

### B1. Document Intelligence

| Capability | Status | Evidence / gap |
|---|---|---|
| PDF/DOCX/XLSX extraction | I | `extractors/*`, `document_service.py:73` |
| Extraction failure handling | I | cleanup + typed errors (`document_service.py:213-279`) |
| Document metadata | I | `Document.extracted_metadata` (`models.py:92`) |
| Document classification | N | no class field/service |
| Chunking | I | `utils/text.py:19`; 2000/200 (`iso27001.py:91`) |
| Chunk persistence | N | chunks live in workflow output, not tables |
| Document versioning | N | no version column/table |
| Duplicate detection | I | SHA-256 unique (`models.py:79`) |
| Source location preservation | I | `EvidenceSourceLocation` (`models.py:529`) |
| Relevant passage retrieval | N | no retrieval; fixed chunks |
| Large document handling | P | 8000-char skip (`engine.py:182`); no streaming |

### B2. Evidence Intelligence

| Capability | Status | Evidence / gap |
|---|---|---|
| Evidence provenance | I | quote + offsets + source locations |
| Source references | I | `Evidence.document_id`, page/section |
| Exact passage link | I | offsets + `EvidenceSourceLocation` |
| Confidence/quality | P | finding confidence optional; no evidence quality |
| Duplication | P | quote validation; no cross-finding dedup |
| Lifecycle | P | finding status drives; no evidence state |
| Reuse across controls | N | evidence is finding-scoped |
| Contradictory/outdated | N | `CONTRADICTION` category exists; no detection |
| Human verification | N | no verification state/actor |

### B3. Compliance Assessment

| Capability | Status | Evidence / gap |
|---|---|---|
| ISO control catalog | I | `ISOControl` (`models.py:100`), loader |
| Evidence→control mapping | P | document-level `ControlEvidenceLink` (`models.py:141`) |
| Applicability/exclusions | P | `StatementOfApplicabilityItem` model; SoA service stub |
| Compliance status model | I | 8 statuses (`constants.py:32`) |
| Gap identification | I | `GapAnalysisService` (`gap_analysis.py:45`) |
| Finding generation | I | `FindingsService`, `Finding` model |
| Explanation/support | I | justification + evidence + report limitations |
| Completeness | P | metrics exist; no completeness contract |
| Reassessment | P | stale fingerprint exists (`:546,568`); not wired to doc updates |

### B4. AI Quality and Governance

| Capability | Status | Evidence / gap |
|---|---|---|
| Prompt versioning | P | profile version; prompts are constants |
| Structured outputs | I | Pydantic closed schemas |
| Response validation | I | offset/quote/ref checks (`engine.py:350-434`) |
| Hallucination prevention | I | no source → no finding |
| Unsupported claims | I | dropped with warnings |
| Citation requirement | I | ≥1 `SourceChunkReference` |
| Confidence calibration | N | optional model confidence only |
| Provider failures/retries | P | adapters; typed errors |
| Model/provider traceability | I | `SemanticAnalysisRun` provider/model/profile |
| Human approval boundary | I | AI cannot approve |
| Reproducibility | P | temp 0.0; no strategy/prompt version |

### B5. Human Review

| Capability | Status | Evidence / gap |
|---|---|---|
| Review queues | P | status filters; no dedicated queue service |
| Approval/rejection | I | `FindingsService.transition_status`, gap approve/reject |
| Editing AI findings | P | status/notes; no field-level edit contract |
| Reviewer comments | I | audit comment / review notes |
| Decision history | I | `AuditLog` + `review_history` |
| Reassignment | N | no reviewer assignment |
| Escalation | N | risk escalation exists; finding escalation not |
| Reopening | I | transitions allow reopen |
| Audit trail | I | `AuditLog` (`models.py:304`) |

### B6. Risk and Treatment

| Capability | Status | Evidence / gap |
|---|---|---|
| Risk model | I | `Risk` (`models.py:667`), treatment/actions/reviews |
| Finding→risk link | P | `source_finding_ids_json` only |
| Risk from gap | I | `risk_service.create_risk_from_gap_assessment:202` |
| Treatment lifecycle | I | `RiskTreatment` (`:748`) |
| Automation of risk creation | N | manual only (by design) |

### B7. End-to-End Workspace

| Capability | Status | Evidence / gap |
|---|---|---|
| Single journey | N | manual screen hopping; placeholders (`ui/auth.py:524-527`) |
| Document workspace | I | `ui/document_workspace.py` |
| Evidence page | I | `ui/evidence.py` |
| Findings review | I | `ui/findings_review.py` (Automation Center tab) |
| Risk register | I (hidden) | `ui/risk_register.py` (tab) |
| Reports | I (hidden) | `ui/assessment_reports.py` (tab) |
| ISO controls / Gap UI | T | placeholders (`ui/auth.py:763-790`) |
| Context preservation | P | `nav_requested` reruns; no first-class journey state |

---

## 2. Target stages (Phase G)

### 7.1 — AI Document Intelligence
* **Outcome:** documents are understood, classified, sectioned and retrievable.
* **User-visible:** document classification, section outline, passage search,
  context preview in the workspace.
* **Reuse:** `DocumentService`, extractors, `utils/text`, chunk task,
  `SemanticAnalysisEngine`.
* **New:** `DocumentIntelligenceService`, `document_classes`,
  `document_sections`, `document_passages`, strategy/prompt versions.
* **Data:** additive tables/columns.
* **API:** classify, sections, retrieve, build-context.
* **UI:** Document Workspace panels.
* **AI:** classification + optional section detection; structured.
* **Security:** project scope, RBAC, no secrets in prompts.
* **Migration:** low; backfill v1.
* **Testing:** extraction/classification/retrieval fixtures; large docs.
* **DoD:** classification + sections + passage retrieval + structured analysis
  with provenance, all tested.
* **Depends on:** none.
* **Excludes:** embeddings/vector DB, OCR.

### 7.2 — Evidence Intelligence & Traceability
* **Outcome:** every material claim links to a verified passage and a control.
* **User-visible:** evidence detail with verification state, passage→control
  links, reuse/contradiction warnings.
* **Reuse:** `FindingsService`, `ControlMappingService`, `Evidence`,
  `EvidenceSourceLocation`, `AuditLogger`.
* **New:** `EvidenceIntelligenceService`, `evidence_row_id`,
  `finding_controls`, `document_versions`, verification fields.
* **Data:** additive.
* **API:** link, reuse, detect contradictions, verify.
* **UI:** Evidence page + workspace.
* **AI:** none for validation; AI recommendations remain `PROPOSED`.
* **Security:** auditor/admin for verification; project scope.
* **Migration:** low–medium (backfill links).
* **Testing:** passage link, reuse, contradiction, RBAC.
* **DoD:** passage-level control links + verification + contradiction report.
* **Depends on:** 7.1.
* **Excludes:** automatic risk creation.

### 7.3 — Intelligent Compliance Assessment
* **Outcome:** control-level status with explainable gaps and snapshots.
* **User-visible:** Gap Analysis page (replace placeholder), control status,
  evidence, findings, reassessment.
* **Reuse:** `GapAnalysisService`, `FindingsService`, `ControlMappingService`,
  `AssessmentReportService`.
* **New:** `ComplianceAssessmentService`, `assessment_snapshots`,
  reassessment triggers.
* **Data:** additive.
* **API:** assess, status, approve, reassess, snapshot.
* **UI:** Gap Analysis + ISO Controls pages.
* **AI:** draft only; human approves.
* **Security:** `APPROVE_GAP_ASSESSMENT`; SoA justification.
* **Migration:** low.
* **Testing:** status semantics, conflicts, snapshots, reassessment.
* **DoD:** status model enforced; missing evidence ≠ non-compliant; snapshots.
* **Depends on:** 7.2.
* **Excludes:** full SoA automation (may be 7.3.1).

### 7.4 — Human Review & Decision Management
* **Outcome:** auditable review queues and decisions.
* **User-visible:** queue, filters, comments, reassignment, reopen.
* **Reuse:** `FindingsService`, `GapAnalysisService`, `AuditLog`.
* **New:** `ReviewDecision` read model, assignment fields, queue queries.
* **Data:** additive.
* **API:** queue, assign, decide, reopen.
* **UI:** Findings Review + Gap review.
* **AI:** none.
* **Security:** reviewer permissions; audit.
* **Migration:** low.
* **Testing:** transitions, reassignment, reopen, audit.
* **DoD:** every decision attributable and reopenable.
* **Depends on:** 7.3.
* **Excludes:** external workflow/BPM.

### 7.5 — AI-assisted Risk & Treatment
* **Outcome:** approved findings/evidence seed risk drafts; Risk Engine owns risk.
* **User-visible:** "create risk from finding/gap" with prefilled evidence.
* **Reuse:** `RiskService`, `RiskAssessmentService`, `AIRiskDraftRun`.
* **New:** draft-from-finding service (thin), `risk_findings`.
* **Data:** additive link table.
* **API:** draft risk, link findings.
* **UI:** Risk Register (wire real page).
* **AI:** draft suggestions only; no mutation.
* **Security:** risk permissions; audit.
* **Migration:** low.
* **Testing:** draft→create→treat; no auto-creation.
* **DoD:** risk traceable to findings/evidence; human-confirmed.
* **Depends on:** 7.4.
* **Excludes:** automatic risk scoring changes.

### 7.6 — End-to-End Compliance Workspace
* **Outcome:** one journey from upload to approved report.
* **User-visible:** unified nav (no placeholders), journey state, "Run
  assessment" action.
* **Reuse:** all services; `AutomationService` for orchestration.
* **New:** journey orchestration (service-level), UI route wiring.
* **Data:** optional `assessment_jobs`.
* **API:** start job, progress, resume.
* **UI:** replace placeholders; add journey stepper.
* **AI:** via stages.
* **Security:** RBAC at each step.
* **Migration:** low.
* **Testing:** full journey, resume, RBAC, browser smoke.
* **DoD:** upload→report without unrelated screen hopping.
* **Depends on:** 7.1–7.5.
* **Excludes:** multi-tenant.

### 7.7 — Product Acceptance & Quality
* **Outcome:** accuracy, regression, security and UX acceptance.
* **User-visible:** stable, documented product.
* **Reuse:** test infra, fixtures.
* **New:** AI-quality dataset, traceability E2E, browser E2E, reassessment tests.
* **Data:** none.
* **API:** none.
* **UI:** none.
* **AI:** evaluation harness.
* **Security:** penetration/abuse cases.
* **Migration:** none.
* **Testing:** the acceptance suite itself.
* **DoD:** all journeys pass; quality thresholds met; docs updated.
* **Depends on:** 7.6.
* **Excludes:** live-LLM mandatory in CI.

---

## 3. Dependency graph

```
7.1 ──► 7.2 ──► 7.3 ──► 7.4 ──► 7.5 ──► 7.6 ──► 7.7
 │       │        │
 └───────┴────────┴── (data/versioning shared)
```

---

## 4. Reference product acceptance journey (Phase H)

| # | Step | Current | Target |
|---|---|---|---|
| 1 | Admin creates project | I | I |
| 2 | User uploads policy | I | I |
| 3 | Extract + index | I | I + classification/sections |
| 4 | Select assessment scope | P | I (scope UI) |
| 5 | AI finds passages/evidence | P | I (retrieval + candidates) |
| 6 | Map evidence to controls | P (document-level) | I (passage-level) |
| 7 | AI proposes findings/status | I | I (draft only) |
| 8 | Reviewer inspects/approves | P | I (queue + decisions) |
| 9 | Approved findings → risks | P (manual JSON) | I (linked) |
| 10 | Treatment planned/tracked | I | I |
| 11 | Generate report | I (hidden) | I (visible) |
| 12 | Report links evidence/decisions | I | I + full chain |

This is the reference acceptance journey for Milestone 7.

---

## 5. Priorities and risks (Phase I)

### Top 10 product gaps
1. No document classification/section/passage retrieval.
2. Control mapping is document-level, not passage-level.
3. No evidence verification/reuse/contradiction.
4. No document versioning/reassessment wiring.
5. Gap Analysis/ISO Controls UI are placeholders.
6. Risk/Reports hidden behind Automation Center tabs.
7. No end-to-end journey or "run assessment" action.
8. No review queue/reassignment/escalation.
9. No AI-quality/accuracy evaluation.
10. SoA service is a stub.

### Top 10 architectural risks
1. UI business logic leakage (RBAC/pagination/report structure).
2. Global analyzer registration in composition (cross-instance contamination).
3. JSON-id links (`source_finding_ids_json`) without referential integrity.
4. Document-level control links weaken defensibility.
5. Mutable control status without snapshot identity.
6. Chunking not persisted → retrieval/reproducibility limited.
7. Two AI abstractions (`ai/` vs `llm/`) risk divergence.
8. No prompt/strategy version end-to-end.
9. Large-document skip behavior may silently omit content.
10. Test gaps for traceability/AI quality/reassessment.

### Highest-value user-visible improvements
1. Wire Gap Analysis + ISO Controls pages to existing services.
2. Passage-level evidence→control links in the report.
3. Unified workspace journey with progress.
4. Document classification/section outline.
5. Review queue with decisions.

### Blocking dependencies
* 7.2 needs 7.1 retrieval/sections.
* 7.3 needs 7.2 passage links.
* 7.6 needs all prior stages.
* Document versioning is a prerequisite for reassessment.

### Explicitly deferred
* Embeddings/vector DB.
* OCR.
* Automatic risk creation.
* Multi-tenant/distributed deployment.
* External BPM/workflow engine.
* Mandatory live-LLM CI.

### Recommended first implementation task
**7.1.2 — Document classification + section/passage retrieval service**
(visible in Document Workspace; unblocks 7.2). It reuses `DocumentService`,
extractors and `utils/text`, adds only additive tables, and requires no new
dependency. A strong alternative quick win is wiring the existing
`GapAnalysisService` into a real Gap Analysis page (7.3.1), but it depends on
passage-level links for full defensibility.

---

## 6. Definition of Done (Milestone 7)

* All 12 journey steps work without unrelated screen hopping.
* Every report finding shows document/version/passage/evidence/control/decision/risk.
* Missing evidence never renders as non-compliance.
* AI drafts are visually and structurally distinct from approved decisions.
* Reassessment creates new snapshots; old ones are superseded.
* Full unit/integration/browser acceptance passes; AI-quality thresholds met.
* Documentation and runbooks updated.