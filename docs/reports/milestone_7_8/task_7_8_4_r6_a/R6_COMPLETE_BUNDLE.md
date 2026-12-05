# TASK 7.8.4-R6 Remediation Complete Bundle

## Purpose

Audit package for TASK 7.8.4-R6: remediation report, diffs, test evidence,
Git snapshots, gate logs, hardened T7 verifier and manifest.

## Included artifacts

- `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_REPORT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_DIFFS.md`
- `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_REMEDIATION_TESTS.md`
- `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_GIT_STATE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T1_targeted.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T2_capabilities.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T3_unit.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T4_integration.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T5_full.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T6_diffcheck.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T7_r5.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T8_negative.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T9_ruff.log`
- `docs/reports/milestone_7_8/task_7_8_4_r6/T7_verify_package_r6.py`
- `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_MANIFEST.txt`

## External files (not embedded, listed in manifest)

- `BUNDLE_SHA256.txt` (bundle SHA-256 and size; recursive to embed)
- `T7_result.txt` (T7 stdout/stderr and exit code; contains bundle SHA-256)

- Generated (UTC): 2026-12-02T10:07:28.791925+00:00
- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`

## Status

- R6-01: VERIFIED. R6-02: VERIFIED.
- R6-03: VERIFIED WITH LIMITATIONS. R6-04: VERIFIED WITH LIMITATIONS.
- Overall TASK 7.8.4: BLOCKED BY ENVIRONMENT.

## Environment constraints

- Missing: `httpx`, `streamlit`, `playwright`, `ruff`.
- Missing repository artifacts cause 27 collection/setup errors.
- No baseline: pre-existing status NOT VERIFIED.
- No independent acceptance claimed.

## Artifact: `TASK_7_8_4_R6_REMEDIATION_REPORT.md`

````
# TASK 7.8.4-R6 Remediation Report

## Status

| Item | Status |
|------|--------|
| R6-01 strict fallback validation | VERIFIED |
| R6-02 constraint context propagation | VERIFIED |
| R6-03 hardened T7 verifier | VERIFIED WITH LIMITATIONS (symlink case skipped) |
| R6-04 final Git evidence | VERIFIED WITH LIMITATIONS (S3 precedes manifest/bundle) |
| R6 audit package | VERIFIED WITH LIMITATIONS |
| Overall TASK 7.8.4 | BLOCKED BY ENVIRONMENT (G1/G2/G6/G7/G8/G9) |

## R6-01 - strict fallback requirement validation

File `src/iso_assistant/verification/capabilities.py`, lines 110-141 (new
`_FALLBACK_NAME`, `_FALLBACK_EXTRAS`, `_FALLBACK_VERSION`, `_FALLBACK_WILDCARD`,
`_FALLBACK_TILDE`, `_FALLBACK_SPECIFIER`, `_FALLBACK_REQUIREMENT`) and 143-160
(`_fallback_requirement_name`, `_requirement_name`).

The fallback now accepts only a conservative PEP 508/440 subset: strict name,
extras, release/pre/post/dev/local versions, `==`/`!=` wildcards, `~=`, and the
existing marker grammar. `===`, parentheses, empty markers, malformed extras and
trailing text are rejected and reported as `UNKNOWN`. `packaging` is still used
when importable; no dependency is installed.

## R6-02 - constraint context propagation

File `src/iso_assistant/verification/capabilities.py`, line 329 in
`_requirements_declares`: `constraint=constraint or option in {"-c", "--constraint"}`.
Constraint context is inherited by nested `-r`/`-c` includes at any depth, while
cycle, missing-file and project-root containment checks are unchanged.

## R6-03 - hardened T7 verifier

New file `docs/reports/milestone_7_8/task_7_8_4_r6/T7_verify_package_r6.py` (187 lines).
It recomputes SHA-256 and size from disk, resolves and confines every manifest path
to the package root, rejects absolute and `..` paths, detects duplicate and missing
entries, verifies embedded inventory verbatim in the bundle, recomputes bundle
SHA-256/size against the sidecar, and handles the previous T7 result explicitly.
The R5 verifier and R5 package are unchanged.

## R6-04 - Git evidence

`TASK_7_8_4_R6_GIT_STATE.md` records S1 (before R6), S2 (after code/tests) and S3
(after reports/logs, before manifest/bundle). HEAD is unchanged at
`6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.

## Gates

| Gate | Exit | Result |
|------|-----:|--------|
| T1 | 0 | 213 passed, 3 skipped |
| T2 | 0 | 100 passed, 2 skipped |
| T3 | 2 | 10 collection errors |
| T4 | 2 | 4 skipped, 9 collection errors |
| T5 | 1 | 8 failed, 2209 passed, 25 skipped, 1 warning, 27 errors |
| T6 | 0 | clean |
| T7 | 0 | embedded=11 external=2 problems=0 |
| T8 | 0 | 12 passed, 1 skipped |
| T9 | - | BLOCKED BY ENVIRONMENT |

## New tests

