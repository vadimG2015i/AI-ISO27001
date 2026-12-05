# TASK 7.8.4-R3 - Complete Audit Bundle

- Generated (UTC): 2026-12-02T06:55:28.751662+00:00
- Repository HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Branch: `feature/document-ingestion`
- Contents: completion report, findings register, test evidence, Git state, source inventory, architecture delta, source appendix, test appendix, test logs, manifest.

## Included artifacts

- `docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_COMPLETION_REPORT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_FINDINGS_REGISTER.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_TEST_EVIDENCE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_GIT_STATE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_SOURCE_INVENTORY.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/TASK_7_8_4_R3_ARCHITECTURE_DELTA.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/SOURCE_APPENDIX_01.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/TEST_APPENDIX_01.md`
- `docs/reports/milestone_7_8/task_7_8_4_r3/T2_unit.log`
- `docs/reports/milestone_7_8/task_7_8_4_r3/T3_integration.log`
- `docs/reports/milestone_7_8/task_7_8_4_r3/T4_full.log`
- `docs/reports/milestone_7_8/task_7_8_4_r3/T5_diffcheck.log`
- `docs/reports/milestone_7_8/task_7_8_4_r3/T6_ruff.log`
- `docs/reports/milestone_7_8/task_7_8_4_r3/SHA256_MANIFEST.txt`

## Artifact: `TASK_7_8_4_R3_COMPLETION_REPORT.md`

````
# TASK 7.8.4-R3 - Completion Report

| Field | Value |
|-------|-------|
| Task | TASK 7.8.4-R3 - Verification Security and Contract Hardening |
| Branch | `feature/document-ingestion` |
| Initial HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Final HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Task status | VERIFIED WITH LIMITATIONS |
| Acceptance | No independent acceptance decision is claimed |

## 1. Summary

Four targeted remediations were implemented with minimal, additive changes:

- R3-01 declaration path isolation;
- R3-02 TOML structure validation;
- R3-03 capability requirement name redaction;
- R3-04 recomputed source inventory.

R1/R2 regression contracts remain green in the targeted suite. Environment-blocked
checks are listed in section 7.

## 2. R3-01 - Declaration path isolation

Root cause: `_declaration_mentions()` joined `project_root / declared_in` without a
containment check, so an absolute path or `../` could read a file outside the project.

Changed behaviour: `_resolve_within_root()` resolves root and candidate and rejects
escapes. A rejected path is never read. Missing, unreadable and escaping paths all
return `UNKNOWN` with a distinct diagnostic. No CWD fallback.

Changed files: `src/iso_assistant/verification/capabilities.py`.

Tests: `test_capabilities.py::test_declaration_parent_traversal_is_rejected`
(also asserts the external file is not read),
`test_declaration_absolute_outside_root_is_rejected`,
`test_declaration_absolute_inside_root_is_accepted`,
`test_declaration_symlink_escape_is_rejected`,
`test_declaration_read_error_is_unknown`.

## 3. R3-02 - TOML structure validation

Root cause: `_toml_declares()` assumed nested TOML values had the expected types and
could raise `AttributeError` or `TypeError` on structurally invalid but syntactically
valid documents.

Changed behaviour: every container is type-checked. Invalid structure returns `None`
and maps to `UNKNOWN`; it is never treated as absence. `check_capability()` does not
raise. No dependency was added.

Tests: `test_toml_project_wrong_type_is_unknown`,
`test_toml_dependencies_wrong_type_is_unknown`,
`test_toml_optional_dependencies_wrong_type_is_unknown`,
`test_toml_dependency_groups_wrong_type_is_unknown`,
`test_toml_poetry_wrong_type_is_unknown`,
`test_toml_build_system_requires_wrong_type_is_unknown`,
`test_valid_toml_is_still_recognized`,
`test_check_capability_does_not_raise_on_malformed_toml`.

## 4. R3-03 - Redaction completeness

Root cause: `capability.checks[].name` was serialized without redaction and could
contain a sensitive repository path.

Changed behaviour: the name is passed through `redact_text()`. All other redacted
fields remain redacted. Source objects are not mutated.

Changed files: `src/iso_assistant/verification/result.py`.

Tests: `test_secret_in_capability_requirement_name_is_redacted`,
`test_secret_in_capability_name_and_other_fields_is_redacted`,
`test_multiple_secrets_including_capability_name_are_redacted`,
`test_no_secrets_leaves_capability_name_unchanged`,
`test_empty_secret_list_with_capability_name`,
`test_repeated_serialization_does_not_mutate_capability`.

Residual limitation: redaction covers only caller-supplied secrets.

## 5. R3-04 - Inventory accuracy

Line counts were recomputed from final file bytes. The R2 collection report values
(293, 322, 66, 179, 166) are not reproducible; actual values are 299, 423, 61, 181,
170. R2 sizes and SHA-256 values for files unchanged in R3 match. The discrepancy is
recorded, not silently overwritten.

Changed files: none (report-only).

## 6. Regression

`python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider`
Exit code 0: 135 passed, 2 skipped.

The targeted suite covers R1/R2 contracts: regression reconciliation, GateResult
validation, evaluator policy, catalog and redaction. No degradation was observed.

## 7. Verification results

| Gate | Command | Exit | Result |
|------|---------|------|--------|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 135 passed, 2 skipped |
| T2 | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | collection interrupted, 10 errors |
| T3 | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 errors |
| T4 | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2131 passed, 24 skipped, 27 errors |
| T5 | `git diff --check` | 0 | no whitespace errors |
| T6 | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT |

All 8 failures and 27 errors are environment-caused (`httpx`, `streamlit`, missing
repository artifacts). No Verification Architecture test failed.

## 8. Environment blockers

- `httpx` not installed (declared runtime dependency).
- `streamlit` not installed (declared dependency).
- `ruff` not installed.
- `docs/reports/evidence_05_6b_e2e_stabilization/` and `sqlite_evidence` absent.
- UI AppTest and browser E2E BLOCKED BY ENVIRONMENT.
- BASELINE NOT AVAILABLE for failure attribution.

## 9. Git integrity

Branch and HEAD unchanged. `git status --short` 231 lines before and after.
Tracked diff unchanged (40 files, +7,314/-3,812). No commit, push, branch switch or
destructive Git operation. New files are the R3 report directory and its logs.

## 10. Appendix inventory

| Appendix | Contents |
|----------|----------|
| `SOURCE_APPENDIX_01.md` | Full text of the two changed source modules |
| `TEST_APPENDIX_01.md` | Full text of the two changed test modules |
| `TASK_7_8_4_R3_FINDINGS_REGISTER.md` | Findings and status |
| `TASK_7_8_4_R3_TEST_EVIDENCE.md` | Commands, exit codes, counters, log paths |
| `TASK_7_8_4_R3_GIT_STATE.md` | Git state before and after |
| `TASK_7_8_4_R3_SOURCE_INVENTORY.md` | Path, lines, bytes, SHA-256, status |
| `TASK_7_8_4_R3_ARCHITECTURE_DELTA.md` | Contract changes |
| `SHA256_MANIFEST.txt` | SHA-256 for every artifact except the manifest and bundle |
| `TASK_7_8_4_R3_COMPLETE_AUDIT_BUNDLE.md` | Full audit bundle |

## 11. Residual limitations

- Declaration parsing outside `pyproject.toml` and `requirements*.txt` uses substring
  matching.
