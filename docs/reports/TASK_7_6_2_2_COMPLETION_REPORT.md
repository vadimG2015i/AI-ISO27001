# TASK 7.6.2.2 — Completion Report

**Task:** Journey Orchestration Core & Durable Persistence
**Milestone:** 7.6 — End-to-End Compliance Workspace
**Final status:** **COMPLETE**

---

## A. Summary
Implemented a persistent, resumable Compliance Workspace Journey as a thin, secure
coordination layer over existing domain services. The orchestrator owns journey state
and sequencing only; it performs no domain mutation, duplicates no domain truth, and
never fakes human approvals.

Implemented functionality:
- Durable two-table persistence (`assessment_jobs`, `assessment_job_operations`).
- Explicit journey + stage lifecycle with validated transitions and terminal-state
  protection.
- Verification-based stage completion against authoritative services (document,
  classification, criterion set, evidence, findings/snapshot, report).
- Human-in-the-loop gates (`WAITING_FOR_USER`) that the orchestrator cannot bypass.
- Idempotency via durable operation records + unique `(journey_id, operation_key)`.
- Optimistic concurrency via a `revision` conditional-UPDATE guard.
- Recovery path with explicit `RECOVERY_REQUIRED` for ambiguous in-flight operations.
- RBAC + project isolation on every public method; cross-project ids are hidden.
- Audit events through the existing `AuditLogger` (no second mechanism).

Architecture decisions: see the pre-implementation audit
(`TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md`). Key deviation from 7.6.2.1 D3: two tables
instead of one, to satisfy the crash-window and concurrency requirements without an
event-sourcing framework.

---

## B. Pre-implementation findings
- Audit: `docs/reports/TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md`.
- Domain services do **not** commit; the caller owns the transaction and the AuditLog
  row shares it. The orchestrator follows the same rule (no `commit()`).
- `DocumentService.get_document` has no project parameter → the orchestrator checks
  `doc.project_id` itself.
- `DocumentWorkspaceService.get_workspace().workflow` is the document stage truth; J3
  validation reads `DocumentIntelligenceService.get_classification().status`.
- Migration framework is version-agnostic in tests; next version was 12 → used 13.

---

## C. Files changed
Created:
- `src/iso_assistant/journey/__init__.py` — package exports.
- `src/iso_assistant/journey/contracts.py` — enums + Pydantic state contracts + transition tables.
- `src/iso_assistant/journey/errors.py` — typed error hierarchy.
- `src/iso_assistant/services/journey_orchestrator_service.py` — the orchestrator.
- `tests/unit/journey/test_journey_contracts.py` — contract tests.
- `tests/unit/journey/test_journey_transitions.py` — transition-table tests.
- `tests/integration/services/test_journey_orchestrator_service.py` — service integration tests.
- `docs/reports/TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md` — audit.
- `docs/reports/task_7_6_2_2_appendices/*` — full-source appendices (A1–A4, T1–T3).

Modified:
- `src/iso_assistant/db/models.py` — added `AssessmentJob`, `AssessmentJobOperation`.
- `src/iso_assistant/db/migrations.py` — `SCHEMA_VERSION` 12→13; added `_journey_orchestration` + `Migration(version=13)`.
- `src/iso_assistant/constants.py` — appended 13 `JOURNEY_*` `AuditAction` members.

No files deleted. No unrelated files modified.

---

## D. Database changes
- Migration revision: **13** (`journey_orchestration`), additive, idempotent
  (`CREATE TABLE/INDEX IF NOT EXISTS`), correct no-op downgrade (framework never drops).
- Tables:
  - `assessment_jobs` (id PK, project_id FK CASCADE, document_id FK SET NULL,
    assessment_id, report_id, status, current_stage, stage_state JSON, state_version,
    revision, started_by, last_error, created_at, updated_at, completed_at).
  - `assessment_job_operations` (id PK, journey_id FK CASCADE, project_id FK CASCADE,
    stage, operation_type, operation_key, status, result_refs, error_code, timestamps,
    UNIQUE(journey_id, operation_key)).
- Indexes: `ix_assessment_jobs_project`, `_project_status`, `_updated`;
  `uq_assessment_job_operations_identity`, `ix_assessment_job_operations_project`,
  `_journey`.
- Upgrade/downgrade verified by `tests/unit/test_migrations.py` (version-agnostic) and
  `test_migration_and_safety.py` (both green).
- Transaction strategy: caller-owned; journey change + operation + audit commit atomically.

---

## E. Service API
`JourneyOrchestratorService` (all `@staticmethod`, no commit):
- Lifecycle: `start_journey`, `get_journey`, `list_journeys`, `pause_journey`,
  `resume_journey`, `cancel_journey`.
- Stages: `begin_stage`, `complete_stage`, `wait_for_user`, `fail_stage`, `skip_stage`,
  `retry_stage`.
- Recovery/validation: `recover_journey`, `validate_stage_completion`, `get_next_action`.

