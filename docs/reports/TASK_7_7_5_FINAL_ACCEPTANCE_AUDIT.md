# TASK 7.7.4-B + TASK 7.7.5 — Evidence Completion & Final Product Acceptance Audit

**Milestone:** 7.7 — Product Acceptance & Quality
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Depends on:** 7.7.2, 7.7.3, 7.7.4
**Mode:** Verification + narrowly-scoped fix + acceptance audit
**Scope note:** The task text was truncated during Section 6 (D3). Phase A (D1–D4) and a
Phase B acceptance summary are covered; any later sections were not provided.

---

## Phase A — Evidence completion & D1–D4 verification

### A.1 D1 — Navigation renderer resolution

`ui/navigation.py::resolve_renderer` and `ui/auth.py::run_app` verified against actual
source. One gap was found and fixed (narrow, justified):

- **Finding (fixed):** a target attribute that exists but is not callable was returned
  as a renderer (scenario 5). `resolve_renderer` now raises `NavigationTargetError` for
  non-callable attributes.
- **Verified scenarios (tests in `tests/unit/ui/test_navigation_targets.py`):**
  1. Valid label → callable returned without executing it
     (`test_resolve_renderer_valid_returns_callable_without_executing`).
  2. Unknown label → `NavigationTargetError` (`..._unknown_label_raises`).
  3. Missing module → `NavigationTargetError` (`..._missing_module_raises_nav_error`).
  4. Missing attribute → `NavigationTargetError` (`..._missing_attribute_raises_nav_error`).
  5. Non-callable attribute → `NavigationTargetError` (`..._non_callable_raises_nav_error`).
  6. Import failure converted to `NavigationTargetError` (same as 3).
  7. Renderer execution is outside resolution: `resolve_renderer` returns the callable and
     does not invoke it; exceptions inside a renderer are therefore not converted into
     resolution errors (by construction; `run_app` calls the renderer outside the try).
  8. User-facing error is `GENERIC_UNAVAILABLE` (no module names/tracebacks/SQL);
     `run_app` logs only the label via `logger.warning` (no internals).
  9. Dispatch passes the validated `trusted` (re-resolved) and `project`
     (`get_valid_selected_project`) — authorization/context preserved.
- **Distinction:** resolution failure (safe error) vs execution failure (propagates to
  Streamlit as a page error) are separate paths.

### A.2 D2 — Session-state inventory (repository-wide)

Inspected all `ui/*.py` for `session_state[...]`, `.get`, `.setdefault`, `.pop`, `del`,
membership, and dynamic `key=` patterns.

Classification (abridged; full key list in `docs/reports/TASK_7_7_4/APPENDICES/session_state_inventory.md`):

| Category | Keys | Cleared on switch |
|---|---|---|
| AUTHENTICATION_STATE | `auth_session_token` | no (correct) |
| GLOBAL_NAVIGATION_STATE | `nav_selection`, `nav_requested`, `__project_selector` | no (correct) |
| GLOBAL_UI_STATE | `show_password_change`, `ui_init_error`, `show_create_project`* | show_create_project yes; others no |
| PROJECT_SCOPED_RECORD_STATE | `*_selected_id`, `workspace_document_id`, `evidence_selected_id` | yes |
| PROJECT_SCOPED_WIDGET_STATE | `risk_open`, `ar_open`, `fr_open`, `ws_open_*`, `view_run`, `evidence_detail_select`, `open_review_task`, `risk_action_select`, `risk_option`, `selected_action`, `ar_documents`, `fr_document` | yes |
| TRANSIENT_OPERATION_STATE | `data_integrity_*`, `restore_*`, `asset_codes`, `automation_*`, `assessment_*`, `findings_*` | yes |

`__project_selector` is the `st.selectbox` widget key; its value is re-derived from the
validated project each render, so it is correctly global (not project data).

**Residual finding D2-b (LOW, documented, not fixed):** dynamic widget keys that embed
record ids are not cleared, e.g. `ar_open_finding_{id}`, `ar_download_{export_id}`,
`ws_accept_link_{id}`, `ws_reject_link_{id}`, `open_workspace_{doc.id}`,
`use_in_automation_{doc.id}`, `map_*_{doc.id}`, `del_*_{doc.id}`. They reference ids not
present in the new project, so no cross-project data leak occurs (services are
project-scoped); they are orphaned widget state. **Recommendation:** pattern-based
cleanup of these prefixes in `_clear_document_context` (needs Streamlit runtime to test;
deferred, not changed here). Also `inspect_backup_set_id` (backup_restore) is global
(backup sets are not project-scoped) — no action.

