# TASK 7.0.0 — Core Product Architecture & Evolution Roadmap

**Project:** AI-ISO27001
**Milestone:** 7.0 — Core Product Evolution
**Task:** 7.0.0
**Type:** Architecture discovery, capability assessment and roadmap design
**Status:** Planning only — no application source changes
**Date:** 2026-11-28

> No feature was implemented. No application source file was modified. No
> dependency was changed. No commit, push or destructive Git command was run.
> All pre-existing uncommitted work is preserved.

---

## 1. Executive summary

Milestone 6.4 delivered a secure, operable platform: ingestion, semantic
analysis, findings/evidence, control mapping, gap assessment, risk, reports,
RBAC, backup/restore, migrations, upgrade and diagnostics. The next stage is
**product intelligence and traceability**, not more infrastructure.

The central architectural deficiency is **traceability granularity**: control
mapping is document-level (`ControlEvidenceLink.evidence_id` → `documents.id`),
while evidence is finding-scoped and passage-precise. The target architecture
therefore adds four thin, in-process components — Document Intelligence,
Evidence Intelligence, a Compliance Assessment facade, and an Analysis Strategy
Registry — and extends existing services rather than replacing them.

The recommended first implementation task is **7.1.2 Document classification +
section/passage retrieval**, because it is user-visible, additive, and unblocks
passage-level evidence→control links.

---

## 2. Actual architecture findings (Phase A)

### 2.1 Source files inspected and roles

| Area | Files | Role |
|---|---|---|
| CLI | `src/iso_assistant/cli.py`, `backup_cli.py` | Operator commands (backup/restore/upgrade/readiness) |
| Config/domain | `config.py`, `constants.py`, `domain_config.py` | Settings, enums, RBAC |
| DB | `db/models.py`, `db/repository.py`, `db/migrations.py`, `db/standards_loader.py` | ORM models, repositories, versioned migrations, ISO catalog |
| Ingestion | `services/document_service.py`, `extractors/*` | Upload, validation, dedup, extraction |
| Analysis | `analysis/*` (`engine`, `contracts`, `findings`, `profile`, `persistence`, `collector`, `context`) | Semantic analysis, DTOs, lifecycle, persistence |
| AI | `ai/*`, `llm/*` | Provider abstraction, prompts, schemas, adapters |
| Compliance | `services/control_mapping.py`, `gap_analysis.py`, `findings_service.py` | Mapping, gap assessment, findings |
| Risk | `services/risk_service.py`, `risk_assessment_service.py`, `risk/*` | Risk and treatment |
| Reporting | `services/assessment_report_service.py`, `assessment_report_export_service.py`, `reports/*` | Immutable report snapshots and exports |
| Automation | `automation/*`, `runtime/composition.py`, `services/automation_service.py`, `automation_center_service.py` | Task registry, workflow, execution |
| Security | `security/audit_logger.py`, `authentication.py`, `user_management.py` | Auth, RBAC, audit |
| UI | `ui/auth.py` (shell), `ui/document_workspace.py`, `evidence.py`, `findings_review.py`, `risk_register.py`, `assessment_reports.py`, `automation_center.py` | Presentation |
| SoA | `soa/service.py`, `soa/models.py` | SoA stub + models |
| Tests | `tests/unit/**`, `tests/integration/**` | Unit/integration/browser/llm_live |
| Docs | `docs/architecture/*`, `docs/DOCUMENTATION_INDEX.md` | Canonical architecture and index |

### 2.2 Capability classification (summary)

| Capability | Status | Key evidence |
|---|---|---|
| Ingestion/extraction | IMPLEMENTED | `document_service.py:73`; `extractors/factory.py` |
| Chunking | IMPLEMENTED (not persisted) | `utils/text.py:19`; `iso27001.py:91` |
| Semantic analysis | IMPLEMENTED (real LLM) | `analysis/engine.py:123`; composition rejects mock |
| AI provider abstraction | PARTIAL (two stacks) | `ai/client.py`, `llm/contracts.py` |
| Evidence model | IMPLEMENTED | `models.py:486`, `:529` |
| Findings lifecycle | IMPLEMENTED | `analysis/findings.py:18-61` |
| Control catalog | IMPLEMENTED | `models.py:100`, `standards_loader.py` |
| Evidence→control | PARTIAL (document-level) | `models.py:141` |
| Gap assessment | IMPLEMENTED (service) | `gap_analysis.py:45` |
| Compliance status | IMPLEMENTED (8 statuses) | `constants.py:32` |
| Risk/treatment | IMPLEMENTED | `models.py:667`, `:748` |
| Finding→risk | PARTIAL (JSON ids) | `models.py:690` |
| Human review | IMPLEMENTED (no queue) | `findings_service.py:483` |
| Reports/exports | IMPLEMENTED (hidden UI) | `models.py:570`, `:625` |
| Automation Core | IMPLEMENTED (1 workflow) | `composition.py:96`, `iso27001.py:36` |
| SoA service | PLACEHOLDER | `soa/service.py:27,41,52` |
| Legacy report service | PLACEHOLDER | `report_service.py:20,26` |
| Gap/ISO/Risk/Reports UI | PLACEHOLDER in sidebar | `ui/auth.py:524-527`, `:763-790` |
| Document versioning | PLANNED | no model |
| Retrieval | PLANNED | no model |
| Reassessment wiring | PARTIAL | `gap_analysis.py:546,568` |

