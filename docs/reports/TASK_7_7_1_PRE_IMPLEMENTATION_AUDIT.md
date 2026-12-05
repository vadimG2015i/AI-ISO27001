# TASK 7.7.1 — Product Acceptance & Quality: Pre-Implementation Audit

**Milestone:** 7.7 — Product Acceptance & Quality
**Task type:** Architecture, implementation and test-readiness audit (audit only)
**Status:** Complete
**Date:** 2026-11-30
**Branch:** `feature/document-ingestion`

> Audit only. No production code, schema, dependency or configuration was changed.
> Every finding below is grounded in repository evidence (file path + symbol, and a
> test name where one exists). Documentation is not treated as proof.

---

## 1. Executive summary

The product has a **broad, real implementation** of the compliance lifecycle: document
ingest, passage-level evidence with source-integrity tracking, control mapping, AI
findings with human approval, risk treatment, immutable assessment snapshots and
report generation with evidence provenance. The Journey orchestrator (J2–J10) is
hardened and covered by unit, integration and acceptance tests.

However, the product **cannot yet demonstrate a fully defensible, end-to-end product
acceptance** for four reasons:

1. **Navigation/entry-point gaps (HIGH).** Four sidebar entries are explicit
   placeholders — ISO Controls, Gap Analysis, Risk Register, Reports
   (`ui/auth.py:795-822`). Functional equivalents exist inside *Automation Center* and
   *Compliance/Document Workspace*, but a first-time user following the sidebar cannot
   reach them. Step 1 (create project) has **no UI at all** (`MISSING`).
2. **Traceability is JSON-based at the weakest links (HIGH).**
   `Risk.source_finding_ids_json` and `AssessmentSnapshot.finding_ids_json` /
   `evidence_provenance_json` are plain JSON arrays with no FK/join table, so an
   auditor cannot rely on referential integrity from a report finding back to source.
3. **AI quality is only evaluable for one stage (HIGH).** Only semantic-finding
   extraction has a versioned dataset + metrics harness
   (`tests/fixtures/llm_evaluation/`, `tests/unit/llm/test_evaluation_dataset.py`).
   Classification, retrieval, evidence suggestion, control mapping and AI risk drafts
   have **no ground-truth dataset or metrics**.
4. **Browser E2E is not reproducible (MEDIUM).** Playwright is neither declared
   (`pyproject.toml`, `requirements-dev.txt`) nor installed; all
   `tests/integration/browser/*` skip. `streamlit`, `httpx`, `ruff` are also absent in
   this environment.

The TASK 7.6.2.5 follow-up points are mostly **confirmed safe by code**, with one
**partial** (J4 validity) and one **documentation** correction (orchestrator file is
untracked, not modified).

Recommended 7.7 decomposition is in §13.

---

## 2. Repository and branch identification

- Repo root: `C:\projects\backup\1511\AI-ISO27001`
- Branch: `feature/document-ingestion` (`git rev-parse --abbrev-ref HEAD`)
- Layout: Streamlit UI in top-level `ui/`; services in `src/iso_assistant/services/`;
  domain in `src/iso_assistant/`; models in `src/iso_assistant/db/models.py`;
  tests in `tests/{unit,integration}`.
- `git status --short` (scoped): `?? docs/reports/`,
  `?? src/iso_assistant/services/journey_orchestrator_service.py`,
  `?? tests/integration/compliance_workspace/`. The orchestrator is **untracked**
  (`git ls-files --error-unmatch` → “did not match any file(s) known to git”).

---

## 3. Reference journey coverage matrix (12 steps)

Status labels: IMPLEMENTED / PARTIAL / MISSING / NOT VERIFIED / BLOCKED BY ENVIRONMENT.

