# TASK 7.7.4 — Completion Report (Navigation & Project Isolation Remediation)

**Milestone:** 7.7 — Product Acceptance & Quality
**Depends on:** TASK 7.7.2, TASK 7.7.3
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Status:** D1–D4 remediated; tests added.
**Scope note:** The task text was truncated after Area A.8. The objective (D1–D4) was
fully specified, so all four findings were remediated; any later areas were not provided.

---

## 1. Remediation summary

| ID | Finding | Change | File |
|---|---|---|---|
| D1 | Dynamic import not fail-safe | Added `resolve_renderer()` + `NavigationTargetError`; `run_app` catches and shows `GENERIC_UNAVAILABLE`, logs a warning | `ui/navigation.py`, `ui/auth.py` |
| D2 | Stale widget record-id keys not cleared | Added record-selection widget keys to `PROJECT_SCOPED_STATE_KEYS` | `ui/navigation.py` |
| D3 | Duplicate check `.one_or_none()` crash | Changed to `.first()` → safe `DomainValidationError` | `src/iso_assistant/services/project_service.py` |
| D4 | `show_create_project` not cleared on switch | Added to `PROJECT_SCOPED_STATE_KEYS` | `ui/navigation.py` |

No architecture change; `NAV_PAGE_TARGETS` remains the authoritative mapping; no business
logic duplicated; RBAC/isolation unchanged.

## 2. Files created / modified

Modified:
- `ui/navigation.py` — `NavigationTargetError`, `resolve_renderer`, expanded
  `PROJECT_SCOPED_STATE_KEYS`.
- `ui/auth.py` — import resolver/logger; safe dispatch in `run_app`.
- `src/iso_assistant/services/project_service.py` — `.first()` duplicate check.
- `tests/unit/ui/test_navigation_targets.py` — resolver + key tests.
- `tests/unit/services/test_project_service.py` — pre-existing-duplicate test.

Created: none (all files pre-existed from 7.7.2/7.7.3).
Deleted: none.

## 3. BEFORE/AFTER

### D1 — `ui/auth.py` `run_app`
BEFORE:
```python
elif selection in NAV_PAGE_TARGETS:
    module_name, func_name = NAV_PAGE_TARGETS[selection]
    module = __import__(module_name, fromlist=[func_name])
    getattr(module, func_name)(trusted, project)
```
AFTER:
```python
elif selection in NAV_PAGE_TARGETS:
    try:
        renderer = resolve_renderer(selection)
    except NavigationTargetError:
        logger.warning("Navigation target unavailable: %s", selection)
        st.error(GENERIC_UNAVAILABLE)
    else:
        renderer(trusted, project)
```

### D1 — `ui/navigation.py` (new)
```python
class NavigationTargetError(Exception): ...
def resolve_renderer(label, targets=None):
    ...
    try:
        module = __import__(module_name, fromlist=[func_name])
        return getattr(module, func_name)
    except (ImportError, AttributeError) as exc:
        raise NavigationTargetError(...) from exc
```

### D2/D4 — `ui/navigation.py` `PROJECT_SCOPED_STATE_KEYS`
Added: `risk_open, risk_action_select, risk_option, selected_action, ar_open,
ar_documents, fr_open, fr_document, ws_open_finding, ws_open_report, ws_open_risk,
ws_open_run, view_run, evidence_detail_select, open_review_task, show_create_project`.

### D3 — `project_service.py`
BEFORE: `.one_or_none()` AFTER: `.first()`.

## 4. Tests

- `tests/unit/ui/test_navigation_targets.py`: unknown label → `NavigationTargetError`;
  missing module → `NavigationTargetError`; new keys present; auth/nav keys preserved.
- `tests/unit/services/test_project_service.py`: pre-existing duplicate rows →
  `DomainValidationError` (no `MultipleResultsFound`).
- D1/D2/D4 UI integration remains covered by AppTest (skipped, streamlit absent).

## 5. Commands and results

- `python -m py_compile ...` → compile OK
- `python -m pytest tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py tests/integration/compliance_workspace -q`
  → **30 passed, 1 skipped** (UI acceptance skipped: streamlit absent)
- `python -m pytest tests/unit/test_security_regression.py tests/unit/test_authentication.py -q`
  → **92 passed** (no RBAC/auth regression)
- `git diff --check` (tracked) → clean.

## 6. Environment limitations

`streamlit` MISSING → UI AppTests skipped (not reported as passed). `ruff` MISSING →
lint NOT VERIFIED. No dependencies installed.

## 7. Git state

- `git status --short` (task files):
  - ` M ui/auth.py` (cumulative; this task added safe dispatch)
  - `?? ui/navigation.py`
  - `?? src/iso_assistant/services/project_service.py`
  - `?? tests/unit/ui/test_navigation_targets.py`
  - `?? tests/unit/services/test_project_service.py`
- `git diff --check`: clean. Untracked whitespace scan: clean.
- No commit or push performed. Pre-existing working-tree changes preserved.

## 8. Known limitations

- UI-level safe-dispatch behavior verified only via unit resolver tests here; full AppTest
  blocked by missing Streamlit.
- Widget keys are cleared by name; if new record-id widgets are added later they must be
  added to `PROJECT_SCOPED_STATE_KEYS` (documented in code).
- Task text truncated after Area A.8; later areas (if any) not addressed.