- Redaction covers only caller-supplied secrets.
- Symlink tests skip where symlinks are unsupported.
- Ruff, UI AppTest and browser E2E remain BLOCKED BY ENVIRONMENT.
- No independent acceptance decision is made here.
````

## Artifact: `TASK_7_8_4_R3_FINDINGS_REGISTER.md`

````
# TASK 7.8.4-R3 - Findings Register

| ID | Finding | Status | Evidence |
|----|---------|--------|----------|
| R3-01 | Declaration file paths were not confined to `project_root` | CLOSED | `capabilities.py::_resolve_within_root`, `_declaration_mentions`; `test_capabilities.py::test_declaration_parent_traversal_is_rejected`, `test_declaration_absolute_outside_root_is_rejected`, `test_declaration_absolute_inside_root_is_accepted`, `test_declaration_symlink_escape_is_rejected`, `test_declaration_read_error_is_unknown` |
| R3-02 | Structurally invalid TOML could raise `AttributeError`/`TypeError` or be read as absence | CLOSED | `capabilities.py::_toml_declares` type checks returning `None`; `test_capabilities.py::test_toml_project_wrong_type_is_unknown`, `test_toml_dependencies_wrong_type_is_unknown`, `test_toml_optional_dependencies_wrong_type_is_unknown`, `test_toml_dependency_groups_wrong_type_is_unknown`, `test_toml_poetry_wrong_type_is_unknown`, `test_toml_build_system_requires_wrong_type_is_unknown`, `test_check_capability_does_not_raise_on_malformed_toml` |
| R3-03 | `capability.checks[].name` was serialized without redaction | CLOSED | `result.py::to_dict`; `test_result.py::test_secret_in_capability_requirement_name_is_redacted`, `test_secret_in_capability_name_and_other_fields_is_redacted`, `test_multiple_secrets_including_capability_name_are_redacted`, `test_repeated_serialization_does_not_mutate_capability` |
| R3-04 | R2 source inventory line counts did not match the files | CLOSED | Recomputed from final files in `TASK_7_8_4_R3_SOURCE_INVENTORY.md`; R2 values were 293/322/66/179/166, actual 299/423/61/181/170 |
| R3-05 | Regression risk to R1/R2 contracts | CLOSED (no degradation observed) | `tests/unit/verification` 135 passed, 2 skipped; full regression shows no Verification failure |

## Partially closed

None.

## Unresolved

| ID | Finding | Reason |
|----|---------|--------|
| ENV-01 | Ruff lint not executed | `ruff` is not installed; BLOCKED BY ENVIRONMENT |
| ENV-02 | UI AppTest and browser E2E not executed | `streamlit` and `playwright` are not installed; BLOCKED BY ENVIRONMENT |
| ENV-03 | Attribution of full-regression failures | BASELINE NOT AVAILABLE |

## Not verified

| Item | Reason |
|------|--------|
| Independent acceptance | Performed by a separate auditor |
| Git provenance of the pre-existing working tree | No pre-task baseline commit exists |

## Notes on R3-04

The R2 `SOURCE_COLLECTION_COMPLETION_REPORT.md` line counts (293, 322, 66, 179, 166)
are not reproducible from the files. The R2 sizes and SHA-256 values do match the
files that were unchanged in R3. R3 recomputes every line count directly from the
final file bytes and records the discrepancy here rather than silently replacing
the earlier report.
````

## Artifact: `TASK_7_8_4_R3_TEST_EVIDENCE.md`

````
# TASK 7.8.4-R3 - Test Evidence

Working directory for every command: `C:\projects\backup\1511\AI-ISO27001`.
Python 3.14.0, pytest 9.2.0, Windows.

## T1. Targeted Verification tests

Command:

```powershell
python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider
```

Exit code: `0`

Result: `135 passed, 2 skipped in 0.45s`

The 2 skips are the two symlink-escape tests, which skip when the platform does not
support symlink creation.

Log: not saved separately (short run, full output captured in this report).

## T2. Unit regression

Command:

```powershell
python -m pytest tests/unit -q --tb=short -p no:cacheprovider
```

Exit code: `2`

Result: collection interrupted after 10 errors.

```text
ERROR tests/unit/llm/test_ollama_adapter.py            (httpx)
ERROR tests/unit/test_ai_provider_selection.py         (httpx)
ERROR tests/unit/test_config.py                        (httpx)
ERROR tests/unit/test_e2e08_cleanup_helpers.py         (missing docs.reports.evidence_05_6b_e2e_stabilization)
ERROR tests/unit/test_e2e08_runtime_context.py         (missing docs.reports.evidence_05_6b_e2e_stabilization)
ERROR tests/unit/test_e2e08_smoke.py                   (missing docs.reports.evidence_05_6b_e2e_stabilization)
ERROR tests/unit/test_e2e_harness_integrity.py         (missing sqlite_evidence)
ERROR tests/unit/test_ollama_provider.py               (httpx)
ERROR tests/unit/test_task_05_4_ai_integrity.py        (httpx)
ERROR tests/unit/test_workflow_correlation.py          (httpx)
```

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T2_unit.log`

## T3. Integration regression

Command:

```powershell
python -m pytest tests/integration -q --tb=short -p no:cacheprovider
```

Exit code: `2`

Result: `4 skipped, 9 errors` (collection interrupted).

The 9 collection errors are 8 modules importing `streamlit` and 1 missing
repository artifact (`docs/reports/evidence_05_6b_e2e_stabilization/harness.py`).

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T3_integration.log`

## T4. Full available regression

Command:

```powershell
python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider
```

Exit code: `1`

Result: `8 failed, 2131 passed, 24 skipped, 1 warning, 27 errors in 559.18s`

Classification:

| Class | Count | Cause |
|-------|------:|-------|
| Assertion/execution failures | 8 | `ModuleNotFoundError: httpx` |
| Collection errors | 19 | `httpx` (17) and missing repository modules (2) |
| Setup errors | 8 | `streamlit` missing (browser fixtures) |
| Module-level skips | 4 | `pytest.importorskip("streamlit")` |
| In-test skips | 20 | environment-dependent tests |
| Deselected | 0 | none |

No Verification Architecture test failed. The 8 failures are the same
`tests/unit/runtime/test_default_analyzer.py` (6),
`tests/unit/test_config_safety.py` (1) and `tests/unit/test_diagnostics_service.py` (1)
failures caused by the missing `httpx` dependency.

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T4_full.log`

## T5. Whitespace check

Command:

```powershell
git diff --check
```

Exit code: `0`

Result: no whitespace errors; only informational CRLF/LF warnings for pre-existing
tracked files.

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T5_diffcheck.log`

## T6. Ruff

Command:

```powershell
python -m ruff check src/iso_assistant/verification tests/unit/verification
```

Exit code: `1`

Result:

```text
C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
```

