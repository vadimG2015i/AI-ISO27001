# D3. Workspace Journey Contracts

**Milestone 7.6.2.** Proposed contracts for the Journey Orchestrator. These are
design proposals (Pydantic v2, closed schemas, matching project conventions). No code
is written in this task.

---

## 1. Enumerations

```python
class JourneyStatus(str, Enum):
    DRAFT = "DRAFT"
    READY = "READY"
    RUNNING = "RUNNING"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    PAUSED = "PAUSED"
    FAILED = "FAILED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"

class StageStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"

class StageId(str, Enum):
    J1_PROJECT = "J1_PROJECT"
    J2_UPLOAD = "J2_UPLOAD"
    J3_INTELLIGENCE = "J3_INTELLIGENCE"
    J4_SCOPE = "J4_SCOPE"
    J5_EVIDENCE_DISCOVERY = "J5_EVIDENCE_DISCOVERY"
    J6_EVIDENCE_VERIFICATION = "J6_EVIDENCE_VERIFICATION"
    J7_ASSESSMENT = "J7_ASSESSMENT"
    J8_HUMAN_REVIEW = "J8_HUMAN_REVIEW"
    J9_RISK_TREATMENT = "J9_RISK_TREATMENT"
    J10_REPORT = "J10_REPORT"
```

These are **journey** states, distinct from Automation `WorkflowRunStatus`
(PENDING/RUNNING/SUCCEEDED/FAILED) and from domain statuses (Finding/
AssessmentSnapshot/Risk). The journey never duplicates domain results — only
references (ids) and stage status.

---

## 2. State contracts

```python
class StageState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    stage: StageId
    status: StageStatus
    required_permission: str | None = None
    waiting_reason: str = ""          # why WAITING_FOR_USER
    result_refs: dict[str, str] = Field(default_factory=dict)  # ids only, no copies
    error: str | None = None          # sanitized
    started_at: datetime | None = None
    finished_at: datetime | None = None

class JourneyState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    journey_id: str
    project_id: str
    document_id: str | None = None
    assessment_id: str | None = None     # criterion set / assessment ref
    report_id: str | None = None
    current_stage: StageId
    status: JourneyStatus
    stage_statuses: tuple[StageState, ...]
    created_at: datetime
    updated_at: datetime
    started_by: str
    last_error: str | None = None
    completed_at: datetime | None = None
```

`result_refs` stores **references only** (document_id, analysis_id, criterion_set_id,
snapshot ids, risk ids, report_id). No domain payloads are copied into the journey.

---

## 3. Service interface (proposed)

```python
class JourneyOrchestratorService:
    @staticmethod
    def start_journey(db, user_context, project_id, *, document_id=None) -> JourneyState
    @staticmethod
    def get_journey(db, user_context, journey_id) -> JourneyState
    @staticmethod
    def list_journeys(db, user_context, project_id) -> list[JourneySummary]
    @staticmethod
    def advance_stage(db, user_context, journey_id, stage: StageId) -> JourneyState
    @staticmethod
    def pause_journey(db, user_context, journey_id) -> JourneyState
    @staticmethod
    def resume_journey(db, user_context, journey_id) -> JourneyState
    @staticmethod
    def cancel_journey(db, user_context, journey_id) -> JourneyState
```

Conventions (identical to existing services):
- `require_trusted_context` → `require_permission` → `require_project_access`.
- Project-scoped queries; cross-project id → `JourneyNotFoundError`.
- Mutations call `AuditLogger.log_action` (no commit); caller commits.
- No `commit()` inside the service.

---

## 4. Permissions matrix

| Operation | Permission |
|---|---|
| start/get/list/pause/resume/cancel | VIEW_PROJECT (start also UPLOAD/RUN per first stage) |
| advance J2 upload | UPLOAD_DOCUMENT |
| advance J3 intelligence | RUN_ANALYSIS |
| advance J4 scope | RUN_ANALYSIS |
| advance J5 evidence discovery | RUN_ANALYSIS |
| advance J6 evidence verification | REVIEW_GAP_ASSESSMENT |
| advance J7 assessment | RUN_ANALYSIS |
| advance J8 human review | REVIEW_GAP_ASSESSMENT / APPROVE_GAP_ASSESSMENT |
| advance J9 risk | CREATE_RISK / UPDATE_RISK (accept: ACCEPT_RISK) |
| advance J10 report | VIEW_PROJECT + RUN_ANALYSIS |

The orchestrator checks the stage permission; the underlying domain service re-checks
its own permission (defense in depth).

---

## 5. Lifecycle
- start → READY (stages PENDING) → RUNNING on first advance.
- advance runs one stage; human-gated stages end WAITING_FOR_USER.
- all COMPLETED → COMPLETED; any unrecoverable stage → FAILED; cancel → CANCELLED.
- resume revalidates access then continues at `current_stage`.

---

## 6. Persistence strategy (decision)

**Recommendation: add a minimal `assessment_jobs` table (Journey) — additive,
nullable, project-scoped — rather than overloading `workflow_runs`.**

Rationale:
- `workflow_runs` models a single Automation DAG execution (no WAITING, no resume,
  no stage model). Overloading it would duplicate/confuse state (GAP-2/3).
- A dedicated journey row stores only orchestration context + refs + stage statuses,
  satisfying resume/recovery without duplicating domain data.
- Minimal fields: `journey_id` PK, `project_id` FK CASCADE, `document_id`,
  `assessment_id`, `report_id`, `current_stage`, `status`, `stage_statuses_json`,
  `started_by`, `created_at`, `updated_at`, `last_error`, `completed_at`.
- Optional: link a stage to a `workflow_runs.run_id` when J3 uses AutomationService
  (store `run_id` in `result_refs`), so the two state machines stay separate but
  correlated.
- **No migration in this task** (design only). The table is additive/indexed like
  existing patterns; downgrade remains safe per project strategy.

Rejected alternatives: (a) reuse `workflow_runs` — no stage/waiting model, high
duplication risk; (b) session_state only — not durable, lost on restart.

---

## 7. Idempotency
- Each stage records `result_refs` + status COMPLETED before advancing; `advance_stage`
  on a COMPLETED stage is a no-op returning current state.
- Irreversible stages (J10 report, J9 acceptance) guard re-run: if `report_id`/
  acceptance ref already present, skip and return.
- `start_journey` is idempotent per (project, active document): reuse an existing
  non-terminal journey for the same project/document.
- No engine idempotency keys are assumed (GAP-4); the journey enforces its own guard.

---

## 8. Resume / recovery
- State persisted after each stage; app restart → `get_journey`/`resume` revalidates
  trusted context and continues.
- In-progress stage at crash: status RUNNING with no result → on resume, re-run that
  stage (it is idempotent or guarded); completed stages are never re-run.
- Recovery never rewrites domain statuses (mirrors Automation recovery principle).

---

## 9. Error model
```python
class JourneyError(RuntimeError): ...
class JourneyNotFoundError(LookupError): ...
class JourneyTransitionError(ValueError): ...   # invalid status transition
class JourneyStageError(RuntimeError): ...       # stage failed; carries sanitized msg
```
`last_error` is sanitized (no provider secrets, no raw prompts). Provider/LLM failures
map to `JourneyStageError` with a generic message; details go to logs, not the UI.

---

## 10. RBAC & isolation requirements
- One `project_id` per journey; every call revalidates membership + role.
- Session expiry / membership revoke / role change → `UnauthorizedActionError`; no advance.
- Cross-project journey id → `JourneyNotFoundError` (no existence leak).
- Resume by another authorized user re-checks access (not session-state trust).
- Errors never expose provider internals/secrets.