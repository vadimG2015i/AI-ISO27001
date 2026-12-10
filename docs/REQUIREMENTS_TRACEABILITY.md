# Requirements Traceability

> **Canonical traceability (DOC-03, 2026-12-10).** Links requirements → component → implementation → tests → evidence → status. A requirement is only covered if a test actually exercises it. Status truth: [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md).

## 1. Phase-level traceability

| Phase | Requirement source | Implementation (modules) | Tests / evidence | Status |
|---|---|---|---|---|
| 1 | `architecture/PHASE1_SPECIFICATION.md` | `services/document_service.py` (FileValidator, extraction, storage, dedup), `db/models.py` Document | ingestion unit/integration suites; SEC-01 reports (`reports/SEC_01/`) | IMPLEMENTED (residual SEC-01-F05/F06 owner decisions) |
| 2 | `architecture/PHASE2_SPECIFICATION.md` (§9.3 as-built), `AI_PIPELINE.md`, `MILESTONE_7_AI_PIPELINE.md`, `MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md` | `DocumentIntelligenceService`, `PassageEvidenceService`, `SemanticAnalysisEngine`/`FindingsService`, `DocumentPipelineService` v1.0 | ARCH-01 reconciliation; M7.1/M7.2 task reports | PARTIALLY IMPLEMENTED (§9.3 gaps) |
| 3 | `architecture/PHASE3_SPECIFICATION.md` | `ComplianceAssessmentService`, `RiskAssessmentService`, `RiskGovernanceService`, `StatementOfApplicabilityService`, `ControlImplementationService`, `AssessmentReportService(+Export)` | M7.3/M7.4/M7.5 task reports; assessment test suites | IMPLEMENTED WITH LIMITATIONS (methodology decisions open) |
| 4 | `architecture/PHASE4_SPECIFICATION.md` (DOC-03) | `ui/` (Streamlit pages, navigation, workspace), auth/RBAC services | M7.10 UI-01..04, M7.16 reports; `tests/unit/ui/` | PARTIALLY IMPLEMENTED (browser/Streamlit gaps POST-01/02) |
| 5 | `architecture/PHASE5_SPECIFICATION.md` (DOC-03), deployment/operations guides | reporting/export services, diagnostics, backup/restore services + CLI | M7.11/7.13/7.14 reports; backup integration suites (38 passed/1 skipped at AUTO-02 closure reproduction) | IMPLEMENTED WITH LIMITATIONS; production GO OWNER ACTION REQUIRED |
| 6 | `architecture/AUTOMATION_ENGINE_SPECIFICATION.md`, `PHASE6_OVERVIEW.md` | `automation/` core, `services/automation_service.py`, `services/task_queue*.py`, `worker/` | Phase 6 suites; AUTO-01/AUTO-02 reports (110-test regression reproduced at closure) | IMPLEMENTED WITH LIMITATIONS (ops G4–G7 open) |
| 7 | `architecture/PHASE7_OVERVIEW.md` (index) | M7.x services per milestone | per-milestone reports in `docs/reports/` | IMPLEMENTED WITH LIMITATIONS (per milestone) |
| 8 | `architecture/PHASE8_PLATFORM_CORE_SPECIFICATION.md`, `architecture/platform/*` | `platform/contracts.py`, `security/authorization_adapter.py`, `tools/architecture/` scanner | M7.12 reports (P0.1.x, P1.2, P2.1, P2.2); `tests/unit/platform/`, `tests/unit/architecture/` | PARTIALLY IMPLEMENTED |
| 9 | `architecture/PHASE9_SECOND_DOMAIN_SPECIFICATION.md` (DOC-03) | — (no second domain registered) | — | PLANNED |

## 2. Automation core requirements (carried forward, verified families)

| Family | Scope | Status |
|---|---|---|
| AC (contracts/registry/compiler/validator/executor/observer) | Phase 6.1–6.5 core | IMPLEMENTED |
| ISO handlers (ISO-1..6) | ISO 27001 task handlers on neutral contracts | IMPLEMENTED WITH LIMITATIONS (handler depth varies; see PHASE6_OVERVIEW) |
| LLM (LLM-1..6) | Provider protocol, Ollama prod, deterministic test | IMPLEMENTED WITH LIMITATIONS (OpenAI unwired) |
| SVC/PER/HIS/CON/REC/UI | Service lifecycle, persistence, history, concurrency, recovery, UI integration (TASK 6.1.8–6.1.14) | IMPLEMENTED WITH LIMITATIONS (sync model; recovery = no-replay policy) |
| DOM (Phase 1–3 domain) | Ingestion/analysis/assessment basics | Superseded by §1 rows (kept for history) |

Detail rows for AC/ISO/LLM/SVC families remain in git history of this file and in `PHASE6_OVERVIEW.md` §2/§8; DOC-03 did not re-audit every row (out of scope, §10 of task).

## 3. Security requirements (SEC-01)

| ID | Requirement | Status |
|---|---|---|
| SEC-01-F01..F04 | Ingestion/security fixes (validation, ZIP handling parts, ACL-related code fixes per SEC-01) | IMPLEMENTED (per SEC-01 reports) |
| SEC-01-F05 | Encryption at rest | OWNER ACTION REQUIRED (unresolved) |
| SEC-01-F06 | Antivirus / malware scanning depth | OWNER ACTION REQUIRED (heuristic only) |

## 4. AUTO-02 traceability

Design authority: `docs/reports/AUTO_01/` (ADR-0009, decisions D-001…D-033 PROPOSED). Implementation evidence: `docs/reports/AUTO_02/final_closure/` (closure report, acceptance matrix ENG-01…OPS-03, owner register OA-01…OA-08, Kilo verification report with reproduced 110 regression / 38+1 backup / Ruff results). Engineering complete; operational items OPS-01…03 = **OWNER ACTION REQUIRED**.

## 5. Phase 8 traceability (reconciled)

Implemented & tested: import-boundary scanner (`tools/architecture/rules.py`, `import_boundary.py`; `tests/unit/architecture/test_import_boundary.py`), neutral contracts (`platform/contracts.py`; `tests/unit/platform/test_contracts.py`), authorization wiring (`security/authorization_adapter.py`; automation service tests). Everything else in §1 Phase 8 row = specified/proposed only (`architecture/platform/PLATFORM_CONTRACTS_AND_EXTENSION_POINTS.md` contracts 1–3, 10–14). Full P0–P4 reconciliation: `PHASE8_PLATFORM_CORE_SPECIFICATION.md` §7.

## 6. Open traceability gaps (explicit, not hidden)

1. Phase 2 §9.3: HUMAN_VERIFIED/verification_scope fidelity + per-analysis lease/heartbeat/recovery (§8 of spec) — PARTIALLY IMPLEMENTED.
2. Phase 4: POST-01 approval-permission enforcement point; POST-02 navigation direct-access; Streamlit/browser acceptance NOT VERIFIED.
3. Phase 3: methodological decisions lacking owner approval recorded as decisions, not requirements coverage.
4. Phase 7.5: no consolidated milestone acceptance report found (task-level only) — milestone status NOT VERIFIED at rollup level.
5. Phase 8: `tests/unit/contracts/` freeze (roadmap P1.1) does not exist; contract tests live under `tests/unit/platform/`.

## 7. Maintenance rule

New requirements enter via phase specifications first, then get a row here with concrete test/evidence paths. Status words must match `IMPLEMENTATION_STATUS.md` vocabulary exactly.
