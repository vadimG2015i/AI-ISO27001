# TASK 7.7.2 — Completion Report (Part A + Part B)

**Milestone:** 7.7 — Product Acceptance & Quality
**Task:** Navigation & Entry-Point Acceptance
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Status:** Part A complete; Part B complete.

---

## 1. Final status

| Part | Status | Notes |
|---|---|---|
| A — Create project | IMPLEMENTED | `ProjectService.create_project` + UI form (unchanged from Part A) |
| B — Sidebar navigation | IMPLEMENTED | Four placeholders replaced with real pages; project-context clearing expanded |

No production business logic was duplicated; navigation only dispatches to existing
page renderers. Part A was preserved (no rewrite).

## 2. Files created / modified / deleted

Created:
- `src/iso_assistant/services/project_service.py` (Part A)
- `ui/navigation.py` (Part B — Streamlit-free nav map + project-scoped keys)
- `tests/unit/services/test_project_service.py` (Part A)
- `tests/unit/ui/test_navigation_targets.py` (Part B)
- `tests/integration/ui/test_create_project_ui.py` (Part A, AppTest)
- `tests/integration/ui/test_navigation_ui.py` (Part B, AppTest)

Modified:
- `src/iso_assistant/constants.py` — added `AuditAction.PROJECT_CREATED` (Part A)
- `ui/auth.py` — create-project form/button (Part A); sidebar labels + dispatch via
  `NAV_PAGE_TARGETS`, `_clear_document_context` uses `PROJECT_SCOPED_STATE_KEYS` (Part B)

Deleted: none.

## 3. Navigation mapping (menu entry → actual page/entry point)

| Menu entry | Module | Function | Authoritative page |
|---|---|---|---|
| ISO Controls | `ui.control_monitoring` | `render_control_monitoring` | Control implementation monitoring (ISO controls) |
| Gap Analysis | `ui.document_workspace` | `render_document_workspace` | Scope/criterion-set + assessment snapshots |
| Risk Register | `ui.risk_register` | `render_risk_register` | Risk register (create/treat/review) |
| Reports | `ui.assessment_reports` | `render_assessment_reports` | Assessment reports list/detail/export |

Dispatch in `ui/auth.py` `run_app`:
```python
elif selection in NAV_PAGE_TARGETS:
    module_name, func_name = NAV_PAGE_TARGETS[selection]
    module = __import__(module_name, fromlist=[func_name])
    getattr(module, func_name)(trusted, project)
```
The four `render_placeholder(...)` branches were removed. `NAV_PAGE_TARGETS` lives in
`ui/navigation.py` (no Streamlit import) so it is unit-testable.

## 4. Project-context preservation & stale-state handling

- `selected_project_id` is set by `render_project_selector` / `get_valid_selected_project`
  and revalidated every render (`resolve_trusted_session` + `get_valid_selected_project`).
- On project change (or invalid id), `_clear_document_context()` now clears
  `PROJECT_SCOPED_STATE_KEYS`:
  `workspace_document_id`, `evidence_selected_id`, `assessment_selected_report_id`,
  `assessment_selected_export_id`, `assessment_view`, `assessment_view_requested`,
  `risk_selected_id`, `risk_view_requested`, `findings_selected_id`, `findings_view`,
  `automation_selected_run_id`, `automation_view`, `asset_codes`,
  `data_integrity_plan`, `data_integrity_recon_plan`, `restore_stage_result`,
  `restore_activation_result`.
- Preserved (never cleared): `auth_session_token`, `selected_project_id`,
  `show_password_change`, `nav_selection`, `nav_requested`.
- Each page loads data for the currently selected project and revalidates access; the
  UI never trusts an old session value.

## 5. RBAC & project isolation

- Navigation does not alter permissions. Pages call service methods that enforce
  `require_trusted_context` + `require_permission` + `require_project_access`.
- `ISO Controls`/`Gap Analysis`/`Reports` require `VIEW_PROJECT`; Risk actions require
  `CREATE_RISK`/`UPDATE_RISK`/`ACCEPT_RISK` at the service layer.
