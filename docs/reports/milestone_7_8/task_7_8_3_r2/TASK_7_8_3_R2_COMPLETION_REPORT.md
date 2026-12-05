# TASK 7.8.3-R2 — Final Test Collection Reconciliation

Task: 7.8.3-R2 Final Test Collection Reconciliation
Type: READ-ONLY AUDIT
Branch: `feature/document-ingestion`
Depends on: TASK 7.8.3-R1
Final status: **VERIFIED**

## 1. Executive summary

The apparent four-test difference between collect-only (2030 collected) and the
full regression (2026 completed outcomes) is fully explained by direct evidence.

Four test modules are skipped at module import time because Streamlit is not
installed. Such modules contribute **one skipped outcome** to a run but **zero
collected items** to a collect-only inventory. Pytest's own collect header states
this explicitly:

```
collecting ... collected 2030 items / 19 errors / 4 skipped
```

Accounting identity (both sides equal 2034):

```
2030 collected items + 4 module-level skips = 2034
2026 outcomes (1996 passed + 22 skipped + 8 failed) + 8 setup errors = 2034
```

No test was deselected, lost, renamed or double-counted. The 27 errors remain
19 collection errors plus 8 setup errors. No UI behaviour is claimed as verified.

## 2. Exact source evidence inspected

| Evidence | Path | Status |
|----------|------|--------|
| A1 collect-only | `docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A1_collect_only.txt` | AVAILABLE |
| B4 full regression | `docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B4_TASK_7_8_3_full_regression.txt` | AVAILABLE |
| New unit test collection | `docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A2_new_tests_collect.txt` | AVAILABLE |
| Verbose collect (this audit) | `docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C1_collect_verbose.txt` | AVAILABLE |
| Module-skip run (this audit) | `docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C2_module_level_skips.txt` | AVAILABLE |

A1 and B4 were read only; their SHA-256 values are unchanged and recorded in
`appendices/A5_RAW_EVIDENCE_REFERENCES.txt`.

## 3. Test counts and arithmetic

| Quantity | Value |
|----------|------:|
| A1 collected items | 2030 |
| A1 collection errors | 19 |
| A1 module-level skips (not items) | 4 |
| B4 passed | 1996 |
| B4 skipped | 22 |
| B4 failed | 8 |
| B4 errors | 27 |
| B4 outcomes (P+S+F) | 2026 |
| A1 collected − B4 outcomes | 4 |

Split of A1 collected items:

```
2030 = 1996 passed + 18 in-test skipped + 8 failed + 8 setup-error tests
```

Split of B4 skipped and errors:

```
22 skipped = 18 in-test skipped + 4 module-level skips
27 errors  = 19 collection errors + 8 setup errors
```

## 4. Node ID comparison results

- A1 contains 2030 collected node IDs and 19 file-level error entries.
- B4 contains 8 failed node IDs and 27 error IDs (19 file-level + 8 node-level).
- B4 passed and skipped node IDs are **NOT AVAILABLE** (quiet mode; dots are not identifiers).
- All 8 B4 failed IDs are present in A1 (8/8).
- All 8 B4 node-level error IDs are present in A1 (8/8).
- All 19 B4 file-level error entries are identical to the A1 error entries (19/19).
- The same selection and options were used; deselected = 0.
- Parameterization: `tests/unit/ui/test_context_isolation.py` has 9 functions,
  one parametrized ×3 → 11 collected cases. No other new parameterization.

Full lists are in `appendices/A1_COLLECTED_NODE_IDS.txt`,
`appendices/A2_FULL_REGRESSION_NODE_IDS.txt` and
`appendices/A3_NODE_ID_COMPARISON.txt`.

## 5. Explanation of every discrepancy

| # | Module | A1 nodes | B4 outcome | Classification |
|---|--------|---------:|------------|----------------|
| 1 | `tests/integration/ui/test_compliance_workspace.py` | 0 | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |
| 2 | `tests/integration/ui/test_create_project_ui.py` | 0 | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |
| 3 | `tests/integration/ui/test_navigation_ui.py` | 0 | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |
| 4 | `tests/integration/ui/test_project_switch_isolation_apptest.py` | 0 | 1 skipped | `EXPLAINED — COLLECTION ACCOUNTING` |

All four call `pytest.importorskip("streamlit", …)` at module level. Running only
these four files yields `4 skipped in 0.05s`
(`appendices/C2_module_level_skips.txt`). No case is `UNRESOLVED`.

