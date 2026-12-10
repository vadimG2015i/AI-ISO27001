# Implementation Status — single source of truth

> **Canonical status document (DOC-03, 2026-12-10).** Baseline: branch `feature/milestone-7-10`, HEAD `54f0f7b4bf301d5a711530329526ecf00b3e50dc`. This file supersedes the pre-Milestone-7 snapshot that previously occupied it (see git history) and the stale `b55bafc`/`aafa881` baselines cited in older documents. If this file and any other document disagree on implementation status, **this file wins** — and the other file should be corrected to point here.
>
> **Vocabulary:** `IMPLEMENTED` · `IMPLEMENTED — ACCEPTANCE VERIFIED` · `IMPLEMENTED WITH LIMITATIONS` · `PARTIALLY IMPLEMENTED` · `PLANNED` · `DEFERRED` · `BLOCKED` · `OWNER ACTION REQUIRED` · `NOT VERIFIED` · `HISTORICAL`. A specification existing is never proof of implementation.

---

## 1. Phase status (authoritative)

| Phase | Status | Evidence anchor |
|---|---|---|
| 1 Ingestion | IMPLEMENTED | `src/iso_assistant/services/document_service.py` (validator/extractor/storage), `PHASE1_SPECIFICATION.md` |
| 2 Understanding | PARTIALLY IMPLEMENTED | `PHASE2_SPECIFICATION.md` §9.3 as-built notice; ARCH-01 reconciliation |
| 3 ISO Domain | IMPLEMENTED WITH LIMITATIONS | Phase 3 services (below); M7.1–7.5 task reports |
| 4 UX | PARTIALLY IMPLEMENTED | Milestone 7.10 UI + 7.16 reports; `PHASE4_SPECIFICATION.md` (DOC-03) |
| 5 Reporting/Ops | IMPLEMENTED WITH LIMITATIONS; production authorization OWNER ACTION REQUIRED | M7.11/7.13/7.14; deployment/operations guides; AUTO-02 G4–G7 open |
| 6 Automation Engine | IMPLEMENTED WITH LIMITATIONS | `PHASE6_OVERVIEW.md`; AUTO-02 engineering closure (`54f0f7b`) |
| 7 Umbrella M7.1–7.16 | IMPLEMENTED WITH LIMITATIONS (per milestone, §4) | `PHASE7_OVERVIEW.md` index |
| 8 Platform Core | PARTIALLY IMPLEMENTED | M7.12 closure (boundary+contracts+authz); `PHASE8_PLATFORM_CORE_SPECIFICATION.md` §7 |
| 9 Second Domain | PLANNED | `PHASE9_SECOND_DOMAIN_SPECIFICATION.md`; domain selection is owner decision |

## 2. Phase 1 — implemented baseline

Implemented: PDF/DOCX/XLSX validation, text/table extraction, stored files with SHA-256 de-duplication, `Document` entities, extraction statuses, audit via audit log. **Known limits (documented, not hidden):** `_scan_for_malware()` is a heuristic deny-list — not antivirus/sandbox (SEC-01-F06 open); no explicit ZIP expanded-size/entry-count/ratio limits visible (SEC-01-F03 fixed parts notwithstanding, owner residual-risk decision open); encryption at rest unresolved (SEC-01-F05). Storage ACL/retention policy: **OWNER ACTION REQUIRED**.

## 3. Phase 2 & 3 — as-built facts

**Phase 2 (preserve spec §9.3 distinction):** `DocumentIntelligenceService` + `PassageEvidenceService` exist (classification/normalization/passage retrieval with provenance); a **separate** `SemanticAnalysisEngine`/`FindingsService` path exists; `DocumentPipelineService` v1.0 is a synchronous contract. Gaps vs target spec: incomplete `HUMAN_VERIFIED`/`verification_scope` correspondence; no full per-analysis lease/heartbeat/recovery contract equivalent to spec §8. Status: **PARTIALLY IMPLEMENTED** — substantial, not fully spec-compliant. Do not confuse Phase 2 runtime stages (spec §10 milestones 2.1–2.5) with development milestones.

**Phase 3:** implemented services — `ComplianceAssessmentService`, `RiskAssessmentService`, `RiskGovernanceService`, `StatementOfApplicabilityService`, `ControlImplementationService`, `AssessmentReportService`, `AssessmentReportExportService` (evidence-first decisions, SoA lifecycle, snapshots/reports). **IMPLEMENTED WITH LIMITATIONS:** methodological/product choices inside assessment/risk semantics that lack recorded owner approval are listed as owner decisions in `PHASE3_SPECIFICATION.md` reconciliation needs — implemented code does not equal approved methodology.

## 4. Phase 7 umbrella — per-milestone status (summary; detail in PHASE7_OVERVIEW)

