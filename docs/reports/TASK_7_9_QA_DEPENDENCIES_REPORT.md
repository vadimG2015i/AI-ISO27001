# TASK 7.9-QA-DEPENDENCIES — Test Environment Dependencies & Full Regression Report

**Project:** AI-ISO27001
**Branch:** `feature/document-ingestion`
**HEAD:** `66c94f8d1721abc62bd17c7ed06cdea723ffe7ad`
**Date:** 2026-12-04
**Commit / push:** Not performed (prohibited)

---

## 1. Initial state

- Targeted Milestone 7.9 tests: `65 passed in 7.06s`.
- Full `python -m pytest -q` (as reported): 15 collection errors, 4 skipped; missing `streamlit` (9 integration/UI modules) and `httpx` (6 unit modules).
- **Root cause identified:** the failing full run used the **global interpreter `C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe` (Python 3.14.0)**, which does not have the project dependencies. The project `.venv` (Python 3.13.14) already contains all required packages. No dependency was actually missing from the project environment.

## 2. Manifests / lock files discovered

| File | Notes |
|---|---|
| `pyproject.toml` | `requires-python = ">=3.11"`; deps incl. `streamlit>=1.39.0`, `httpx>=0.27.0`, `openai>=1.66.0`, `sqlalchemy>=2.0.30`, `pydantic>=2.7.0`; dev extras `pytest>=8.2.0`, `ruff>=0.4.0`, `mypy>=1.10.0`; `[tool.pytest.ini_options] pythonpath=["src"]` |
| `requirements.txt` | lower-bound pins (streamlit, sqlalchemy, httpx, openai, pandas, plotly, …) |
| `requirements-dev.txt` | `-r requirements.txt` + pytest, pytest-cov, ruff, mypy |
| lock files | **none** (no poetry/pipenv/requirements lock) |
| `.python-version` | absent |

Project constraint `requires-python >=3.11` confirms **Python 3.13 is supported**; Python 3.14 is not required and was not used.

## 3. Python & virtual environment

| Item | Value |
|---|---|
| Active venv | `C:\projects\backup\0312\AI-ISO27001\.venv` |
| Venv interpreter | `.venv\Scripts\python.exe` → **Python 3.13.14** |
| Global interpreter (NOT used) | `...\Python314\python.exe` → Python 3.14.0 |
| `VIRTUAL_ENV` env var | empty (venv invoked explicitly by path) |

## 4. Installed dependencies (already present in `.venv`; versions)

`streamlit==1.67.0`, `httpx==0.28.1`, `openai==3.46.0`, `SQLAlchemy==2.1.8`, `pydantic==2.14.3`, `pandas==3.1.1`, `plotly==7.1.0`, `pytest==9.2.0`, `ruff==0.17.4` (80 packages total per `pip freeze`). All satisfy the manifest lower bounds.

**No installation was performed** — Stage 2 required no action because the project `.venv` already satisfied every manifest requirement. No global `pip`, no version changes.

## 5. Commands and exit codes

| # | Command | Result | Exit |
|---|---|---|---|
| 1 | `.venv\Scripts\python.exe --version` | Python 3.13.14 | 0 |
| 2 | import check streamlit/httpx/openai/… | all OK | 0 |
| 3 | `.venv\Scripts\python.exe -m pytest tests/unit/governance tests/unit/test_migrations.py tests/unit/ui/test_navigation_targets.py tests/unit/test_security.py tests/unit/test_audit_logger_traceability.py -q` | **65 passed in 5.84s** | 0 |
| 4 | `.venv\Scripts\python.exe -m pytest -q` (first attempt, default basetemp) | 100% reached; teardown `PermissionError` on `pytest-current`; no test failures | non-zero (teardown only) |
| 5 | `.venv\Scripts\python.exe -m pytest -q --basetemp=<fresh> --junitxml=<file>` | **2520 passed, 23 skipped, 1 warning in 998.91s** | 0 |

The first full attempt's non-zero exit was a **pytest teardown artifact**: `PermissionError [WinError 5] Access is denied: ...\pytest-of-home\pytest-current` while cleaning a stale temp symlink. It is not a test failure. Re-running with a fresh `--basetemp` resolved it and produced a clean exit 0.

## 6. Test results

### Targeted (Milestone 7.9)
- **65 passed**, 0 failed, 0 errors, exit 0.

### Full regression (`.venv`, fresh basetemp, JUnit XML)
- **tests=2543, failures=0, errors=0, skipped=23** (JUnit XML).
- Console: **2520 passed, 23 skipped, 1 warning in 998.91s (0:16:38)**, exit 0.
- Collection: **no collection errors** (all modules imported; streamlit/httpx present).

### Remaining errors
- **None.** No test failures, no collection errors, no import errors. The only anomaly (first-attempt teardown `PermissionError`) is an environment/temp-symlink artifact, not a code/test defect, and does not recur with a fresh `--basetemp`.

## 7. Environment files changed

- **None.** No packages installed/updated; no manifest/lock/config edited; no `.venv` changes.

## 8. Confirmation of non-modification

- **Source/tests/migrations:** not modified by this task. `git status` shows only the pre-existing 7.9-integration modifications (from the earlier task); this QA task added no source/test/migration change.
- **Databases:** not touched. Tests use in-memory SQLite; the full run used a temp `--basetemp` under `%TEMP%\kilo`. No new `.db`/`.sqlite` files appear in `git status` (the 17 pre-existing DB files are tracked/untouched).
- **Git:** no commit/push/reset/checkout/clean; HEAD unchanged at `66c94f8`.

## 9. Readiness conclusion

**The full regression suite is READY and GREEN.** With the correct project interpreter (`.venv` Python 3.13.14), collection succeeds and the entire suite passes: **2520 passed / 23 skipped / 0 failed / 0 errors**. The reported "missing streamlit/httpx" was a wrong-interpreter (global Python 3.14) artifact, not a project dependency gap.

## 10. Artifact inventory

| Path | Bytes | SHA-256 |
|---|---:|---|
| `docs/reports/TASK_7_9_QA_DEPENDENCIES_REPORT.md` | (this file) | see companion `.sha256` |
| `%TEMP%\kilo\full_pytest_79b.log` | 3700 | `21b8aab6be0d809279be292b49fddcbf1e3ad9828c13b370d7ab412c68e4350b` |
| `%TEMP%\kilo\full_pytest_79.xml` | 347167 | `c7df41f422245727679e8e9d4aae5f151138f2288efbe22a85e0605e268f4745` |

Companion digest file: `docs/reports/TASK_7_9_QA_DEPENDENCIES_REPORT.sha256` (report + log + xml digests). Large logs are kept as the separate artifacts above rather than inlined.