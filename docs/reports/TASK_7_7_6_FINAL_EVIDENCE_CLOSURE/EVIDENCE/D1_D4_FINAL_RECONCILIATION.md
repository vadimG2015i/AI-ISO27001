# D1–D4 Final Reconciliation

**Milestone:** 7.7 — Product Acceptance & Quality
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Mode:** Documentation-only reconciliation. No source/test/schema/config changes. No tests rerun.

## 1. Purpose and scope

Consolidate the final evidence and status of the four remediation areas D1–D4:
safe renderer resolution (D1), project session-state isolation (D2), database
uniqueness/integrity (D3) and project-creation lifecycle (D4). This document
reconciles original findings, implemented remediation, actual source locations,
existing test coverage with full pytest node IDs, reported execution results,
remaining limitations and final acceptance status. It implements no fixes.

## 2. Evidence methodology

Evidence hierarchy: source/DB > tests > captured results > git > prior reports.
Every node ID below was checked against the actual test file. Test-execution
results are REPORT-BASED (not rerun in this task). Evidence classes used:

- TEST-VERIFIED — a test result exists in a previously prepared report.
- CODE-VERIFIED — behaviour confirmed by reading source code.
- REPORT-BASED — result quoted from a prior report, not independently reproduced.
- NOT EXECUTED — test not run.
- NOT VERIFIED — insufficient evidence.

REPORT-BASED is never promoted to TEST-VERIFIED without an actual run, which is
prohibited here.

## 3. D1 — Safe renderer resolution

**Original issue:** dynamic import/`getattr` in `run_app` could raise an unhandled
exception on a missing module/renderer.

**Implementation (actual):**
- `ui/navigation.py::resolve_renderer` (line 67) — resolves module, gets attribute,
  raises `NavigationTargetError` on unknown label, `ImportError`, `AttributeError`,
  and when the attribute is not callable; returns the callable without invoking it.
- `ui/navigation.py::NavigationTargetError` (line 12).
- `ui/auth.py::run_app` (line 768) — wraps `resolve_renderer` in
  `try/except NavigationTargetError`, logs `logger.warning("Navigation target
  unavailable: %s", selection)`, shows `GENERIC_UNAVAILABLE` (line 74); calls the
  renderer **outside** the try block (line 869).

**D1 primary tests (renderer resolution), TEST-VERIFIED:**
- `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_unknown_label_raises`
- `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_missing_module_raises_nav_error`
- `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_missing_attribute_raises_nav_error`
- `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_non_callable_raises_nav_error`
- `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_valid_returns_callable_without_executing`

**D1 supporting tests (navigation mapping config), TEST-VERIFIED:**
- `tests/unit/ui/test_navigation_targets.py::test_four_entries_map_to_existing_pages`
- `tests/unit/ui/test_navigation_targets.py::test_no_placeholder_targets_remain`

**Reconciliation:**
- Resolution safety (unknown / missing module / missing attr / non-callable) —
  VERIFIED (TEST-VERIFIED).
- UI generic message (`GENERIC_UNAVAILABLE`) — CODE-VERIFIED in source; runtime
  INSUFFICIENT (AppTest `tests/integration/ui/test_navigation_ui.py::test_sidebar_navigation_opens_real_pages`
  NOT EXECUTED, E1).
- Administrative logging — CODE-VERIFIED; log content not asserted.
- Renderer **execution** exception handling — **NOT VERIFIED**; the renderer is called
  outside the try, so execution exceptions are not converted. Resolver tests do not
  prove execution safety. Do not claim execution-exception safety.

**Conclusion:** resolution is safe; UI presentation and execution-exception handling
are not runtime-verified. Matrix: F2 VERIFIED; F20 VERIFIED WITH LIMITATIONS (aspects
4 and 6 NOT VERIFIED).

## 4. D2 — Project session-state isolation

**Implementation (actual):**
- `ui/navigation.py::PROJECT_SCOPED_STATE_KEYS` (line 19) — static record selections,
  widget record ids (`risk_open`, `ar_open`, `fr_open`, `ws_open_*`, `view_run`,
  `evidence_detail_select`, `open_review_task`, `risk_action_select`, `risk_option`,
  `selected_action`, `ar_documents`, `fr_document`), transient ops, `show_create_project`.
- `ui/auth.py::_clear_document_context` (line 343) — pops `PROJECT_SCOPED_STATE_KEYS`;
  preserves `auth_session_token`, `selected_project_id`, `nav_selection`,
  `nav_requested`, `show_password_change`, `ui_init_error`.