### A.3 D3 — Project uniqueness & DB integrity

- `Project` model (`models.py:31`) has **no unique constraint** on `(name,
  organization_name)`; migrations create tables via raw SQL with no project unique index
  (verified in `db/migrations.py`). No Alembic.
- Uniqueness is application-level only, case-sensitive, whitespace-trimmed
  (`project_service.py`).
- `.first()` (fixed in 7.7.4) tolerates pre-existing duplicates and still rejects creation
  with `DomainValidationError` (test `test_create_project_rejects_when_duplicates_already_exist`).
- **Residual risk D3-b (MEDIUM, documented):** concurrent creation can bypass the
  application check (no DB constraint). **Recommendation (needs authorization):** add a
  unique index on `projects(name, organization_name)` via a new migration; until then the
  application check is best-effort.
- Atomicity: project + membership + audit in one transaction; service flushes only; UI
  commits/rolls back. Verified by `test_create_project_does_not_commit` and
  `test_create_project_rolls_back_on_audit_failure` (audit failure → rollback → no project).

### A.4 D4 — Create-project form lifecycle

- Authorized admins see the form (`ADMIN_CONFIG`); service enforces it
  (`test_create_project_requires_admin`).
- `show_create_project` is in `PROJECT_SCOPED_STATE_KEYS` → cleared on project switch.
- Success selects the new project and clears prior project state (`ui/auth.py`).
- Failure paths roll back; validation errors leave no partial state.
- UI-level behavior covered by AppTest (skipped: Streamlit absent).

---

## Phase B — Final product acceptance (Milestone 7.7)

| Area | Status | Evidence |
|---|---|---|
| Navigation entry points | IMPLEMENTED | 4 pages wired via `NAV_PAGE_TARGETS`; no placeholders; safe dispatch |
| Project creation | IMPLEMENTED | `ProjectService` + UI form + tests |
| Project isolation | IMPLEMENTED (service-authoritative) | `require_project_access`; `get_valid_selected_project`; tests |
| Session cleanup | IMPLEMENTED (static keys) | `PROJECT_SCOPED_STATE_KEYS`; dynamic-id residual D2-b |
| RBAC | IMPLEMENTED | 92 auth/security tests pass; creation/risk denial tests |
| Audit logging | IMPLEMENTED | `PROJECT_CREATED`; immutable audit log |
| Transaction safety | IMPLEMENTED | no service `commit()`; rollback test |
| DB uniqueness | PARTIAL | app-level only; D3-b |
| Browser E2E | BLOCKED BY ENVIRONMENT | Playwright/Streamlit absent |
| Lint | NOT VERIFIED | ruff absent |

### Residual findings
| ID | Severity | Location | Issue | Recommendation |
|---|---|---|---|---|
| D2-b | LOW | `ui/*.py` dynamic widget keys | record-id widget keys not cleared (no leak) | pattern cleanup (needs Streamlit test) |
| D3-b | MEDIUM | `db/models.py` / migrations | no DB unique constraint on project | add unique index migration (authorized) |
| ENV | — | environment | streamlit/ruff/playwright absent | install in CI (authorized) |

No critical/high defect. No production defect required a fix beyond the D1 callable check.

---

## Tests executed

- `pytest tests/unit/ui tests/unit/services/test_project_service.py tests/integration/compliance_workspace tests/unit/test_security_regression.py tests/unit/test_authentication.py tests/unit/test_passage_evidence_service.py -q`
  → **145 passed, 1 skipped** (UI acceptance skipped: Streamlit absent).
- Focused D1/D3/D4: **21 passed**.
- Not executed: UI AppTests, `test_ui_rbac.py` (Streamlit import), full repo regression.

## Git state

- ` M ui/auth.py`; untracked `ui/navigation.py`,
  `src/iso_assistant/services/project_service.py`,
  `tests/unit/ui/test_navigation_targets.py`,
  `tests/unit/services/test_project_service.py`.
- `git diff --check` clean; untracked whitespace clean.
- **No commit or push.** Pre-existing working-tree changes preserved.

## Production changes in this task
- `ui/navigation.py`: `resolve_renderer` now rejects non-callable attributes (D1 scenario 5).
- Tests added: 4 resolver tests + 1 rollback test. No other source changed.