### 2.3 Key findings

1. **Traceability is strong at the bottom and weak in the middle.** Document →
   passage → evidence is precise; evidence → control is document-level;
   finding → control is JSON; finding → risk is JSON.
2. **Services are richer than the UI exposes.** Gap Analysis, Risk and Reports
   are real services/pages hidden behind placeholders or Automation Center tabs.
3. **Automation is orchestration-only and underused.** One workflow, four tasks;
   risk/report are not tasks (by design).
4. **AI governance is solid but under-versioned.** Validation is strong; prompt/
   strategy versions and retrieval context ids are missing.
5. **SoA and legacy reporting are stubs**, not partial implementations.
6. **UI contains presentation-side domain rules** (RBAC mapping, pagination,
   report outline), which the target should move behind services over time.

---

## 3. Capability matrix (Phase B)

See `docs/MILESTONE_7_PRODUCT_ROADMAP.md` §1 for the full B1–B7 matrix. Summary:

* **B1 Document Intelligence:** extraction/dedup/provenance implemented;
  classification, versioning, retrieval, chunk persistence missing.
* **B2 Evidence Intelligence:** provenance implemented; verification, reuse,
  contradiction, passage→control missing.
* **B3 Compliance Assessment:** catalog, mapping, gap service, status model
  implemented; passage links, SoA, reassessment wiring partial.
* **B4 AI Quality:** validation/human boundary strong; prompt versioning,
  calibration, reproducibility partial.
* **B5 Human Review:** transitions/audit implemented; queue, assignment,
  escalation missing.
* **B6 Risk:** rich engine; finding link is JSON-only.
* **B7 Workspace:** real pages exist; unified journey missing.

---

## 4. Target architecture (Phase C)

Full detail: `docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md`.

Four thin components, all in-process and service-bound:

1. `DocumentIntelligenceService` — classification, sections, passage retrieval,
   context assembly.
2. `EvidenceIntelligenceService` — verification, reuse, contradiction,
   passage→control links.
3. `ComplianceAssessmentService` — facade over gap/findings/mapping/report with
   snapshots and reassessment.
4. `AnalysisStrategyRegistry` — versioned prompt/strategy/model/profile.

Explicitly deferred: vector DB/embeddings, OCR, automatic risk creation,
distributed deployment, external BPM.

---

## 5. Data and traceability model (Phase D)

Full detail: `docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md`.

Required chain:

```
Source Document → Source Passage → Evidence → Control → Finding →
Review Decision → Risk → Treatment → Assessment Report
```

| Link | As-is | Target (additive) |
|---|---|---|
| Document | `Document` | + `DocumentVersion` |
| Passage | `EvidenceSourceLocation` | unchanged |
| Evidence | `Evidence` | + verification fields |
| Evidence→Control | document-level FK | + `evidence_row_id` |
| Finding→Control | JSON refs | + `finding_controls` |
| Review decision | status + audit | + `ReviewDecision` read model |
| Finding→Risk | JSON ids | + `risk_findings` |
| Report | immutable snapshot | + control-level `assessment_snapshots` |

All changes are additive; no destructive migration.

---

## 6. AI pipeline design (Phase E)

Full detail: `docs/architecture/MILESTONE_7_AI_PIPELINE.md`.

Ten stages: extraction → classification → sections → retrieval → context →
structured analysis → evidence candidates → evidence validation → finding
candidates → human review. Each stage has defined input, output, owner,
persistence, AI involvement, validation, error handling and acceptance criteria.

The pipeline explicitly avoids one giant prompt and treats
`INSUFFICIENT_CONTEXT` / `NO_PASSAGE` as normal outcomes.

---

## 7. Compliance status proposal (Phase F)

Reuse `ComplianceStatus` (`constants.py:32`):

