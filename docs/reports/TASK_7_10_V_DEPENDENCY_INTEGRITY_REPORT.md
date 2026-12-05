# TASK 7.10.V — Dependency Integrity & Full Unit Test Validation

- **Project:** AI-ISO27001
- **Branch:** `feature/milestone-7-10`
- **HEAD (verified):** `66c94f8d1721abc62bd17c7ed06cdea723ffe7ad`
- **Milestone:** 7.10
- **Git commits:** none (prohibited without explicit user approval)
- **Verdict:** **PASS** (7.10.V + 7.10.V-F closure)
- **SHA-256 manifest:** `docs/reports/TASK_7_10_V_SHA256_MANIFEST.txt`

---

## 1. Executive Summary

The reported `ModuleNotFoundError: No module named 'httpx'` was **not** a project
defect and **not** a Milestone 7.10 defect. It was caused by running the suite with
the **system Python 3.14** interpreter, which lacks the project dependencies. The
project's canonical, reproducible environment is the in-repo `.venv` (Python 3.13.14),
which has `httpx 0.28.1` and all other dependencies installed and consistent
(`pip check` → no broken requirements).

Running the full `tests/unit` suite in the correct environment exposed **7 real,
time-dependent (flaky) failures** in `tests/unit/governance/test_isms_governance_service.py`.
Root cause: the tests used the **local** `date.today()` for the measurement period,
while the service validates `measured_at` against **UTC** `_now()`. Around local
midnight (local date ahead of UTC date) the period check fails. This is a test bug,
not a product bug; the service's UTC contract is correct and was left unchanged.

After making the measurement window timezone-independent, the full unit suite is green:
**2056 passed, 17 skipped, 0 failed** (317.66 s). All Milestone 7.10 governance
facade/services/UI artifacts compile and import cleanly.

---

## 2. Stage A — Dependency Audit

| Manifest | Present | `httpx` declared |
|----------|---------|------------------|
| `pyproject.toml` | yes | yes (`httpx>=0.27.0`, L29) |
| `requirements.txt` | yes | yes (`httpx>=0.27.0`, L28) |
| `requirements-dev.txt` | yes | yes (via `-r requirements.txt`) |
| lock (`uv.lock`/`poetry.lock`/`Pipfile`) | no | n/a |

- `requires-python = ">=3.11"`; README recommends **Python 3.12/3.13**.
- `requirements-dev.txt` → `-r requirements.txt` + pytest/pytest-cov/ruff/mypy.
- No separate test/prod requirements files; no lock file.

**Installed environments**

| Interpreter | Version | `httpx` | `pytest` |
|-------------|---------|---------|----------|
| `.venv` (project) | 3.13.14 | 0.28.1 | 9.2.0 |
| system | 3.14.0 | **missing** | 9.2.0 |

`.venv` `pip check` → **No broken requirements found** (80 packages).

---

## 3. Stage B — Diagnosis (4 hypotheses)

| # | Hypothesis | Verdict |
|---|------------|---------|
| 1 | Missing dependency in manifests | **Rejected** — `httpx` declared in both `pyproject.toml` and `requirements.txt`. |
| 2 | Incomplete install in current environment | **CONFIRMED** — the failing run used system Python 3.14, which has no project deps. |
| 3 | Optional/dev/test dependency misconfig | **Rejected** — `httpx` is a core dependency, not optional. |
| 4 | Version incompatibility with Python 3.14 | **Rejected as cause** — 3.14 is outside the documented 3.12/3.13 support range; the venv (3.13) is complete. |

**Conclusion:** cause **#2** — wrong interpreter. The reproducible fix is to use the
documented `.venv` (Python 3.13), per README §"Create and activate Python 3.13 virtual
environment" + `pip install -r requirements.txt -r requirements-dev.txt`.

---

## 4. Stage C — Fix

### C.1 Environment (no code change)
No manifest change required. The reproducible install path is the documented venv:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

### C.2 Flaky governance tests (test-side fix)
File: `tests/unit/governance/test_isms_governance_service.py`

The service (`isms_governance_service.py:511-515`) defaults `measured_at` to `_now()`
(UTC) and rejects a timestamp outside `[period_start, period_end]`. The tests passed
`period_start=date.today()` (local). When the local date is ahead of the UTC date
(local past midnight, positive UTC offset), the check fails.

Fix: introduced a fixed, timezone-independent window and used it in all 7
`record_measurement` calls:

```python
from datetime import UTC, date, datetime, timedelta
...
_PERIOD_START = date(2026, 1, 1)
_PERIOD_END = date(2026, 12, 31)
_MEASURED_AT = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
...
period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
```

Product code was **not** modified (the UTC contract is intentional and correct).

---

## 5. Stage D — Validation

| Check | Result |
|-------|--------|
| `tests/unit` collection (venv) | 2073 tests collected, 0 errors |
| `tests/unit/governance` | 32 passed |
| `tests/unit/governance/test_governance_facade.py` | 3 passed |
| **Full `tests/unit` (venv, after fix)** | **2056 passed, 17 skipped, 0 failed** (317.66 s) |
| `pip check` (venv) | No broken requirements |