| # | Step | UI entry point | Service / API | Authoritative model | Status | Key evidence |
|---|---|---|---|---|---|---|
| 1 | Admin creates project | **none** | `Project` inserted directly | `Project` `models.py:31` | **MISSING** | No create-project page; `ui/auth.py:438` only selects existing |
| 2 | Upload policy | `ui/evidence.py:447` `render_evidence_page` (uploader 480-519) | `DocumentService.ingest_document` (`ui/evidence.py:113`) | `Document` `models.py:84` | IMPLEMENTED | `test_task_05_6b_evidence_ui.py::test_evidence_upload_list_details_search_delete_audit` |
| 3 | Extract & index | `ui/automation_center.py:437`; `ui/document_workspace.py:663` | `AutomationCenterService.execute_workflow`; `DocumentIntelligenceService.process_document` | `SemanticAnalysisRun` `models.py:590` | IMPLEMENTED | `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey` |
| 4 | Select scope | J4 in `ui/compliance_workspace.py:164`; doc-workspace 504-569 | `ComplianceAssessmentService.create_criterion_set/verify_criterion_set` | `AssessmentCriterionSet` `models.py:2071` | **PARTIAL** | Sidebar “Gap Analysis (Placeholder)” `ui/auth.py:802` |
| 5 | AI passages/evidence | `ui/document_workspace.py:276-403` | `PassageEvidenceService.create_from_passage_key/suggest_for_control` | `PassageEvidence` `models.py:1950` | IMPLEMENTED | `tests/unit/test_passage_evidence_service.py` |
| 6 | Map evidence→control | `ui/evidence.py:380-418`; doc-ws 570-613 | `ControlMappingService.map_evidence_to_control`; `PassageEvidenceService.review_link` | `ControlEvidenceLink` `models.py:134`; `PassageEvidenceControlLink` `models.py:2021` | IMPLEMENTED | `test_task_05_6b_evidence_ui.py::test_control_mapping_audit_and_no_unlink` |
| 7 | AI findings/status | `ui/findings_review.py:152`; automation run | `FindingsService.persist_from_analysis`; `GapAnalysisService.run_ai_assessment_for_control` | `Finding` `models.py:653` | IMPLEMENTED | `tests/unit/test_findings_service.py` |
| 8 | Reviewer approves | `ui/findings_review.py:269-383` (confirm checkbox 347) | `FindingsService.transition_status`; J6/J8 gates | `Finding` + `AuditLog` | IMPLEMENTED | `test_journey_human_gates.py::test_j6_blocks_until_every_evidence_reviewed`, `::test_j8_blocks_until_snapshot_approved` |
| 9 | Findings→risks | `ui/risk_register.py:257-311` (source finding ids) | `RiskAssessmentService.create_risk/link_findings` | `Risk.source_finding_ids_json` `models.py:1033` | IMPLEMENTED | `tests/unit/test_risk_service.py` |
| 10 | Risk treatment | `ui/risk_register.py:324-550`; review queue 892 | `RiskAssessmentService.create_treatment_plan/.../close_risk` | `RiskTreatment` `models.py:1107` | IMPLEMENTED | `test_task_6_3_5_browser_journeys.py` (full lifecycle) |
| 11 | Generate report | `ui/assessment_reports.py:273-346` | `AssessmentReportService.generate_report` | `AssessmentReport` `models.py:801` | IMPLEMENTED | `tests/integration/services/test_assessment_report_service.py` |
| 12 | Report links evidence/decisions | `ui/assessment_reports.py:349-494` | `AssessmentReportService.get_report/get_report_sources` | `snapshot_json` `models.py:844` | IMPLEMENTED | `tests/integration/services/test_stage2_document_traceability.py` |

**Placeholder sidebar pages** (`ui/auth.py`): ISO Controls (795), Gap Analysis (802),
Risk Register (809), Reports (816) — all render “Not implemented yet.” Real
equivalents live in Automation Center (Risk Register, Assessment Reports) and
Compliance/Document Workspace (scope/gap). This is a **navigation** gap, not a
missing-engine gap.

---

## 4. Traceability-chain matrix

Chain: Project → Document → Document Version → Passage → Evidence → Control →
Finding → Assessment Snapshot → Human Decision → Risk → Treatment → Report.

| Link | Relationship | Project-scoped | Immutable | In report snapshot | Survives doc update | Safe on missing source |
|---|---|---|---|---|---|---|
| Project→Document | FK `documents.project_id` CASCADE (`models.py:95`) | yes | doc metadata mutable | yes (`ReportDocument`) | new version = new row | cascade |
| Document→Passage | `document_passages.document_id` (`models.py:1910`) | via doc | rebuilt on re-extract | partial (offsets/hashes) | old passages remain | `passage_id` nullable |
| Passage→Evidence | `passage_evidence.passage_id` nullable + denormalized snapshot (`models.py:1950`) | yes | status mutable | yes (`ReportPassageEvidenceProvenance`) | STALE/MISSING detection | never re-pointed (`_source_status` 188-203) |
| Evidence→Control | `PassageEvidenceControlLink` real M:N (`models.py:2021`) | yes | link review mutable | yes | survives by id | accept requires CURRENT |
| Finding→Snapshot | **JSON** `finding_ids_json` (`models.py:2245`) | via snapshot | snapshot immutable | yes | new snapshot | **dangling ids possible** |
| Snapshot→Decision | `approval_status/approved_by/approved_at` on snapshot (`models.py:2269`) | yes | approval mutates row* | yes | survives | n/a |
| Finding→Risk | **JSON** `Risk.source_finding_ids_json` (`models.py:1033`) | via risk | risk mutable | yes (`source_finding_count`) | survives as ids | **dangling ids possible** |
| Risk→Treatment | FK `risk_treatments.risk_id` (`models.py:1107`) | yes | mutable | yes | survives | FK |
| Report identity | `content_fingerprint` + `snapshot_version` (`models.py:849`) | yes | immutable | self | new report via `supersedes_report_id` | validated on read |

