# AI ISO 27001 Compliance Assistant — Universal Automation Platform

A Python/SqlAlchemy/SQLite/Streamlit application for evidence-oriented ISO/IEC 27001:2022 readiness work, built so that its automation core can evolve into a reusable Universal Automation Platform. Today the primary (and only) implemented domain is ISO/IEC 27001; the platform core is being separated from that domain incrementally (Phase 8), and platform universality will only be considered proven after a second domain is connected without changing the core (Phase 9).

> **Documentation baseline (DOC-03, 2026-12-10):** branch `feature/milestone-7-10`, HEAD `54f0f7b4bf301d5a711530329526ecf00b3e50dc` at DOC-03 start. Older documents cite older baselines (`b55bafc`, `aafa881`) — those are historical snapshots, not current checkout facts.
> **Status vocabulary (single source: [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md)):** `IMPLEMENTED` · `IMPLEMENTED — ACCEPTANCE VERIFIED` · `IMPLEMENTED WITH LIMITATIONS` · `PARTIALLY IMPLEMENTED` · `PLANNED` · `DEFERRED` · `BLOCKED` · `OWNER ACTION REQUIRED` · `NOT VERIFIED` · `HISTORICAL`.
> A specification, plan, ADR or class declaration alone is **not** proof that a feature is operational. Production is **NO-GO** until the owner signs staging acceptance and an explicit GO (Phase 5 / G7).

---

## 1. What this product is

Organizations must establish, operate, audit and continually improve an Information Security Management System (ISMS): understand context and assets, assess risks, implement Annex A controls, maintain documented information, and collect evidence. This application structures that work:

- secure ingestion of compliance documents (PDF/DOCX/XLSX) with validation, extraction, storage, de-duplication and audit trail (Phase 1);
- document understanding: classification, normalization, semantic chunking, fact/passage retrieval and evidence provenance with human review (Phase 2);
- an ISO 27001 domain engine: control catalog/mapping, gap assessment, risk assessment & treatment, Statement of Applicability (SoA), approvals and reproducible reports (Phase 3);
- a guided Streamlit user experience with authentication/RBAC, project workspace and human gates (Phase 4);
- reporting, exports, diagnostics, installation/upgrade, Backup/Restore and release gates (Phase 5);
- a synchronous Universal Automation Engine — neutral task contracts, registry, workflow compilation/execution, persistence observer, history, recovery and authorization (Phase 6);
- product maturation of the ISMS domain through milestones 7.1–7.16 (Phase 7, an umbrella track, not a separate engine);
- extraction of a universal Platform Core from the ISO domain (Phase 8);
- proof of universality by connecting a second domain without modifying the core (Phase 9).

**Intended users:** ISMS managers, security-control owners, auditors/reviewers, and platform/operations engineers. **Business tasks solved:** evidence management, gap/risk analysis, SoA maintenance, governance cycles (objectives, internal audit, corrective actions, management review), and auditable reporting — with every AI-generated claim traceable to source passages.

## 2. Current architecture (as-built)

- **Application shell:** Streamlit UI (`ui/`) calling service-layer facades; no HTTP API in the core product (CLI entry points exist for backup/restore and worker tooling).
- **Service layer:** `src/iso_assistant/services/` (44 modules: assessment, risk, SoA, assets, governance, backup/restore, automation, task-queue).
- **Domain layer:** ISO 27001 services and persistence (`ComplianceAssessmentService`, `RiskAssessmentService`, `RiskGovernanceService`, `StatementOfApplicabilityService`, `ControlImplementationService`, `AssessmentReportService`, `AssessmentReportExportService`, asset/documentation services).
- **Universal core (domain-neutral):** `src/iso_assistant/automation/` — task contracts, registry/compiler/validator, sequential executor, persistence observer protocol; `src/iso_assistant/platform/contracts.py` — neutral `Identity`, `AuthorizationDecision`, `AuthorizationExtension`, `Runtime` contracts (Milestone 7.12). The core must not import ISO domain modules; this is enforced locally by an AST import-boundary scanner (`tools/architecture/`, pytest — not CI).
- **Persistence:** SQLAlchemy ORM over SQLite, schema version 19 (migrations in `src/iso_assistant/db/`). Single database; per-domain persistence isolation is Phase 8 work, not current fact.
- **Execution model (actual boundary):** synchronous, sequential, single-process workflow execution. AUTO-02 (durable SQLite task queue, recovery classifier, worker runtime engineering) is **engineering-complete** and committed (`54f0f7b`), but operational acceptance (G4/G5/G6/G7) is owner-controlled and pending; production remains NO-GO. Worker queues as a deployed operational capability, distributed execution, schedulers and automatic retry are **not** operationally accepted features.