Status: BLOCKED BY ENVIRONMENT. Ruff was not installed and was not installed by this task.

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T6_ruff.log`

## Counter summary

| Counter | T1 | T2 | T3 | T4 |
|---------|----|----|----|----|
| Passed | 135 | - | - | 2131 |
| Failed | 0 | - | - | 8 |
| Skipped | 2 | - | 4 | 24 |
| Errors | 0 | 10 | 9 | 27 |
| Exit code | 0 | 2 | 2 | 1 |

T2 and T3 were interrupted during collection, so no pass/fail totals are reported for them.
````

## Artifact: `TASK_7_8_4_R3_GIT_STATE.md`

````
# TASK 7.8.4-R3 - Git State

## Before changes

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `git status --short` lines | 231 |
| Untracked files | 1,358 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| `git diff --name-status` lines | 40 |
| `git diff --check` | exit 0 |
| R2 manifest verification | 8/8 hashes matched, 0 mismatches |

## After changes

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `git status --short` lines | 231 |
| Untracked files | 1,367 (increase is the new R3 report directory and its logs) |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| `git diff --name-status` lines | 40 |
| `git diff --check` | exit 0 |

## Created files

All files under `docs/reports/milestone_7_8/task_7_8_4_r3/`:

- `TASK_7_8_4_R3_COMPLETION_REPORT.md`
- `TASK_7_8_4_R3_FINDINGS_REGISTER.md`
- `TASK_7_8_4_R3_TEST_EVIDENCE.md`
- `TASK_7_8_4_R3_GIT_STATE.md`
- `TASK_7_8_4_R3_SOURCE_INVENTORY.md`
- `TASK_7_8_4_R3_ARCHITECTURE_DELTA.md`
- `SOURCE_APPENDIX_01.md`
- `TEST_APPENDIX_01.md`
- `SHA256_MANIFEST.txt`
- `TASK_7_8_4_R3_COMPLETE_AUDIT_BUNDLE.md`
- `T2_unit.log`, `T3_integration.log`, `T4_full.log`, `T5_diffcheck.log`, `T6_ruff.log`

## Modified files

| Path | Change |
|------|--------|
| `src/iso_assistant/verification/capabilities.py` | Declaration path containment, TOML structure validation |
| `src/iso_assistant/verification/result.py` | Redact capability requirement names |
| `tests/unit/verification/test_capabilities.py` | R3-01 and R3-02 negative tests |
| `tests/unit/verification/test_result.py` | R3-03 redaction tests |

## Unchanged files (regression evidence)

`regression.py`, `commands.py`, `evaluator.py`, `__init__.py`,
`test_regression.py`, `test_evaluator.py`, `test_catalog.py`, `test_classifier.py`.

## Untracked-count difference

The untracked count rose from 1,358 to 1,367. The difference is the newly created
R3 report directory and its log files. `git status --short` stayed at 231 lines
because the new directory is a single untracked entry. No tracked file was staged
or committed.

## Prohibited operations

No commit, push, branch switch, `git reset`, `git clean`, `git checkout`,
`git restore` or `git stash` was performed. No dependency or lock file was changed.

## Baseline note

BASELINE NOT AVAILABLE - no pre-task baseline commit exists for the pre-existing
working tree, so attribution of the 8 failures and 27 errors cannot be established
from Git alone.
````

## Artifact: `TASK_7_8_4_R3_SOURCE_INVENTORY.md`

````
# TASK 7.8.4-R3 - Source Inventory

Line counts are computed from the final file bytes.

| # | Repository-relative path | Status | Lines | Bytes | SHA-256 | Purpose |
|---|--------------------------|--------|------:|------:|---------|---------|
| 1 | `src/iso_assistant/verification/regression.py` | unchanged | 299 | 10308 | `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E` | R1/R2 regression contract |
| 2 | `src/iso_assistant/verification/capabilities.py` | modified | 423 | 14280 | `FA5B3EB62EEBD12D9E04991FA68A4883287337BA156523B342204D266555B16F` | R3-01 declaration isolation, R3-02 TOML validation |
| 3 | `src/iso_assistant/verification/commands.py` | unchanged | 61 | 2250 | `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149` | R2 workdir redaction |
| 4 | `src/iso_assistant/verification/result.py` | modified | 181 | 7356 | `998FE8205565819AC87B9F8DA6EED6A8DDE249CB39747803CE58F1442C1BA7D0` | R3-03 capability name redaction |
| 5 | `src/iso_assistant/verification/evaluator.py` | unchanged | 170 | 7299 | `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281` | R2 missing optional policy |
| 6 | `src/iso_assistant/verification/__init__.py` | unchanged | 89 | 2499 | `0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800` | R2 export |
| 7 | `tests/unit/verification/test_regression.py` | unchanged | 386 | 14732 | `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213` | R1/R2 regression tests |
| 8 | `tests/unit/verification/test_capabilities.py` | modified | 377 | 14428 | `4542465C5E2F982775CBF75C4D280967D9C969A2CD4972CB4E405DE2A0C86064` | R3-01/R3-02 tests |
| 9 | `tests/unit/verification/test_result.py` | modified | 330 | 11705 | `CABC6A7D954E5EF595F75AB22577891D53622C8A2E5DD50C42EBE08C507FC5BD` | R3-03 tests |
| 10 | `tests/unit/verification/test_evaluator.py` | unchanged | 260 | 9108 | `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520` | R2 evaluator tests |
| 11 | `tests/unit/verification/test_catalog.py` | unchanged | 108 | 3267 | `B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4` | catalog tests |
| 12 | `tests/unit/verification/test_classifier.py` | unchanged | 95 | 3175 | `DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248` | classifier tests |

## R3-04 reconciliation

R2 collection report line counts (293, 322, 66, 179, 166) are not reproducible.
Actual values for the same files are 299, 423, 61, 181, 170 (capabilities.py and
result.py changed in R3). R2 sizes and SHA-256 values for unchanged files match.
````

## Artifact: `TASK_7_8_4_R3_ARCHITECTURE_DELTA.md`

````
# TASK 7.8.4-R3 - Architecture Delta

Changes relative to TASK 7.8.4-R2. No approved semantics were changed beyond the
four remediations.

## 1. Declaration path isolation (R3-01)

- `_resolve_within_root()` is the single containment helper for both declaration
  files and repository artifacts.
- The root and candidate are resolved (following existing symlinks) before the
  containment check.
- Absolute paths outside the root and `..` traversals are rejected.
- A rejected declaration path is never read.
- No current-working-directory fallback is used.
- Outcomes: confirmed declaration, checked absence, missing/unreadable file, and
  escaping path are distinct. Unverifiable cases return `UNKNOWN`.

## 2. TOML structure validation (R3-02)

- `_toml_declares()` validates the type of `project`, `project.dependencies`,
  `project.optional-dependencies`, `dependency-groups`,
  `tool.poetry.dependencies` and `build-system.requires`.
- Structurally invalid documents return `None`, which maps to `UNKNOWN`.
- Invalid structure is never treated as proven absence.
- `check_capability()` does not raise on malformed structures.
- No new runtime dependency was added (`tomllib` is standard library).

## 3. Redaction completeness (R3-03)

- `GateResult.to_dict()` redacts `capability.checks[].name` in addition to
  command argv, command workdir, top-level workdir, explanation, evidence refs,
  limitations and capability details.
- Redaction applies only to caller-supplied secrets; this boundary is documented.
- Serialization does not mutate the source objects.

## 4. Inventory accuracy (R3-04)

- Line counts are recomputed from final file bytes.
- R2 line counts were not reproducible and are recorded as a discrepancy.
- Size and SHA-256 values for files unchanged since R2 match the R2 records.

## 5. Regression

R1/R2 contracts (regression reconciliation, GateResult validation, evaluator
policy, catalog, redaction) are covered by the existing tests, which pass in the
targeted run.
````

## Artifact: `SOURCE_APPENDIX_01.md`

````
# TASK 7.8.4-R3 - Source Appendix 01

Full text of every modified source file.

## `src/iso_assistant/verification/capabilities.py`

- Repository-relative path: `src/iso_assistant/verification/capabilities.py`
- Status: modified
- Lines: 423
- Bytes: 14280
- SHA-256: `FA5B3EB62EEBD12D9E04991FA68A4883287337BA156523B342204D266555B16F`
- Purpose: R3-01 declaration isolation, R3-02 TOML validation

```python
"""Environment capability detection for verification gates.

Detection is strictly read-only: it inspects import specs, executable lookup and
file existence. It never installs packages, downloads browsers or mutates the
environment. Package declaration is never treated as package installation, and
a non-empty ``declared_in`` string is never treated as proof of declaration.

Filesystem checks are anchored to an explicit ``project_root``. When no root is
supplied, artifact checks return ``UNKNOWN`` instead of falling back to the
process current working directory.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from iso_assistant.verification.catalog import (
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
    DEFAULT_CATALOG,
)


class CapabilityState(str, Enum):
    """Outcome of a single capability probe."""

    INSTALLED = "INSTALLED"
    DECLARED_NOT_INSTALLED = "DECLARED_NOT_INSTALLED"
    PACKAGE_NOT_DECLARED = "PACKAGE_NOT_DECLARED"
    EXECUTABLE_PRESENT = "EXECUTABLE_PRESENT"
    EXECUTABLE_MISSING = "EXECUTABLE_MISSING"
    ARTIFACT_PRESENT = "ARTIFACT_PRESENT"
    ARTIFACT_ABSENT = "ARTIFACT_ABSENT"
    UNKNOWN = "UNKNOWN"


SATISFIED_STATES: frozenset[CapabilityState] = frozenset(
    {
        CapabilityState.INSTALLED,
        CapabilityState.EXECUTABLE_PRESENT,
        CapabilityState.ARTIFACT_PRESENT,
    }
)


@dataclass(frozen=True)
class CapabilityCheck:
    """Result of probing one requirement.

    ``declaration_verified`` is ``True`` when the declaration source was read
    and mentions the requirement, ``False`` when it was read and does not, and
    ``None`` when declaration could not be verified.
    """

    requirement: CapabilityRequirement
    state: CapabilityState
    detail: str = ""
    declaration_verified: bool | None = None

    @property
    def satisfied(self) -> bool:
        return self.state in SATISFIED_STATES

    @property
    def blocking(self) -> bool:
        return self.requirement.required and not self.satisfied


@dataclass(frozen=True)
class CapabilityReport:
    """Capability assessment for one gate."""

    gate_id: str
    checks: tuple[CapabilityCheck, ...]

    @property
    def all_satisfied(self) -> bool:
        return all(check.satisfied for check in self.checks if check.requirement.required)

    @property
    def blocking_checks(self) -> tuple[CapabilityCheck, ...]:
        return tuple(check for check in self.checks if check.blocking)

    @property
    def is_blocked(self) -> bool:
        return bool(self.blocking_checks)


_REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def normalize_package_name(name: str) -> str:
    """Normalize a distribution name per PEP 503."""

    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(entry: object) -> str | None:
    """Extract the distribution name from a requirement specifier string."""

    if not isinstance(entry, str):
        return None
    match = _REQUIREMENT_NAME.match(entry)
    return normalize_package_name(match.group(1)) if match else None


def _toml_declares(text: str, name: str) -> bool | None:
    """Return whether a parsed ``pyproject.toml`` declares ``name``.

    ``None`` means the document is syntactically valid but structurally
    unusable, so the declaration cannot be verified. A structurally invalid
    document is never treated as proof of absence.
    """

    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    names: set[str] = set()

    def _add_entries(entries: object) -> bool:
        if not isinstance(entries, list):
            return False
        for entry in entries:
            parsed = _requirement_name(entry)
            if parsed is None:
                return False
            names.add(parsed)
        return True

    project = data.get("project")
    if project is not None:
        if not isinstance(project, dict):
            return None
        dependencies = project.get("dependencies")
        if dependencies is not None and not _add_entries(dependencies):
            return None
        optional = project.get("optional-dependencies")
        if optional is not None:
            if not isinstance(optional, dict):
                return None
            for group in optional.values():
                if not _add_entries(group):
                    return None

    groups = data.get("dependency-groups")
    if groups is not None:
        if not isinstance(groups, dict):
            return None
        for group in groups.values():
            if not _add_entries(group):
                return None

    tool = data.get("tool")
    if tool is not None:
        if not isinstance(tool, dict):
            return None
        poetry = tool.get("poetry")
        if poetry is not None:
            if not isinstance(poetry, dict):
                return None
            poetry_dependencies = poetry.get("dependencies")
            if poetry_dependencies is not None:
                if not isinstance(poetry_dependencies, dict):
                    return None
                for key in poetry_dependencies:
                    names.add(normalize_package_name(str(key)))

    build_system = data.get("build-system")
    if build_system is not None:
        if not isinstance(build_system, dict):
            return None
        requires = build_system.get("requires")
        if requires is not None and not _add_entries(requires):
            return None

    return normalize_package_name(name) in names


def _requirements_declares(text: str, name: str) -> bool:
    """Return whether a ``requirements.txt``-style file declares ``name``."""

    target = normalize_package_name(name)
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        parsed = _requirement_name(line)
        if parsed == target:
            return True
    return False


def _resolve_within_root(project_root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve ``name`` inside ``project_root`` or explain why it escapes.

    Both the root and the candidate are resolved (following existing symlinks)
    before a containment check. Absolute paths and ``..`` segments that leave
    the root are rejected. No current-working-directory fallback is used.
    """

    try:
        root = project_root.resolve(strict=False)
    except OSError as exc:
        return None, f"project root could not be resolved: {type(exc).__name__}"
    raw = Path(name)
    try:
        candidate = (
            raw.resolve(strict=False)
            if raw.is_absolute()
            else (root / raw).resolve(strict=False)
        )
    except OSError as exc:
        return None, f"path could not be resolved: {type(exc).__name__}"
    try:
        candidate.relative_to(root)
    except ValueError:
        return None, "path escapes project root"
    return candidate, ""