\* `AssessmentSnapshot` has `before_update`/`before_delete` guards (`models.py:2278-2285`)
that raise on any ORM update, so approval must be a **new snapshot version** — verify in
`compliance_assessment_service` (the approval columns exist but the guard forbids
in-place mutation).

**Exact traceability-loss points:**

1. **JSON identifier links** — `Risk.source_finding_ids_json`,
   `AssessmentSnapshot.finding_ids_json`, `evidence_provenance_json`,
   journey `result_refs`. No FK/join table → no DB referential integrity; deletion of a
   finding leaves dangling ids; an auditor cannot guarantee the referenced object still
   exists. (`models.py:1033,2245`; `journey/contracts.py:136-150`)
2. **Document version identity is implicit** — no `version_number`/`parent_document_id`
   on `Document`; re-upload creates a new row linked only by filename/hash.
3. **Prompt/strategy version** — `profile_version` and `model` are captured
   (`analysis/profile.py`, `models.py:641`), but there is **no independent prompt
   version or strategy registry**.
4. **Passage vs document level** — passage evidence carries a denormalized snapshot
   (good), but legacy `ControlEvidenceLink` is document-level without staleness
   tracking.

---

## 5. AI-quality evaluation readiness

| Capability | Exists? | Evidence |
|---|---|---|
| Versioned eval dataset | PARTIAL (1 stage) | `tests/fixtures/llm_evaluation/*.json` (3 files, 15 findings, 7 categories) |
| Positive + negative examples | PARTIAL (positives only) | fixtures have expected findings; no “no-finding” spans |
| Reproducible fixtures | PARTIAL | semantic fixtures deterministic; other stages use in-test constants |
| Eval harness | PARTIAL | `tests/fixtures/llm_evaluation/metrics.py:51` `compute_metrics` (P/R/F1) |
| Quality metrics | PARTIAL | only semantic findings (P/R/F1) |
| Regression baseline | PARTIAL | `test_evaluation_dataset.py::test_analyzer_matches_golden_dataset_perfectly` (FakeLLM = 1.0) |
| Prompt/strategy/model tracking | PARTIAL | `profile_version`, `model`, `provider`, `ai_schema_version` present; no prompt/strategy version |
| AI vs human separation | IMPLEMENTED | `review_status`, `origin`, `mapping_source`, `FindingStatus.NEW`, `AIRiskDraftRun`, `approval_status` |

Per-stage evaluability **without live LLM in CI**:

| Stage | Deterministic CI? | Dataset | Metric support |
|---|---|---|---|
| Document classification | yes (rule) | none | none |
| Section detection | yes (regex) | none | none |
| Passage retrieval | yes (lexical) | none | none |
| Evidence candidate gen | yes (lexical) | none | none |
| Evidence→control mapping | yes (rules) | none | none |
| Finding/status proposals | engine yes (FakeLLM) | **yes** | **P/R/F1** |
| AI risk drafts | no (direct `AIClient`) | none | none |

**No defensible baseline exists** for classification, retrieval, evidence suggestion,
control mapping or risk drafts. Proposed (do not invent thresholds): build versioned
fixtures with human labels, then measure classification accuracy/macro-F1,
Recall@k/Precision@k, evidence/control-mapping precision/recall, finding FP/FN,
unsupported-claim rate, provenance completeness — stored under
`tests/fixtures/evaluation_baselines/<pipeline>_<version>.json`.