R6-01: 11 tests in `tests/unit/verification/test_capabilities.py`.
R6-02: 11 tests in the same file, including the nested constraint chain
`requirements -> -c constraints -> -r nested -> synthetic==1.0`.
R6-03: 13 tests in `tests/unit/verification/test_t7_verifier_r6.py`.

## Environment limitations

`httpx`, `streamlit`, `playwright` and `ruff` are absent. UI AppTest, browser E2E
and lint were not executed. Missing repository artifacts cause the remaining
collection/setup errors. No baseline exists, so pre-existing status is NOT VERIFIED.
The symlink escape negative test is skipped because the platform does not permit
symlink creation. No independent acceptance is claimed.

## Bundle

The complete bundle is `TASK_7_8_4_R6_COMPLETE_BUNDLE.md`; its exact size and
SHA-256 are recorded in `BUNDLE_SHA256.txt`. They are not repeated here because the
bundle embeds this report, so embedding its own hash would be recursive.

## S3 Git snapshot

Branch `feature/document-ingestion`, HEAD `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`,
staged 0, modified tracked 40, untracked 1,441, status lines 229,
`git diff --stat` 40 files +7,314/-3,812, `git diff --check` exit 0. The manifest,
bundle, sidecar, this report, the Git-state report and the T7 result are created
after S3 and add six untracked files.
````

## Artifact: `TASK_7_8_4_R6_REMEDIATION_DIFFS.md`

````
# TASK 7.8.4-R6 Remediation Diffs

Only changed fragments are shown. No full project source file is reproduced.

## R6-01 - strict fallback requirement validation

File: `src/iso_assistant/verification/capabilities.py` (lines 110-141, 143-160).

BEFORE (permissive version/extras/marker regex):

```python
_FALLBACK_REQUIREMENT = re.compile(
    rf"""^\s*
    (?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)
    \s*(?:\[[A-Za-z0-9][A-Za-z0-9._-]*(?:\s*,\s*[A-Za-z0-9][A-Za-z0-9._-]*)*\])?
    \s*(?:(?:===|==|!=|<=|>=|<|>|~=)\s*[0-9*][0-9A-Za-z.*+!_-]*
        (?:\s*,\s*(?:===|==|!=|<=|>=|<|>|~=)\s*[0-9*][0-9A-Za-z.*+!_-]*)*)?
    \s*(?:;\s*{_MARKER})?
    \s*$""",
    re.VERBOSE,
)
```

AFTER (strict PEP 508/440 subset; `===` and unsupported syntax are rejected):

```python
_FALLBACK_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_FALLBACK_EXTRAS = rf"\[{_FALLBACK_NAME}(?:\s*,\s*{_FALLBACK_NAME})*\]"
_FALLBACK_VERSION = (
    r"(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*"
    r"(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?"
    r"(?:\.dev[0-9]+)?"
    r"(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?"
)
_FALLBACK_WILDCARD = r"[0-9]+(?:\.[0-9]+)*\.\*"
_FALLBACK_TILDE = r"[0-9]+(?:\.[0-9]+)+"
_FALLBACK_SPECIFIER = (
    rf"(?:(?:==|!=)\s*(?:{_FALLBACK_WILDCARD}|{_FALLBACK_VERSION})"
    rf"|~=\s*{_FALLBACK_TILDE}"
    rf"|(?:<=|>=|<|>)\s*{_FALLBACK_VERSION})"
)
_FALLBACK_REQUIREMENT = re.compile(
    rf"""^\s*
    (?P<name>{_FALLBACK_NAME})
    \s*(?:{_FALLBACK_EXTRAS})?
    \s*(?:{_FALLBACK_SPECIFIER}(?:\s*,\s*{_FALLBACK_SPECIFIER})*)?
    \s*(?:;\s*{_MARKER})?
    \s*$""",
    re.VERBOSE | re.IGNORECASE,
)
```

Rejected examples: `1..2`, `1+`, `1.0+`, `1.0-1`, `>=>1`, `===1.0`, `httpx[a,]`, `httpx[]`,
`httpx;`, `httpx; python_version ===`, `httpx; python_version >= "3.10" garbage`,
parenthesised markers and parenthesised specifiers (unsupported subset -> `UNKNOWN`).

## R6-02 - constraint context propagation

File: `src/iso_assistant/verification/capabilities.py` (line 329, inside `_requirements_declares`).

BEFORE:

```python
constraint=option in {"-c", "--constraint"},
```

AFTER:

```python
constraint=constraint or option in {"-c", "--constraint"},
```

The inherited `constraint` flag is now preserved across nested `-r`/`-c` includes at any depth.

## R6-03 - hardened T7 verifier

New file: `docs/reports/milestone_7_8/task_7_8_4_r6/T7_verify_package_r6.py` (187 lines).
The existing R5 verifier is not modified. The hardened verifier adds manifest path
containment (`resolve()` + `relative_to`), duplicate detection, required-entry checks,
embedded/external inventory checks, bundle/sidecar recomputation and explicit
previous-result handling.

## R6-04 - Git evidence

New file: `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_GIT_STATE.md` with S1/S2/S3.
````

## Artifact: `TASK_7_8_4_R6_REMEDIATION_TESTS.md`