**Core vs ISO Domain:** the automation contracts/executor and platform contracts are intended as reusable Core; task handlers named `iso27001`, the control catalog, risk/SoA semantics, ISO permissions vocabulary and ISO tables are Domain. Milestone 7.12 closed the basic boundary and neutral authorization; full Platform Migration P0–P4 is **not** complete (see Phase 8).

## 3. Technology stack

Python (project `.venv` 3.13.x for development; a separately provisioned Python 3.15.3/SQLite 3.53.4 venv is required for worker-runtime acceptance because the shared SQLite policy rejects the older linked SQLite), SQLAlchemy 2.x, SQLite, Streamlit, Pydantic v2, provider-based LLM clients (Ollama production path; deterministic test client), pytest, Ruff. See [`docs/SUPPORTED_ENVIRONMENTS.md`](docs/SUPPORTED_ENVIRONMENTS.md) and [`docs/INSTALLATION.md`](docs/INSTALLATION.md).

## 4. Master development plan — nine phases

There are **nine main phases** to proving platform universality; after Phase 9, new industries are added as Domain Packs, not new phases.

| Phase | Name | Status (DOC-03) | Exit criterion (summary) |
|---|---|---|---|
| 1 | Secure Document Ingestion | IMPLEMENTED | Ingestion baseline accepted; residual hardening tracked |
| 2 | Document Understanding & Content Analysis | PARTIALLY IMPLEMENTED | Target contract reconciled with as-built (§9.3 gaps closed or formally accepted) |
| 3 | ISO 27001 Domain Engine | IMPLEMENTED WITH LIMITATIONS | Domain services accepted; owner methodological decisions recorded |
| 4 | User Experience & Guided Workflows | PARTIALLY IMPLEMENTED | Guided journeys acceptance-verified incl. Streamlit/browser checks |
| 5 | Reporting, Deployment & Operational Readiness | IMPLEMENTED WITH LIMITATIONS (technical); production authorization OWNER ACTION REQUIRED | Staging acceptance + signed owner GO |
| 6 | Universal Automation Engine | IMPLEMENTED WITH LIMITATIONS | Sync engine accepted; operational worker acceptance (G4–G7) by owner |
| 7 | Product Maturity & ISMS Governance (umbrella, M7.1–7.16) | IMPLEMENTED WITH LIMITATIONS per milestone | Per-milestone limitations/owner actions closed |
| 8 | Universal Platform Core | PARTIALLY IMPLEMENTED | Migration P0–P4 reconciled and completed; second domain connectable |
| 9 | Second Domain Proof | PLANNED | Second Domain Solution runs on unchanged Core with regression pass |

### Phase 1 — Secure Document Ingestion · `IMPLEMENTED`

- **Why:** nothing downstream is trustworthy if files are accepted unsafely.
- **In scope:** format/content validation, text & table extraction, storage + hash de-duplication, audit trail, failure handling.
- **Result:** ingestion baseline in production code; specification [`docs/architecture/PHASE1_SPECIFICATION.md`](docs/architecture/PHASE1_SPECIFICATION.md).
- **Depends on:** — (foundation).
- **Remaining:** security hardening (heuristic malware scan is **not** antivirus; ZIP-bomb limits), storage access policy/retention — SEC-01-F05/F06 remain unresolved owner decisions.
- **Done when:** baseline acceptance retained and residual risks formally accepted by owner.

### Phase 2 — Document Understanding & Content Analysis · `PARTIALLY IMPLEMENTED`

- **Why:** turn ingested files into classified, retrievable, provenance-carrying evidence.
- **In scope:** normalization, classification, semantic chunking, fact extraction, passage retrieval, provenance/evidence, human review. Normative sources: [`PHASE2_SPECIFICATION.md`](docs/architecture/PHASE2_SPECIFICATION.md), [`AI_PIPELINE.md`](docs/architecture/AI_PIPELINE.md), [`MILESTONE_7_AI_PIPELINE.md`](docs/architecture/MILESTONE_7_AI_PIPELINE.md), [`MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md`](docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md).
- **Preserved distinction (spec §9.3, do not erase):** existing `DocumentIntelligenceService`/`PassageEvidenceService`; separate `SemanticAnalysisEngine`/`FindingsService`; synchronous `DocumentPipelineService` v1.0 contract; incomplete correspondence to the original `HUMAN_VERIFIED`/`verification_scope` semantics; no full per-analysis lease/heartbeat/recovery contract. Phase 2 must not be declared fully spec-compliant without reconciliation (`ARCH-01`).
- **Depends on:** Phase 1.
- **Done when:** §9.3 gaps are closed or explicitly accepted with a recorded decision.