**Live-LLM policy:** CI defaults to `llm_provider=mock`
(`tests/integration/test_pipeline.py:12-13`); live tests are opt-in via
`llm_live` marker + `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1`
(`pyproject.toml:52`, `tests/integration/llm_live/conftest.py`). **Gap:**
`RiskService.generate_ai_risk_draft` instantiates `AIClient()` directly
(`risk_service.py:62,247-350`) with no fake-client test.

---

## 6. Reassessment / versioning readiness

| Aspect | Status | Evidence |
|---|---|---|
| Document version identity | PARTIAL | `Document` has `file_hash` + unique `(project_id,file_hash)` (`models.py:91,100`); **no version number / parent link** |
| Versions↔passages | PARTIAL | passages rebuilt per document row; old rows remain |
| Evidence provenance vs original version | PARTIAL | `PassageEvidence.document_id` → current doc; old evidence becomes STALE/MISSING, not linked to original version |
| Changed doc invalidates derived results | IMPLEMENTED | `_source_status` CURRENT/STALE/MISSING; accept requires CURRENT (`passage_evidence_service.py:188-203,601-613`) |
| Reassessment → new snapshot | IMPLEMENTED | `AssessmentSnapshot` versioned + immutable (`models.py:2203-2285`) |
| Old snapshots immutable/accessible | IMPLEMENTED | `before_update`/`before_delete` guards |
| Reports identify doc version + snapshot | PARTIAL | snapshot_id + document_ids captured; **document version number not captured** |
| Obsolete evidence reused as current | prevented | accept requires SOURCE_CURRENT |

**Scenario classification: PARTIAL** — upload → assess → report → upload new version →
reassess → new snapshots/reports distinct → old report/provenance intact. Snapshot/report
immutability and supersedes links are implemented; document versioning and original-version
provenance are row/hash-based, not explicit lineage; JSON id links lack integrity.

---

## 7. Browser / UI acceptance readiness

| Question | Finding | Classification |
|---|---|---|
| Real browser E2E runnable? | Playwright not declared/installed; `importorskip` skips | **BLOCKED BY ENVIRONMENT** (dependency-not-installed) |
| Browser framework | Playwright sync only | — |
| Auth fixture | `make_user_context` + `in_memory_db` + `sample_project` (`tests/conftest.py`) | test-implemented |
| Project context survives nav/rerun | `resolve_trusted_session` + `get_valid_selected_project` + `_clear_document_context` (`ui/auth.py:187-216,329-356`) | IMPLEMENTED (AppTest) |
| Stepper actions in real runtime | unit/AppTest covered; browser not executable | test-implemented-not-executable |
| Human gates UI+backend | confirm checkbox + `APPROVE_GAP_ASSESSMENT` + J6/J8 | IMPLEMENTED |
| Report export/nav | PDF/DOCX/XLSX + detail | IMPLEMENTED (browser not executable) |
| Errors/waiting states | generic safe messages, no tracebacks | IMPLEMENTED |

Executable UI coverage without a browser: `tests/integration/test_task_05_6a_streamlit_shell.py`
and `test_task_05_6b_evidence_ui.py` (Streamlit AppTest; require `streamlit`, absent here).

**Minimal proposed browser suite:** login → create/select project → upload → run
workflow → J4 scope → J6 evidence review → J8 approve → generate report → export →
assert no traceback and project isolation.

---

## 8. Security and abuse-case matrix

| # | Scenario | Entry point | Existing protection | Test coverage | Gap / remediation |
|---|---|---|---|---|---|
| 1 | Cross-project doc/evidence/report | services `_get_scoped` | project match, no existence leak | `test_ui_rbac.py`, `test_assessment_report_service.py::test_project_isolation_and_report_id_substitution` | export **download** isolation untested → add test |
| 2 | Foreign ids via `result_refs` | `complete_stage` | validate-before-claim + per-stage project checks | `test_journey_orchestrator_hardening.py::test_start_rejects_foreign_document` | no test passes foreign assessment/report id via `result_refs` → add |
| 3 | Unauthorized approval/reject | `review_evidence`, J6/J8 | `REVIEW_GAP_ASSESSMENT` + CURRENT | `test_passage_evidence_service.py::test_review_lifecycle_and_permissions` | link-level denial untested → add |
| 4 | Unauthorized risk create/treat | `RiskAssessmentService` | RBAC + isolation | `test_risk_assessment_service.py::test_rbac_and_project_isolation` | none material |
| 5 | Replay / idempotency-key forge | `complete_stage` | state machine + op claim | `test_journey_orchestrator_hardening.py::test_repeated_success_is_idempotent` | caller-supplied `operation_key` not tested → add |
| 6 | Concurrent/stale revision | `_guarded_update` | conditional UPDATE + partial unique index | `test_journey_orchestrator_hardening.py::test_stale_revision_across_sessions` | None-path concurrency minor |
| 7 | Another user’s/project’s Journey | `_load` | project-scoped, same error | `test_journey_project_isolation.py` | journeys are project- not per-user-scoped (design note) |
| 8 | Report export w/o permission | `export_service` | export needs RUN_ANALYSIS; download needs VIEW_PROJECT | `test_assessment_report_export_service.py::test_rbac_auditor_cannot_export` | auditor **can download** existing export — decide policy + test |
| 9 | Forged/stale UI session | `ui/auth.py` | revalidate each render, never trust UI | `test_task_05_6a_streamlit_shell.py`, `test_authentication.py` | no streamlit-free unit test of helpers → add |
| 10 | Provenance/snapshot tamper | fingerprint + guards | deterministic fingerprint, path guards | `test_assessment_report_export_service.py::test_fingerprint_mismatch_is_refused` | none material |