- `ui/auth.py::get_valid_selected_project` / `render_project_selector` — validate
  `selected_project_id`; clear context on change.

**Patterns inspected:** `st.session_state[...]`, `.get(...)`, `.setdefault(...)`,
`.pop(...)`, `del`, membership, widget `key=` (static and f-string dynamic).

**D2 tests, TEST-VERIFIED:**
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_cover_stale_selections`
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_preserve_auth_and_nav`
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle`

**Classification:**
- `__project_selector` — selectbox widget key; re-derived from validated project each
  render → correctly global.
- `inspect_backup_set_id` (`ui/backup_restore.py`) — backup sets are not project-scoped →
  global/transient; no action.
- Dynamic record-id widget keys (`ar_open_finding_{id}`, `ar_download_{export_id}`,
  `ws_accept_link_{id}`, `ws_reject_link_{id}`, `open_workspace_{doc.id}`,
  `use_in_automation_{doc.id}`, `map_*_{doc.id}`, `del_*_{doc.id}`) — **not cleared**
  (D2-b). Not a confirmed data leak: services enforce `require_project_access`; only
  orphaned widget state remains.

**Conclusion:** static cleanup VERIFIED WITH LIMITATIONS; dynamic widget cleanup PARTIAL
(D2-b accepted residual risk). Dynamic cleanup is **not** marked implemented or verified.

## 5. D3 — Project uniqueness and database integrity

**Implementation (actual):**
- `src/iso_assistant/db/models.py::Project` — **no** `__table_args__`; no unique
  constraint on `(name, organization_name)`.
- `src/iso_assistant/db/migrations.py` — raw-SQL DDL; **no** unique index on `projects`.
- `src/iso_assistant/services/project_service.py::create_project` (line 43) — app-level
  duplicate check via `.first()` + `DomainValidationError`; case-sensitive, trimmed;
  `flush()` only (caller commits).

**D3 tests, TEST-VERIFIED:**
- `tests/unit/services/test_project_service.py::test_create_project_rejects_duplicate`
- `tests/unit/services/test_project_service.py::test_create_project_rejects_when_duplicates_already_exist`
- `tests/unit/services/test_project_service.py::test_create_project_does_not_commit`
- `tests/unit/services/test_project_service.py::test_create_project_rolls_back_on_audit_failure`

**Conclusion:** application-level duplicate validation VERIFIED; DB-enforced uniqueness
PARTIAL (D3-b: no `(name, organization_name)` unique constraint; concurrent duplicate
creation remains possible). `.first()` is **not** a guarantee of concurrent integrity.

## 6. D4 — Project creation lifecycle

**Implementation (actual):** `project_service.py::create_project` (line 43) requires
`require_trusted_context` + `Permission.ADMIN_CONFIG`; validates name/org (≤128,
trimmed); rejects duplicates; creates `Project` + ACTIVE `ProjectMembership` +
`PROJECT_CREATED` audit; `flush()` only; caller commits/rolls back.
`ui/auth.py::render_create_project_form` (line 484) + `run_app` create button; success
selects the new project and clears context.

**D4 tests, TEST-VERIFIED:**
- `tests/unit/services/test_project_service.py::test_create_project_grants_membership_and_audits`
- `tests/unit/services/test_project_service.py::test_create_project_requires_admin`
- `tests/unit/services/test_project_service.py::test_create_project_validation`
- `tests/unit/services/test_project_service.py::test_create_project_does_not_commit`
- `tests/unit/services/test_project_service.py::test_create_project_rolls_back_on_audit_failure`

**UI AppTest (NOT EXECUTED / BLOCKED BY ENVIRONMENT, E1):**
- `tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui`

**Conclusion:** VERIFIED (service-level); UI runtime blocked by E1.

## 7. Complete pytest evidence inventory

### tests/unit/ui/test_navigation_targets.py (10 unique node IDs)
| # | Node ID | Area |
|---|---|---|
| 1 | `tests/unit/ui/test_navigation_targets.py::test_four_entries_map_to_existing_pages` | D1 (mapping, supporting) |
| 2 | `tests/unit/ui/test_navigation_targets.py::test_no_placeholder_targets_remain` | D1 (mapping, supporting) |
| 3 | `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_cover_stale_selections` | D2 |
| 4 | `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_preserve_auth_and_nav` | D2 |
| 5 | `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle` | D2 |
| 6 | `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_unknown_label_raises` | D1 (primary) |
| 7 | `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_missing_module_raises_nav_error` | D1 (primary) |
| 8 | `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_missing_attribute_raises_nav_error` | D1 (primary) |
| 9 | `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_non_callable_raises_nav_error` | D1 (primary) |
| 10 | `tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_valid_returns_callable_without_executing` | D1 (primary) |

### tests/unit/services/test_project_service.py (7 unique node IDs)
| # | Node ID | Area |
|---|---|---|
| 1 | `tests/unit/services/test_project_service.py::test_create_project_grants_membership_and_audits` | D4 |
| 2 | `tests/unit/services/test_project_service.py::test_create_project_requires_admin` | D4 |
| 3 | `tests/unit/services/test_project_service.py::test_create_project_validation` | D4 |
| 4 | `tests/unit/services/test_project_service.py::test_create_project_rejects_duplicate` | D3 (+D4 creation) |
| 5 | `tests/unit/services/test_project_service.py::test_create_project_rejects_when_duplicates_already_exist` | D3 |
| 6 | `tests/unit/services/test_project_service.py::test_create_project_does_not_commit` | D4 (also D3 integrity) |
| 7 | `tests/unit/services/test_project_service.py::test_create_project_rolls_back_on_audit_failure` | D4 (also D3 integrity) |

### UI AppTests (NOT EXECUTED)
- `tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui` — D4 UI, NOT EXECUTED (E1).
- `tests/integration/ui/test_navigation_ui.py::test_sidebar_navigation_opens_real_pages` — D1 UI, NOT EXECUTED (E1).

## 8. Test overlap and unique test counts

- Unique node IDs in `test_navigation_targets.py`: **10** (matches prior claim of 10).
- Unique node IDs in `test_project_service.py`: **7** (matches prior claim of 7).
- Total unique node IDs (both files): **17**.
- Area distribution (unique node IDs per area, overlaps counted in each area):
  - D1: 7 (5 primary resolution + 2 supporting mapping)
  - D2: 3
  - D3: 4 (`test_create_project_rejects_duplicate`, `..._rejects_when_duplicates_already_exist`, `..._does_not_commit`, `..._rolls_back_on_audit_failure`)
  - D4: 5 (`..._grants_membership_and_audits`, `..._requires_admin`, `..._validation`, `..._does_not_commit`, `..._rolls_back_on_audit_failure`)
- Overlaps (same node ID in multiple areas):
  - D3 ∩ D4: `test_create_project_does_not_commit`, `test_create_project_rolls_back_on_audit_failure` (2 node IDs).
  - `test_create_project_rejects_duplicate` is D3 primary and also exercises D4 creation.
- Reconciliation: 7 + 3 + 4 + 5 = 19 area-slots; minus 2 D3∩D4 overlaps = **17** unique node IDs. ✔
- No discrepancy found: the prior claims of 10 (nav) and 7 (project) are both confirmed by the actual files.

## 9. Residual risks

- **D2-b** — dynamic record-ID widget keys are not cleared on project switch (PARTIAL;
  accepted residual risk; not a confirmed data leak).
- **D3-b** — no DB unique constraint on `(name, organization_name)`; concurrent
  duplicate creation remains possible (PARTIAL; migration required, not performed).
- **F20 aspect 6** — renderer execution exception handling NOT VERIFIED (renderer called
  outside the try block).
- **F20 aspect 4** — UI runtime NOT VERIFIED (Streamlit unavailable).

## 10. Environment and verification limitations

`streamlit`, `httpx`, `ruff`, `playwright` unavailable → UI runtime, E2E and lint
BLOCKED; E1–E3 BLOCKED BY ENVIRONMENT. All test-execution results are REPORT-BASED;
no tests were rerun in this task. Raw pytest logs absent → evidence REPORT-BASED.

## 11. Final D1–D4 status

| Area | Status | Residual |
|---|---|---|
| D1 | VERIFIED (resolution); UI/execution NOT VERIFIED | F20 aspects 4 & 6 |
| D2 | VERIFIED WITH LIMITATIONS | D2-b dynamic widget keys |
| D3 | PARTIAL | D3-b no DB unique constraint |
| D4 | VERIFIED (service-level) | UI runtime E1 |

No critical/high defect. No source/test/schema/config change made by this reconciliation.