# Milestone 7 — Target Architecture

**Project:** AI-ISO27001
**Milestone:** 7.0 (architecture target)
**Task:** 7.0.0
**Status:** Planning only — no source changes
**Date:** 2026-11-28

This document defines the target architecture for Milestone 7. It is derived
from the actual repository (see `TASK_7_0_0_ARCHITECTURE_ROADMAP.md` for the
evidence map) and is deliberately incremental: it extends existing services and
does not introduce microservices, distributed infrastructure or a new framework.

---

## 1. Design principles (preserved)

1. Python-native core.
2. UI is not a business-logic layer.
3. Business logic remains in services.
4. Repositories own persistence.
5. RBAC and trusted `UserContext` are enforced at service boundaries.
6. AI output is untrusted until validated.
7. Every material compliance claim is traceable to evidence or explicitly marked
   unsupported.
8. Human decisions remain distinguishable from AI recommendations.
9. Automation Core orchestrates work but does not own domain business logic.
10. The existing Risk Engine remains the risk domain owner.
11. Existing Backup, Restore and migration mechanisms remain authoritative.

---

## 2. Current architecture (as built)

```
Streamlit UI (ui/auth.py shell + page modules)
        │  service calls only (with some presentation-side rules)
        ▼
Service Layer (src/iso_assistant/services/*)
  DocumentService · FindingsService · ControlMappingService ·
  GapAnalysisService · RiskService/RiskAssessmentService ·
  AssessmentReportService · AutomationService · ...
        │
        ▼
Domain contracts (analysis/*, risk/*, reports/*, automation/*)
        │
        ▼
Repositories / SQLAlchemy models (db/models.py, db/repository.py)
        │
        ▼
SQLite + versioned migrations (db/migrations.py)

Automation Core (automation/*, runtime/composition.py)
  task registry → workflow compiler → sequential executor → persistence observer
  Domain work is delegated to services/tasks; the core owns orchestration only.
```

Observed reality that constrains the target:

* The only executable workflow is `iso27001.document_processing` v2.0.0
  (`automation/workflows/iso27001.py:36`) with four tasks
  (`runtime/composition.py:96`).
* Risk and report generation are **not** automation tasks; they are service/UI
  flows.
* The sidebar exposes `ISO Controls`, `Gap Analysis`, `Risk Register` and
  `Reports` as placeholders (`ui/auth.py:524-527`, `:763-790`), while real
  pages exist behind Automation Center tabs.
* Control mapping is document-level: `ControlEvidenceLink.evidence_id` is a
  foreign key to `documents.id` (`db/models.py:141`), not to `evidence.id`.
* SoA service is a stub (`soa/service.py:27,41,52`); legacy `ReportService` is a
  stub (`services/report_service.py:20,26`).

---

## 3. Target component view

The target keeps the same layers and adds four thin, single-purpose components.
None is a microservice; all are in-process Python modules behind service
boundaries.

| Component | Kind | Responsibility | Reuses | Replaces/extends |
|---|---|---|---|---|
| `DocumentIntelligenceService` | New thin service | Classification, section detection, passage retrieval, document context assembly | `DocumentService`, extractors, `utils/text.chunk_text`, automation chunk task | Extends `DocumentService`; no new storage engine |
| `EvidenceIntelligenceService` | New thin service | Evidence validation, reuse, contradiction detection, passage→control linking | `FindingsService`, `ControlMappingService`, `Evidence`, `EvidenceSourceLocation` | Extends `FindingsService` + `ControlMappingService` |
| `ComplianceAssessmentService` | New facade | Control status evaluation, gap/finding aggregation, assessment snapshot, reassessment triggers | `GapAnalysisService`, `FindingsService`, `ControlMappingService`, `AssessmentReportService` | Facade over existing services; no duplicate logic |
| `AnalysisStrategyRegistry` | New registry | Versioned prompt/strategy/model/profile selection and provenance | `analysis/profile.py`, `ai/schemas.py`, `llm/contracts.py` | Extends profile with `strategy_version` + prompt version |

Everything else stays where it is: `RiskService`/`RiskAssessmentService` own
risk; `AssessmentReportService` owns report snapshots; `AutomationService` owns
orchestration; `AuditLogger` owns audit.

---

## 4. Candidate evaluation

### 4.1 Dedicated Evidence Intelligence service — **needed (thin)**