| Milestone | Status | Note |
|---|---|---|
| 7.1 Classification/retrieval foundations | IMPLEMENTED WITH LIMITATIONS | Task-level reports; no single milestone rollup |
| 7.2 Evidence traceability/provenance | IMPLEMENTED WITH LIMITATIONS | Task-level reports |
| 7.3 Compliance assessment engine | IMPLEMENTED WITH LIMITATIONS | Criteria provenance/coverage tasks |
| 7.4 SoA lifecycle | IMPLEMENTED WITH LIMITATIONS | Task-level reports |
| 7.5 (7.5.x tasks) | NOT VERIFIED at milestone level | Task dirs exist; no consolidated rollup found by DOC-03 agents |
| 7.6 Consolidated audit/workspace | IMPLEMENTED WITH LIMITATIONS | Completion reports present |
| 7.7 Final acceptance sign-off | HISTORICAL (sign-off doc) | Acceptance evidence only; not production authorization |
| 7.8 Architecture/completion | IMPLEMENTED WITH LIMITATIONS | Final acceptance + residual actions documented |
| 7.9 Governance hardening/closure | IMPLEMENTED WITH LIMITATIONS | Residual actions documented |
| 7.10 Architecture consolidation + UI-01..04 | IMPLEMENTED WITH LIMITATIONS | Streamlit/browser checks limited (§5) |
| 7.11 Product hardening/release readiness | IMPLEMENTED WITH LIMITATIONS | Backup/restore verified in scope |
| 7.12 Platform boundary remediation | IMPLEMENTED — ACCEPTANCE VERIFIED (boundary scope only) | Scanner + neutral contracts + authz wiring; see Phase 8 spec |
| 7.13 Deployment/operational readiness | IMPLEMENTED WITH LIMITATIONS | Release gates/blockers documented; GO still owner decision |
| 7.14 Pilot/staging/production gates | OWNER ACTION REQUIRED | Go/no-go framework exists; no production GO signed |
| 7.15 LLM integration/evaluation/security | IMPLEMENTED WITH LIMITATIONS | Capability/gap reports present |
| 7.16 UI journey hardening | IMPLEMENTED WITH LIMITATIONS | Defect registers/limitations documented |

Milestone 7 as a whole is **not** production-accepted. Completion reports are evidence, not authorization.

## 5. Phase 4 known gaps (from code inspection, DOC-03)

- **POST-01 (approval permission):** Human Gate approve/reject actions in `ui/` rely on session context; the UI layer does not independently enforce a distinct APPROVE permission (backend automation authorization does enforce `RUN_ANALYSIS`/node permissions). Recorded as a Phase 4 acceptance gap — **OWNER ACTION REQUIRED** (decide enforcement point); not fixed by DOC-03 (documentation task).
- **POST-02 (navigation gate):** Automation Center navigation visibility is permission-gated (`VIEW_PROJECT`/`RUN_ANALYSIS` at service/navigation layer); direct page access relies on page-level session checks. Recorded gap; browser-level verification **BLOCKED** historically (Streamlit not always available) — never report skipped renderer/browser checks as PASS.
- Streamlit-dependent acceptance (7.10: 11 skipped; browser not run) remains **NOT VERIFIED** for those checks.

## 6. Phase 6 / AUTO-02 boundary

Implemented (synchronous, sequential): neutral task contracts/registry/compiler/validator, `SequentialWorkflowExecutor`, `PersistenceObserver` + DB observer, execution history, `AutomationService` authorization (`authorize_workflow()`), ISO task handlers, LLM client protocol (Ollama production; OpenAI adapter unwired). AUTO-02 added (engineering-verified, committed `54f0f7b`): SQLite `task_queue`/`task_attempts` (schema v19), claim/fencing, recovery classifier, worker runtime + runner acceptance in isolated fixtures. **Not operationally accepted:** production worker deployment, scheduler, distributed execution, automatic retry enablement — G4/G5/G6/G7 remain **OWNER ACTION REQUIRED**; production **NO-GO**. Five accepted Ruff BLE001 findings remain a documented limitation. ADR-0010 and D-001…D-033 remain PROPOSED.

## 7. Phase 8 factual state (summary; full §7 in Phase 8 spec)

Implemented: local import-boundary scanner (AST + pytest; **not CI/ruff/import-linter**), six neutral contracts in `iso_assistant/platform/contracts.py`, `AuthorizationExtension` wired via `IsoAuthorizationAdapter` (transitional per-execution default remains). Not implemented: `DomainSolution`/`DomainManifest`, generic `RuntimeScope<T>`, legacy analyzer global removal (mitigated only), `PersistenceAdapter`, `AuditEvent`/`AuditSink`, `ProviderAdapter` registration, domain persistence isolation, Application Shell/UI DTO boundary, lifecycle split (roadmap P1.3), CI enforcement. Platform ADR proposals 001–005 are PROPOSED (separate series from accepted decisions 0001–0009).

## 8. Explicitly NOT implemented / not to claim

HTTP API serving layer; distributed/scheduled execution; automatic retry as an operational feature; antivirus; encryption at rest (SEC-01-F05); multi-domain support (Phase 9 not started); per-domain DB isolation; UI DTO shell; signed production release.

## 9. How to update this file

A status may be raised only with: code reference + test evidence + (for acceptance claims) the acceptance report path. Update `REQUIREMENTS_TRACEABILITY.md` in the same change. Never edit historical reports to match new status.
