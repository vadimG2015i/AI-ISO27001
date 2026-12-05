# D2. Workspace Journey Architecture

**Milestone 7.6.2 — End-to-End Compliance Workspace**
Companion docs: D1 Discovery, D3 Contracts, D4 Implementation Plan.
This document proposes architecture only; it does not change source.

---

## 1. Principles
1. Orchestration is a **thin coordinating layer** over existing domain services. It
   owns *journey state and sequencing*, never domain data.
2. **No new engines.** No second Risk/Compliance/Automation engine. `AutomationService`
   is reused where a step is a deterministic, restartable unit; plain service calls are
   used where a step needs a human decision.
3. **Human-in-the-loop is mandatory.** The orchestrator never auto-approves findings,
   evidence, snapshots, risks or reports.
4. **Single project scope.** A journey is bound to one `project_id` and a trusted
   `UserContext`; every stage revalidates access.
5. **Resumable & idempotent.** Journey state persists minimal orchestration context +
   references; irreversible steps are guarded against re-execution.
6. **Reuse stage truth.** Where `DocumentWorkspaceService.get_workspace().workflow`
   already computes stage/next-action, the journey reads it instead of duplicating.

---

## 2. Component architecture (in-process)

```
┌──────────────────────────────────────────────────────────────────────┐
│ Streamlit UI (existing router: ui/auth.py run_app + nav_requested)      │
│   • Journey Stepper (new thin component)  • existing pages (unchanged)  │
└───────────────▲───────────────────────────────┬────────────────────────┘
                │ trusted UserContext + project  │ start/advance/resume
                │                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│ JourneyOrchestratorService (NEW, thin)                                  │
│   start_journey / get_journey / advance_stage / resume / cancel         │
│   - owns JourneyState (stage statuses) - calls domain services           │
│   - revalidates RBAC + project on every call - writes AuditLog           │
└───┬───────────┬───────────┬───────────┬───────────┬───────────┬─────────┘
    │           │           │           │           │           │
    ▼           ▼           ▼           ▼           ▼           ▼
 Document    Document    Passage     Compliance  Risk        Assessment
 Service/    Intelligence Evidence    Assessment  Assessment  Report
 Workspace   Service     Service     Service     Service     Service(+Export)
    │           │           │           │           │           │
    └───────────┴───────────┴───────────┴───────────┴───────────┘
                          │ AuditLogger (same tx)
                          ▼
        Existing domain tables + workflow_runs/node_runs (optional)
```

The orchestrator **does not** embed domain logic; each stage is a call to an existing
service. `AutomationService` is used only for the deterministic document-intelligence
stage (already a registered workflow), not for human-gated stages.

---

## 3. Stage → service mapping (target)

| ID | Stage | Service call | Permission | Human gate |
|----|-------|--------------|-----------|-----------|
| J1 | Project Selection | `get_valid_selected_project` (existing) | VIEW_PROJECT | select |
| J2 | Document Upload | `DocumentService.ingest_document` | UPLOAD_DOCUMENT | — |
| J3 | Document Intelligence | `AutomationService.execute_workflow(ISO_DOCUMENT_PROCESSING_WORKFLOW)` or `DocumentIntelligenceService.process_document` | RUN_ANALYSIS | optional correction (REVIEW_GAP_ASSESSMENT) |
| J4 | Assessment Scope | scope = selected analysis/documents; `ComplianceAssessmentService.create_criterion_set` | RUN_ANALYSIS | confirm scope |
| J5 | Evidence Discovery | `PassageEvidenceService.suggest_for_control` / `create_from_passage` | RUN_ANALYSIS | — |
| J6 | Evidence Verification | `PassageEvidenceService.review_evidence` / `review_link` | REVIEW_GAP_ASSESSMENT | accept/reject |
| J7 | Compliance Assessment | `ComplianceAssessmentService.assess_control` (+ `GapAnalysisService`) | RUN_ANALYSIS | — (draft) |
| J8 | Human Review | `FindingsService.transition_status`, `ComplianceAssessmentService.approve_snapshot` | REVIEW/APPROVE_GAP_ASSESSMENT | approve/reject |
| J9 | Risk & Treatment | `RiskAssessmentService.create_risk`/link; `RiskGovernanceService` | CREATE_RISK/UPDATE_RISK | accept (ACCEPT_RISK) |
| J10 | Assessment Report | `AssessmentReportService.generate_report` (+ export) | VIEW_PROJECT + RUN_ANALYSIS | final confirm (optional) |