*Why:* evidence is currently finding-scoped and control mapping is
document-scoped. Reuse, contradiction and passage-level control links have no
owner.
*Uses:* `Evidence`, `EvidenceSourceLocation`, `FindingsService`,
`ControlMappingService`, `AuditLogger`.
*Extends:* `FindingsService` (validation/reuse) and `ControlMappingService`
(passage links).
*Data model:* add nullable `evidence_row_id` to `control_evidence_links`; add
`evidence_reuse` and `evidence_verification` fields (or a side table).
*API:* `link_evidence_to_control`, `reuse_evidence`, `detect_contradictions`,
`verify_evidence`.
*Security:* admin/auditor permissions; project scoping; audit every mutation.
*Testing:* unit + integration for reuse, contradiction, passage link, RBAC.
*Migration:* additive columns/tables; no rewrite.
*When:* **now (7.2)** — it is the central traceability fix.

### 4.2 Dedicated Compliance Assessment service — **needed (facade)**

*Why:* control status, gaps, findings and reports are spread across three
services with no single assessment identity or reassessment contract.
*Uses:* `GapAnalysisService` (AI draft + human approval + stale detection),
`FindingsService`, `ControlMappingService`, `AssessmentReportService`.
*Extends:* `GapAnalysisService`; does not duplicate its logic.
*Data model:* `assessment_snapshots` (control-level status + evidence refs +
finding refs + fingerprint) or reuse `AssessmentReport` snapshots.
*API:* `assess(project, scope)`, `get_status(control)`, `approve`, `reassess`.
*Security:* `APPROVE_GAP_ASSESSMENT` for final status; AI cannot approve.
*Testing:* status semantics, conflicting evidence, reassessment, snapshot
immutability.
*Migration:* additive; existing `GapAssessment` rows remain valid.
*When:* **now (7.3)**.

### 4.3 Reusable retrieval / context-building layer — **needed (deterministic first)**

*Why:* the engine analyzes fixed 2000/200 character chunks with no
section/classification awareness and no retrieval; large documents are skipped
at 8000 chars (`analysis/engine.py:182`).
*Uses:* `utils/text.py`, chunk task, `EvidenceSourceLocation`, `ISOControl`
catalog.
*Extends:* `analysis/context.py` and the chunk task.
*Data model:* `document_sections`, `document_passages` (or reuse chunk rows if
chunking is persisted).
*API:* `retrieve_passages(document, control, query)`, `build_context(...)`.
*Security:* no document content in prompts beyond validated passages; no secrets.
*Testing:* retrieval relevance fixtures, section offsets, large docs.
*Migration:* additive; chunking persistence is a prerequisite.
*When:* **now (7.1), embeddings deferred**.

### 4.4 Versioned prompt and analysis strategy registry — **needed (lightweight)**

*Why:* prompts are module constants; profile version exists but prompt/strategy
version is not captured end-to-end.
*Uses:* `analysis/profile.py`, `ai/schemas.py`, `SemanticAnalysisRun`.
*Extends:* `AnalysisProfile` with `strategy_version` and `prompt_version`.
*Data model:* add `prompt_version`, `strategy_version` to `semantic_analysis_runs`.
*API:* `registry.resolve(profile_id, strategy_version)`.
*Security:* prompts are code/config, never user-controlled; no secrets.
*Testing:* version pinning, reproducibility, unknown version rejection.
*Migration:* additive columns.
*When:* **now (7.1), minimal**.

### 4.5 Explicit analysis provenance — **needed (extend existing)**

*Why:* `SemanticAnalysisRun` already stores provider/model/profile/standard and
validated result (`db/models.py:359-417`), but not prompt/strategy version or
retrieval context id.
*Uses:* existing run table.
*Extends:* run table + report snapshot.
*Data model:* additive columns; `context_id`.
*API:* read-only provenance view.
*Security:* no raw prompts/responses stored.
*Testing:* provenance completeness.
*Migration:* additive.
*When:* **now (7.1/7.2)**.

### 4.6 Assessment snapshots — **needed (reuse reports where possible)**

*Why:* reports are immutable and versioned (`db/models.py:570`), but control
status is mutable current state (`GapAssessment`) with no snapshot identity.
*Uses:* `AssessmentReport` snapshot pattern.
*Extends:* `AssessmentReport` or adds `assessment_snapshots`.
*Data model:* snapshot JSON + fingerprint + supersedes.
*API:* `snapshot`, `get`, `diff`.
*Security:* auditor/admin; immutable.
*Testing:* immutability, diff, fingerprint.
*Migration:* additive.
*When:* **7.3**.