No destructive testing performed; local code/test audit only.

---

## 9. TASK 7.6.2.5 follow-up verification

| # | Point | Verdict | Evidence |
|---|---|---|---|
| 1 | J6 must not complete with zero evidence | **CONFIRMED SAFE** | `journey_orchestrator_service.py:994-995` `if not evidence: return False` |
| 2 | J4 must establish project ownership **and actual validity** | **PARTIAL** | ownership checked `:964-965`; validity only `verified_by is None` `:966-967`; **does not check `completeness_status`/`source_verification_status`** |
| 3 | J7/J8 reject other-project/control snapshots | **CONFIRMED SAFE** | `get_latest` filters `project_id`+`control_id` (`compliance_assessment_service.py:1875-1883`); criterion set project checked `:1016,1036` |
| 4 | J10 verifies report readable + current project | **CONFIRMED SAFE** | `get_report` → `_get_scoped(project_id, report_id)` (`assessment_report_service.py:1637-1650`) |
| 5 | `result_refs` cannot attach foreign ids | **CONFIRMED SAFE (code)** | J2 `_require_document_in_project`; J4 project check; J10 scoped — **but no test passes foreign assessment/report id** (coverage gap) |
| 6 | Git classification of orchestrator file | **CORRECTED** | file is **untracked** (`git ls-files --error-unmatch` fails), not “modified”; prior report label was contradictory |

**Smallest corrective task for point 2 (separate task, not this audit):** in
`validate_stage_completion` J4, additionally require
`criterion_set.completeness_status == "COMPLETE"` and
`criterion_set.source_verification_status == "VERIFIED"`.
Reproduction: seed a criterion set with `verified_by="x"` but
`completeness_status="UNVERIFIED"`, then `complete_stage(J4)` → currently succeeds
(should fail).

---

## 10. Test infrastructure matrix

| Layer | Command | Env requirements | Current result | Gap |
|---|---|---|---|---|
| Unit | `python -m pytest tests/unit -q` | Python + requirements, in-memory SQLite | NOT VERIFIED (env) | 4 legacy files import missing `docs/reports/evidence_05_6b_e2e_stabilization` → collection error |
| Service integration | `python -m pytest tests/integration/services -q` | + reportlab/docx/openpyxl | NOT VERIFIED (env) | streamlit/httpx absent |
| Journey acceptance | `python -m pytest tests/integration/compliance_workspace -q` | in-memory SQLite; UI needs streamlit | **13 passed, 1 skipped** (this env) | UI acceptance skips without streamlit |
| Browser E2E | `python -m pytest tests/integration/browser -q` | streamlit + **playwright + chromium** (undeclared) | BLOCKED BY ENVIRONMENT | playwright not in deps |
| Lint/type | `python -m ruff check .` ; `mypy` | ruff/mypy (dev) | BLOCKED BY ENVIRONMENT | ruff/mypy absent; `.ruff.toml` ignores F821 |
| Migration | `python -m pytest tests/unit/test_migrations.py tests/unit/test_migration_and_safety.py -q` | in-memory SQLite | NOT VERIFIED (env) | symlink cases skip on Windows |

Environment check (this machine): `streamlit MISSING`, `httpx MISSING`, `ruff MISSING`,
`playwright MISSING`; `pytest/sqlalchemy/reportlab/docx/openpyxl OK`.
No CI workflow, Makefile or tox present; commands live in `README.md:454-459`.

