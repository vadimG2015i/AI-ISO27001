# D4. Implementation Plan — End-to-End Compliance Workspace

**Milestone 7.6.2.** Decomposes the journey into independent follow-up tasks. Each is
independently shippable and testable. No source is changed by TASK 7.6.2.1.

Ordering respects dependencies; tasks 2–6 depend on task 1 (contracts), task 4 on 2/3.

---

## Task 7.6.2.2 — Journey Orchestration Service (core)
- **Files:** new `src/iso_assistant/asset/../services/journey_orchestrator_service.py`
  (proposed `src/iso_assistant/services/journey_orchestrator_service.py`);
  new `src/iso_assistant/journey/contracts.py` (enums + Pydantic models from D3).
- **Changes:** implement `JourneyOrchestratorService` (start/get/list/advance/pause/
  resume/cancel) calling existing services per D2 §3; RBAC + project scoping; AuditLog;
  no commit.
- **Deps:** D3 contracts; existing domain services.
- **Tests:** `tests/integration/services/test_journey_orchestrator_service.py` —
  happy path (mocked/faked domain services), RBAC negatives, cross-project, resume.
- **DoD:** all stages advance via real services; human gates end WAITING_FOR_USER;
  no domain data copied into journey.
- **Risks:** stage-permission duplication; keep thin.

## Task 7.6.2.3 — Journey Persistence (only if needed)
- **Files:** `src/iso_assistant/db/models.py` (+`AssessmentJob`), `db/migrations.py`
  (migration 13, additive), `db/` repository helper.
- **Changes:** `assessment_jobs` table per D3 §6; additive, indexed, project-scoped.
- **Deps:** 7.6.2.2.
- **Tests:** `tests/unit/test_migrations.py` additions; persistence round-trip.
- **DoD:** journey survives restart; downgrade safe; no domain duplication.
- **Risks:** schema drift; mitigate with additive/idempotent migration + tests.
- **Note:** defer if session-only MVP acceptable; document decision.

## Task 7.6.2.4 — UI Journey Stepper
- **Files:** new `ui/journey.py` (`render_journey_stepper(trusted, project)`); edit
  `ui/auth.py` (mount stepper between project selector and sidebar; add dispatch entry).
- **Changes:** read `JourneyOrchestratorService.get_journey`; render stage list with
  status + next action; buttons call `advance_stage`/`pause`/`resume`/`cancel` via
  service; reuse `nav_requested` + `*_selected_id` handoff to existing pages.
- **Deps:** 7.6.2.2 (and 7.6.2.3 if persistence).
- **Tests:** `tests/integration/test_journey_ui.py` (streamlit AppTest if available, else
  service-level); RBAC gating.
- **DoD:** stepper drives existing pages; no direct ORM in UI; no UserContext in UI.
- **Risks:** streamlit unavailable in CI → mark UI runtime NOT VERIFIED.

## Task 7.6.2.5 — Navigation & Context Integration
- **Files:** `ui/auth.py`, `ui/document_workspace.py`, `ui/automation_center.py`,
  `ui/findings_review.py`, `ui/risk_register.py`, `ui/assessment_reports.py`.
- **Changes:** replace placeholder top-level entries (Risk Register/Reports) with real
  nested views or repoint; wire stepper stage → page via `nav_requested`; retire/redirect
  legacy `ui/pages/*` duplicates; keep SoA reachable.
- **Deps:** 7.6.2.4.
- **Tests:** navigation dispatch tests; no duplicate route.
- **DoD:** unified nav, no placeholders on the journey path; context preserved across
  reruns.
- **Risks:** touching working pages — minimal edits only.

## Task 7.6.2.6 — End-to-End Acceptance
- **Files:** `tests/integration/test_assessment_journey_e2e.py`.
- **Changes:** full J1→J10 with real services (fakes for LLM), asserting human gates,
  snapshot immutability, report id, audit trail.
- **Deps:** 7.6.2.2–7.6.2.5.
- **DoD:** single scenario passes; GAPs documented.
- **Risks:** environment (streamlit/LLM) → use fakes; mark env limits.

---

## Dependency graph
```
7.6.2.2 (service) ──► 7.6.2.3 (persistence, optional)
        │                     │
        └──────► 7.6.2.4 (UI stepper) ──► 7.6.2.5 (nav) ──► 7.6.2.6 (e2e)
```

## Cross-cutting constraints (all tasks)
No second engine; no domain duplication; no `commit()` in services; no ORM in UI; no
snapshot mutation; no new deps; additive migrations only; RBAC revalidated per call.