A stage the current code cannot perform is marked **GAP** (see D1 §6), not faked.

---

## 4. Sequence (happy path with one human gate)

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Streamlit UI
    participant O as JourneyOrchestratorService
    participant D as Domain Services
    participant A as AuditLogger
    U->>UI: select project, click "Run assessment"
    UI->>O: start_journey(ctx, project_id, document_id)
    O->>A: audit JOURNEY_STARTED
    O->>D: ingest + process_document (J2,J3)
    D-->>O: document/analysis ids
    O->>D: create_criterion_set + suggest_for_control (J4,J5)
    O->>A: audit STAGE_COMPLETED(J5)
    O-->>UI: status=WAITING_FOR_USER (J6 evidence verification)
    U->>UI: accept/reject evidence (REVIEW_GAP_ASSESSMENT)
    UI->>D: PassageEvidenceService.review_evidence
    UI->>O: advance_stage(J6)
    O->>D: assess_control (J7) -> draft snapshots
    O-->>UI: WAITING_FOR_USER (J8 human review)
    U->>UI: approve findings/snapshot (APPROVE_GAP_ASSESSMENT)
    UI->>O: advance_stage(J8)
    O->>D: risk link (J9) [optional human accept]
    O->>D: generate_report (J10)
    O->>A: audit JOURNEY_COMPLETED + report_id
    O-->>UI: status=COMPLETED, report_id
```

---

## 5. State model (summary; full contract in D3)

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> READY: stages configured
    READY --> RUNNING: start/advance
    RUNNING --> WAITING_FOR_USER: human gate
    WAITING_FOR_USER --> RUNNING: advance_stage
    RUNNING --> PAUSED: pause
    PAUSED --> RUNNING: resume
    RUNNING --> FAILED: stage error
    FAILED --> RUNNING: retry stage
    RUNNING --> COMPLETED: all stages done
    READY --> CANCELLED: cancel
    RUNNING --> CANCELLED: cancel
    WAITING_FOR_USER --> CANCELLED: cancel
    COMPLETED --> [*]
    CANCELLED --> [*]
```

Stage status: PENDING → RUNNING → (WAITING_FOR_USER) → COMPLETED | SKIPPED | FAILED.

---

## 6. Error / recovery flows
- **Stage failure:** orchestrator catches domain exception, sets stage FAILED +
  `last_error` (sanitized, no secrets), journey FAILED. Retry re-runs only the failed
  stage; completed stages are not re-run (idempotency guard, D3 §7).
- **App restart:** journey state is persisted (D3 §6); on reopen `resume` revalidates
  access and continues from `current_stage`. Completed irreversible stages are skipped
  via recorded result references.
- **Session expiry / role change / membership revoke:** every orchestrator call
  revalidates trusted context; revoked → `UnauthorizedActionError`, journey not advanced.
- **Provider/LLM error:** surfaced as sanitized `last_error`; never persisted raw.

---

## 7. Human-in-the-loop boundaries
Mandatory WAITING_FOR_USER at: J4 scope confirm, J6 evidence accept/reject, J8 finding/
snapshot approve/reject, J9 risk acceptance (if applicable), J10 final confirm (optional).
The orchestrator exposes *what* is pending and *who* may act (permission), but the
decision is always a separate authorized domain-service call by the user.

---

## 8. Why not one big AutomationService DAG
`execute_workflow` is synchronous/in-request and has no WAITING_APPROVAL/resume/
idempotency (D1 §3, GAP-2/3/4/6). A single blocking DAG spanning human gates would
block the Streamlit request and could not resume. Therefore the journey is a thin
stateful coordinator that calls services per stage and persists minimal state; the
deterministic J3 may delegate to `AutomationService` as one stage.