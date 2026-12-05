# TASK 7.6.2.1 — D1. Workspace Discovery Report

**Milestone:** 7.6.2 — End-to-End Compliance Workspace
**Nature:** Discovery only. No application source, tests, models, migrations or config changed.
**Repository is authoritative.** Prior task reports are historical evidence.

---

## 1. Method
Inspected current repository source (services, UI, automation, db) and the
architecture corpus (`docs/architecture/*`, `docs/MILESTONE_7_PRODUCT_ROADMAP.md`,
`docs/MASTER_ROADMAP.md`, `docs/reports/TASK_7_0_0_ARCHITECTURE_ROADMAP.md`).
Findings below cite `path:line` where known.

---

## 2. Component status (as-built)

### 2.1 Document Workspace
- `services/document_service.py` — `DocumentService.ingest_document` (`:74`,
  `UPLOAD_DOCUMENT`), `get_document`/`read_document_bytes`/`list_documents`
  (`VIEW_PROJECT`), `delete_document` (`DELETE_DOCUMENT`).
- `services/document_workspace_service.py` — `DocumentWorkspaceService.get_workspace`
  (`:222`, `VIEW_PROJECT`) returns a workspace model that already includes
  `workflow_progress` with `current_stage`, `next_action_target/label/id`
  (`ui/document_workspace.py:835-880`). **This is the de-facto single source of
  stage truth.**
- `services/document_intelligence_service.py` —
  `process_document` (`:594`, `RUN_ANALYSIS`) → classification+sections+passages;
  `correct_classification` (`REVIEW_GAP_ASSESSMENT`); `retrieve`/`list_passages`/
  `list_sections`/`get_classification` (`VIEW_PROJECT`).
- UI: `ui/document_workspace.py`, `ui/evidence.py`.

### 2.2 Evidence Intelligence
- `services/passage_evidence_service.py` — `create_from_passage[_key]`,
  `suggest_for_control` (`RUN_ANALYSIS`); `review_evidence`/`review_link`/
  `remove_link` (`REVIEW_GAP_ASSESSMENT`); `get`/`list_for_document`/
  `list_for_control` (`VIEW_PROJECT`). Source-integrity via `source_status`.
- No separate `EvidenceIntelligenceService` class exists; reuse/contradiction live
  inside `PassageEvidenceService` internals. **GAP-E1:** cross-run reuse/contradiction
  is not a first-class orchestration API.

### 2.3 Compliance Assessment
- `services/compliance_assessment_service.py` — `create_criterion_set` (`RUN_ANALYSIS`),
  `verify_criterion_set` (`APPROVE_GAP_ASSESSMENT`), `review_criterion_evidence_link`
  (`REVIEW_GAP_ASSESSMENT`), `assess_control` (`RUN_ANALYSIS`), `approve_snapshot`/
  `reject_snapshot` (`APPROVE_GAP_ASSESSMENT`), `get_snapshot`/`list_history`/
  `get_latest` (`VIEW_PROJECT`).
- `services/gap_analysis.py` — `run_ai_assessment_for_control` (`RUN_ANALYSIS`),
  `approve/reject_human_assessment` (`APPROVE_GAP_ASSESSMENT`), `get_pending`/
  `check_stale`/`history`/`metrics` (`VIEW_PROJECT`).
- `services/findings_service.py` — `persist_from_analysis`/`persist_records`
  (`RUN_ANALYSIS`); `transition_status` (approve/reject/reopen) requires
  `REVIEW_GAP_ASSESSMENT`/`APPROVE_GAP_ASSESSMENT`; `review_history` (`VIEW_PROJECT`).
- SoA: `soa/service.py` (`UPDATE_SOA`/`VERIFY_SOA`).
- Control mapping: `services/control_mapping.py`.

### 2.4 Human Review
- Findings transitions via `FindingsService.transition_status` (`:483`) — human only.
- Assessment snapshots approved/rejected via `ComplianceAssessmentService.approve_snapshot`
  / `reject_snapshot` — human only.