### Phase 3 — ISO 27001 Domain Engine · `IMPLEMENTED WITH LIMITATIONS`

- **Why:** evidence-first ISO domain decisions (controls, gaps, risks, SoA).
- **In scope:** Control Catalog & Mapping, Gap Assessment, evidence-first decisions, Risk Assessment/Treatment, residual risk, SoA, human approval, audit history, reproducible snapshots. Specification: [`PHASE3_SPECIFICATION.md`](docs/architecture/PHASE3_SPECIFICATION.md). As-built crosswalk: `ComplianceAssessmentService`, `RiskAssessmentService`, `RiskGovernanceService`, `StatementOfApplicabilityService`, `ControlImplementationService`, `AssessmentReportService`, `AssessmentReportExportService`.
- **Remaining:** methodological/product decisions that require owner approval are separated from implemented functionality in [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) — implemented ≠ methodologically approved.
- **Depends on:** Phase 2.
- **Done when:** implemented scope acceptance-verified and open owner decisions recorded.

### Phase 4 — User Experience & Guided Workflows · `PARTIALLY IMPLEMENTED`

- **Why:** humans must review evidence, approve decisions and operate gates safely.
- **In scope:** UI authN/RBAC integration, project workspace, guided document journey, evidence/assessment review, human gates, risk-treatment workflow, navigation, project isolation, error/recovery UX. Specification: [`docs/architecture/PHASE4_SPECIFICATION.md`](docs/architecture/PHASE4_SPECIFICATION.md) (created by DOC-03). Evidence: Milestone 7.10 UI tasks and Milestone 7.16 (`docs/reports/milestone_7_16/`, `docs/reports/UI_0*/`).
- **Remaining:** Streamlit/browser acceptance is limited — renderer/browser checks historically skipped/BLOCKED are **not** PASS.
- **Depends on:** Phases 1–3 services.
- **Done when:** guided journeys (J-scenarios) acceptance-verified in a real Streamlit runtime.

### Phase 5 — Reporting, Deployment & Operational Readiness · `IMPLEMENTED WITH LIMITATIONS`

- **Why:** a usable system must report reproducibly and be installable, backup-able and recoverable — without conflating technical readiness with production permission.
- **In scope:** assessment reports/exports, diagnostics, configuration, installation/upgrade, Backup/Restore, disaster recovery, monitoring, release acceptance, staging/production gates. Specification: [`docs/architecture/PHASE5_SPECIFICATION.md`](docs/architecture/PHASE5_SPECIFICATION.md) (created by DOC-03); evidence: Milestones 7.11/7.13/7.14, [`docs/deployment/`](docs/deployment/), [`docs/operations/`](docs/operations/).
- **Explicit separation:** technical preparation ≠ staging readiness ≠ production authorization. **No Production GO without a signed owner decision** (no such GO exists; AUTO-02 G7 still pending).
- **Depends on:** Phases 1–4.
- **Done when:** staging acceptance evidence complete and owner GO/NO-GO signed.

### Phase 6 — Universal Automation Engine · `IMPLEMENTED WITH LIMITATIONS`

- **Why:** one neutral contract for tasks/workflows so domains compose instead of hard-coding pipelines.
- **In scope:** neutral task contracts, task registry, workflow definition/validation/compilation, execution, service lifecycle, persistence observer, history, recovery, authorization. Sources: [`AUTOMATION_ENGINE_SPECIFICATION.md`](docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md), [`PHASE6_OVERVIEW.md`](docs/architecture/PHASE6_OVERVIEW.md).
- **Actual boundary (do not overstate):** current execution is synchronous and sequential. AUTO-02 queue/worker **engineering** is complete and independently verified; operational acceptance G4/G5/G6/G7 remains owner-controlled; production NO-GO. Distributed execution, scheduler and automatic retry are not assumed implemented.
- **Depends on:** Phase 1–2 task handlers; authorization contracts from Phase 8 (partially landed via 7.12).
- **Done when:** sync engine acceptance stands; worker operational acceptance signed by owner (separate gate).

