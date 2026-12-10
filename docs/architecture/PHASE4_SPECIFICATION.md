# Phase 4 Specification — User Experience & Guided Workflows

> **Created by DOC-03 (2026-12-10)** to close the Phase 4 specification gap. Baseline: `feature/milestone-7-10` @ `54f0f7b`. Status of the phase: **PARTIALLY IMPLEMENTED** (see §7). This document specifies the target; it does not claim unimplemented behavior exists. Evidence: Milestone 7.10 UI tasks, UI-01…UI-04 and Milestone 7.16 reports under `docs/reports/`.

## 1. Purpose, scope, boundaries

Phase 4 is the human-facing layer: authenticated, role-aware, project-isolated interactive work over Phase 1–3 services and Phase 5/6 capabilities. **In scope:** Streamlit application architecture, authentication/authorization integration, project workspace, navigation, guided journeys (document → evidence → assessment → risk → SoA/report), evidence & assessment review, human approval gates, error/recovery UX. **Out of scope:** domain decision logic (Phase 3), execution engine internals (Phase 6), deployment mechanics (Phase 5). No HTTP API is part of the current product surface.

## 2. Architecture (AS-IS)

Streamlit multipage app: `ui/app.py` entry, page modules under `ui/`, service facades/services called directly (no DTO shell — Phase 8 P4 open). Session carries authenticated principal (`UserContext` with permissions); pages check session + project selection before service calls. `AutomationService` remains the authorization bridge for workflow execution (`RUN_ANALYSIS` + node permissions double-checked server-side). Navigation targets are permission-filtered (`tests/unit/ui/test_navigation_targets.py`).

### Known gaps (recorded, not fixed by DOC-03)

- **POST-01:** Human Gate approve/reject UI actions do not independently enforce a distinct APPROVE permission at the UI layer; enforcement today is backend workflow authorization. **Decision required:** enforcement point (UI gate check + backend check both recommended).
- **POST-02:** navigation visibility is gated, but direct page access relies on per-page session checks; consistent deny UX is not uniformly verified.
- Browser/Streamlit acceptance historically incomplete (M7.10: 11 renderer checks skipped when Streamlit unavailable; browser not run). Skipped ≠ PASS.

## 3. Functional requirements

| ID | Requirement | Acceptance |
|---|---|---|
| UX-01 | Authenticated access only; expired/revoked sessions denied everywhere | Auth tests + manual scenario |
| UX-02 | RBAC-visible navigation (no dead links for role) | Navigation target tests per role |
| UX-03 | Project isolation: no cross-project data/command leakage in UI | Isolation tests + review |
| UX-04 | Guided document journey J1…Jn states consistent service↔UI vocabulary | M7.16 journey evidence, defect register closed |
| UX-05 | Evidence review shows provenance (source passage, verification status/scope) | UI displays Phase 2 fields; HUMAN_VERIFIED never implied by AI |
| UX-06 | Assessment/risk/SoA review with explicit human approval actions | Approval requires distinct permission (POST-01 decision implemented) |
| UX-07 | Human gates: pause/resume semantics visible, no silent auto-approval | Gate scenario tests |
| UX-08 | Errors are recoverable and non-destructive; destructive ops need confirmation | Backup/restore UX conforms to Phase 5 runbooks |
| UX-09 | Mojibake/i18n defects from M7.9 remain absent | Regression check |

## 4. Non-functional requirements

Responsive-enough local performance for interactive pages; no secrets/tokens in URLs, logs or screenshots; browser console free of credential leakage; accessibility basics (labels, focus) for primary flows; deterministic behavior under headless test where Streamlit allows.

## 5. Implementation plan (remaining)

1. Decide POST-01/POST-02 enforcement (owner/architecture).
2. Re-run Streamlit runtime + browser acceptance in an environment with Streamlit installed; record results as evidence (never extrapolate).
3. Close M7.16 defect register items or formally accept residuals.
4. Phase 8 P4: introduce Application Shell DTOs so UI stops importing concrete services.

## 6. Traceability

Requirements UX-01…09 → `ui/` modules + auth services → `tests/unit/ui/`, M7.10/M7.16 reports (`docs/reports/UI_0*/`, `docs/reports/milestone_7_16/`, `docs/reports/TASK_7_10_UI_01_C/`). Status per requirement: UX-01/02/03 IMPLEMENTED WITH LIMITATIONS; UX-04 IMPLEMENTED WITH LIMITATIONS; UX-05 PARTIALLY IMPLEMENTED (depends Phase 2 §9.3); UX-06/07 PARTIALLY IMPLEMENTED (POST-01); UX-08 IMPLEMENTED WITH LIMITATIONS; UX-09 NOT VERIFIED (re-run needed).

## 7. Risks & operations

Risks: client-side-only checks mistaken for security (mitigation: backend re-checks — partially present); Streamlit session/token handling; long-running ops blocking UI (mitigation: delegate to Phase 6 services, show progress honestly). Operations: see `OPERATIONS_RUNBOOK.md`; UI incidents must not corrupt project data (services remain transactional authority).

## 8. Acceptance criteria (exit)

All UX-01…09 verified with executed tests in a Streamlit-capable environment; POST-01/02 closed by implementation + tests; M7.16 limitations either closed or owner-accepted in `IMPLEMENTATION_STATUS.md`.
