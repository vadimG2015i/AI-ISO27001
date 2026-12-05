# TASK 7.6.2.3 — Pre-Implementation Audit

## 1. Current UI structure & routing
- Entry: `ui/auth.py:run_app()` (line 687). Sidebar built by `render_sidebar`
  (line 509) with a single `st.radio("Navigation", pages, key="nav_selection")`.
- Dispatch: `run_app` if/elif on `selection` (lines 743–804). Each page module exposes a
  `render_*(trusted, project)` function imported lazily inside the branch.
- Project context: `render_project_selector(trusted)` → `get_valid_selected_project`
  (line 741) yields `AccessibleProject` (`.id`, `.name`, ...). Passed to every page.
- User/permissions: `TrustedSession` (line 68) carries `.context: UserContext`,
  `.display_name`, `.must_change_password`. Pages use `trusted.context.has_permission(...)`
  and pass `trusted.context` as the UserContext to services.
- Session/DB: pages open `SessionLocal()`, call a service, then `db.commit()` on success /
  `db.rollback()` on error (caller-owned transaction). No ORM writes in UI.

## 2. Selected project handoff
`project` (AccessibleProject) is resolved once per run and passed into the page render
function. The Stepper uses `project.id` and `trusted.context` only.

## 3. Current user & permissions
`trusted.context` is the trusted `UserContext` (revalidated by `resolve_trusted_session`).
UI only *hints* visibility; the backend re-checks RBAC + project access on every call.

## 4. How the UI calls the Journey Orchestrator
Through `JourneyOrchestratorService` static methods with `(db, trusted.context, project.id,
journey_id, stage, ...)`, then `db.commit()`. Errors mapped to friendly messages;
`JourneyConflictError` → "reload and retry"; `JourneyNotFoundError`/`UnauthorizedActionError`
→ generic access error; `JourneyTransitionError`/`JourneyStageError` → show reason.

## 5. Reusable existing pages
Document Workspace (J2/J3), Evidence (J5/J6), Control Monitoring (J4/J7), Automation Center
(Findings Review J8, Risk Register J9, Assessment Reports J10). The Stepper links to these
via `st.session_state["nav_requested"]` + `st.rerun()`; it does not duplicate them.

## 6. Actions needing explicit user confirmation
J4 scope confirm, J6 evidence accept/reject, J8 finding/snapshot approve/reject, J9 risk
accept, J10 final confirm — all performed on the domain pages, never auto by the Stepper.
The Stepper only sequences and reflects state.

## 7. Error & recovery display
Map Journey states: FAILED (reason + Retry), WAITING_FOR_USER (required action), PAUSED
(Resume), RECOVERY_REQUIRED (Recover, no blind retry), CANCELLED (terminal), COMPLETED
(final). `last_error`/`sanitized_error` shown; no secrets.

## 8. Files
- Create `ui/compliance_workspace.py` (render) and `ui/compliance_workspace_helpers.py`
  (pure, streamlit-free helpers for testability).
- Modify `ui/auth.py` (sidebar entry + dispatch branch).
- Add tests under `tests/unit/ui/` (helpers) and `tests/integration/ui/` (streamlit smoke,
  skipped when streamlit absent).

## Deviation
The task text proposes `src/iso_assistant/ui/compliance_workspace.py`, but the actual UI
package is top-level `ui/` (imported as `from ui.<module> import ...`). To match the real
architecture the file is created at `ui/compliance_workspace.py`.