````
# TASK 7.8.4-R6 Remediation Tests

Working directory: `C:\projects\backup\1511\AI-ISO27001`.

| ID | Command | Exit | Result | Log |
|----|---------|-----:|--------|-----|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 213 passed, 3 skipped | `T1_targeted.log` |
| T2 | `python -m pytest tests/unit/verification/test_capabilities.py -q --tb=short -p no:cacheprovider` | 0 | 100 passed, 2 skipped | `T2_capabilities.log` |
| T3 | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors | `T3_unit.log` |
| T4 | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors | `T4_integration.log` |
| T5 | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2209 passed, 25 skipped, 1 warning, 27 errors (506.32s) | `T5_full.log` |
| T6 | `git diff --check` | 0 | clean | `T6_diffcheck.log` |
| T7 | `python T7_verify_package_r6.py <r5-package> --manifest ... --bundle ... --require ... --require-result` | 0 | embedded=11 external=2 problems=0 | `T7_r5.log` |
| T8 | `python -m pytest tests/unit/verification/test_t7_verifier_r6.py -q --tb=short -p no:cacheprovider` | 0 | 12 passed, 1 skipped | `T8_negative.log` |
| T9 | `ruff check src/iso_assistant/verification tests/unit/verification` | - | BLOCKED BY ENVIRONMENT (`ruff` not found; `python -m ruff` exit 1) | `T9_ruff.log` |

## New R6 tests

R6-01 (`tests/unit/verification/test_capabilities.py`): `test_r6_fallback_valid_simple`,
`..._valid_extras`, `..._valid_specifiers`, `..._valid_marker`,
`..._invalid_versions`, `..._invalid_operators`, `..._invalid_extras`,
`..._empty_marker`, `..._invalid_marker`, `..._text_after_marker`,
`..._unsupported_syntax_is_unknown`.

R6-02: `test_r6_requirement_plain_include`,
`test_r6_constraint_plain_does_not_declare`,
`test_r6_nested_requirement_inside_requirement`,
`test_r6_nested_requirement_inside_constraint_stays_constraint`,
`test_r6_nested_constraint_inside_requirement_switches_branch`,
`test_r6_constraint_context_survives_multiple_levels`,
`test_r6_constraint_chain_with_nested_requirement`, `test_r6_cyclic_includes_are_safe`,
`test_r6_missing_include_is_unknown`, `test_r6_traversal_include_is_unknown`,
`test_r6_unknown_directive_is_unknown`.

R6-03 (`tests/unit/verification/test_t7_verifier_r6.py`): 13 verifier tests
(correct package, missing embedded file, modified file, wrong SHA-256, wrong size,
absolute path, `../` traversal, symlink escape, duplicate entry, missing external
file, wrong bundle hash, missing previous result, missing required entry).

## Classification

- T3/T4: collection errors only (missing modules/artifacts), no test failures.
- T5: 8 execution failures, all `ModuleNotFoundError: httpx`; 27 errors are
  collection/setup errors from missing `httpx`/`streamlit` and missing repository
  artifacts. Not attributable to R6. No baseline exists, so pre-existing status is
  NOT VERIFIED.
- T8: symlink escape test skipped because the platform does not permit symlink
  creation; all other negative tests pass.
- T9: genuine missing executable/module, not a PowerShell artefact.
- No test was skipped, xfailed or modified to obtain a green result.

## Environment blockers

`httpx`, `streamlit`, `playwright` and `ruff` are absent. UI AppTest, browser E2E
and lint were not executed. Missing repository artifacts
(`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`, `harness.py`)
cause the remaining collection/setup errors.
````

## Artifact: `TASK_7_8_4_R6_GIT_STATE.md`

````
# TASK 7.8.4-R6 Git State

Expected HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.

## S1 - before R6 changes

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged files | 0 |
| Modified tracked files | 40 (pre-existing) |
| Untracked files | 1,426 |
| `git status --short` lines | 229 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| `git diff --check` | exit 0 |

## S2 - after code and test changes

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged files | 0 |
| Modified tracked files | 40 (pre-existing) |
| Untracked files | 1,439 |
| `git status --short` lines | 229 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| `git diff --check` | exit 0 |

## S3 - final (after reports and logs, before manifest/bundle/sidecar/T7 result)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged files | 0 |
| Modified tracked files | 40 (pre-existing) |
| Untracked files | 1,441 |
| `git status --short` lines | 229 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| Changed files in diff | 40 |
| `git diff --check` | exit 0 |

S3 is the last Git check before the manifest, complete bundle, sidecar, this report
and the T7 result are created; those six files add exactly six untracked files
(1,441 -> 1,447). No tracked file changes. The final response reports the actual
post-package count.

## HEAD comparison

HEAD equals the expected `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`; no divergence.

## Preservation

The 40 tracked modifications and all pre-existing untracked files are preserved.
Nothing was staged, committed, reset, cleaned, checked out, restored or stashed.
No unknown untracked file was deleted or renamed.

## Baseline

BASELINE NOT AVAILABLE - pre-existing status of the 8 failures and 27 errors is NOT VERIFIED.
````