- Evidence accepted/rejected via `PassageEvidenceService.review_evidence`.
- All decisions audited via `AuditLogger` in the same transaction.
- **Completion signal:** the entity status (Finding/AssessmentSnapshot/Evidence) +
  AuditLog row. No first-class `ReviewDecision` entity (see traceability doc §2).

### 2.5 Risk & Treatment
- `services/risk_assessment_service.py` — `CREATE_RISK`/`UPDATE_RISK`/`ACCEPT_RISK`;
  `_record_trigger` reassessment; `affected_assets_json`.
- `services/risk_governance_service.py` — appetite/criteria/methodology governance.
- `services/risk_service.py` — legacy RiskItem; Finding→Risk linkage.
- UI: `ui/risk_register.py` (nested under Automation Center `risk_view`).
- **No auto risk creation/acceptance** (by design).

### 2.6 Assessment Reports
- `services/assessment_report_service.py` — `generate_report`/`generate_new_version`
  (VIEW_PROJECT + RUN_ANALYSIS), immutable snapshot + `content_fingerprint`,
  `SNAPSHOT_VERSION` with legacy pruning.
- `services/assessment_report_export_service.py` — PDF/DOCX/XLSX; renderers pure
  functions of the snapshot.
- UI: `ui/assessment_reports.py` (nested under Automation Center `assessment_view`).

### 2.7 Asset Inventory (7.6.1.x)
- `services/asset_inventory_service.py`, `ui/asset_inventory.py` — catalog control
  association, risk links, material-change triggers. Read-only `implementation_status`.

---

## 3. Automation Engine (as-built vs spec)
- Public API: `AutomationService.execute_workflow(db, workflow_definition,
  project_id, user_context, external_inputs=None, correlation_id=None, persist=True,
  persistence_observer=None) -> ExecutionResult` (`services/automation_service.py:163`).
  Revalidates trusted context + project access + per-node permissions.
- Model: in-memory frozen `WorkflowDefinition` (nodes/edges/external_inputs) +
  `TaskRegistry` (explicit registration) + `SequentialWorkflowExecutor`
  (synchronous, in-process). `ExecutionContext` carries only ids
  (run_id/task_run_id/project_id/actor_user_id/correlation_id).
- Persistence: `workflow_runs` + `workflow_node_runs` (unique `(workflow_run_id,
  node_id)`), written by `DatabasePersistenceObserver` per-event short transactions.
- Recovery: `workflow_recovery_service.py` **classifies** `recovery_state`
  (none/active/interrupted/unknown); it does **not** re-execute handlers.
- **Not implemented (spec MVP gaps):** persisted workflow definitions/versions,
  attempts table, run-events journal, worker/queue/lease enforcement, retry execution
  (`RetryPolicy` declared, unused), cancellation, timeouts, idempotency keys,
  `WAITING_APPROVAL`/`QUEUED`/`CANCELLED` states, automatic crash resume.
- Tier: **Prototype** (registry + validator + in-process executor + durable runs).
- **No task adapters** for assessment domain (only extraction/prep/chunk/analyze/backup).

---

## 4. Current navigation (as-built)
- Entry `ui/app.py` → `ui/auth.py:run_app` (`:687`). Single `st.radio`
  (`nav_selection`, `:539`) + `if/elif` dispatch (`:743-804`); `nav_requested`
  session key drives cross-page jumps (`:536-538`).
- Sidebar (`render_sidebar:509`): Dashboard; Evidence; Document Workspace; Control
  Monitoring; Asset Inventory; Automation Center; **placeholders** ISO Controls /
  Gap Analysis / Risk Register / Reports (`:526-529`); admin Backup & Restore /
  Data Integrity; Settings.
- Real Findings Review, Risk Register, Assessment Reports are **nested** inside
  Automation Center (`automation_view`), not top-level.
- Project context: `selected_project_id` + `get_valid_selected_project`
  (`:329`), passed as `project` to every page.
- Legacy `ui/pages/*` (6 files) are dead under the custom router; `4_…SoA.py` is a
  real orphan route not wired into dispatch.