- `get_valid_selected_project` rejects an injected/inaccessible `selected_project_id`
  and resets to an allowed project (existing test
  `test_task_05_6a_streamlit_shell.py::test_bootstrap_login_mandatory_password_change_logout_and_project_isolation`).
- No permission was weakened.

## 6. Part A regression results

`tests/unit/services/test_project_service.py` — all pass (create+membership+audit,
`ADMIN_CONFIG` denial, 5 validation cases, duplicate rejection, no-commit contract,
auto-select + context clear covered by UI AppTest when Streamlit present).

## 7. Commands and results

- `python -m py_compile ...` → compile OK
- `python -m pytest tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py tests/integration/ui tests/integration/compliance_workspace -q`
  → **26 passed, 4 skipped**
  - skipped: 2 UI AppTests (`test_create_project_from_ui`, `test_sidebar_navigation_opens_real_pages`)
    and 2 streamlit-dependent compliance-workspace UI tests — all **BLOCKED BY ENVIRONMENT**
    (`streamlit` absent).
- `git diff --check` (tracked) → clean (only CRLF warnings).
- Untracked whitespace scan (new files) → 0 files with trailing whitespace.

## 8. Environment limitations

- `streamlit` MISSING → UI AppTests skipped (not reported as passed).
- `ruff` MISSING → lint NOT VERIFIED.
- No dependencies installed.

## 9. BEFORE/AFTER fragments

### 9.1 Sidebar labels (`ui/auth.py`, `render_sidebar`)
BEFORE:
```python
"ISO Controls (Placeholder)",
"Gap Analysis (Placeholder)",
"Risk Register (Placeholder)",
"Reports (Placeholder)",
```
AFTER:
```python
"ISO Controls",
"Gap Analysis",
"Risk Register",
"Reports",
```

### 9.2 Dispatch (`ui/auth.py`, `run_app`)
BEFORE: four `elif selection == "... (Placeholder)": render_placeholder(...)` branches.
AFTER:
```python
elif selection in NAV_PAGE_TARGETS:
    module_name, func_name = NAV_PAGE_TARGETS[selection]
    module = __import__(module_name, fromlist=[func_name])
    getattr(module, func_name)(trusted, project)
```

### 9.3 Context clearing (`ui/auth.py`, `_clear_document_context`)
BEFORE: `for key in ("workspace_document_id", "evidence_selected_id"):`
AFTER: `for key in PROJECT_SCOPED_STATE_KEYS:` (full list in §4).

### 9.4 New nav map (`ui/navigation.py`)
`NAV_PAGE_TARGETS` and `PROJECT_SCOPED_STATE_KEYS` (see §3–§4).

## 10. Git state

- `git status --short` (scoped to this task):
  - ` M src/iso_assistant/constants.py` (cumulative; this task added one enum member)
  - ` M ui/auth.py` (cumulative; this task added nav + context clearing)
  - `?? ui/navigation.py`
  - `?? src/iso_assistant/services/project_service.py`
  - `?? tests/unit/ui/`, `?? tests/integration/ui/`,
    `?? tests/unit/services/test_project_service.py`
  - `?? docs/reports/`
  - (Other ` M`/`??` entries such as `ui/app.py`, `ui/evidence.py`, `ui/automation_center.py`
    are pre-existing from earlier tasks, not this task.)
- `git diff --stat` (tracked, cumulative): `constants.py` +177, `ui/auth.py` +308/-59
  (includes prior 7.6.x/7.7.1 work).
- `git diff --check`: clean.
- Untracked whitespace scan: clean.
- No commit or push performed.

## 11. Known limitations

- UI AppTests not executed here (Streamlit absent) — BLOCKED BY ENVIRONMENT.
- `render_placeholder` remains defined but unused (harmless; no callers).
- Gap Analysis reuses the Document Workspace page (scope/assessment); no separate gap
  page exists by design.
- Full regression not run; scope limited to navigation, project-context and Part A
  tests plus journey acceptance.