## Artifact: `T1_targeted.log`

````
.................s........s............................................. [ 33%]
........................................................................ [ 66%]
..................................................................s..... [100%]
213 passed, 3 skipped in 3.84s
````

## Artifact: `T2_capabilities.log`

````
.................s........s............................................. [ 70%]
..............................                                           [100%]
100 passed, 2 skipped in 0.93s
````

## Artifact: `T3_unit.log`

````

=================================== ERRORS ====================================
___________ ERROR collecting tests/unit/llm/test_ollama_adapter.py ____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\llm\test_ollama_adapter.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\llm\test_ollama_adapter.py:6: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_ai_provider_selection.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ai_provider_selection.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ai_provider_selection.py:7: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________________ ERROR collecting tests/unit/test_config.py __________________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_config.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_config.py:11: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_e2e08_cleanup_helpers.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_cleanup_helpers.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_cleanup_helpers.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e08_runtime_context.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_runtime_context.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_runtime_context.py:6: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
_______________ ERROR collecting tests/unit/test_e2e08_smoke.py _______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_smoke.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_smoke.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e_harness_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e_harness_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e_harness_integrity.py:20: in <module>
    from sqlite_evidence import sqlite_snapshot_copy
E   ModuleNotFoundError: No module named 'sqlite_evidence'
_____________ ERROR collecting tests/unit/test_ollama_provider.py _____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ollama_provider.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ollama_provider.py:5: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________ ERROR collecting tests/unit/test_task_05_4_ai_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_task_05_4_ai_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_task_05_4_ai_integrity.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_workflow_correlation.py ___________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_workflow_correlation.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_workflow_correlation.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
=========================== short test summary info ===========================
ERROR tests/unit/llm/test_ollama_adapter.py
ERROR tests/unit/test_ai_provider_selection.py
ERROR tests/unit/test_config.py
ERROR tests/unit/test_e2e08_cleanup_helpers.py
ERROR tests/unit/test_e2e08_runtime_context.py
ERROR tests/unit/test_e2e08_smoke.py
ERROR tests/unit/test_e2e_harness_integrity.py
ERROR tests/unit/test_ollama_provider.py
ERROR tests/unit/test_task_05_4_ai_integrity.py
ERROR tests/unit/test_workflow_correlation.py
!!!!!!!!!!!!!!!!!! Interrupted: 10 errors during collection !!!!!!!!!!!!!!!!!!!
10 errors in 3.88s
````

## Artifact: `T4_integration.log`

````

=================================== ERRORS ====================================
______ ERROR collecting tests/integration/test_assessment_reports_ui.py _______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_assessment_reports_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_assessment_reports_ui.py:35: in <module>
    from ui import assessment_reports
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_backup_restore_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_backup_restore_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_backup_restore_ui.py:9: in <module>
    from ui import backup_restore
ui\backup_restore.py:13: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_data_integrity_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_data_integrity_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_data_integrity_ui.py:9: in <module>
    from ui import data_integrity
ui\data_integrity.py:12: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_findings_review_ui.py ________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_findings_review_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_findings_review_ui.py:32: in <module>
    from ui import findings_review
ui\findings_review.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
_________ ERROR collecting tests/integration/test_risk_register_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_risk_register_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_risk_register_ui.py:17: in <module>
    from ui import risk_register
ui\risk_register.py:14: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
____ ERROR collecting tests/integration/test_task_05_6a_streamlit_shell.py ____
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6a_streamlit_shell.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6a_streamlit_shell.py:15: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
__ ERROR collecting tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py ___
tests\integration\test_task_05_6b_e2e_08c2_valid_pdf.py:30: in <module>
    _harness_spec.loader.exec_module(e2e_harness)
<frozen importlib._bootstrap_external>:758: in exec_module
    ???
<frozen importlib._bootstrap_external>:895: in get_code
    ???
<frozen importlib._bootstrap_external>:953: in get_data
    ???
E   FileNotFoundError: [Errno 2] No such file or directory: 'C:\\projects\\backup\\1511\\AI-ISO27001\\docs\\reports\\evidence_05_6b_e2e_stabilization\\harness.py'
______ ERROR collecting tests/integration/test_task_05_6b_evidence_ui.py ______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6b_evidence_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6b_evidence_ui.py:19: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
_____________ ERROR collecting tests/integration/test_ui_rbac.py ______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_ui_rbac.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_ui_rbac.py:7: in <module>
    from ui import assessment_reports, findings_review, risk_register
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
=========================== short test summary info ===========================
ERROR tests/integration/test_assessment_reports_ui.py
ERROR tests/integration/test_backup_restore_ui.py
ERROR tests/integration/test_data_integrity_ui.py
ERROR tests/integration/test_findings_review_ui.py
ERROR tests/integration/test_risk_register_ui.py
ERROR tests/integration/test_task_05_6a_streamlit_shell.py
ERROR tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py - FileNotFoundE...
ERROR tests/integration/test_task_05_6b_evidence_ui.py
ERROR tests/integration/test_ui_rbac.py
!!!!!!!!!!!!!!!!!!! Interrupted: 9 errors during collection !!!!!!!!!!!!!!!!!!!
4 skipped, 9 errors in 3.14s
````