### Phase 7 — Product Maturity & ISMS Governance · umbrella track `IMPLEMENTED WITH LIMITATIONS` (per milestone)

- **Why:** mature the ISO product (assets, control implementation, governance, objectives/measurement, internal audit, corrective actions, management review, guided end-to-end workflows, AI quality/release readiness) through milestones **7.1–7.16**. Phase 7 is an umbrella over those milestones — not a separate parallel engine. Index: [`docs/architecture/PHASE7_OVERVIEW.md`](docs/architecture/PHASE7_OVERVIEW.md).
- **Remaining:** several milestones are PASS WITH LIMITATIONS or task-level only; owner actions remain open. Milestone 7 as a whole is **not** declared production-accepted on the basis of completion reports alone.

### Phase 8 — Universal Platform Core · `PARTIALLY IMPLEMENTED`

- **Why:** convert the ISO-oriented engine into a genuinely reusable platform: ISO 27001 becomes the first Domain Solution that *uses* the core without defining its internal contracts.
- **Sources:** [`docs/architecture/platform/`](docs/architecture/platform/) (AS-IS inventory/analysis, TO-BE, boundaries, contracts & extension points, migration roadmap P0–P4, risk register, validation matrix, ADR proposals) and the DOC-03 consolidated specification [`docs/architecture/PHASE8_PLATFORM_CORE_SPECIFICATION.md`](docs/architecture/PHASE8_PLATFORM_CORE_SPECIFICATION.md).
- **Already closed (Milestone 7.12, executed `TASK 7.12.0-P*` chain):** import-boundary enforcement (local AST scanner + pytest, not CI), six neutral platform contracts, authorization wiring via `AuthorizationExtension` with ISO adapter, closure audit (`TASK 7.12.0-P2.2`).
- **Not complete (do not conflate namespaces):** executed `TASK 7.12.0-P2.1` (authorization wiring) ≠ roadmap `P2.1` (`DomainSolution`/`DomainManifest`). Still open: `DomainSolution`/`DomainManifest`, generalized `RuntimeScope<T>`, legacy analyzer global removal, `PersistenceAdapter`, `AuditEvent`/`AuditSink`, `ProviderAdapter` registration, domain persistence isolation, Application Shell/UI DTOs, lifecycle split, CI enforcement — see the Phase 8 specification for the reconciled P0–P4 status table.
- **Depends on:** Phase 6 core cleanliness; Phase 3 as existing domain.
- **Done when:** P0–P4 reconciled/complete enough that a second domain can register without core changes.

### Phase 9 — Second Domain Proof · `PLANNED`

- **Why:** universality is a claim that must be demonstrated, not asserted.
- **In scope:** a second real Domain Solution with its own task/workflow packs, domain rules, authorization extension, persistence ownership, audit events, provider selection and Application Shell scenarios — registered **without modifying Core**; data/test isolation; ISO regression pass. Specification: [`docs/architecture/PHASE9_SECOND_DOMAIN_SPECIFICATION.md`](docs/architecture/PHASE9_SECOND_DOMAIN_SPECIFICATION.md).
- **Constraint:** the second domain is **not** chosen by engineering; it is a separate owner decision. Only after a successful second domain may universality be considered proven; afterwards, new industries are Domain Packs, not new phases.
- **Depends on:** Phase 8 exit criteria.

### Dependency graph

```mermaid
flowchart LR
  P1[Phase 1 Ingestion] --> P2[Phase 2 Understanding]
  P2 --> P3[Phase 3 ISO Domain]
  P1 --> P4[Phase 4 UX]
  P3 --> P4
  P3 --> P5[Phase 5 Reporting/Ops]
  P4 --> P5
  P2 --> P6[Phase 6 Automation Engine]
  P6 --> P8[Phase 8 Platform Core]
  P3 --> P8
  P8 --> P9[Phase 9 Second Domain]
  P7[Phase 7 Umbrella M7.1-7.16] -. product maturation over .- P1
  P7 -.-> P3
  P7 -.-> P5
```

## 5. Current stage and next step

**Current:** documentation consolidation (DOC-03) on top of completed AUTO-02 engineering closure (committed `54f0f7b`, pushed). Phase 2/3 reconciliation residuals, Phase 4 browser acceptance, Phase 5/AUTO-02 staging gates (G4–G7) and Phase 8 migration workstreams remain open.