Before the fix the full run was `7 failed, 2049 passed, 17 skipped`; all 7 were the
timezone-dependent governance tests now fixed.

Note: a `PermissionError [WinError 5]` on `pytest-current` tmpdir cleanup can appear at
session teardown on this Windows host; it is a teardown-only artifact and does not affect
results. Using an explicit `--basetemp` avoids it.

---

## 6. Stage E — Milestone 7.10 Integrity

| Artifact | Compile | Import |
|----------|---------|--------|
| `services/isms_governance_service.py` | OK | OK |
| `services/governance_facade.py` | OK | OK (`GovernanceServiceFacade`, `governance_services`, `get_governance_services`) |
| `services/governance_dashboard_service.py` | OK | OK |
| `services/corrective_action_service.py` | OK | OK |
| `services/internal_audit_service.py` | OK | OK |
| `services/management_review_service.py` | OK | OK |
| `ui/isms_governance.py` | OK | OK |
| `ui/isms_governance_extended.py` | OK | OK |
| `ui/navigation.py` | OK | 15 main pages |

No architectural regression detected in governance services or UI.

---

## 7. Stage F — Git & Final State

- Branch `feature/milestone-7-10`, HEAD `66c94f8…` (unchanged).
- No commits made.
- Only source change: `tests/unit/governance/test_isms_governance_service.py`
  (timezone-independent measurement window).
- Pre-existing ruff `I001` at `test_isms_governance_service.py:245` (function-local
  import block) is unrelated to this task and was left untouched.

**Verdict: PASS** — dependencies are reproducible via the documented venv; full unit
suite is green; Milestone 7.10 governance facade/services/UI are intact.

---

## 8. TASK 7.10.V-F — Final Validation & Audit Evidence Closure

### 8.1 Environment
- Activated project `.venv` (Python **3.13.14**); all commands run with `.venv\Scripts\python.exe`.
- `pyproject.toml` `pythonpath=["src"]` applied automatically by pytest.

### 8.2 Full project test suite
Command: `.venv\Scripts\python.exe -m pytest -q` (entire project: unit + integration).

| Metric | Value |
|--------|-------|
| Passed | **2577** |
| Skipped | 23 |
| Failed | **0** |
| Errors | **0** |
| Duration | 999.65 s (0:16:39) |

(For reference, the prior `tests/unit`-only run was 2056 passed / 17 skipped / 0 failed.)

### 8.3 Failure classification
No failures. The 7 previously observed failures were **flaky tests** (timezone-dependent,
local `date.today()` vs UTC `_now()`), already fixed in 7.10.V. No new regressions, no
infrastructure problems, no existing errors remained. No production code was changed to
force a green result.

### 8.4 Git status — before vs after
| Snapshot | `git status --short` | `-uall` | tracked (non-`??`) | HEAD |
|----------|----------------------|---------|---------------------|------|
| Before | 187 | 1467 | 151 | `66c94f8…` |
| After  | 187 | 1469 | 151 | `66c94f8…` |

- Branch `feature/milestone-7-10`; HEAD unchanged (`66c94f8d1721abc62bd17c7ed06cdea723ffe7ad`).
- Delta in `-uall` (+2) = the two new report artifacts (this report + Appendix A).
- No `git add` / `reset` / `clean` / checkout / commit / push performed.

### 8.5 Changes introduced specifically by TASK 7.10.V
1. `tests/unit/governance/test_isms_governance_service.py` — replaced local
   `date.today()` measurement periods with a fixed UTC window
   (`_PERIOD_START`/`_PERIOD_END`/`_MEASURED_AT`) in all 7 `record_measurement` calls;
   added `UTC`/`datetime` imports. (Product code untouched.)
2. `docs/reports/TASK_7_10_V_DEPENDENCY_INTEGRITY_REPORT.md` — this report.
3. `docs/reports/TASK_7_10_V_APPENDIX_A_test_isms_governance_service.md` — full test text.
4. `docs/reports/TASK_7_10_V_SHA256_MANIFEST.txt` — SHA-256 manifest.

### 8.6 Audit artifacts inventory
| Artifact | Path |
|----------|------|
| Main report | `docs/reports/TASK_7_10_V_DEPENDENCY_INTEGRITY_REPORT.md` |
| Appendix A (full test text, 334 lines) | `docs/reports/TASK_7_10_V_APPENDIX_A_test_isms_governance_service.md` |
| SHA-256 manifest | `docs/reports/TASK_7_10_V_SHA256_MANIFEST.txt` |
| Fixed test source | `tests/unit/governance/test_isms_governance_service.py` |

SHA-256 values are recorded in `TASK_7_10_V_SHA256_MANIFEST.txt`.

### 8.7 Final verdict
**PASS** — all acceptance criteria met: reproducible dependency install (documented venv),
full project suite green (2577 passed / 23 skipped / 0 failed), Milestone 7.10 governance
facade/services/UI intact, no production code altered, no git mutations, full audit
evidence captured with SHA-256.