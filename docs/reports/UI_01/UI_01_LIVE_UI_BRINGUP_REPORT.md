# UI-01 — Live UI Bring-up & Runtime Acceptance Report

**Project:** AI-ISO27001
**Milestone:** 7.10
**Branch:** `feature/milestone-7-10`
**HEAD at start:** `aafa8817c22e1c8773cb6136a707f8416fd444dc`
**Task type:** Live application startup, runtime inspection and focused remediation
**Date:** 2026-12-06

## 1. Executive Summary

AI-ISO27001 was started as a real Streamlit application against an **isolated temporary database** and exercised in a real headless Chromium browser. The app booted, applied migrations, seeded standards, rendered the login page, authenticated an administrator, loaded the dashboard, and navigated **8 primary UI entry points** with **no Python tracebacks, no Streamlit application errors, no browser page errors, and no console errors**. No blocking startup defect was found, so no remediation was required. Production `data/app.db` was never used or modified.

**Final verdict: PASS.**

## 2. Initial Git and Environment State

| Item | Value |
|---|---|
| Branch | `feature/milestone-7-10` |
| HEAD | `aafa8817c22e1c8773cb6136a707f8416fd444dc` (matches expected) |
| Staged | 0 |
| Modified (tracked) | 62 |
| Untracked entries | 144 |
| `data/app.db` SHA-256 | `7F52AAA17D4B1721C612BD171CE733E02815D088246210B1AED89B4A224E3297` (655,360 B) |
| `README.md` SHA-256 | `43E85456C47C9A796C36008E6BFA5F80ABE9139CD58E6577CDD6DF5BF9B57380` |
| Python (venv) | 3.13.14 |
| Streamlit | installed (`streamlit>=1.39.0`) |
| Playwright | installed (Chromium launches) |

Full baseline `git status --short` captured to `%TEMP%\kilo\ui01_baseline_status.txt` (11,566 B). No user changes were altered; no reset/clean/restore/checkout/rebase/amend; no staging/commit/push.

## 3. Launch Configuration (verified)

- **Web entry point:** `streamlit run ui/app.py`. `ui/app.py` inserts `src/` onto `sys.path` and calls `ui.auth.run_app()`; it catches `DatabaseConfigurationError` and renders a safe error instead of crashing.
- **Console script:** `iso-assistant = iso_assistant.cli:main` (`pyproject.toml [project.scripts]`).
- **DB configuration priority:** `Settings.database_url` (pydantic-settings) with `env_file=.env`; default `sqlite:///{BASE_DIR}/data/app.db`. The `DATABASE_URL` environment variable overrides the default, which is how isolation was achieved.
- **Startup DB init:** `run_app()` → `init_db()` → `Base.metadata.create_all` + `apply_migrations` + `_check_schema_compatibility` (`db/connection.py:405–420`).

## 4. Isolated Runtime Bring-up

- Isolated DB: `%TEMP%\kilo\ui01_app.db` (fresh; production DB untouched).
- Isolated dirs: `UPLOAD_DIR`, `EXPORT_DIR`, `STANDARDS_DIR`, `BACKUP_OPERATIONS_DIR`, `RESTORE_DRILL_ROOT`, `QUARANTINE_DIR` all redirected to `%TEMP%\kilo\ui01_*`.
- Seeded an administrator (`admin` / `ChangeMe_123!`, `must_change_password=False`) via `BootstrapService`.
- Started Streamlit headless on port 8599 (background process, pid 18488).
- Startup log (verbatim, trimmed): migrations 1–17 applied, `Successfully seeded 118 baseline controls`, `Successful local login`; only non-blocking `use_container_width` deprecation warnings. No tracebacks/errors.

## 5. Browser Smoke Results

Real Chromium (Playwright, headless) against `http://127.0.0.1:8599`. **14/14 checks passed, exit 0** (evidence: `ui01_smoke_result.json`).

| Check | Result |
|---|---|
| Login form rendered | PASS |
| Dashboard after login (`Project dashboard`) | PASS |
| Nav: Evidence | PASS |
| Nav: Automation Center | PASS |
| Nav: Risk Register | PASS |
| Nav: Reports | PASS |
| Nav: Document Workspace | PASS |
| Nav: Asset Inventory | PASS |
| Nav: Statement of Applicability | PASS |
| Nav: ISMS Governance | PASS |
| No `Traceback` overall | PASS |
| No `Application error` overall | PASS |
| No browser `pageerror` | PASS |
| No console errors | PASS |

Screenshots (temp): `%TEMP%\kilo\ui01_smoke\01_dashboard.png` (121,291 B), `99_final.png` (125,918 B).

Note: an initial run flagged "Assessment Reports" — this was a **smoke-script label error** (the real sidebar label is `Reports`, per `ui/navigation.py:75–76`); after correcting the label, all 14 checks pass. No application defect.

## 6. Critical Error Check

- Python: none (no tracebacks in Streamlit log or browser).
- Streamlit: only `use_container_width` deprecation warnings (removed after 2025-12-31) — non-blocking, not a startup error.
- Browser: 0 `pageerror`, 0 console errors, no `Traceback`/`Application error` in rendered DOM.

## 7. Remediation

None required. No blocking startup error was observed; no source/UI/config file was changed.

## 8. Database and Git Integrity

| Item | Before | After |
|---|---|---|
| `data/app.db` SHA-256 | `7F52AAA1…4E3297` | `7F52AAA1…4E3297` (unchanged) |
| `README.md` SHA-256 | `43E85456…B57380` | `43E85456…B57380` (unchanged) |
| HEAD | `aafa8817…` | `aafa8817…` (unchanged) |
| Staged | 0 | 0 |
| Modified (tracked) | 62 | 62 |

The app ran entirely against the isolated temp DB; production `data/app.db` was not opened for write and is byte-identical.

## 9. Evidence Inventory

| Path | Size (bytes) | SHA-256 | Supports |
|---|---|---|---|
| `docs/reports/UI_01/ui01_smoke_result.json` | 1,361 | `7FE78BBD…EDD2A162` | 14/14 smoke checks, 0 errors |
| `%TEMP%\kilo\ui01_smoke\01_dashboard.png` | 121,291 | (temp) | Dashboard render |
| `%TEMP%\kilo\ui01_smoke\99_final.png` | 125,918 | (temp) | Final nav state |
| `%TEMP%\kilo\ui01_baseline_status.txt` | 11,566 | (temp) | Baseline git status |

## 10. Remaining Limitations

1. `use_container_width` deprecation warnings will become breaking after 2025-12-31 (Streamlit); cosmetic today.
2. This is a smoke-level bring-up only; full functional UI acceptance is deferred to UI-02.
3. Browser E2E remains slow (~30 s/test) — time-budget consideration, not a defect.

## 11. Final Verdict

**PASS** — the application starts and serves a working Streamlit UI in a real browser against an isolated DB, with authentication, dashboard, and 8 navigation entry points rendering without critical errors. Production data and repository source were not modified.

**End of report.**