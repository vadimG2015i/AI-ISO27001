# TASK 7.8.3-R1 — Audit Evidence Reconciliation Report

Task: 7.8.3-R1 Audit Evidence Reconciliation
Parent: TASK 7.8.3 — Context Isolation
Workstream: B — Context Isolation
Task type: Read-only audit and evidence reconciliation
Branch: `feature/document-ingestion`
Implementation changes: NONE
Test changes: NONE
Git commits/pushes: NONE
Final status: **VERIFIED WITH LIMITATIONS**

## 1. Objective and outcome

Independently reconcile the verification evidence of TASK 7.8.2, TASK 7.8.2-R1
and TASK 7.8.3 from raw outputs, without accepting prior classifications.

Outcome:

- All 8 failures are proven to share one root cause: `httpx` is not installed,
  while `httpx>=0.27.0` is a declared **required** dependency in `pyproject.toml`.
- All 27 errors are individually explained: 22 missing-dependency, 5 missing
  repository artifact.
- Test-count differences are fully reconciled (+11 collected, +12 outcomes).
- TASK 7.8.3 introduced **no production change** (byte-identical to R1).
- The AppTest was **not executed**; real application flow is NOT VERIFIED.
- Git provenance is NOT VERIFIED (no pre-task baseline commit).

TASK 7.8.3 can be accepted as **VERIFIED WITH LIMITATIONS**.

## 2. Scope compliance

No production source, test, configuration, dependency, migration or database file
was modified. No dependency was installed. No Git branch/commit/push/reset/
clean/checkout/restore/stash was performed. Existing reports, appendices and raw
outputs were not overwritten; historical outputs were copied read-only into this
task's `appendices/` under new `B*` names. New files were created only in
`docs/reports/milestone_7_8/task_7_8_3_r1/`.

Read-only commands used: `pytest --collect-only`, `pytest` on existing raw
artifacts (no re-run of the full suite), `git status/log/diff`, hashing, file
reads. The full suite was **not** re-run.

## 3. Evidence inventory

| # | Evidence | Location | Status |
|---|----------|----------|--------|
| 1 | TASK 7.8.2 completion report | `docs/reports/milestone_7_8/TASK_7_8_2_COMPLETION_REPORT.md` | AVAILABLE |
| 2 | TASK 7.8.2-R1 completion report | `.../task_7_8_2_r1/TASK_7_8_2_R1_COMPLETION_REPORT.md` | AVAILABLE |
| 3 | TASK 7.8.2 raw full regression | `.../TASK_7_8_2_COMPLETE_AUDIT_BUNDLE.md` (l.1509–1544) | AVAILABLE |
| 4 | TASK 7.8.2-R1 raw full regression | `.../task_7_8_2_r1/appendices/C2_full_regression.txt` | AVAILABLE |
| 5 | TASK 7.8.2-R1 failure details | `.../task_7_8_2_r1/appendices/C3_failure_details.txt` | AVAILABLE |
| 6 | TASK 7.8.2-R1 collect-only | `.../task_7_8_2_r1/appendices/C4_collect_only.txt` | AVAILABLE |
| 7 | TASK 7.8.3 completion report | `.../task_7_8_3/TASK_7_8_3_COMPLETION_REPORT.md` | AVAILABLE |
| 8 | TASK 7.8.3 source appendix | `.../task_7_8_3/TASK_7_8_3_SOURCE_APPENDIX.md` | AVAILABLE |
| 9 | TASK 7.8.3 test appendix | `.../task_7_8_3/TASK_7_8_3_TEST_APPENDIX.md` | AVAILABLE |
| 10 | TASK 7.8.3 verification appendix | `.../task_7_8_3/TASK_7_8_3_VERIFICATION_APPENDIX.md` | AVAILABLE |
| 11 | TASK 7.8.3 raw full regression (C1) | `.../task_7_8_3/appendices/C1_full_regression.txt` | AVAILABLE |
| 12 | TASK 7.8.3 targeted (C2) | `.../task_7_8_3/appendices/C2_targeted.txt` | AVAILABLE |
| 13 | TASK 7.8.3 AppTest (C3) | `.../task_7_8_3/appendices/C3_apptest.txt` | AVAILABLE |
| 14 | SHA-256 manifests | both task directories | AVAILABLE |
| 15 | Current test sources | `tests/unit/ui/test_context_isolation.py`, `tests/integration/ui/test_project_switch_isolation_apptest.py` | AVAILABLE |
| 16 | Production sources (actual paths) | `ui/context.py`, `ui/navigation.py`, `ui/auth.py`, `ui/runtime.py` | AVAILABLE — brief's `src/iso_assistant/ui/...` does not exist |
| 17 | TASK 7.8.2 raw per-test tracebacks | only summary in bundle; full tracebacks NOT AVAILABLE for 7.8.2 | PARTIAL |
| 18 | Pre-task Git baseline commit | none | NOT AVAILABLE |