- Context handoff keys: `workspace_document_id`, `evidence_selected_id`,
  `automation_selected_run_id`, `findings_selected_id`, `risk_selected_id`,
  `assessment_selected_report_id`, `*_view`/`*_view_requested`.

---

## 5. Reusable services (orchestrator must call these, not reimplement)
`DocumentService`, `DocumentWorkspaceService`, `DocumentIntelligenceService`,
`PassageEvidenceService`, `ComplianceAssessmentService`, `GapAnalysisService`,
`FindingsService`, SoA `service`, `RiskAssessmentService`, `RiskGovernanceService`,
`AssessmentReportService`, `AssessmentReportExportService`, `AssetInventoryService`,
`AutomationService` (+ `AutomationCenterService` facade), `AuditLogger`.

---

## 6. Gaps & constraints (carry into design)
- **GAP-1 (stage truth):** stage progression exists only inside
  `DocumentWorkspaceService.get_workspace().workflow`; no cross-stage journey state.
- **GAP-2 (waiting-for-user):** Automation Engine has no `WAITING_APPROVAL`; human
  gates exist only as domain statuses. Journey must model waiting itself.
- **GAP-3 (resume):** no automatic resume; recovery only classifies. Journey needs
  its own resumable state (or persisted job).
- **GAP-4 (idempotency):** no engine idempotency keys; journey must guard re-runs of
  irreversible ops (report generation, risk acceptance).
- **GAP-5 (definitions):** no persisted workflow definitions; journey definition is
  in-code (like `ISO_DOCUMENT_PROCESSING_WORKFLOW`).
- **GAP-6 (sync execution):** `execute_workflow` runs inline on caller session/thread;
  a long journey would block a Streamlit request → journey must be thin, stage-scoped,
  and resumable, not one blocking DAG.
- **GAP-7 (SoA stub/orphan):** SoA UI is orphaned; SoA service partially stubbed.
- **GAP-8 (traceability weaknesses):** Evidence→Control and Finding→Risk links are
  JSON/document-level (per traceability doc §2); journey must not depend on strong FKs
  that do not exist.
- **GAP-9 (chunk persistence):** chunking not persisted (workflow output only).

---

## 7. Permission model (constants.py:88)
VIEW_PROJECT, UPLOAD_DOCUMENT, DELETE_DOCUMENT, RUN_ANALYSIS,
REVIEW_GAP_ASSESSMENT, APPROVE_GAP_ASSESSMENT, CREATE_RISK, UPDATE_RISK,
ACCEPT_RISK, UPDATE_SOA, VERIFY_SOA, MANAGE_ASSETS, ADMIN_CONFIG, RESTORE_EXECUTE.
Roles: ANALYST, RISK_OWNER, AUDITOR, ADMINISTRATOR (ROLE_PERMISSIONS).

---

## 8. Key file index (studied)
Services: `src/iso_assistant/services/{document_service,document_workspace_service,
document_intelligence_service,passage_evidence_service,compliance_assessment_service,
gap_analysis,findings_service,control_mapping,risk_assessment_service,
risk_governance_service,risk_service,assessment_report_service,
assessment_report_export_service,asset_inventory_service,automation_service,
automation_center_service,workflow_persistence_observer,workflow_recovery_service,
workflow_history_service}.py`; `src/iso_assistant/soa/service.py`;
`src/iso_assistant/db/{models,workflow_repository,migrations}.py`;
`src/iso_assistant/automation/**`; `src/iso_assistant/constants.py`.
UI: `ui/{auth,document_workspace,evidence,findings_review,risk_register,
assessment_reports,asset_inventory,control_monitoring,automation_center,app}.py`,
`ui/pages/*`.
Docs: `docs/architecture/{MILESTONE_7_TARGET_ARCHITECTURE,
MILESTONE_7_DATA_AND_TRACEABILITY_MODEL,MILESTONE_7_AI_PIPELINE,
AUTOMATION_ENGINE_SPECIFICATION,DATABASE,SECURITY}.md`,
`docs/{MILESTONE_7_PRODUCT_ROADMAP,MASTER_ROADMAP}.md`,
`docs/reports/TASK_7_0_0_ARCHITECTURE_ROADMAP.md`.