def _declaration_mentions(
    project_root: Path | None, declared_in: str | None, name: str
) -> tuple[bool | None, str]:
    """Return whether the declaration source declares ``name`` and how it was read.

    The second element describes the verification method or the reason the
    declaration is unverifiable. ``None`` means the declaration could not be
    verified (no root, escaping path, missing or unreadable file, invalid TOML
    structure). A non-empty ``declared_in`` alone is never proof, and an
    unverifiable declaration is never reported as absence.
    """

    if not declared_in or project_root is None:
        return None, "no declaration source"
    candidate, problem = _resolve_within_root(project_root, declared_in)
    if candidate is None:
        return None, problem
    try:
        if not candidate.is_file():
            return None, "declaration file missing"
        text = candidate.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, f"declaration unreadable ({type(exc).__name__})"

    suffix = Path(declared_in).name.lower()
    if suffix == "pyproject.toml":
        verified = _toml_declares(text, name)
        if verified is None:
            return None, "pyproject.toml structure invalid (tomllib)"
        return verified, "pyproject.toml (tomllib)"
    if suffix.endswith(".txt") or "requirements" in suffix:
        return _requirements_declares(text, name), f"{suffix} (requirement parser)"
    return name in text, f"{suffix} (substring fallback)"


def _artifact_candidate(project_root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve an artifact path inside ``project_root`` (see helper)."""

    return _resolve_within_root(project_root, name)


def check_capability(
    requirement: CapabilityRequirement,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> CapabilityCheck:
    """Probe one requirement without modifying the environment."""

    find_spec = finder or importlib.util.find_spec
    which_path = which or shutil.which
    path_exists = exists

    if requirement.kind is CapabilityKind.PYTHON_PACKAGE:
        try:
            spec = find_spec(requirement.name)
        except (ImportError, ValueError):
            spec = None
        if spec is not None:
            return CapabilityCheck(requirement, CapabilityState.INSTALLED, "import spec found")
        if not requirement.declared_in:
            return CapabilityCheck(
                requirement,
                CapabilityState.PACKAGE_NOT_DECLARED,
                "not importable and no declaration source specified",
                declaration_verified=False,
            )
        verified, method = _declaration_mentions(
            project_root, requirement.declared_in, requirement.name
        )
        if verified is True:
            return CapabilityCheck(
                requirement,
                CapabilityState.DECLARED_NOT_INSTALLED,
                f"declared in {requirement.declared_in} ({method}) but not importable",
                declaration_verified=True,
            )
        if verified is False:
            return CapabilityCheck(
                requirement,
                CapabilityState.PACKAGE_NOT_DECLARED,
                f"declaration source checked ({method}); package not declared",
                declaration_verified=False,
            )
        return CapabilityCheck(
            requirement,
            CapabilityState.UNKNOWN,
            f"declaration could not be verified ({method})",
            declaration_verified=None,
        )

    if requirement.kind is CapabilityKind.EXECUTABLE:
        if which_path(requirement.name):
            return CapabilityCheck(
                requirement, CapabilityState.EXECUTABLE_PRESENT, "found on PATH"
            )
        return CapabilityCheck(
            requirement, CapabilityState.EXECUTABLE_MISSING, "not found on PATH"
        )

    if requirement.kind is CapabilityKind.REPOSITORY_ARTIFACT:
        if project_root is None:
            return CapabilityCheck(
                requirement,
                CapabilityState.UNKNOWN,
                "project root not provided; refusing current-working-directory fallback",
            )
        candidate, problem = _artifact_candidate(project_root, requirement.name)
        if candidate is None:
            return CapabilityCheck(requirement, CapabilityState.UNKNOWN, problem)
        try:
            if path_exists is not None:
                present = path_exists(str(candidate))
            else:
                candidate.stat()
                present = True
        except FileNotFoundError:
            return CapabilityCheck(
                requirement, CapabilityState.ARTIFACT_ABSENT, "path does not exist"
            )
        except OSError as exc:
            return CapabilityCheck(
                requirement,
                CapabilityState.UNKNOWN,
                f"path could not be inspected: {type(exc).__name__}",
            )
        if present:
            return CapabilityCheck(
                requirement, CapabilityState.ARTIFACT_PRESENT, "path exists"
            )
        return CapabilityCheck(
            requirement, CapabilityState.ARTIFACT_ABSENT, "path does not exist"
        )

    return CapabilityCheck(requirement, CapabilityState.UNKNOWN, "unsupported kind")


def detect_gate_capability(
    gate: GateDefinition,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> CapabilityReport:
    checks = tuple(
        check_capability(
            requirement,
            project_root=project_root,
            finder=finder,
            which=which,
            exists=exists,
        )
        for requirement in gate.required_capabilities
    )
    return CapabilityReport(gate_id=gate.gate_id, checks=checks)


def detect_all(
    catalog: GateCatalog = DEFAULT_CATALOG,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> tuple[CapabilityReport, ...]:
    return tuple(
        detect_gate_capability(
            gate,
            project_root=project_root,
            finder=finder,
            which=which,
            exists=exists,
        )
        for gate in catalog
    )


def blocking_summary(reports: Iterable[CapabilityReport]) -> tuple[str, ...]:
    """Return human-readable blocking reasons across reports."""

    reasons: list[str] = []
    for report in reports:
        for check in report.blocking_checks:
            reasons.append(
                f"{report.gate_id}: {check.requirement.name} -> {check.state.value}"
            )
    return tuple(reasons)
```python

## `src/iso_assistant/verification/result.py`

- Repository-relative path: `src/iso_assistant/verification/result.py`
- Status: modified
- Lines: 181
- Bytes: 7356
- SHA-256: `998FE8205565819AC87B9F8DA6EED6A8DDE249CB39747803CE58F1442C1BA7D0`
- Purpose: R3-03 capability name redaction

```python
"""Structured gate result contract.

A result separates the approved evidence status from the technical execution
outcome. Capability checks and exit codes never promote a result to VERIFIED.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from iso_assistant.verification.capabilities import CapabilityReport
from iso_assistant.verification.commands import REDACTED, CommandSpec
from iso_assistant.verification.status import EvidenceStatus, RootCause

OUTCOME_EXECUTED = "EXECUTED"
OUTCOME_NOT_EXECUTED = "NOT_EXECUTED"
OUTCOME_CAPABILITY_CHECK_ONLY = "CAPABILITY_CHECK_ONLY"

_EXECUTED_OUTCOMES = frozenset({OUTCOME_EXECUTED})


@dataclass(frozen=True)
class TestCounts:
    """Technical pytest-style counts, never an evidence status."""

    __test__ = False

    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    deselected: int = 0
    collected: int = 0

    def __post_init__(self) -> None:
        for name in ("passed", "failed", "skipped", "errors", "deselected", "collected"):
            value = getattr(self, name)
            if value < 0:
                raise ValueError(f"TestCounts.{name} must be non-negative")

    @property
    def outcomes(self) -> int:
        return self.passed + self.failed + self.skipped

    def to_dict(self) -> dict[str, int]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "errors": self.errors,
            "deselected": self.deselected,
            "collected": self.collected,
            "outcomes": self.outcomes,
        }


