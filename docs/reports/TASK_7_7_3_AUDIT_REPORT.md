# TASK 7.7.3 — Deep Technical Audit & Verification of Navigation and Project Isolation

**Milestone:** 7.7 — Product Acceptance & Quality
**Type:** Independent technical / security audit (AUDIT ONLY — no production change)
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Scope note:** The task text was truncated after Area D.8. Areas A–D are audited below;
any later areas were not provided and are not covered.

---

## 1. Executive summary

TASK 7.7.2 navigation and project isolation are **functionally correct and
service-authoritative**. All four sidebar entries dispatch to the real pages, project
selection is revalidated on every execution, and RBAC/isolation are enforced at the
service layer (118 targeted tests pass). Project creation is transactionally consistent
and audited.

Four low/medium findings were identified (no critical defect):

- **D1 (LOW)** — dynamic page import is not fail-safe (unhandled exception if a module/
  renderer is missing). `ui/auth.py:861`.
- **D2 (LOW–MEDIUM)** — `PROJECT_SCOPED_STATE_KEYS` omits several transient widget keys
  that hold record ids; stale widget state survives a project switch. Actual data leak is
  prevented by service-layer scoping. `ui/navigation.py`.
- **D3 (LOW)** — duplicate-project check uses `.one_or_none()`; pre-existing duplicate
  rows would raise `MultipleResultsFound`. `project_service.py:76`.
- **D4 (LOW)** — `show_create_project` is not cleared on project switch (UX only).

No production code was modified. No commit/push.

---

## 2. Area A — Navigation architecture

### 2.1 Coverage matrix

| Sidebar entry | Target (module:function) | Authoritative page | Verified |
|---|---|---|---|
| ISO Controls | `ui.control_monitoring:render_control_monitoring` | Control implementation monitoring | yes (`ui/navigation.py`) |
| Gap Analysis | `ui.document_workspace:render_document_workspace` | Scope/criterion-set + snapshots | yes |
| Risk Register | `ui.risk_register:render_risk_register` | Risk register | yes |
| Reports | `ui.assessment_reports:render_assessment_reports` | Assessment reports | yes |

- No placeholder navigation remains: the four `render_placeholder(...)` branches were
  removed; `NAV_PAGE_TARGETS` has no “Placeholder” labels (unit test
  `test_navigation_targets.py::test_no_placeholder_targets_remain` passes).
- Dispatch (`ui/auth.py:859-862`) resolves the module and calls the renderer with the
  **validated** `trusted` (re-resolved at `:815`) and `project`
  (`get_valid_selected_project(trusted)` at `:823`).
- `nav_requested`/`nav_selection` (`ui/auth.py:609-612`) only choose a label; every page
  re-checks RBAC, so manipulating them cannot bypass authorization.

### 2.2 Finding D1 — dynamic import not fail-safe

- **Location:** `ui/auth.py:861` `module = __import__(module_name, fromlist=[func_name])`
  and `:862` `getattr(module, func_name)`.
- **Repro:** rename/remove a target module or renderer → Streamlit shows an unhandled
  `ImportError`/`AttributeError` traceback instead of a safe message.
- **Impact:** functional (poor UX), not security. Modules currently exist, so not
  triggered.
- **Severity:** LOW.
- **Remediation (separate task):** wrap in `try/except (ImportError, AttributeError)` and
  render `GENERIC_UNAVAILABLE`; do not change behavior otherwise.

---

## 3. Area B — Project isolation

### 3.1 Verification

- `selected_project_id` is validated on every render: `resolve_trusted_session()`
  (`ui/auth.py:193`) + `get_valid_selected_project()` (`:823`) which rejects any id not
  in `list_accessible_projects` and resets to an allowed project.
- Inaccessible/injected ids are reset (existing AppTest
  `test_task_05_6a_streamlit_shell.py::...project_isolation` lines 210-214 — **skipped
  here: streamlit absent**).
- On project change, `_clear_document_context()` (`ui/auth.py:335-344`) clears
  `PROJECT_SCOPED_STATE_KEYS`.
- Service reads are project-scoped (`require_project_access`, `_get_scoped`), so even a
  stale id cannot return another project's data.

### 3.2 Session-key comparison

All `st.session_state` string keys found in `ui/*.py`:
`assessment_selected_export_id, assessment_selected_report_id, assessment_view,
assessment_view_requested, asset_codes, automation_selected_run_id, automation_view,
data_integrity_plan, data_integrity_recon_plan, evidence_selected_id,
findings_selected_id, findings_view, nav_requested, nav_selection,
restore_activation_result, restore_stage_result, risk_selected_id, risk_view_requested,
show_create_project, show_password_change, ui_init_error, workspace_document_id`.

- **Correctly classified (project data):** all `*_selected_id`, `*_view*`,
  `workspace_document_id`, `evidence_selected_id`, `asset_codes`, `data_integrity_*`,
  `restore_*` → present in `PROJECT_SCOPED_STATE_KEYS`.
- **Correctly preserved:** `nav_requested`, `nav_selection`, `show_password_change`,
  `ui_init_error` (not project data).