State transitions: `JOURNEY_TRANSITIONS` / `STAGE_TRANSITIONS` in `contracts.py`;
terminal states (COMPLETED/CANCELLED, stage COMPLETED/SKIPPED) have no outgoing edges.
Recovery: `RECOVERY_REQUIRED` → `RUNNING` only when no ambiguous op is in flight.
Idempotency: durable operation rows + unique key; re-complete returns current state.
Concurrency: `revision` conditional UPDATE; stale writers get `JourneyConflictError`.

---

## F. RBAC and audit
- Every method: `require_trusted_context` → `require_permission(stage/view)` →
  `require_project_access`. No new permissions introduced.
- Project isolation: journey + referenced ids validated against the project;
  cross-project journey id → `JourneyNotFoundError` (no existence leak).
- Audit events: JOURNEY_CREATED/STARTED/STAGE_STARTED/STAGE_COMPLETED/STAGE_SKIPPED/
  STAGE_FAILED/WAITING_FOR_USER/PAUSED/RESUMED/RECOVERY_REQUIRED/CANCELLED/COMPLETED.
- Sanitization: `last_error`/`sanitized_error` truncated to 500 chars; no SQL,
  tracebacks, secrets or document contents stored.

---

## G. Tests
- `PYTHONPATH=src python -m pytest tests/unit/journey tests/integration/services/test_journey_orchestrator_service.py tests/unit/test_migrations.py tests/unit/test_migration_and_safety.py -q`
  → **51 passed, 2 skipped**.
- `... tests/integration/services tests/unit/reports tests/unit/test_migration_and_safety.py tests/unit/risk -q`
  → **241 passed, 2 skipped**.
- `... tests/unit/services tests/unit/test_security_regression.py tests/unit/test_user_management.py tests/unit/test_identity_models.py -q`
  → **134 passed**.
- Full `tests/unit` collection has 10 pre-existing **environment-only** errors
  (`httpx`/`streamlit`/legacy harness not installed) — unrelated to this task.
- Known limitation: UI runtime not exercised (no streamlit); full suite not rerun end
  to end due to the same environment gaps.

---

## H. Full source-code appendix
Complete contents of every created source/test file are in
`docs/reports/task_7_6_2_2_appendices/`:
- `A1_journey__init__.py`, `A2_journey_contracts.py`, `A3_journey_errors.py`,
  `A4_journey_orchestrator_service.py`.
- `T1_test_journey_contracts.py`, `T2_test_journey_transitions.py`,
  `T3_test_journey_orchestrator_service.py`.

Modified-file additions (verbatim):

`src/iso_assistant/constants.py` (appended to `AuditAction`):
```python
    JOURNEY_CREATED = "JOURNEY_CREATED"
    JOURNEY_STARTED = "JOURNEY_STARTED"
    JOURNEY_STAGE_STARTED = "JOURNEY_STAGE_STARTED"
    JOURNEY_STAGE_COMPLETED = "JOURNEY_STAGE_COMPLETED"
    JOURNEY_STAGE_SKIPPED = "JOURNEY_STAGE_SKIPPED"
    JOURNEY_STAGE_FAILED = "JOURNEY_STAGE_FAILED"
    JOURNEY_WAITING_FOR_USER = "JOURNEY_WAITING_FOR_USER"
    JOURNEY_PAUSED = "JOURNEY_PAUSED"
    JOURNEY_RESUMED = "JOURNEY_RESUMED"
    JOURNEY_RECOVERY_REQUIRED = "JOURNEY_RECOVERY_REQUIRED"
    JOURNEY_CANCELLED = "JOURNEY_CANCELLED"
    JOURNEY_COMPLETED = "JOURNEY_COMPLETED"
```

`src/iso_assistant/db/models.py` (appended): `AssessmentJob` and
`AssessmentJobOperation` (see §D). Full text in the models file at the
`Journey Orchestration (TASK 7.6.2.2)` block.

`src/iso_assistant/db/migrations.py`: `SCHEMA_VERSION = 13`; `_journey_orchestration`
(creates both tables + indexes); `Migration(version=13, name="journey_orchestration",
func=_journey_orchestration)` appended to `MIGRATIONS`.

---

## I. Git verification
`git status --short` (task files only):
```
 M src/iso_assistant/constants.py
 M src/iso_assistant/db/models.py
?? docs/reports/TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/journey/
?? src/iso_assistant/services/journey_orchestrator_service.py
?? tests/integration/services/test_journey_orchestrator_service.py
?? tests/unit/journey/
```
`git diff --stat` (tracked modifications):
```
 src/iso_assistant/constants.py |  176 ++-
 src/iso_assistant/db/models.py | 2333 +++++++++++++++++++++++++++++++++++++---
 2 files changed, 2348 insertions(+), 161 deletions(-)
```
(Note: `migrations.py` is untracked in this working tree, so it shows as `??`; the
edits are within it. The large models.py diff is pre-existing milestone work; this task
appended only the two new models.)
`git diff --check`: clean (only benign CRLF warnings). Working tree is **not** clean
(many pre-existing uncommitted milestone files); no commit was made.