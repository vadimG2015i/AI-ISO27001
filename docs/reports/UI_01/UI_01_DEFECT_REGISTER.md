# TASK 7.10.UI-01 Defect Register

**Branch:** `feature/milestone-7-10`  
**HEAD:** `0e659b6`  
**Status:** All defects recorded for UI-02/UI-03 follow-up remediation  
**Severity scale:** Critical / High / Medium / Low

## Defects

### UI-01-D01 — Application startup requires manual PYTHONPATH configuration

**Severity:** Medium  
**Component:** `ui/app.py`  
**Description:** Running `streamlit run ui/app.py` from the project root produces
`ModuleNotFoundError: No module named 'ui'` because `app.py` adds `src/` to `sys.path`
but not the project root directory where the `ui/` package resides. The application only
starts when `PYTHONPATH` includes both `src` and the project root.

**Reproduction:**
```
cd C:\projects\backup\0312\AI-ISO27001
streamlit run ui/app.py
# → ModuleNotFoundError: No module named 'ui'
```

**Workaround:** Set `PYTHONPATH=src;<project_root>` before launching Streamlit.

**Suggested fix:** Add the project root (`Path(__file__).resolve().parent.parent`) to
`sys.path` in `ui/app.py` alongside `src/`.

---

### UI-01-D02 — Missing `argon2` dependency in virtual environment

**Severity:** Medium  
**Component:** Virtual environment / dependencies  
**Description:** The `argon2` package is not installed in the project virtual environment.
`src/iso_assistant/security/password_hasher.py` imports `from argon2 import PasswordHasher`,
which causes `ModuleNotFoundError: No module named 'argon2'` at application startup.

**Reproduction:**
```
streamlit run ui/app.py
# → ModuleNotFoundError: No module named 'argon2'
#   in src/iso_assistant/security/password_hasher.py
```

**Workaround:** Install `argon2-cffi` into the virtual environment.

**Suggested fix:** Add `argon2-cffi` to the project's dependency specification
(requirements or equivalent).

---

### UI-01-D03 — sidebar=False pages not accessible via main navigation

**Severity:** Low  
**Component:** `ui/navigation.py`  
**Description:** `ISO Controls` and `Gap Analysis` are registered in `PAGE_REGISTRY` with
`sidebar=False`. They duplicate existing renderers (`Control Monitoring` and `Document
Workspace` respectively) and are not accessible via the sidebar navigation. They are listed
in `NAV_PAGE_TARGETS` but no navigation path exposes them.

**Evidence:** `PAGE_REGISTRY` entries:
- `"ISO Controls"`: `ui.control_monitoring.render_control_monitoring`, `sidebar=False`
- `"Gap Analysis"`: `ui.document_workspace.render_document_workspace`, `sidebar=False`

**Suggested fix:** Either set `sidebar=True` for these entries or remove them from
`PAGE_REGISTRY`/`NAV_PAGE_TARGETS` to avoid confusion.

---

### Non-defect observations

| Observation | Explanation |
|---|---|
| App title "AI ISO 27001 Compliance Assistant" not visible on dashboard | The title appears on the login/bootstrap screen but not on the post-login dashboard. This is by design, not a defect. |
| Smoke test `app_title` check fails on dashboard | Same as above — title check is only valid on the login screen. |

## Prioritization for UI-02/UI-03

| Priority | Defect | Reason |
|---|---|---|
| 1 | UI-01-D01 | Blocks application startup without manual environment configuration |
| 2 | UI-01-D02 | Blocks application startup due to missing dependency |
| 3 | UI-01-D03 | Cosmetic/UX issue; duplicate pages not accessible via nav |