### 4.7 Reassessment and invalidation — **needed (extend existing)**

*Why:* `GapAnalysisService.compute_evidence_fingerprint` and
`check_and_flag_stale_assessment` already exist (`gap_analysis.py:546,568`) but
are not wired to document updates/new versions.
*Uses:* document hash/version, evidence fingerprint, `GapAssessment`.
*Extends:* `DocumentService` + `ComplianceAssessmentService`.
*Data model:* `document_versions`, `assessment_staleness` fields.
*API:* `invalidate(project, document)`, `reassess(control)`.
*Security:* admin/auditor; audit.
*Testing:* update → stale → reassess → new snapshot.
*Migration:* additive; document versioning is the main prerequisite.
*When:* **7.2/7.3**.

### 4.8 Deferred

* Vector database / embeddings — defer until deterministic retrieval proves
  insufficient.
* Automatic risk creation from findings — defer; keep human-initiated.
* Multi-worker/distributed deployment — out of scope.
* OCR — explicitly deferred (PDF extractor documents this).
* SoA business service — defer to 7.3/7.4 (currently a stub).

---

## 5. Target dependency graph

```
7.1 Document Intelligence
  ├─ extraction/normalization (exists)
  ├─ classification (new)
  ├─ section/passage retrieval (new)
  └─ structured analysis + provenance (extend)
        │
        ▼
7.2 Evidence Intelligence & Traceability
  ├─ passage→control link (new)
  ├─ evidence reuse/contradiction (new)
  └─ document versioning + invalidation (new)
        │
        ▼
7.3 Intelligent Compliance Assessment
  ├─ status model + facade (new)
  ├─ gap/finding aggregation (reuse)
  └─ assessment snapshots (new)
        │
        ▼
7.4 Human Review & Decision Management
  ├─ review queues (extend findings/gap)
  └─ decision history (reuse AuditLog)
        │
        ▼
7.5 AI-assisted Risk & Treatment (reuse Risk Engine)
        │
        ▼
7.6 End-to-End Workspace (wire real pages + journey)
        │
        ▼
7.7 Product Acceptance & Quality
```

---

## 6. Security implications

* Every new service method revalidates `require_trusted_context` and project
  access, matching existing services.
* AI output remains untrusted: structured validation, offset/quote verification
  and requirement-ref filtering stay in the engine.
* New prompt/strategy registry is code/config, not user input.
* Evidence passage links and assessments are audited via `AuditLogger`.
* No raw prompts, provider responses or secrets are persisted.
* Report snapshots remain immutable; exports remain bound to fingerprints.

---

## 7. Testing implications

* Unit tests for each new service and registry.
* Integration tests for the full chain (document → evidence → control →
  finding → review → risk → report).
* AI-quality fixtures with deterministic fake LLM plus a small live-LLM
  opt-in suite.
* Reassessment/invalidation tests.
* RBAC tests for every new mutation.
* Browser smoke for the unified workspace.

---

## 8. Migration impact

* All changes are additive: new tables/columns, new services, new UI routes.
* Existing `GapAssessment`, `Finding`, `Evidence`, `AssessmentReport` rows remain
  valid.
* Backfill: document versions and passage links can be derived from existing
  hashes/offsets.
* No destructive migration; versioned migrations remain authoritative.

---

## 9. What is explicitly not changing

* Risk Engine remains the risk owner.
* Backup/Restore/migration remain authoritative.
* Automation Core remains orchestration-only.
* SQLite remains the datastore.
* Streamlit remains the UI.
* No new dependency is required for 7.1–7.3.
---

## 10. Task 7.3.1 � Evidence-based compliance assessment (implemented)

`ComplianceAssessmentService` is the coordinating service for control assessment.
It does not duplicate evidence, findings, reports, RBAC or audit:

* Evidence is read from `PassageEvidence` + `PassageEvidenceControlLink`.
* Legacy `ControlEvidenceLink` rows are reported separately and never counted as
  passage-level confirmation.
* Only `ACCEPTED` evidence + `ACCEPTED` link + `CURRENT` source + matching
  content hash/quote is accepted current evidence.
* `PROPOSED`, `REJECTED`, `STALE`, `MISSING` and legacy links never produce a
  positive conformity claim.
* Missing information produces `INFORMATION_ABSENT` or
  `INSUFFICIENT_EVIDENCE`, never `NON_COMPLIANT`.
* `COMPLIANT` / `PARTIALLY_COMPLIANT` / `NON_COMPLIANT` require human approval;
  the internal criteria set is explicitly non-normative.