## Artifact: `T5_full.log`

````
........................................................................ [  3%]
........................................................................ [  6%]
........................................................................ [  9%]
........................................................................ [ 12%]
........................................................................ [ 16%]
........................................................................ [ 19%]
........................................................................ [ 22%]
........................................................................ [ 25%]
........................................................................ [ 28%]
........................................................................ [ 32%]
.....................................................................FFF [ 35%]
FFF..................................................................... [ 38%]
........................................................................ [ 41%]
.....................................s..............sss......s.......... [ 44%]
.................................F...................................... [ 48%]
.........................................s................sss........... [ 51%]
.....................F.................................................. [ 54%]
...................................................................ss... [ 57%]
........................................................................ [ 60%]
........................................................................ [ 64%]
........................................................................ [ 67%]
........................................................................ [ 70%]
....................................s........s.......................... [ 73%]
........................................................................ [ 76%]
........................................................................ [ 80%]
.............s.................................................EEEEEEEEs [ 83%]
...................................................ssss................. [ 86%]
........................................................................ [ 89%]
........................................................................ [ 92%]
........................................................................ [ 96%]
s...........................s........................................... [ 99%]
..............                                                           [100%]
=================================== ERRORS ====================================
___________ ERROR collecting tests/unit/llm/test_ollama_adapter.py ____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\llm\test_ollama_adapter.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\llm\test_ollama_adapter.py:6: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_ai_provider_selection.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ai_provider_selection.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ai_provider_selection.py:7: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________________ ERROR collecting tests/unit/test_config.py __________________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_config.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_config.py:11: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_e2e08_cleanup_helpers.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_cleanup_helpers.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_cleanup_helpers.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e08_runtime_context.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_runtime_context.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_runtime_context.py:6: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
_______________ ERROR collecting tests/unit/test_e2e08_smoke.py _______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_smoke.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_smoke.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e_harness_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e_harness_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e_harness_integrity.py:20: in <module>
    from sqlite_evidence import sqlite_snapshot_copy
E   ModuleNotFoundError: No module named 'sqlite_evidence'
_____________ ERROR collecting tests/unit/test_ollama_provider.py _____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ollama_provider.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ollama_provider.py:5: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________ ERROR collecting tests/unit/test_task_05_4_ai_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_task_05_4_ai_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_task_05_4_ai_integrity.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_workflow_correlation.py ___________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_workflow_correlation.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_workflow_correlation.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
______ ERROR collecting tests/integration/test_assessment_reports_ui.py _______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_assessment_reports_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_assessment_reports_ui.py:35: in <module>
    from ui import assessment_reports
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_backup_restore_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_backup_restore_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_backup_restore_ui.py:9: in <module>
    from ui import backup_restore
ui\backup_restore.py:13: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_data_integrity_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_data_integrity_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_data_integrity_ui.py:9: in <module>
    from ui import data_integrity
ui\data_integrity.py:12: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_findings_review_ui.py ________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_findings_review_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_findings_review_ui.py:32: in <module>
    from ui import findings_review
ui\findings_review.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
_________ ERROR collecting tests/integration/test_risk_register_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_risk_register_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_risk_register_ui.py:17: in <module>
    from ui import risk_register
ui\risk_register.py:14: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
____ ERROR collecting tests/integration/test_task_05_6a_streamlit_shell.py ____
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6a_streamlit_shell.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6a_streamlit_shell.py:15: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
__ ERROR collecting tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py ___
tests\integration\test_task_05_6b_e2e_08c2_valid_pdf.py:30: in <module>
    _harness_spec.loader.exec_module(e2e_harness)
<frozen importlib._bootstrap_external>:758: in exec_module
    ???
<frozen importlib._bootstrap_external>:895: in get_code
    ???
<frozen importlib._bootstrap_external>:953: in get_data
    ???
E   FileNotFoundError: [Errno 2] No such file or directory: 'C:\\projects\\backup\\1511\\AI-ISO27001\\docs\\reports\\evidence_05_6b_e2e_stabilization\\harness.py'
______ ERROR collecting tests/integration/test_task_05_6b_evidence_ui.py ______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6b_evidence_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6b_evidence_ui.py:19: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
_____________ ERROR collecting tests/integration/test_ui_rbac.py ______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_ui_rbac.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_ui_rbac.py:7: in <module>
    from ui import assessment_reports, findings_review, risk_register
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
_____________ ERROR at setup of test_admin_backup_restore_journey _____________
tests\integration\browser\test_backup_restore_browser_journeys.py:130: in streamlit_url
    _wait_for_port(port, process)
tests\integration\browser\test_backup_restore_browser_journeys.py:41: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early: C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named streamlit
_________ ERROR at setup of test_auditor_cannot_access_admin_controls _________
tests\integration\browser\test_backup_restore_browser_journeys.py:130: in streamlit_url
    _wait_for_port(port, process)