def redact_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    """Replace sensitive substrings in a human-readable string."""

    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, REDACTED)
    return redacted


@dataclass(frozen=True)
class GateResult:
    """Immutable result for one gate execution or assessment."""

    gate_id: str
    status: EvidenceStatus
    technical_outcome: str
    root_cause: RootCause
    explanation: str
    command: CommandSpec | None = None
    workdir: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_seconds: float | None = None
    exit_code: int | None = None
    counts: TestCounts | None = None
    capability: CapabilityReport | None = None
    evidence_refs: tuple[str, ...] = field(default=())
    limitations: tuple[str, ...] = field(default=())
    secrets: tuple[str, ...] = field(default=(), compare=False, repr=False)

    def __post_init__(self) -> None:
        if not self.gate_id:
            raise ValueError("GateResult requires a gate_id")
        if not isinstance(self.status, EvidenceStatus):
            raise ValueError("GateResult status must be an EvidenceStatus")
        if not isinstance(self.root_cause, RootCause):
            raise ValueError("GateResult root_cause must be a RootCause")
        if self.technical_outcome not in {
            OUTCOME_EXECUTED,
            OUTCOME_NOT_EXECUTED,
            OUTCOME_CAPABILITY_CHECK_ONLY,
        }:
            raise ValueError(f"Unsupported technical outcome: {self.technical_outcome}")
        if self.status is EvidenceStatus.VERIFIED:
            if not self.evidence_refs:
                raise ValueError("VERIFIED requires evidence references")
            if self.technical_outcome not in _EXECUTED_OUTCOMES:
                raise ValueError("VERIFIED requires an executed technical outcome")
            if self.exit_code != 0:
                raise ValueError("VERIFIED requires exit code 0")
        if self.status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
            if self.technical_outcome not in _EXECUTED_OUTCOMES:
                raise ValueError(
                    "VERIFIED WITH LIMITATIONS requires an executed technical outcome"
                )
            if self.exit_code != 0:
                raise ValueError("VERIFIED WITH LIMITATIONS requires exit code 0")
            if not self.evidence_refs:
                raise ValueError("VERIFIED WITH LIMITATIONS requires evidence references")
            if not self.limitations:
                raise ValueError(
                    "VERIFIED WITH LIMITATIONS requires at least one concrete limitation"
                )
        if self.status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT and self.root_cause is RootCause.NONE:
            raise ValueError("BLOCKED BY ENVIRONMENT requires a root cause")
        if self.status is EvidenceStatus.NOT_APPLICABLE:
            if self.technical_outcome in _EXECUTED_OUTCOMES:
                raise ValueError("NOT APPLICABLE cannot be an executed outcome")
            if self.root_cause is not RootCause.OUT_OF_SCOPE:
                raise ValueError("NOT APPLICABLE requires root cause OUT_OF_SCOPE")
        if self.status is EvidenceStatus.NOT_VERIFIED and self.technical_outcome in _EXECUTED_OUTCOMES:
            if self.root_cause is RootCause.NONE:
                raise ValueError("Executed but NOT VERIFIED requires a root cause")

    @property
    def executed(self) -> bool:
        return self.technical_outcome in _EXECUTED_OUTCOMES

    def to_dict(self) -> dict[str, Any]:
        """Deterministic, redacted serialization suitable for tests and reports."""

        payload: dict[str, Any] = {
            "gate_id": self.gate_id,
            "status": self.status.value,
            "technical_outcome": self.technical_outcome,
            "root_cause": self.root_cause.value,
            "explanation": redact_text(self.explanation, self.secrets),
            "command": self.command.redact(self.secrets).render() if self.command else None,
            "workdir": redact_text(self.workdir, self.secrets) if self.workdir else None,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": self.duration_seconds,
            "exit_code": self.exit_code,
            "counts": self.counts.to_dict() if self.counts else None,
            "capability": (
                {
                    "gate_id": self.capability.gate_id,
                    "is_blocked": self.capability.is_blocked,
                    "checks": [
                        {
                            "kind": check.requirement.kind.value,
                            "name": redact_text(
                                check.requirement.name, self.secrets
                            ),
                            "state": check.state.value,
                            "required": check.requirement.required,
                            "detail": redact_text(
                                check.detail, self.secrets
                            ),
                            "declaration_verified": check.declaration_verified,
                        }
                        for check in self.capability.checks
                    ],
                }
                if self.capability
                else None
            ),
            "evidence_refs": [redact_text(ref, self.secrets) for ref in self.evidence_refs],
            "limitations": [
                redact_text(item, self.secrets) for item in self.limitations
            ],
        }
        return payload