`NOT_ASSESSED`, `INFORMATION_ABSENT`, `INSUFFICIENT_EVIDENCE`,
`NOT_APPLICABLE`, `OUT_OF_SCOPE`, `PARTIALLY_COMPLIANT`, `COMPLIANT`,
`NON_COMPLIANT`.

Rules:
* Missing evidence ≠ non-compliance.
* AI writes `ai_status`; human approval writes `human_status`.
* Conflicting evidence → `UNDER_REVIEW`.
* Final approval requires `APPROVE_GAP_ASSESSMENT`.
* Snapshots preserve versions; reassessment supersedes.

---

## 8. Milestone roadmap and dependency graph (Phase G)

```
7.1 Document Intelligence
  └─► 7.2 Evidence Intelligence & Traceability
        └─► 7.3 Intelligent Compliance Assessment
              └─► 7.4 Human Review & Decision Management
                    └─► 7.5 AI-assisted Risk & Treatment
                          └─► 7.6 End-to-End Workspace
                                └─► 7.7 Product Acceptance & Quality
```

Per-stage business outcome, user-visible capability, reuse, new components,
data/API/UI changes, AI dependencies, security, migration risk, testing, DoD,
dependencies and exclusions are in `docs/MILESTONE_7_PRODUCT_ROADMAP.md` §2.

---

## 9. Product demonstration scenario (Phase H)

1. Administrator creates a project.
2. User uploads an information security policy.
3. System extracts, classifies and indexes sections/passages.
4. User selects assessment scope.
5. AI retrieves relevant passages and proposes evidence candidates.
6. System links verified evidence to applicable controls (passage-level).
7. AI proposes findings and draft compliance statuses.
8. Reviewer inspects source passages and approves/rejects.
9. Approved findings are linked to risks.
10. Treatment is planned and tracked.
11. User generates an assessment report.
12. Report preserves links to evidence, decisions, risks and snapshots.

Current: steps 1,2,3(partial),7,10,11 implemented; 4,5,6,8,9,12 partial;
unified journey missing. This is the Milestone 7 acceptance journey.

---

## 10. Priorities, risks and deferred work (Phase I)

### Top 10 product gaps
1. No classification/section/passage retrieval.
2. Document-level control mapping.
3. No evidence verification/reuse/contradiction.
4. No document versioning/reassessment wiring.
5. Gap/ISO Controls UI placeholders.
6. Risk/Reports hidden.
7. No unified journey.
8. No review queue/reassignment.
9. No AI-quality evaluation.
10. SoA stub.

### Top 10 architectural risks
1. UI business-logic leakage.
2. Global analyzer registration.
3. JSON-id links without integrity.
4. Document-level control links.
5. Mutable status without snapshots.
6. Chunking not persisted.
7. Two AI abstractions.
8. No prompt/strategy version.
9. Large-document silent skip.
10. Traceability/AI-quality test gaps.

### Highest-value improvements
Wire Gap/ISO pages; passage-level links; unified journey; classification;
review queue.

### Blocking dependencies
7.1 → 7.2 → 7.3 → 7.6; document versioning for reassessment.

### Deferred
Embeddings/vector DB, OCR, automatic risk creation, multi-tenant/distributed,
external BPM, mandatory live-LLM CI.

### Recommended first implementation task
**7.1.2 — Document classification + section/passage retrieval service.**
User-visible in the Document Workspace; reuses `DocumentService`, extractors and
`utils/text`; additive tables only; no new dependency; unblocks 7.2.

---

## 11. Deliverables

* `docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md`
* `docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md`
* `docs/architecture/MILESTONE_7_AI_PIPELINE.md`
* `docs/MILESTONE_7_PRODUCT_ROADMAP.md`
* `docs/reports/TASK_7_0_0_ARCHITECTURE_ROADMAP.md` (this report)

The repository's established layout is `docs/architecture/` for architecture and
`docs/reports/` for task reports; `docs/DOCUMENTATION_INDEX.md` is the index.

---

## 12. Git status

* Before: **188 entries** (`git status --porcelain`, captured in
  `C:\Users\home\AppData\Local\Temp\kilo\gitstatus_700_before.txt`).
* After: **189 entries** (five new documentation files; `docs/architecture/` and
  `docs/reports/` are collapsed as untracked directories in the default status).
* No commit, push, reset, checkout, clean, restore or stash.
* No dependency changes; no production database or deployment access.
* Pre-existing uncommitted source changes (from earlier milestones) are
  untouched; this task modified no application source file.

**Overall status: COMPLETE (planning only).**