tests\integration\browser\test_backup_restore_browser_journeys.py:41: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early: C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named streamlit
______________ ERROR at setup of test_browser_smoke_all_modules _______________
tests\integration\browser\test_streamlit_browser_smoke.py:101: in streamlit_url
    _wait_for_port(port, process)
tests\integration\browser\test_streamlit_browser_smoke.py:31: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early: C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named streamlit
______________ ERROR at setup of test_admin_full_browser_journey ______________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
__________ ERROR at setup of test_persisted_document_browser_journey __________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
__________ ERROR at setup of test_document_workspace_browser_journey __________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
____ ERROR at setup of test_document_workspace_read_only_browser_scenario _____
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
_________ ERROR at setup of test_rbac_and_negative_browser_scenarios __________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
================================== FAILURES ===================================
_______________________ test_mock_provider_fails_closed _______________________
tests\unit\runtime\test_default_analyzer.py:14: in test_mock_provider_fails_closed
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
___________________ test_unsupported_provider_fails_closed ____________________
tests\unit\runtime\test_default_analyzer.py:20: in test_unsupported_provider_fails_closed
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
____________________ test_ollama_provider_builds_analyzer _____________________
tests\unit\runtime\test_default_analyzer.py:27: in test_ollama_provider_builds_analyzer
    analyzer = create_default_analyzer()
               ^^^^^^^^^^^^^^^^^^^^^^^^^
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
________________________ test_ollama_requires_base_url ________________________
tests\unit\runtime\test_default_analyzer.py:36: in test_ollama_requires_base_url
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________________________ test_ollama_requires_model __________________________
tests\unit\runtime\test_default_analyzer.py:44: in test_ollama_requires_model
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________________ test_invalid_provider_value_fails_closed ___________________
tests\unit\runtime\test_default_analyzer.py:50: in test_invalid_provider_value_fails_closed
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________ test_invalid_ollama_url_is_rejected_without_leaking_secret __________
tests\unit\test_config_safety.py:152: in test_invalid_ollama_url_is_rejected_without_leaking_secret
    AIClient()
src\iso_assistant\ai\client.py:138: in __init__
    self.provider: AbstractLLMProvider = provider or self._resolve_provider()
                                                     ^^^^^^^^^^^^^^^^^^^^^^^^
src\iso_assistant\ai\client.py:159: in _resolve_provider
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
______________ test_ai_configuration_check_does_not_use_network _______________
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'