---

## 11. Critical and high-priority gaps

1. **CRITICAL — Step 1 create-project has no UI** (`MISSING`). Blocks a non-technical
   user from starting the journey.
2. **HIGH — Sidebar placeholders** for ISO Controls / Gap Analysis / Risk Register /
   Reports (`ui/auth.py:795-822`); users cannot discover real features.
3. **HIGH — JSON-based traceability** (`source_finding_ids_json`, `finding_ids_json`,
   `evidence_provenance_json`) lacks referential integrity.
4. **HIGH — AI quality evaluable for only 1 of 7 stages**; no datasets/metrics for the rest.
5. **HIGH — `RiskService.generate_ai_risk_draft` not testable without live LLM**
   (`risk_service.py:62`).
6. **MEDIUM — Browser E2E not reproducible** (playwright undeclared/absent).
7. **MEDIUM — J4 validity check partial** (completeness/source verification ignored).
8. **MEDIUM — Test hygiene:** legacy e2e-harness tests import removed artifacts;
   `.ruff.toml` ignores F821; no CI.

---

## 12. Dependencies and implementation risks

- Adding Playwright/streamlit to CI must be an explicit, separate decision (no new deps
  in this audit).
- Any traceability hardening must not break the accepted immutable-snapshot model.
- AI dataset work must stay deterministic (FakeLLM/ScriptedLLM) to avoid mandatory live
  calls.
- Reassessment lineage changes must preserve the accepted row/hash versioning.
- Risk: “endless testing cycle” — 7.7 tasks must be scoped to concrete, evidenced gaps.

---

## 13. Recommended Milestone 7.7 breakdown

Merge/reorder of the initial structure, justified by evidence:

- **7.7.2 — Navigation & Entry-Point Acceptance (was part of 7.7.5/7.7.7).** Add
  create-project UI + replace sidebar placeholders with real pages/redirects. *Justified
  by §3 Step 1 MISSING and §11.1–11.2.*
- **7.7.3 — Traceability & Report Defensibility Acceptance.** Add FK/join tables or
  validated id resolution for finding↔risk↔snapshot; auditor navigation report→source.
  *Justified by §4 loss points.*
- **7.7.4 — Document Versioning & Reassessment Acceptance.** Explicit version lineage +
  original-version provenance + distinct snapshots/reports. *Justified by §6 PARTIAL.*
- **7.7.5 — AI Quality Evaluation Dataset & Harness.** Versioned fixtures + metrics for
  all 7 stages; mock `AIClient` for risk drafts. *Justified by §5.*
- **7.7.6 — Browser E2E & User Journey Acceptance.** Declare/install Playwright; minimal
  journey suite. *Justified by §7.*
- **7.7.7 — Security & Abuse-Case Regression.** Close §8 gaps (export download isolation,
  foreign `result_refs`, link-level RBAC, forged `operation_key`, streamlit-free session
  tests). *Justified by §8.*
- **7.7.8 — Milestone 7 Product Acceptance & Documentation Closure.** Reconcile docs
  with reality, CI wiring, F821, legacy harness quarantine.

(7.7.1 = this audit.)

---

## 14. Proposed acceptance criteria per implementation task

- **7.7.2:** a new user can create a project, upload, and reach every real feature from
  the sidebar with no placeholder dead-ends; covered by AppTest.
- **7.7.3:** for a report finding, an auditor can navigate to the original passage and
  evidence; deletion of a source yields an explicit “missing” state, never a silent
  dangling id; covered by integration test.
- **7.7.4:** uploading a new document version yields a new snapshot + new report; old
  report/provenance unchanged; covered by integration test.
- **7.7.5:** each pipeline stage has a versioned fixture and a deterministic metric
  test; risk-draft path uses an injected fake client; no live LLM in CI.
- **7.7.6:** a Playwright suite runs the 12-step journey in CI; skips are explicit.
- **7.7.7:** each §8 gap has a passing regression test; no RBAC/isolation weakening.
- **7.7.8:** `ruff` clean (F821 enabled), no legacy collection errors, docs match code.

---

## 15. Explicitly deferred

- Live-LLM quality baselining (optional, opt-in only).
- Per-user (as opposed to project) Journey isolation — design decision, not a defect.
- Rewriting accepted immutable-snapshot/report architecture.
- Adding new orchestration engines or duplicating domain logic.
- Any production-code change — all fixes are separate 7.7.x tasks.