**Strategic order:** (1) fix true Phase 1–7 state and release gates; (2) finish documentation consolidation with one source of truth (this DOC-03); (3) continue Phase 8 remaining migration workstreams — stabilize contracts/extension points first, no mass module moves or service rewrites; (4) only then add a second Domain Solution (Phase 9); (5) only after its success, expand via Domain Packs. Phase 8 priorities come from `PLATFORM_MIGRATION_ROADMAP.md` after status reconciliation in the Phase 8 specification.

## 6. Persistent limitations and owner decisions

- Production authorization: **none** — staging acceptance and signed GO outstanding (Phase 5/AUTO-02 G4–G7).
- SEC-01-F05 (encryption at rest) and SEC-01-F06 (antivirus) unresolved; retention defaults in design docs are proposals, not approved policy.
- ADR-0010 (synchronous runtime) and decision register D-001…D-033 remain PROPOSED — engineering must not self-accept them.
- Phase 2 spec-vs-as-built gaps (§9.3) and Phase 3 methodological decisions require owner/architecture reconciliation, not silent redefinition.
- Streamlit/browser acceptance gaps (Phase 4) must not be reported as PASS.

## 7. Documentation map (canonical entry points)

Start with [`docs/DOCUMENTATION_INDEX.md`](docs/DOCUMENTATION_INDEX.md). Canonical roles:

| Document | Role |
|---|---|
| `README.md` (this file) | Product overview + full Phase 1–9 plan |
| [`docs/MASTER_ROADMAP.md`](docs/MASTER_ROADMAP.md) | Strategic roadmap, dependencies, exit criteria |
| [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) | **Single source of truth** for implementation status |
| [`docs/REQUIREMENTS_TRACEABILITY.md`](docs/REQUIREMENTS_TRACEABILITY.md) | Requirements → code → tests → evidence |
| [`docs/DOCUMENTATION_INDEX.md`](docs/DOCUMENTATION_INDEX.md) | Documentation catalog |
| [`docs/ACCEPTANCE_MATRIX.md`](docs/ACCEPTANCE_MATRIX.md) | Acceptance model (per-phase/milestone criteria) |
| [`docs/PROJECT_CONTINUATION_BACKLOG.md`](docs/PROJECT_CONTINUATION_BACKLOG.md) | Detailed tasks, dependencies, execution order |
| [`docs/DOCUMENTATION_DISPOSITION_MATRIX.md`](docs/DOCUMENTATION_DISPOSITION_MATRIX.md) | Canonical/historical/duplicate/deprecation dispositions |
| [`docs/PHASE_DOCUMENTATION_COVERAGE_MATRIX.md`](docs/PHASE_DOCUMENTATION_COVERAGE_MATRIX.md) | Phase 1–9 documentation completeness standard |

Historical evidence lives under `docs/reports/` and is never rewritten; DOC-03 evidence is in [`docs/reports/DOC_03/`](docs/reports/DOC_03/DOC_03_COMPLETION_REPORT.md).

## 8. Installation and quick start

```powershell
git clone <repository-url>
cd AI-ISO27001
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m iso_assistant.cli init-db   # verify exact CLI in docs/INSTALLATION.md before use
```

Authoritative steps (including supported environments, safe-runtime policy for worker acceptance, backup/restore CLI and upgrade) are in [`docs/INSTALLATION.md`](docs/INSTALLATION.md), [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md), [`docs/CLI_BACKUP_RESTORE.md`](docs/CLI_BACKUP_RESTORE.md) and [`docs/UPGRADE.md`](docs/UPGRADE.md). Do not improvise production deployment: see Phase 5 gates.

## 9. Development and testing

```powershell
.venv\Scripts\python.exe -m pytest tests/unit -q
.venv\Scripts\python.exe -m pytest tests/integration -q
.venv\Scripts\python.exe -m ruff check src tests
```

Consult [`docs/architecture/TESTING.md`](docs/architecture/TESTING.md), [`docs/REQUIREMENTS_TRACEABILITY.md`](docs/REQUIREMENTS_TRACEABILITY.md) and per-phase acceptance evidence before claiming a status. Worker-runtime acceptance requires the separately provisioned safe venv (SQLite policy) — see Phase 6/AUTO-02 evidence; never launch production operations (real DB migration/seed, real LLM providers, service installation) as part of a documentation or test task without explicit authorization.