The above exception was the direct cause of the following exception:
tests\unit\test_diagnostics_service.py:369: in test_ai_configuration_check_does_not_use_network
    monkeypatch.setattr(
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\site-packages\_pytest\monkeypatch.py:107: in derive_importpath
    target = resolve(module)
             ^^^^^^^^^^^^^^^
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\site-packages\_pytest\monkeypatch.py:88: in resolve
    raise ImportError(f"import error in {used}: {ex}") from ex
E   ImportError: import error in iso_assistant.llm.ollama_adapter: No module named 'httpx'
============================== warnings summary ===============================
tests/integration/automation/test_iso_workflow.py::test_full_iso_workflow_invalid_chunk_overlap
  C:\projects\backup\1511\AI-ISO27001\tests\integration\automation\test_iso_workflow.py:224: PydanticDeprecatedSince20: The `copy` method is deprecated; use `model_copy` instead. See the docstring of `BaseModel.copy` for details about how to handle `include` and `exclude`. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.14/migration/
    definition = definition.copy(update={"nodes": tuple(nodes)})

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
=========================== short test summary info ===========================
FAILED tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_unsupported_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_provider_builds_analyzer
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_base_url
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_model
FAILED tests/unit/runtime/test_default_analyzer.py::test_invalid_provider_value_fails_closed
FAILED tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret
FAILED tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network
ERROR tests/unit/llm/test_ollama_adapter.py
ERROR tests/unit/test_ai_provider_selection.py
ERROR tests/unit/test_config.py
ERROR tests/unit/test_e2e08_cleanup_helpers.py
ERROR tests/unit/test_e2e08_runtime_context.py
ERROR tests/unit/test_e2e08_smoke.py
ERROR tests/unit/test_e2e_harness_integrity.py
ERROR tests/unit/test_ollama_provider.py
ERROR tests/unit/test_task_05_4_ai_integrity.py
ERROR tests/unit/test_workflow_correlation.py
ERROR tests/integration/test_assessment_reports_ui.py
ERROR tests/integration/test_backup_restore_ui.py
ERROR tests/integration/test_data_integrity_ui.py
ERROR tests/integration/test_findings_review_ui.py
ERROR tests/integration/test_risk_register_ui.py
ERROR tests/integration/test_task_05_6a_streamlit_shell.py
ERROR tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py - FileNotFoundE...
ERROR tests/integration/test_task_05_6b_evidence_ui.py
ERROR tests/integration/test_ui_rbac.py
ERROR tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey
ERROR tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls
ERROR tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios
8 failed, 2209 passed, 25 skipped, 1 warning, 27 errors in 506.32s (0:08:26)
````

## Artifact: `T6_diffcheck.log`

````
git : warning: in the working copy of '.env.example', LF will be replaced by CRLF the next time Git touches it
At line:4 char:88
+ ... 7_8/task_7_8_4_r6'; git diff --check *> "$d/T6_diffcheck.log"; "T6=$L ...
+                         ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (warning: in the... Git touches it:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
warning: in the working copy of 'README.md', CRLF will be replaced by LF the next time Git touches it
warning: in the working copy of 'src/iso_assistant/constants.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/__init__.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/connection.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/models.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/repository.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/domain_config.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/services/document_service.py', CRLF will be replaced by LF the next 
time Git touches it
warning: in the working copy of 'src/iso_assistant/services/gap_analysis.py', CRLF will be replaced by LF the next 
time Git touches it
warning: in the working copy of 'tests/unit/test_risk_service.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'ui/auth.py', CRLF will be replaced by LF the next time Git touches it
````

## Artifact: `T7_r5.log`

````
embedded=11 external=2 problems=0
exit=0
````

## Artifact: `T8_negative.log`

````
.......s.....                                                            [100%]
12 passed, 1 skipped in 3.00s
````

## Artifact: `T9_ruff.log`

````
== ruff ==
ruff: command not found (CommandNotFoundException)
ruff_exit=not-run
== python -m ruff ==
No module named ruff
python_ruff_exit=1
== python -m ruff --version ==
No module named ruff
python_ruff_version_exit=1
````

## Artifact: `T7_verify_package_r6.py`

````
"""T7 - hardened package integrity verifier (TASK 7.8.4-R6).

Independent of the values recorded in the manifest: every SHA-256 and size is
recomputed from the bytes on disk. Path entries are resolved and confined to
the package root. Exits 1 on any mismatch, 0 only on a full match.

Manifest format (two-space separated, ``#`` comments ignored):

    <sha256>  <bytes>  EMBEDDED  <relative-path>
    EXTERNAL  <bytes|->  NOT-EMBEDDED  <relative-path>

External entries are files that cannot be embedded without a recursive hash
(the sidecar and the previous T7 result). They are checked for existence and,
where a size is recorded, for size; the sidecar is additionally verified
against the real bundle bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

EXTERNAL = "EXTERNAL"
EMBEDDED = "EMBEDDED"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if b"\x00" in data[:4]:
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", data, 0, len(data), "unsupported encoding")


def resolve_entry(root: Path, name: str) -> tuple[Path | None, str]:
    if not name or name != name.strip():
        return None, "empty or padded path"
    raw = Path(name)
    if raw.is_absolute():
        return None, "absolute path"
    candidate = (root / raw).resolve(strict=False)
    try:
        candidate.relative_to(root)
    except ValueError:
        return None, "path escapes package root"
    return candidate, ""


def parse_manifest(text: str) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    entries: list[tuple[str, str, str, str]] = []
    errors: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("  ", 3)
        if len(parts) != 4:
            errors.append(f"MISMATCH manifest line {number}: malformed")
            continue
        if parts[0] == EXTERNAL:
            entries.append((EXTERNAL, "-", parts[1], parts[3]))
        else:
            entries.append((parts[2], parts[0], parts[1], parts[3]))
    return entries, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package_root")
    parser.add_argument("--manifest", default="TASK_7_8_4_R6_MANIFEST.txt")
    parser.add_argument("--bundle", default="TASK_7_8_4_R6_COMPLETE_BUNDLE.md")
    parser.add_argument("--sidecar", default="BUNDLE_SHA256.txt")
    parser.add_argument("--result", default="T7_result.txt")
    parser.add_argument("--require", action="append", default=[])
    parser.add_argument("--require-result", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.package_root).resolve(strict=False)
    problems: list[str] = []
    manifest_path = root / args.manifest
    bundle_path = root / args.bundle
    sidecar_path = root / args.sidecar
    result_path = root / args.result

    if not manifest_path.is_file():
        print(f"MISMATCH manifest missing: {args.manifest}")
        return 1
    entries, errors = parse_manifest(read_text(manifest_path))
    problems += errors

    seen: set[str] = set()
    embedded: list[str] = []
    external: list[str] = []
    for kind, digest, size, name in entries:
        if name in seen:
            problems.append(f"MISMATCH duplicate manifest entry: {name}")
        seen.add(name)
        path, reason = resolve_entry(root, name)
        if path is None:
            problems.append(f"MISMATCH path {name}: {reason}")
            continue
        if not path.is_file():
            if name == args.result and not args.require_result:
                external.append(name)
                continue
            problems.append(f"MISMATCH missing {kind.lower()} file: {name}")
            continue
        if kind == EMBEDDED:
            embedded.append(name)
            actual_size = path.stat().st_size
            if str(actual_size) != size:
                problems.append(
                    f"MISMATCH size {name}: manifest={size} disk={actual_size}"
                )
            actual_sha = sha256(path)
            if actual_sha != digest:
                problems.append(
                    f"MISMATCH sha256 {name}: manifest={digest} disk={actual_sha}"
                )
        else:
            external.append(name)
            if size != "-" and str(path.stat().st_size) != size:
                problems.append(
                    f"MISMATCH size {name}: manifest={size} disk={path.stat().st_size}"
                )

    for required in args.require:
        if required not in seen:
            problems.append(f"MISMATCH required entry missing from manifest: {required}")

    if not bundle_path.is_file():
        problems.append(f"MISMATCH bundle missing: {args.bundle}")
        bundle_text = ""
    else:
        bundle_text = read_text(bundle_path)
        for name in embedded:
            if read_text(root / name) not in bundle_text:
                problems.append(f"MISMATCH not embedded verbatim: {name}")
        if read_text(manifest_path) not in bundle_text:
            problems.append("MISMATCH manifest not embedded verbatim")

    if not sidecar_path.is_file():
        problems.append(f"MISMATCH sidecar missing: {args.sidecar}")
    elif bundle_path.is_file():
        values = dict(
            line.split("=", 1)
            for line in read_text(sidecar_path).splitlines()
            if "=" in line
        )
        if values.get("bundle") != bundle_path.name:
            problems.append(
                f"MISMATCH sidecar bundle name: {values.get('bundle')} disk={bundle_path.name}"
            )
        if values.get("sha256") != sha256(bundle_path):
            problems.append(
                f"MISMATCH bundle sha256: sidecar={values.get('sha256')} disk={sha256(bundle_path)}"
            )
        if values.get("bytes") != str(bundle_path.stat().st_size):
            problems.append(
                f"MISMATCH bundle bytes: sidecar={values.get('bytes')} disk={bundle_path.stat().st_size}"
            )

    if result_path.is_file():
        result_text = read_text(result_path)
        if "problems=0" not in result_text:
            problems.append("MISMATCH previous T7 result does not record a clean run")
        elif "exit=1" in result_text:
            problems.append("MISMATCH previous T7 result records a failed run")
    elif args.require_result:
        problems.append(f"MISMATCH previous T7 result missing: {args.result}")

    for problem in problems:
        print(problem)
    print(
        f"embedded={len(embedded)} external={len(external)} problems={len(problems)}"
    )
    print("exit=0" if not problems else "exit=1")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
````

## Artifact: `TASK_7_8_4_R6_MANIFEST.txt`

````
# TASK 7.8.4-R6 manifest.
# Embedded entries: <sha256>  <bytes>  EMBEDDED  <relative-path>.
# External entries: EXTERNAL  -  NOT-EMBEDDED  <relative-path>.
# External files contain the bundle hash and cannot be embedded without recursion.
# The manifest is not included in its own hash calculation.
DC3D8E2B1D0E0087006DD24C42264C828E43D36A2449EB5304FD4BF917C433A5  3972  EMBEDDED  TASK_7_8_4_R6_REMEDIATION_REPORT.md
88294FF103C3972966DEFD698C3F134DE31FBDDBEBF66BB1304A42F9500ED220  2773  EMBEDDED  TASK_7_8_4_R6_REMEDIATION_DIFFS.md
0898E6D64A464AA6942CA217EA768CD89571F1D05E4D40A2DB3628818061099D  3582  EMBEDDED  TASK_7_8_4_R6_REMEDIATION_TESTS.md
E355AF05FC945055119E1FEDCF919BA71EFEB3C0D92801248F809B9312562FA7  2110  EMBEDDED  TASK_7_8_4_R6_GIT_STATE.md
FD71CAA676041824455710B95AEE53A56BFFA5C8A5F3521DE48D759EDA7244F6  275  EMBEDDED  T1_targeted.log
8EAB1E789AA87D89ADB2F5504BCB2DA9D7D0F812253E5B8471F3F23C0757AF79  194  EMBEDDED  T2_capabilities.log
509AEBB5F044E7D67595669B9BB911740824A865C0092CAB2DBE7EDB2A482FE9  7668  EMBEDDED  T3_unit.log
210900B628B31B9C2FFCFBDBAFC6E4C18BCEB0D406E7EBA88BEB3F63D5B33F7E  7166  EMBEDDED  T4_integration.log
DF457C65615D7C41241AA9B836E3F6ACB6A713B87DF68B5A9E1A42A51FD213F9  27478  EMBEDDED  T5_full.log
B97469E50631F8C0493B72EB4E842FAAF7B90B6F0AF0608603CC9E3C60D0FB5C  1826  EMBEDDED  T6_diffcheck.log
F774682E8C8B8A37A5B7068AD3EC34B75BC265A78A4C12D04F2424428E78F8EF  43  EMBEDDED  T7_r5.log
FF1F8BD1B03BF0F48CE6E07D7ABE5C17CD17C2E075E3211EA59BF7ECB0E4AEFA  112  EMBEDDED  T8_negative.log
535565AB602BF087A60B83A59BD127CB518E3B19F93C4EF342DC1DC3D8EF565B  220  EMBEDDED  T9_ruff.log
47560869AE5AE88B1967B53B8B13F73CF3BD63055463CE7028CA3834D7D429A9  7245  EMBEDDED  T7_verify_package_r6.py
EXTERNAL  -  NOT-EMBEDDED  BUNDLE_SHA256.txt
EXTERNAL  -  NOT-EMBEDDED  T7_result.txt
````