## 6. Reconciliation of the 19 collection errors and 8 execution errors

| Category | Count | Identity |
|----------|------:|----------|
| Collection errors (file-level) | 19 | identical to A1 error entries |
| Setup/runtime errors (node-level) | 8 | browser tests, all collected in A1 |
| Total | 27 | matches B4 summary |

Causes are unchanged from TASK 7.8.3-R1: 22 missing required dependencies
(`httpx` / `streamlit`) and 5 missing repository artifacts
(`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`,
`harness.py`). Nothing is reclassified as an implementation regression.

## 7. Remaining limitations

- B4 passed/skipped node IDs are not recoverable from quiet output. This does not
  affect the four-test explanation.
- The 18 non-module-level skipped outcomes are inferred (22 − 4); their IDs are
  NOT AVAILABLE.
- No full regression rerun was performed (not required; existing evidence was sufficient).
- Git provenance remains NOT VERIFIED: no pre-task baseline commit exists.
- UI runtime behaviour is not verified by this task; no AppTest or browser E2E was executed.

## 8. Final audit conclusion

**VERIFIED** — the four-test discrepancy is fully explained by direct evidence:
four module-level skipped modules account for exactly the difference, and the
2034/2034 accounting identity leaves no unaccounted test.

## 9. Artifact inventory and SHA-256

| Artifact | SHA-256 |
|----------|---------|
| `appendices/A1_COLLECTED_NODE_IDS.txt` | `A1398799D2C1933183B1980FF63D297E274C55C152DD269426155F659EE9D0E2` |
| `appendices/A2_FULL_REGRESSION_NODE_IDS.txt` | `F3B9923AEFF77EB40251B1EE822E79B8E1E1F6CE4FD6B188ABCE32F46970A675` |
| `appendices/A3_NODE_ID_COMPARISON.txt` | `443DD5AF53552FE6B0CFE10AFDA399DA66DF941DE5E2AE85CB500B315F2EC828` |
| `appendices/A4_DISCREPANCY_ANALYSIS.md` | `D042DD5AA3E39786688D7ABE704D9FCCD43678776F03E3AC83A3E15AD5843CF4` |
| `appendices/A5_RAW_EVIDENCE_REFERENCES.txt` | `F6F10DE803FB23F91BA7EBA6B6115E965F40A9A2283E7EB69D19ADA89F9FA2EC` |
| `appendices/B1_git_status_before.txt` | `9F40BAF154A99930DBA5D4E40BC9BB3DEFF80E8CEAA1EE954D446F581362E1AF` |
| `appendices/B2_git_diffstat_before.txt` | `1ABBC408B84C00476F240E3244A80C001C21885C580DC8686DAFD574BD86577A` |
| `appendices/B3_untracked_before.txt` | `DE8F4E4479BA83796C4D56DBA5F3E944567ADD6B120A55C43F47151A6068F86A` |
| `appendices/B5_git_status_after.txt` | `9F40BAF154A99930DBA5D4E40BC9BB3DEFF80E8CEAA1EE954D446F581362E1AF` |
| `appendices/B6_git_diffstat_after.txt` | `1ABBC408B84C00476F240E3244A80C001C21885C580DC8686DAFD574BD86577A` |
| `appendices/B7_untracked_after.txt` | `3EB02DCA716AC2A786BD56788B3D6D6407293700C1B5A7FAA4E4199C70130F8A` |
| `appendices/C1_collect_verbose.txt` | `13244425E118DC78D49792EDFF71E8F650EF392044EC398513691805C39EB41C` |
| `appendices/C2_module_level_skips.txt` | `E8AE622A68864C70B0E3B5ECD27DD5F1DB5C1EA8201F3AA82A83843E5FE43526` |
| `TASK_7_8_3_R2_COMPLETION_REPORT.md` | excluded (self-referential) |
| `SHA256_MANIFEST.txt` | excluded (self) |

The authoritative hash list is `SHA256_MANIFEST.txt`, verified against the generated files (0 mismatches).

## 10. Git state

| Item | Before | After |
|------|--------|-------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `status --short` lines | 229 | 229 |
| Untracked | 1242 | 1267 |
| Diffstat | 40 files, +7314/−3812 | 40 files, +7314/−3812 |

The +25 untracked are this audit's directory and files. No commit, push, branch
switch, reset, clean, checkout, restore or stash. Git provenance: **NOT VERIFIED**.