* `NOT_APPLICABLE` requires a verified SoA exclusion with justification.
* `AssessmentSnapshot` rows are immutable and versioned per project/control.
* Human approval/rejection creates a new snapshot version; history is never
  rewritten.
* Report snapshots embed the latest assessment snapshot per control; PDF/DOCX/XLSX
  render only the stored report snapshot.
* Passage evidence creation/approval now enforces `REVIEW_GAP_ASSESSMENT` for
  accepted links and revalidates source integrity before acceptance.
* `GapAnalysisService` no longer substitutes all document IDs when AI returns no
  evidence references and rejects unverified quotes.

## 11. Task 7.3.2 � Criterion-level decision correction (implemented)

Task 7.3.1 is extended, not rewritten:

* `assess_control(..., criteria=[CriterionInput(...)])` evaluates caller-supplied
  criteria against accepted current passage evidence. The engine never invents
  official ISO criteria; unsourced criteria remain `INTERNAL_NON_NORMATIVE`.
* Evidence or a finding alone never produces `COMPLIANT`,
  `PARTIALLY_COMPLIANT` or `NON_COMPLIANT`. Without criteria, evidence yields
  `INSUFFICIENT_EVIDENCE`; no evidence yields `INFORMATION_ABSENT`.
* `NON_COMPLIANT` requires at least one applicable criterion contradicted by
  accepted current evidence. `COMPLIANT` requires every applicable criterion to
  be supported and normatively sourced. `PARTIALLY_COMPLIANT` requires at least
  one supported criterion.
* Snapshots persist both `status` and `preliminary_status` plus criterion-level
  decisions. Human approval creates a new immutable version and preserves the
  pre-approval status.
* Approval is blocked when the current evidence/criteria fingerprint differs from
  the snapshot fingerprint.
* Report snapshot v4 embeds preliminary status and criterion decisions; exports
  and the UI render them from the stored snapshot only.

## 12. Task 7.3.3 � Criterion provenance, completeness and conflicts (implemented)

Task 7.3.2 is extended with verifiable criterion governance:

* `AssessmentCriterionSet` stores source type/title, source document/version,
  location, criterion set version, criteria fingerprint, completeness status,
  source verification status, normative basis, reviewer and review time.
* `AssessmentCriterionEvidenceLink` stores reviewed evidence-to-criterion
  associations. Caller-provided evidence ids are proposals only.
* `normative=True` and free-text `source` are claims. They become effective only
  after an authorized reviewer verifies the source and completeness.
* `COMPLIANT` requires a verified complete criterion set, a verified normative
  source, and every applicable criterion supported by accepted current evidence.
* `PARTIALLY_COMPLIANT` requires a verified complete set and no unresolved
  conflict.
* `NON_COMPLIANT` requires a verified source and a criterion contradicted by
  accepted current evidence.
* Unresolved support/contradiction conflicts produce `INSUFFICIENT_EVIDENCE`.
* `OUT_OF_SCOPE` is available when the control is outside the assessed scope.
* Snapshot v5/report v5 persist criterion-set provenance, completeness, source
  verification and conflicts. Versions 1�4 remain readable.
* Migration 6 is additive: criterion sets, criterion-evidence links and snapshot
  provenance columns.

## 13. Task 7.4.1 � SoA lifecycle and control applicability (implemented)

The existing `StatementOfApplicabilityItem` remains the current projection. A new
versioned SoA layer records immutable approved history:

* `SoAVersion`: project, version number, catalog version, workflow status,
  fingerprint, creator, submitter, approver, approval rationale and timestamps.
* `SoAVersionItem`: control applicability, justification, implementation status,
  responsible role, target date, explicit risk/treatment/evidence ids and an
  optional assessment snapshot link.
* Lifecycle: draft ? under review ? approved; changes create a new draft revision.
- `UPDATE_SOA` edits drafts; `VERIFY_SOA` approves; `VIEW_PROJECT` reads history.
- Exclusions require a substantive justification. Linked risks/treatments create
  approval-blocking conflicts.
- Assessment snapshots record `soa_version_id`, `soa_fingerprint` and workflow
  status; changing the approved SoA makes prior assessments stale.
- `NOT_APPLICABLE` approval requires an approved SoA exclusion.
- Report snapshot v6 embeds SoA provenance; versions 1�5 remain readable.
- Migration 7 adds the SoA version tables and snapshot SoA columns.
