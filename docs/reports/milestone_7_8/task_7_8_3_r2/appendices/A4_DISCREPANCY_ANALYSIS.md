# A4 — Discrepancy Analysis

## 1. The arithmetic

| Quantity | Value | Source |
|----------|------:|--------|
| A1 collected items | 2030 | A1 summary line |
| A1 collection errors | 19 | A1 summary line |
| A1 module-level skips (not items) | 4 | A1 collect header: `collected 2030 items / 19 errors / 4 skipped` |
| B4 passed | 1996 | B4 summary |
| B4 skipped | 22 | B4 summary |
| B4 failed | 8 | B4 summary |
| B4 errors | 27 | B4 summary |
| B4 outcomes (P+S+F) | 2026 | 1996 + 22 + 8 |
| A1 collected − B4 outcomes | 4 | 2030 − 2026 |

The four-test difference is **not** a missing or deselected test. It is the four
modules that are skipped at module import time and therefore never become
collected items.

## 2. Accounting identity (directly verified)

A1 collected items split by B4 outcome:

```
2030 collected = 1996 passed + 18 in-test skipped + 8 failed + 8 setup-error tests
```

- 1996 passed and 8 failed are B4 outcomes whose IDs are all present in A1.
- 8 setup-error tests are the browser tests: collected in A1, errored at setup in B4.
- 18 in-test skipped = 22 B4 skipped − 4 module-level skips (inference; IDs NOT AVAILABLE).

B4 skipped split:

```
22 skipped = 18 in-test skipped + 4 module-level skips
```

B4 errors split:

```
27 errors = 19 collection errors (file-level) + 8 setup errors (node-level)
```

Total accounted:

```
2030 collected + 4 module-level skips = 2034
2026 outcomes + 8 setup errors = 2034
```

Both sides equal 2034, so no test is unaccounted for.

## 3. The four cases

| # | Module | Collected in A1 | Outcome in B4 | Classification |
|---|--------|-----------------|---------------|----------------|
| 1 | `tests/integration/ui/test_compliance_workspace.py` | 0 node IDs | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |
| 2 | `tests/integration/ui/test_create_project_ui.py` | 0 node IDs | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |
| 3 | `tests/integration/ui/test_navigation_ui.py` | 0 node IDs | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |
| 4 | `tests/integration/ui/test_project_switch_isolation_apptest.py` | 0 node IDs | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |

Cause for all four: module-level `pytest.importorskip("streamlit", …)` executes
while the module is imported. Streamlit is not installed, so the module raises
`Skipped` before any test function is registered. Pytest reports the module as
one skipped item in a run, but it contributes zero items to the collect-only
item count.

Direct evidence: `appendices/C2_module_level_skips.txt` contains `4 skipped in 0.05s`
when only these four files are run.

No case is `UNRESOLVED`. No case required a different selection, parameterization
or reporting explanation.

## 4. Verification of the 27-error classification

| Category | Count | Identity |
|----------|------:|----------|
| Collection errors (file-level) | 19 | identical to A1 error entries |
| Setup/runtime errors (node-level) | 8 | browser tests, all present in A1 |
| Total | 27 | matches B4 summary |

Causes are unchanged from TASK 7.8.3-R1: 22 missing required dependencies
(`httpx` / `streamlit`) and 5 missing repository artifacts
(`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`,
`harness.py`). No error is reclassified as an implementation regression.

## 5. Facts, inferences, unresolved

Directly verified facts:

- A1 has 2030 collected node IDs and 19 file-level error entries.
- A1's collect header reports 4 module-level skips.
- B4 reports 1996 passed, 22 skipped, 8 failed, 27 errors.
- All 8 failed IDs and all 8 node-level error IDs are present in A1.
- All 19 file-level error entries are identical between A1 and B4.
- The four named modules have zero collected node IDs in A1 and produce 4 skipped when run.

Inferences:

- The 18 non-module-level skipped outcomes (22 − 4). Their node IDs are not
  recoverable from quiet output.

Unresolved:

- Passed and skipped node IDs from B4 (quiet mode). Not required to explain the
  four-test difference; would require a non-quiet rerun, which was not performed.