Path correction: the brief lists `src/iso_assistant/ui/context.py` etc. The
actual package is top-level `ui/`. Recorded exact paths: `ui/context.py`,
`ui/navigation.py`, `ui/auth.py`, `ui/runtime.py`.

## 4. Investigation A — the 8 failures

Raw evidence: `appendices/B2_TASK_7_8_2_R1_failure_details.txt` (full tracebacks)
and `appendices/B4_TASK_7_8_3_full_regression.txt` (identical FAILED IDs).
TASK 7.8.2 bundle lines 1509–1544 list the same 8 IDs.

| # | Test ID | Historical result (7.8.2 / R1 / 7.8.3) | Exception / assertion | Root cause | Dependency | 7.8.3 attribution | Status | Evidence |
|---|---------|----------------------------------------|-----------------------|------------|------------|-------------------|--------|----------|
| 1 | `tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed` | F / F / F | `ModuleNotFoundError: No module named 'httpx'` at `ollama_adapter.py:18` via `composition.py:203` | module import of `httpx` before provider selection | `httpx` (required, `>=0.27.0`) | DISPROVEN — no UI/context code on path | VERIFIED | B2 l.3–10; B4 FAILED list |
| 2 | `…::test_unsupported_provider_fails_closed` | F / F / F | same | same | same | DISPROVEN | VERIFIED | B2 l.11–18 |
| 3 | `…::test_ollama_provider_builds_analyzer` | F / F / F | same | same | same | DISPROVEN | VERIFIED | B2 l.19–27 |
| 4 | `…::test_ollama_requires_base_url` | F / F / F | same | same | same | DISPROVEN | VERIFIED | B2 l.28–35 |
| 5 | `…::test_ollama_requires_model` | F / F / F | same | same | same | DISPROVEN | VERIFIED | B2 l.36–43 |
| 6 | `…::test_invalid_provider_value_fails_closed` | F / F / F | same | same | same | DISPROVEN | VERIFIED | B2 l.44–51 |
| 7 | `tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret` | F / F / F | `ModuleNotFoundError` at `ai/ollama_provider.py:16` via `ai/client.py:159` | module import of `httpx` during provider resolution | `httpx` | DISPROVEN | VERIFIED | B2 l.52–62 |
| 8 | `tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network` | F / F / F | `ImportError: import error in iso_assistant.llm.ollama_adapter: No module named 'httpx'` (monkeypatch `derive_importpath`) | monkeypatch target import pulls `httpx` | `httpx` | DISPROVEN | VERIFIED | B2 l.63–79 |

All 8 are reproducible from the captured tracebacks; the failing line is always
`import httpx` in production modules, never a UI/context assertion. No failure
is an application defect in the audited scope.

Root-cause category (separate from status): **missing required dependency**
(`httpx` declared in `pyproject.toml` dependencies, absent from the interpreter).

## 5. Investigation B — the 27 errors

Raw evidence: `appendices/B4_TASK_7_8_3_full_regression.txt` (ERRORS section) and
`appendices/A1_collect_only.txt` (19 collection errors).