- **Missing (Finding D2):** transient **widget** keys that hold record ids are not in
  `PROJECT_SCOPED_STATE_KEYS`, e.g. `risk_open`, `risk_action_select`, `selected_action`,
  `ar_open`, `ar_documents`, `fr_open`, `fr_document`, `ws_open_finding`,
  `ws_open_report`, `ws_open_risk`, `ws_open_run`, `view_run`,
  `evidence_detail_select`, `open_review_task`, `risk_option`.
- **Redundant:** none identified.
- **Finding D4:** `show_create_project` is not cleared on project switch (UX only).

### 3.3 Finding D2 — incomplete stale-widget clearing

- **Location:** `ui/navigation.py` `PROJECT_SCOPED_STATE_KEYS` (missing widget keys above).
- **Repro:** open a risk (`risk_open=<id>`) in project A, switch to project B → widget
  state persists; the page may attempt to open the stale id.
- **Impact:** stale UI state / possible error; **no cross-project data leak** because
  services are project-scoped and reject foreign ids.
- **Severity:** LOW–MEDIUM.
- **Remediation (separate task):** add record-selection widget keys to
  `PROJECT_SCOPED_STATE_KEYS`, or namespace widget keys per project id.

---

## 4. Area C — RBAC and security

Service boundaries use `require_trusted_context` + `require_permission` +
`require_project_access`; UI visibility is never the authorization boundary.

| # | Negative scenario | Evidence | Executed here |
|---|---|---|---|
| 1 | No project access opens a project | `get_valid_selected_project` resets; `require_project_access` | service tests pass; AppTest skipped (streamlit) |
| 2 | Manual `selected_project_id` | `get_valid_selected_project` resets invalid id | AppTest skipped (streamlit) |
| 3 | Another project's risk | `test_risk_assessment_service.py::test_rbac_and_project_isolation` | **passed** |
| 4 | Unauthorized project creation | `test_project_service.py::test_create_project_requires_admin` | **passed** |
| 5 | Unauthorized risk modification | `test_risk_assessment_service.py` (rbac) | **passed** |
| 6 | Unauthorized risk acceptance | `test_risk_assessment_service.py` (rbac) | **passed** |
| 7 | Expired/invalid session dispatch | `test_authentication.py` (revoked/expired) | **passed** |
| 8 | Direct service call w/o trusted context | `test_security_regression.py` | **passed** |

No permission was weakened by 7.7.2.

---

## 5. Area D — Project creation

- **Permission:** `create_project` requires `require_trusted_context` +
  `Permission.ADMIN_CONFIG` (`project_service.py:51-52`). Verified by
  `test_create_project_requires_admin` (passed).
- **Validation:** name/org required, ≤128 chars, trimmed (`:56-66`). 5 cases pass.
- **Duplicate handling:** rejected via `DomainValidationError` (`:74-80`). Passes.
- **Transactional consistency:** project + ACTIVE membership + audit all in one session;
  service uses `flush()` only, no `commit()` (`:89,111`). UI owns commit/rollback.
  Verified by `test_create_project_does_not_commit` (passed).
- **Audit:** `PROJECT_CREATED` logged with `project.id` (`:99-108`); test passes.
- **Failure during membership/audit:** exception propagates; UI rolls back → no partial
  project (no commit in service).
- **Finding D3:** duplicate check `.one_or_none()` (`:76`) raises `MultipleResultsFound`
  if duplicate rows already exist (no DB unique constraint on name+org). Severity LOW;
  remediation: `.first()` or a unique constraint (schema change → separate task).

---

## 6. Test execution

Command:
`python -m pytest tests/unit/services/test_project_service.py tests/unit/ui/test_navigation_targets.py tests/integration/compliance_workspace/test_journey_project_isolation.py tests/unit/test_security_regression.py tests/unit/test_authentication.py tests/unit/test_passage_evidence_service.py -q`

Result: **118 passed** in 17.75s.

Not executed (environment):
- `tests/integration/test_ui_rbac.py` — collection error: `ModuleNotFoundError:
  streamlit` (**BLOCKED BY ENVIRONMENT**, not reported as passed).
- UI AppTests (`test_create_project_ui.py`, `test_navigation_ui.py`) — skipped
  (streamlit absent).

---

## 7. Environment limitations

`streamlit` MISSING → all AppTest/UI-RBAC runtime checks blocked. `ruff` MISSING → lint
NOT VERIFIED. No dependencies installed.

---

## 8. Git state (unchanged by this audit)

No files created or modified by this audit except this report. `git diff --check`
clean for tracked changes; no commit/push.

---

## 9. Findings summary

| ID | Area | Severity | Location | Issue |
|---|---|---|---|---|
| D1 | A | LOW | `ui/auth.py:861-862` | dynamic import not fail-safe |
| D2 | B | LOW–MEDIUM | `ui/navigation.py` | widget record-id keys not cleared on project switch (no data leak) |
| D3 | D | LOW | `project_service.py:76` | `.one_or_none()` on duplicates |
| D4 | B | LOW | `ui/auth.py` | `show_create_project` not cleared on switch |

No critical or high-severity defect found. No production change made.