```python
````

## Artifact: `TEST_APPENDIX_01.md`

````
# TASK 7.8.4-R3 - Test Appendix 01

Full text of every modified test file.

## `tests/unit/verification/test_capabilities.py`

- Repository-relative path: `tests/unit/verification/test_capabilities.py`
- Status: modified
- Lines: 377
- Bytes: 14428
- SHA-256: `4542465C5E2F982775CBF75C4D280967D9C969A2CD4972CB4E405DE2A0C86064`
- Purpose: R3-01/R3-02 tests

```python
"""Tests for read-only capability detection (TASK 7.8.4-R2)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from iso_assistant.verification.capabilities import (
    CapabilityState,
    check_capability,
    detect_all,
)
from iso_assistant.verification.catalog import (
    CapabilityKind,
    CapabilityRequirement,
    DEFAULT_CATALOG,
)

ROOT = Path(__file__).resolve().parents[3]


def _package(name: str, declared_in: str | None = None) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.PYTHON_PACKAGE, name, declared_in=declared_in)


def _artifact(name: str) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, name)


def test_installed_dependency() -> None:
    check = check_capability(_package("pytest"))
    assert check.state is CapabilityState.INSTALLED
    assert check.satisfied


def test_missing_declared_dependency_is_verified_against_declaration_source() -> None:
    check = check_capability(
        _package("httpx", declared_in="pyproject.toml"), project_root=ROOT
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True
    assert check.blocking


def test_declaration_is_not_proof_without_project_root() -> None:
    check = check_capability(_package("httpx", declared_in="pyproject.toml"))
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None


def test_declaration_source_without_mention_is_package_not_declared() -> None:
    check = check_capability(
        _package("definitely-not-declared", declared_in="pyproject.toml"),
        project_root=ROOT,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declared_package_absent_from_environment(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['synthetic-declared-only']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-declared-only", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_package_absent_from_checked_declaration(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['other-package']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-absent", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declaration_file_missing_is_unknown(tmp_path: Path) -> None:
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "missing" in check.detail


def test_declaration_file_unreadable_is_unknown(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\ndependencies = []\n", encoding="utf-8")

    def _raise(*args: object, **kwargs: object) -> str:
        raise OSError("denied")

    monkeypatch.setattr(Path, "read_text", _raise)
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "unreadable" in check.detail


def test_declaration_substring_fallback_is_not_exact(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "synthetic-package-extra==1.0\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-package", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_missing_executable() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "definitely-not-real-exe")
    check = check_capability(requirement)
    assert check.state is CapabilityState.EXECUTABLE_MISSING


def test_missing_repository_artifact_with_root() -> None:
    check = check_capability(
        _artifact("docs/reports/does-not-exist-7-8-4-r2"), project_root=ROOT
    )
    assert check.state is CapabilityState.ARTIFACT_ABSENT


def test_repository_artifact_without_root_is_unknown() -> None:
    check = check_capability(_artifact("docs/reports/anything"))
    assert check.state is CapabilityState.UNKNOWN
    assert "project root" in check.detail


def test_absolute_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "inside.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact(str(tmp_path / "inside.txt")), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_absolute_path_outside_root_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-7-8-4-r2.txt"
    check = check_capability(_artifact(str(outside)), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_relative_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "file.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact("docs/file.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_parent_traversal_outside_root_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_multi_level_parent_traversal_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_symlink_escape_is_rejected_when_supported(tmp_path: Path) -> None:
    outside_dir = tmp_path.parent / "outside-dir-7-8-4-r2"
    outside_dir.mkdir(exist_ok=True)
    (outside_dir / "secret.txt").write_text("x", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported on this platform")
    check = check_capability(_artifact("link/secret.txt"), project_root=root)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_filesystem_access_error_is_unknown(tmp_path: Path) -> None:
    def _denied(value: str) -> bool:
        raise OSError("denied")

    check = check_capability(_artifact("anything.txt"), project_root=tmp_path, exists=_denied)
    assert check.state is CapabilityState.UNKNOWN
    assert "could not be inspected" in check.detail


def test_unknown_capability_kind() -> None:
    requirement = CapabilityRequirement("UNKNOWN_KIND", "mystery")  # type: ignore[arg-type]
    check = check_capability(requirement)
    assert check.state is CapabilityState.UNKNOWN


def test_detection_does_not_modify_environment() -> None:
    env_before = dict(os.environ)
    path_before = list(sys.path)
    detect_all(DEFAULT_CATALOG, project_root=ROOT)
    assert dict(os.environ) == env_before
    assert list(sys.path) == path_before


def test_same_root_is_stable_across_working_directories(tmp_path, monkeypatch) -> None:
    first = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    monkeypatch.chdir(tmp_path)
    second = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    assert first.state is second.state is CapabilityState.ARTIFACT_ABSENT


def test_declaration_is_not_installation() -> None:
    declared = check_capability(_package("httpx", declared_in="pyproject.toml"))
    installed = check_capability(_package("httpx"))
    assert declared.state is not CapabilityState.INSTALLED
    assert installed.state is CapabilityState.PACKAGE_NOT_DECLARED
def test_declaration_parent_traversal_is_rejected(tmp_path: Path, monkeypatch) -> None:
    outside = tmp_path.parent / "outside-declaration-7-8-4-r3.toml"
    outside.write_text("[project]\ndependencies = ['synthetic']\n", encoding="utf-8")
    calls: list[str] = []
    original = Path.read_text

    def _spy(self, *args, **kwargs):
        calls.append(str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _spy)
    check = check_capability(
        _package("synthetic", declared_in="../outside-declaration-7-8-4-r3.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "escapes project root" in check.detail
    assert calls == []


def test_declaration_absolute_outside_root_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-absolute-7-8-4-r3.toml"
    outside.write_text("[project]\ndependencies = ['synthetic']\n", encoding="utf-8")
    check = check_capability(
        _package("synthetic", declared_in=str(outside)),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_declaration_absolute_inside_root_is_accepted(tmp_path: Path) -> None:
    inside = tmp_path / "pyproject.toml"
    inside.write_text("[project]\ndependencies = ['synthetic-inside']\n", encoding="utf-8")
    check = check_capability(
        _package("synthetic-inside", declared_in=str(inside)),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_declaration_symlink_escape_is_rejected(tmp_path: Path) -> None:
    outside_dir = tmp_path.parent / "outside-decl-dir-7-8-4-r3"
    outside_dir.mkdir(exist_ok=True)
    (outside_dir / "pyproject.toml").write_text(
        "[project]\ndependencies = ['synthetic']\n", encoding="utf-8"
    )
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported on this platform")
    check = check_capability(
        _package("synthetic", declared_in="link/pyproject.toml"),
        project_root=root,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_declaration_read_error_is_unknown(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\ndependencies = []\n", encoding="utf-8")

    def _raise(*args: object, **kwargs: object) -> str:
        raise OSError("denied")

    monkeypatch.setattr(Path, "read_text", _raise)
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "unreadable" in check.detail


def _declaration_check(tmp_path: Path, body: str) -> object:
    (tmp_path / "pyproject.toml").write_text(body, encoding="utf-8")
    return check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )


def test_toml_project_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, 'project = "not-a-table"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
    assert "structure invalid" in check.detail  # type: ignore[attr-defined]


def test_toml_dependencies_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[project]\ndependencies = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_optional_dependencies_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, "[project]\noptional-dependencies = []\n")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_dependency_groups_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, 'dependency-groups = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_poetry_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[tool]\npoetry = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_build_system_requires_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[build-system]\nrequires = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_valid_toml_is_still_recognized(tmp_path: Path) -> None:
    check = _declaration_check(
        tmp_path, "[project]\ndependencies = ['synthetic']\n"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]
    assert check.declaration_verified is True  # type: ignore[attr-defined]


def test_check_capability_does_not_raise_on_malformed_toml(tmp_path: Path) -> None:
    bodies = [
        'project = "x"\n',
        "[project]\ndependencies = 1\n",
        "[project]\noptional-dependencies = 1\n",
        "dependency-groups = 1\n",
        "[tool]\npoetry = 1\n",
        "[build-system]\nrequires = 1\n",
    ]
    for body in bodies:
        check = _declaration_check(tmp_path, body)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
```python

## `tests/unit/verification/test_result.py`

- Repository-relative path: `tests/unit/verification/test_result.py`
- Status: modified
- Lines: 330
- Bytes: 11705
- SHA-256: `CABC6A7D954E5EF595F75AB22577891D53622C8A2E5DD50C42EBE08C507FC5BD`
- Purpose: R3-03 tests

```python
"""Tests for the gate result contract (TASK 7.8.4)."""

from __future__ import annotations

import json

import pytest

from iso_assistant.verification.capabilities import CapabilityCheck, CapabilityReport, CapabilityState
from iso_assistant.verification.catalog import CapabilityKind, CapabilityRequirement
from iso_assistant.verification.commands import CommandSpec
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
    TestCounts,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause


def _result(**overrides: object) -> GateResult:
    base = dict(
        gate_id="G1",
        status=EvidenceStatus.VERIFIED,
        technical_outcome=OUTCOME_EXECUTED,
        root_cause=RootCause.NONE,
        explanation="all unit tests passed",
        exit_code=0,
        evidence_refs=("appendices/C1.txt",),
    )
    base.update(overrides)
    return GateResult(**base)  # type: ignore[arg-type]


def test_valid_result_construction() -> None:
    result = _result()
    assert result.status is EvidenceStatus.VERIFIED
    assert result.executed


def test_invalid_status_rejected() -> None:
    with pytest.raises(ValueError):
        _result(status="PASS")


def test_missing_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=())


def test_zero_exit_without_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=(), technical_outcome=OUTCOME_NOT_EXECUTED)


def test_nonzero_exit_cannot_be_verified() -> None:
    with pytest.raises(ValueError):
        _result(exit_code=1)


def test_blocked_requires_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialization_is_deterministic() -> None:
    first = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    second = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    assert first == second
    assert list(first) == list(second)


def test_sensitive_values_are_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest", "--token", "sk-secret")),
        explanation="failed with sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["command"]
    assert "sk-secret" not in payload["explanation"]
    assert "***REDACTED***" in payload["command"]


def test_verified_with_limitations_requires_execution() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            exit_code=None,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_zero_exit() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            exit_code=1,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_concrete_limitation() -> None:
    with pytest.raises(ValueError):
        _result(status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS, limitations=())


def test_verified_with_limitations_valid() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("browser E2E not executed",),
    )
    assert result.status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_not_applicable_cannot_be_executed() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            root_cause=RootCause.OUT_OF_SCOPE,
            evidence_refs=(),
        )


def test_not_applicable_requires_out_of_scope_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialized_sensitive_fields_are_redacted() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("token sk-secret leaked",),
        evidence_refs=("appendices/sk-secret.txt",),
        workdir="C:\\users\\sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["workdir"]
    assert all("sk-secret" not in ref for ref in payload["evidence_refs"])
    assert all("sk-secret" not in item for item in payload["limitations"])

def test_counts_reject_negative_values() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)


def _capability(detail: str) -> CapabilityReport:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "synthetic-tool")
    return CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING, detail),),
    )


def test_secret_in_every_field_is_absent_from_whole_payload() -> None:
    secret = "sk-synthetic-0001"
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        command=CommandSpec(("python", "-m", "pytest", secret), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        explanation=f"failed with {secret}",
        evidence_refs=(f"appendices/{secret}.txt",),
        limitations=(f"token {secret} leaked",),
        capability=_capability(f"missing {secret}"),
        secrets=(secret,),
    )
    payload = result.to_dict()
    serialized = json.dumps(payload, sort_keys=True)
    assert secret not in serialized
    assert "***REDACTED***" in serialized


def test_secret_only_in_workdir_is_redacted_in_command_and_workdir() -> None:
    secret = "sk-synthetic-0002"
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        secrets=(secret,),
    )
    payload = result.to_dict()
    assert secret not in payload["command"]
    assert secret not in payload["workdir"]
    assert "***REDACTED***" in payload["command"]
    assert "***REDACTED***" in payload["workdir"]


def test_command_spec_redact_covers_workdir_without_mutating_original() -> None:
    secret = "sk-synthetic-0003"
    original = CommandSpec(("python", secret), workdir=f"C:\\tmp\\{secret}")
    redacted = original.redact((secret,))
    assert original.argv == ("python", secret)
    assert original.workdir == f"C:\\tmp\\{secret}"
    assert secret not in redacted.render()
    assert "***REDACTED***" in redacted.render()


def test_multiple_secrets_are_all_redacted() -> None:
    first = "sk-synthetic-0004"
    second = "sk-synthetic-0005"
    result = _result(
        command=CommandSpec(("python", first, second), workdir=f"C:\\{first}\\{second}"),
        explanation=f"{first} and {second}",
        secrets=(first, second),
    )
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert first not in serialized
    assert second not in serialized


def test_empty_secret_list_leaves_payload_unchanged() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir="C:\\tmp"),
        explanation="plain text",
        secrets=(),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest (workdir=C:\\tmp)"
    assert payload["explanation"] == "plain text"


def test_strings_without_secrets_are_not_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest")),
        explanation="all good",
        secrets=("sk-synthetic-0006",),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest"
    assert payload["explanation"] == "all good"
def test_secret_in_capability_requirement_name_is_redacted() -> None:
    secret = "sk-synthetic-0101"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"docs/{secret}/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, "missing"),),
    )
    result = _result(capability=capability, secrets=(secret,))
    payload = result.to_dict()
    serialized = json.dumps(payload, sort_keys=True)
    assert secret not in serialized
    assert "***REDACTED***" in serialized
    assert requirement.name == f"docs/{secret}/file.toml"


def test_secret_in_capability_name_and_other_fields_is_redacted() -> None:
    secret = "sk-synthetic-0102"
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, secret)
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING, secret),),
    )
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        command=CommandSpec(("python", secret), workdir=f"C:\\{secret}"),
        workdir=f"C:\\{secret}",
        explanation=secret,
        evidence_refs=(f"appendices/{secret}.txt",),
        limitations=(secret,),
        capability=capability,
        secrets=(secret,),
    )
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert secret not in serialized


def test_multiple_secrets_including_capability_name_are_redacted() -> None:
    first = "sk-synthetic-0103"
    second = "sk-synthetic-0104"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"{first}/{second}")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability, secrets=(first, second))
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert first not in serialized
    assert second not in serialized


def test_no_secrets_leaves_capability_name_unchanged() -> None:
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, "docs/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability, secrets=())
    payload = result.to_dict()
    assert payload["capability"]["checks"][0]["name"] == "docs/file.toml"


def test_empty_secret_list_with_capability_name() -> None:
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, "docs/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability)
    first = result.to_dict()
    second = result.to_dict()
    assert first == second
    assert first["capability"]["checks"][0]["name"] == "docs/file.toml"


def test_repeated_serialization_does_not_mutate_capability() -> None:
    secret = "sk-synthetic-0105"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"docs/{secret}")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, secret),),
    )
    result = _result(capability=capability, secrets=(secret,))
    first = result.to_dict()
    second = result.to_dict()
    assert first == second
    assert capability.checks[0].requirement.name == f"docs/{secret}"
    assert capability.checks[0].detail == secret
```python
````

## Artifact: `T2_unit.log`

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
10 errors in 6.45s
````

## Artifact: `T3_integration.log`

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
4 skipped, 9 errors in 3.81s
````

## Artifact: `T4_full.log`

````
........................................................................ [  3%]
........................................................................ [  6%]
........................................................................ [  9%]
........................................................................ [ 13%]
........................................................................ [ 16%]
........................................................................ [ 19%]
........................................................................ [ 23%]
........................................................................ [ 26%]
........................................................................ [ 29%]
........................................................................ [ 33%]
.....................................................................FFF [ 36%]
FFF..................................................................... [ 39%]
........................................................................ [ 43%]
.....................................s..............sss......s.......... [ 46%]
.................................F...................................... [ 49%]
.........................................s................sss........... [ 53%]
.....................F.................................................. [ 56%]
...................................................................ss... [ 59%]
........................................................................ [ 63%]
........................................................................ [ 66%]
........................................................................ [ 69%]
........................................................................ [ 73%]
....................................s........s.......................... [ 76%]
........................................................................ [ 79%]
........................................................EEEEEEEEs....... [ 83%]
............................................ssss........................ [ 86%]
........................................................................ [ 89%]
........................................................................ [ 93%]
.................................................................s...... [ 96%]
.....................s.................................................. [ 99%]
.......                                                                  [100%]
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
8 failed, 2131 passed, 24 skipped, 1 warning, 27 errors in 559.18s (0:09:19)
````

## Artifact: `T5_diffcheck.log`

````
git : warning: in the working copy of '.env.example', LF will be replaced by CRLF the next time Git touches it
At line:4 char:41
+ cd C:\projects\backup\1511\AI-ISO27001; git diff --check 2>&1 | Tee-O ...
+                                         ~~~~~~~~~~~~~~~~~~~~~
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

## Artifact: `T6_ruff.log`

````
python : C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
At line:4 char:177
+ ... TEXITCODE"; python -m ruff check src/iso_assistant/verification tests ...
+                 ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (C:\Users\home\A...dule named ruff:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
````

## Artifact: `SHA256_MANIFEST.txt`

````
7D5B519DBC8C96B4152F26C507586A39E3974D9B67C1865DA32EEE5846AC9B8B  TASK_7_8_4_R3_COMPLETION_REPORT.md
5E3F296F7BF6074DC1FC0C8414EBD66BC97E61C9E1B1CBBDF1418296101629E8  TASK_7_8_4_R3_FINDINGS_REGISTER.md
B6C93D1EFED5E9F68E7B23AC1D3328CC9750651736E915C7B576D716C7480711  TASK_7_8_4_R3_TEST_EVIDENCE.md
492FE72F8803A8F2249235708A11FCC324C37A9D43EA73548B9FADC9A65CA911  TASK_7_8_4_R3_GIT_STATE.md
5FAC579A4EA7CF56B60A518AD80CC8EC02EDA502CDBCE037334895A28A785BDA  TASK_7_8_4_R3_SOURCE_INVENTORY.md
490B43D2483139C03FC13301D484D13EA436365D622DA60F5A7B1C00DD4C874D  TASK_7_8_4_R3_ARCHITECTURE_DELTA.md
650665244C06A33917C05ED3530B0121F9EC26420792BE91C2925791E35225A9  SOURCE_APPENDIX_01.md
DD9E37342C9EE934662BB038AB1380FD97417C2F05B225203CF69BC38F9F1CDF  TEST_APPENDIX_01.md
BD10FA8F542F3C8B8418D34EFF56630EADF09710BFF87229D6532A635F04878A  T2_unit.log
1A9246A5A246AB476F96CD473B82954E998AD324EC84F0BEDF572EB6130D145F  T3_integration.log
AC2E3EF88CD09A8FA9BE95623BCF4A056E6FEC90F523201292522317987DD59C  T4_full.log
ADDBC1F9AAA57A9811546DF7E2BC3FE070F16DB7E5ECCB59444CA039C034E9BE  T5_diffcheck.log
9A6ED2AF7B174B6B08EF099286CABB7DFED8AB7F3F01F5E736B8DEE6457FF82D  T6_ruff.log
````