| # | Node ID | First exception | Origin | Root-cause category | 7.8.3 attribution | Status |
|---|---------|-----------------|--------|---------------------|-------------------|--------|
| 1 | `tests/unit/llm/test_ollama_adapter.py` | `ModuleNotFoundError: No module named 'httpx'` | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 2 | `tests/unit/test_ai_provider_selection.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 3 | `tests/unit/test_config.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 4 | `tests/unit/test_e2e08_cleanup_helpers.py` | `ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'` | test module import | missing repository artifact | DISPROVEN | VERIFIED |
| 5 | `tests/unit/test_e2e08_runtime_context.py` | same | test module import | missing repository artifact | DISPROVEN | VERIFIED |
| 6 | `tests/unit/test_e2e08_smoke.py` | same | test module import | missing repository artifact | DISPROVEN | VERIFIED |
| 7 | `tests/unit/test_e2e_harness_integrity.py` | `ModuleNotFoundError: No module named 'sqlite_evidence'` | test module import | missing repository artifact | DISPROVEN | VERIFIED |
| 8 | `tests/unit/test_ollama_provider.py` | `ModuleNotFoundError: No module named 'httpx'` | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 9 | `tests/unit/test_task_05_4_ai_integrity.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 10 | `tests/unit/test_workflow_correlation.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 11 | `tests/integration/test_assessment_reports_ui.py` | `ModuleNotFoundError: No module named 'streamlit'` | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 12 | `tests/integration/test_backup_restore_ui.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 13 | `tests/integration/test_data_integrity_ui.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 14 | `tests/integration/test_findings_review_ui.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 15 | `tests/integration/test_risk_register_ui.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 16 | `tests/integration/test_task_05_6a_streamlit_shell.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 17 | `tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py` | `FileNotFoundError: … \docs\reports\evidence_05_6b_e2e_stabilization\harness.py` | test module import | missing repository artifact | DISPROVEN | VERIFIED |
| 18 | `tests/integration/test_task_05_6b_evidence_ui.py` | `ModuleNotFoundError: No module named 'streamlit'` | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 19 | `tests/integration/test_ui_rbac.py` | same | test module import | missing required dependency | DISPROVEN | VERIFIED |
| 20 | `tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey` | `RuntimeError: Streamlit exited early … No module named streamlit` | browser fixture | missing required dependency | DISPROVEN | VERIFIED |
| 21 | `…::test_auditor_cannot_access_admin_controls` | same | browser fixture | missing required dependency | DISPROVEN | VERIFIED |
| 22 | `tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules` | same | browser fixture | missing required dependency | DISPROVEN | VERIFIED |
| 23 | `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey` | same | browser fixture | missing required dependency | DISPROVEN | VERIFIED |
| 24 | `…::test_persisted_document_browser_journey` | same | browser fixture | missing required dependency | DISPROVEN | VERIFIED |
| 25 | `…::test_document_workspace_browser_journey` | same | browser fixture | missing required dependency | DISPROVEN | VERIFIED |
| 26 | `…::test_document_workspace_read_only_browser_scenario` | same | browser fixture | missing required dependency | DISPROVEN | VERIFIED |
| 27 | `…::test_rbac_and_negative_browser_scenarios` | same | browser fixture | missing required dependency | DISPROVEN | VERIFIED |

Dependency declaration check: `pyproject.toml` lists `streamlit>=1.39.0` and
`httpx>=0.27.0` under `[project].dependencies` (required). The interpreter has
neither (`importlib.util.find_spec` → `None`). Therefore the cause is the
**environment**, not an incorrect project declaration. `playwright` is not
declared and not installed; browser tests fail earlier at the Streamlit fixture.

Missing repository artifacts verified absent:
`docs/reports/evidence_05_6b_e2e_stabilization/` (and `harness.py`) and module
`sqlite_evidence` (`find_spec` → `None`). Historical output for these cannot be
reconstructed: **NOT AVAILABLE**.

## 6. Investigation C — test-count reconciliation

| Metric | TASK 7.8.2-R1 | TASK 7.8.3 | Difference | Explanation |
|--------|--------------:|-----------:|-----------:|-------------|
| Passed | 1985 | 1996 | +11 | 11 new unit cases |
| Skipped | 21 | 22 | +1 | new AppTest module skipped (module-level `importorskip`) |
| Failed | 8 | 8 | 0 | identical IDs and tracebacks |
| Errors | 27 | 27 | 0 | identical IDs and causes |
| Total collected (collect-only) | 2019 | 2030 | +11 | 11 new unit cases; module-level skip contributes 0 in collect-only |
| Deselected | 0 | 0 | 0 | same command, no `-k`/`-m` |
| Total outcomes (P+S+F+E) | 2041 | 2053 | +12 | 11 passed + 1 skipped |

Same selection and options in both runs:
`pytest tests/unit tests/integration -q --continue-on-collection-errors --tb=line -p no:cacheprovider`
(R1 used `--tb=line`; 7.8.2 used `--tb=no`; both are outcome-identical).

New unit file: 9 functions, one parametrized ×3 → **11 collected cases**
(`appendices/A2_new_tests_collect.txt`). The AppTest file contributes **0** to
collect-only (module-level skip) but **1 skipped** in a full run. 11 + 1 = 12
outcomes; 11 collected. This exactly explains +11 passed, +1 skipped, +11
collected, +12 outcomes.

No test was removed, renamed, deselected or weakened. Pytest version identical
(9.2.0), same interpreter, same working tree. No baseline was manufactured.

## 7. Investigation D — new Context Isolation tests

### `tests/unit/ui/test_context_isolation.py` — 11 cases, all EXECUTED (passed)

| Test function | Parametrization | Cases | Verified behaviour |
|---------------|-----------------|------:|--------------------|
| `test_switch_from_a_to_b_removes_every_a_scoped_key` | none | 1 | A→B removes every project-scoped key; `selected_project_id` preserved |
| `test_switch_to_b_does_not_expose_a_document` | none | 1 | no A document/state visible after switch |
| `test_global_and_auth_state_survive_every_switch` | none | 1 | `nav_selection`, token, selector survive A→B→C→A |
| `test_document_switch_isolates_document_state_but_keeps_project` | none | 1 | document keys cleared, project keys kept |
| `test_widget_keys_are_isolated_per_project_and_document` | none | 1 | keys differ per project/document, deterministic |
| `test_repeated_switches_never_accumulate_scoped_state` | 3 sequences | 3 | no stale scoped state after repeated switches |
| `test_clear_project_context_is_idempotent` | none | 1 | second clear is a no-op |
| `test_every_inventoried_prefix_is_detected` | none | 1 | all prefixes and document keys recognized |
| `test_unknown_keys_are_not_treated_as_scoped` | none | 1 | global/auth/selector keys untouched |

### `tests/integration/ui/test_project_switch_isolation_apptest.py` — 1 case, SKIPPED

| Test function | Parametrization | Cases | Executed? | Verified behaviour |
|---------------|-----------------|------:|-----------|--------------------|
| `test_project_switch_clears_scoped_state_and_preserves_global_state` | none | 1 | NO — skipped (`streamlit` absent) | intended: real login, two memberships, inject scoped state, switch project, assert cleared and global preserved |

The AppTest asserts real application flow but **did not run**. It is NOT evidence
that the runtime behaviour works. Status for AppTest coverage:
**BLOCKED BY ENVIRONMENT**; runtime behaviour **NOT VERIFIED**.

## 8. Investigation E — production-code scope

Current hashes equal the TASK 7.8.2-R1 appendix copies byte-for-byte:

| File | Current SHA-256 | R1 appendix | Match |
|------|-----------------|-------------|-------|
| `ui/runtime.py` | `B1380485…94CAF` | `A1_ui_runtime.py` | YES |
| `ui/context.py` | `C9B6649B…A1957` | `A2_ui_context.py` | YES |
| `ui/auth.py` | `38B96F6E…F16` | `A3_ui_auth.py` | YES |
| `ui/navigation.py` | `B15892F8…2038` | `A4_ui_navigation.py` | YES |

Claim "TASK 7.8.3 introduced tests only" is **CONFIRMED**.

Behaviour verified by source inspection (not by execution):

- `transition_project` (`ui/context.py:92`) clears project context on id change,
  no-op on equal ids.
- `get_valid_selected_project` (`ui/auth.py:369`) clears on no accessible
  projects and on invalid stored project (`:375`, `:384`).
- `render_project_selector` (`ui/auth.py:472`) clears on no projects (`:476`)
  and on selector change (`:495`).
- `clear_document_context` (`ui/context.py:83`) removes document keys only.
- Global/auth keys (`nav_selection`, `auth_session_token`,
  `__project_selector`) are not in the scoped inventories.

Runtime confirmation of these paths: **NOT VERIFIED** (AppTest blocked).

## 9. Investigation F — Git and provenance

| Item | Historical (R1 → 7.8.3) | Current (audit) |
|------|--------------------------|-----------------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `status --short` lines | 229 → 229 | 229 |
| Untracked | 1206 → 1235 | 1242 |
| Diffstat | 40 files, +7314/−3812 | 40 files, +7314/−3812 |

`git log` for `ui/auth.py` → last commit `b2438fe` (pre-existing checkpoint).
`git log` for `tests/unit/ui/test_context_isolation.py` → empty (untracked, never
committed). The +7 untracked since 7.8.3 are this audit's new directory/files.

No pre-task baseline commit exists; historical values are reference points only.
Provenance classification: **NOT VERIFIED**.

## 10. Findings (audit boundary — no repair performed)

| ID | Finding | Category | Status |
|----|---------|----------|--------|
| F-783R1-01 | `httpx`/`streamlit` are declared required dependencies but absent from the interpreter; 8 failures + 22 errors result | environment | VERIFIED |
| F-783R1-02 | 5 errors reference absent repository artifacts (`docs/reports/evidence_05_6b_e2e_stabilization`, `sqlite_evidence`, `harness.py`) | missing repository artifact | VERIFIED |
| F-783R1-03 | AppTest never executed; real UI project-switch flow unverified | verification gap | VERIFIED |
| F-783R1-04 | No pre-task Git baseline; working-tree provenance unproven | provenance gap | VERIFIED |
| F-783R1-05 | Prior reports used `DEPENDENCY_MISSING` as a formal status; approved vocabulary requires a status plus a separate root-cause category | documentation defect | VERIFIED |
| F-783R1-06 | Count difference (+11 collected / +12 outcomes) is fully explained by 11 unit cases + 1 module-level skip | none — reconciled | VERIFIED |
| F-783R1-07 | TASK 7.8.3 changed no production code (hashes match R1) | none — confirmed | VERIFIED |

## 11. Acceptance decision

| Deliverable | Status |
|-------------|--------|
| Project-switch context clear (implementation) | VERIFIED (source + hashes) |
| Isolation tests (unit) | VERIFIED — 11 cases passed |
| Unit gate | VERIFIED |
| UI AppTest gate | BLOCKED BY ENVIRONMENT |
| Failure reconciliation (8) | VERIFIED — single `httpx` root cause |
| Error reconciliation (27) | VERIFIED — 22 dependency, 5 missing artifact |
| Count reconciliation | VERIFIED |
| Production scope | VERIFIED — no change |
| Git provenance | NOT VERIFIED |

**TASK 7.8.3: VERIFIED WITH LIMITATIONS.** No finding requires implementation
change within this audit's scope; the environment and provenance gaps are
recorded, not repaired.

## 12. Artifacts

- `TASK_7_8_3_R1_RECONCILIATION_REPORT.md`
- `appendices/A1_collect_only.txt`, `A2_new_tests_collect.txt`
- `appendices/B1…B6` (read-only copies of historical raw outputs)
- `TASK_7_8_3_R1_SHA256_MANIFEST.txt`