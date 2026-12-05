# TASK 7.8.4-R4 Remediation Complete Bundle

- Generated (UTC): 2026-12-02T08:56:24.261574+00:00
- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Scope: five audit findings R4-AUD-01..05; no full sources embedded.

## Included artifacts

- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_REPORT.md` (remediation report)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_DIFFS.md` (BEFORE/AFTER diffs)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_TESTS.md` (test results)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_GIT_STATE.md` (final Git snapshot)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T1_targeted.log` (targeted log)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_unit.log` (unit log)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_integration.log` (integration log)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_full.log` (full log)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_diffcheck.log` (diff check log)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_ruff.log` (ruff log)
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md` (corrected G3/G4 evidence)
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md` (restored ENV findings)
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md` (corrected source manifest)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_MANIFEST.txt` (manifest)

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_REPORT.md` (remediation report)

````
# TASK 7.8.4-R4 Remediation Report

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Task status | BLOCKED BY ENVIRONMENT |
| Acceptance | Independent review required; not claimed |

## Findings

| ID | Problem | Fix | Test | Result | Residual |
|----|---------|-----|------|--------|----------|
| R4-AUD-01 | Fallback parser accepted name-like prefixes; requirements parser turned malformed entries into `False` | Full-string fallback regex; requirements parser returns `None` for malformed/unsupported entries and includes | `test_fallback_parser_*`, `test_requirements_*` | 159 passed, 2 skipped | Fallback is a conservative subset when `packaging` absent |
| R4-AUD-02 | G3/G4 cited R3 evidence | Re-pointed to R2 test-evidence report; no R4 re-run claimed | n/a | n/a | G3/G4 remain R2 evidence |
| R4-AUD-03 | Historical ENV findings lost | Restored ENV-01/02/03 with mapping to R4-04/R4-05 | n/a | n/a | None |
| R4-AUD-04 | Manifest incomplete | Remediation manifest includes all artifacts and the R4 source manifest; exclusions stated | machine check | 13/13 hashes | Bundle hash reported here, not embedded |
| R4-AUD-05 | No final Git snapshot | Final snapshot after artifacts | `git status` etc. | exit 0 | Untracked count varies with report files |

## Verification

| Command | Exit | Result |
|---------|-----:|--------|
| `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 159 passed, 2 skipped |
| `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors |
| `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors |
| `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2155 passed, 24 skipped, 27 errors |
| `git diff --check` | 0 | clean |
| `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT |

## Blockers

`httpx`, `streamlit`, `playwright`, `ruff` absent; evidence artifacts missing. No dependency installed, no test weakened. Full acceptance remains BLOCKED BY ENVIRONMENT.

## Changed files

- `src/iso_assistant/verification/capabilities.py`
- `tests/unit/verification/test_capabilities.py`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md`
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_DIFFS.md` (BEFORE/AFTER diffs)

````
# TASK 7.8.4-R4 Remediation Diffs

## A. PEP 508 fallback parser

File: `src/iso_assistant/verification/capabilities.py`

BEFORE (lines 98-119):

```python
_REQUIREMENT_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")
_SPECIFIER_START = frozenset("[<>=!~; ")


def normalize_package_name(name: str) -> str:
    """Normalize a distribution name per PEP 503."""

    return re.sub(r"[-_.]+", "-", name).lower()


def _fallback_requirement_name(text: str) -> str | None:
    """Conservative PEP 508 subset used only when ``packaging`` is unavailable."""

    match = _REQUIREMENT_NAME.match(text)
    if not match:
        return None
    remainder = text[match.end():]
    if remainder:
        stripped = remainder.strip()
        if not stripped or stripped[0] not in _SPECIFIER_START:
            return None
    return normalize_package_name(match.group(1))
```

AFTER (lines 98-124):

```python
_FALLBACK_REQUIREMENT = re.compile(
    r"""^\s*
    (?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)
    \s*(?:\[[A-Za-z0-9][A-Za-z0-9._,-]*\])?
    \s*(?:(?:===|==|!=|<=|>=|<|>|~=)\s*[^;,\s]+
        (?:\s*,\s*(?:===|==|!=|<=|>=|<|>|~=)\s*[^;,\s]+)*)?
    \s*(?:;\s*\S.*)?
    \s*$""",
    re.VERBOSE,
)


def normalize_package_name(name: str) -> str:
    """Normalize a distribution name per PEP 503."""

    return re.sub(r"[-_.]+", "-", name).lower()


def _fallback_requirement_name(text: str) -> str | None:
    """Conservative PEP 508 subset used only when ``packaging`` is unavailable.

    The whole string must match; a name-like prefix with trailing garbage is
    rejected and reported as unverifiable rather than as a valid requirement.
    """

    match = _FALLBACK_REQUIREMENT.match(text)
    return normalize_package_name(match.group("name")) if match else None
```

Reason: a name-like prefix with trailing garbage must not be accepted.

## B. Requirements parser and includes

File: `src/iso_assistant/verification/capabilities.py`

BEFORE (lines 252-263):

```python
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
```

AFTER (lines 252-304):

```python
def _requirements_declares(
    name: str,
    *,
    project_root: Path,
    declared_in: str,
    seen: set[Path] | None = None,
) -> bool | None:
    """Return whether a requirements file declares ``name``.

    ``None`` means the file or an include is missing, unreadable, cyclic,
    outside the project root, or contains an unsupported or malformed entry.
    A malformed entry is never reported as proven absence.
    """

    if seen is None:
        seen = set()
    current, _ = _resolve_within_root(project_root, declared_in)
    if current is None or current in seen:
        return None
    seen.add(current)
    try:
        content = current.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    target = normalize_package_name(name)
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("-"):
            parts = line.split(None, 1)
            option = parts[0]
            if option not in {"-r", "--requirement", "-c", "--constraint"}:
                return None
            if len(parts) < 2:
                return None
            nested, _ = _resolve_within_root(
                project_root, str(current.parent / parts[1].strip())
            )
            if nested is None:
                return None
            outcome = _requirements_declares(
                name,
                project_root=project_root,
                declared_in=str(nested),
                seen=seen,
            )
            if outcome is None:
                return None
            if outcome:
                return True
            continue
        parsed = _requirement_name(line)
        if parsed is None:
            return None
        if parsed == target:
            return True
    return False
```

Reason: malformed or unsupported entries and includes must yield `UNKNOWN`, not `PACKAGE_NOT_DECLARED`; includes are resolved inside `project_root` with cycle protection.

## C. Declaration dispatch

File: `src/iso_assistant/verification/capabilities.py`

BEFORE (line 365 in R4):

```python
    if suffix.endswith(".txt") or "requirements" in suffix:
        return _requirements_declares(text, name), f"{suffix} (requirement parser)"
```

AFTER (lines 371-377):

```python
    if suffix.endswith(".txt") or "requirements" in suffix:
        verified = _requirements_declares(
            name, project_root=project_root, declared_in=declared_in
        )
        if verified is None:
            return None, f"{suffix} (requirement parser; unverifiable)"
        return verified, f"{suffix} (requirement parser)"
```

Reason: propagate `UNKNOWN` with a diagnostic.

## D. Tests

File: `tests/unit/verification/test_capabilities.py`

BEFORE: ended at line 497 (R4).

AFTER: lines 500-597 add fallback-branch, malformed declaration, nested/missing/cyclic include, unsupported option and outside-root include tests. Existing `test_pep508_requirement_file_option_is_skipped` now creates the included `requirements.txt`.

Reason: cover the fallback branch and conservative include handling.

## E. G3/G4 evidence

File: `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md`

BEFORE:

```text
| G3 | ... | F1_targeted.log (R3 run) | VERIFIED | none |
| G4 | ... | R3 run | VERIFIED | none |
```

AFTER:

```text
| G3 | ... | docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md (R2 T4) | VERIFIED | none |
| G4 | ... | docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md (R2 T5) | VERIFIED | none |
```

Reason: cite the actual R2 evidence; no R4 re-run is claimed.

## F. ENV findings

File: `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md`

BEFORE: only R4-04/R4-05.

AFTER: ENV-01/02/03 rows restored plus mapping table (ENV-01 -> R4-04 lint, ENV-02 -> R4-04 UI/browser, ENV-03 -> R4-05).

Reason: preserve historical IDs.

## G. Source manifest

File: `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md`

BEFORE: artifact table omitted the source manifest and stated exclusions ambiguously.

AFTER: corrected artifact inventory appended; manifest and bundle excluded to avoid recursion; bundle hash recorded in the remediation report.

Reason: remove the manifest inconsistency without recursive self-hashing.
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_TESTS.md` (test results)

````
# TASK 7.8.4-R4 Remediation Tests

Working directory: `C:\projects\backup\1511\AI-ISO27001`.

| # | Command | Exit | Result | Log |
|---|---------|-----:|--------|-----|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 159 passed, 2 skipped | `T1_targeted.log` |
| T2a | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors | `T2_unit.log` |
| T2b | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors | `T2_integration.log` |
| T2c | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2155 passed, 24 skipped, 27 errors | `T2_full.log` |
| T3a | `git diff --check` | 0 | clean | `T3_diffcheck.log` |
| T3b | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT (`No module named ruff`) | `T3_ruff.log` |

## New tests

- `test_fallback_parser_accepts_valid_requirement`
- `test_fallback_parser_rejects_trailing_garbage`
- `test_fallback_parser_rejects_malformed_extras`
- `test_fallback_parser_rejects_malformed_marker`
- `test_requirements_nested_include_is_declared`
- `test_requirements_missing_include_is_unknown`
- `test_requirements_cyclic_include_is_unknown`
- `test_requirements_unsupported_option_is_unknown`
- `test_requirements_malformed_entry_is_unknown`
- `test_requirements_include_outside_root_is_unknown`

## Classification

- T2a/T2b: collection errors only; no pass/fail totals.
- T2c: 19 collection + 8 setup = 27 errors; 8 execution failures (`httpx`); 24 skipped (4 module + 20 in-test).
- T3b: genuine missing dependency, not a PowerShell artefact.
- Pre-existing status: NOT VERIFIED (no baseline).
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_GIT_STATE.md` (final Git snapshot)

````
# TASK 7.8.4-R4 Remediation Git State

## Before remediation (end of R4)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged | 0 |
| `git status --short` lines | 231 |
| Untracked files | 1,396 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |

## After remediation code changes (before report artifacts)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged | 0 |
| Modified tracked files | 40 (pre-existing) |
| `git status --short` lines | 229 |
| Untracked files | 1,402 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| `git diff --name-status` lines | 40 |
| `git diff --check` | exit 0 |

## Untracked-count explanation

- 1,375 -> 1,390: R4 log files and the first R4 report files.
- 1,390 -> 1,396: remaining R4 reports, manifest, source manifest and bundle.
- 1,396 -> 1,402: remediation log files created before this report.
- The remediation report files are created after this measurement and add to the final count.

`git status --short` line count varies (231 -> 229) because untracked directories are reported as single entries and some generated files are grouped; no tracked file was added, staged or removed.

## R4/remediation-created files

- `docs/reports/milestone_7_8/task_7_8_4_r4/` (historical R4 bundle, unchanged by remediation)
- `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/` (this remediation package)

## R4-modified files

- `src/iso_assistant/verification/capabilities.py`
- `tests/unit/verification/test_capabilities.py`

## R4 report files corrected by remediation

- `TASK_7_8_4_R4_GATE_ASSESSMENT.md`
- `TASK_7_8_4_R4_FINDINGS_REGISTER.md`
- `TASK_7_8_4_R4_SOURCE_MANIFEST.md`

## Unrelated user changes

The 40 tracked modifications/deletions and pre-existing untracked files predate R4 and are preserved. Remediation did not stage, commit, revert or delete any user change.

## Prohibited operations

No commit, push, branch switch, `git reset`, `git clean`, `git checkout`, `git restore` or `git stash`. No dependency or lock file changed.

## Baseline

BASELINE NOT AVAILABLE - pre-existing status of the 8 failures and 27 errors is NOT VERIFIED.
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T1_targeted.log` (targeted log)

````
.................s........s............................................. [ 44%]
........................................................................ [ 89%]
.................                                                        [100%]
159 passed, 2 skipped in 1.91s
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_unit.log` (unit log)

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
10 errors in 3.36s
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_integration.log` (integration log)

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
4 skipped, 9 errors in 2.78s
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_full.log` (full log)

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
........................................................................ [ 32%]
.....................................................................FFF [ 36%]
FFF..................................................................... [ 39%]
........................................................................ [ 42%]
.....................................s..............sss......s.......... [ 46%]
.................................F...................................... [ 49%]
.........................................s................sss........... [ 52%]
.....................F.................................................. [ 55%]
...................................................................ss... [ 59%]
........................................................................ [ 62%]
........................................................................ [ 65%]
........................................................................ [ 69%]
........................................................................ [ 72%]
....................................s........s.......................... [ 75%]
........................................................................ [ 78%]
........................................................................ [ 82%]
........EEEEEEEEs...................................................ssss [ 85%]
........................................................................ [ 88%]
........................................................................ [ 92%]
........................................................................ [ 95%]
.................s...........................s.......................... [ 98%]
...............................                                          [100%]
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
8 failed, 2155 passed, 24 skipped, 1 warning, 27 errors in 576.38s (0:09:36)
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_diffcheck.log` (diff check log)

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

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_ruff.log` (ruff log)

````
python : C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
At line:4 char:189
+ ... TEXITCODE"; python -m ruff check src/iso_assistant/verification tests ...
+                 ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (C:\Users\home\A...dule named ruff:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md` (corrected G3/G4 evidence)

````
# TASK 7.8.4-R4 - G1-G9 Gate Assessment

Mandatory/optional designations are taken from the existing catalog and were not changed.

| Gate | Name | Mandatory | Procedure | Executed | Exit | Counts | Evidence | Status | Blocker |
|------|------|-----------|-----------|----------|------|--------|----------|--------|---------|
| G1 | Unit tests | yes | `python -m pytest tests/unit` | yes | 2 | 10 collection errors | `F2_unit.log` | BLOCKED BY ENVIRONMENT | `httpx`, missing evidence package, `sqlite_evidence` |
| G2 | Integration tests | yes | `python -m pytest tests/integration` | yes | 2 | 4 skipped, 9 collection errors | `F2_integration.log` | BLOCKED BY ENVIRONMENT | `streamlit`, missing `harness.py` |
| G3 | Migration tests | yes | `python -m pytest tests/unit/test_migrations.py` | yes (R2) | 0 | 10 passed | `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md` (R2 T4) | VERIFIED | none |
| G4 | Concurrency / project integrity | yes | `python -m pytest tests/integration/services/test_project_integrity.py` | yes (R2) | 0 | 7 passed | `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md` (R2 T5) | VERIFIED | none |
| G5 | Whitespace / patch integrity | yes | `git diff --check` | yes | 0 | no errors | `F3_diffcheck.log` | VERIFIED | none |
| G6 | Lint | yes | `ruff check .` | no | 1 | `No module named ruff` | `F3_ruff.log` | BLOCKED BY ENVIRONMENT | `ruff` not installed |
| G7 | UI AppTest | yes | `python -m pytest tests/integration/ui` | no | - | not run | - | BLOCKED BY ENVIRONMENT | `streamlit` not installed |
| G8 | Browser E2E | yes | `python -m pytest tests/integration/browser` | partial | - | 8 setup errors | `F2_full.log` | BLOCKED BY ENVIRONMENT | `playwright`, `streamlit` not installed |
| G9 | HTTP-related verification | yes | `python -m pytest tests/unit/llm tests/unit/test_ollama_provider.py` | no | - | not run | - | BLOCKED BY ENVIRONMENT | `httpx` not installed |

## Notes

- G3 and G4 were executed in R2, not in R4. Their evidence is the R2 test-evidence report (10 passed and 7 passed, exit 0). R4 did not re-run them and does not claim a new execution.
- G1 and G2 were executed in R4 and failed during collection because of missing dependencies; a missing dependency is not a passing result.
- G8 partially executed and produced 8 fixture setup errors; it is not verified.
- No mandatory/optional designation was changed.

## E2. Evaluator result

Command: `python C:\Users\home\AppData\Local\Temp\kilo\r4_evaluate.py` (uses `iso_assistant.verification.evaluator.evaluate`).

Exact output:

```json
{
  "overall": "BLOCKED BY ENVIRONMENT",
  "verified": ["G3", "G4", "G5"],
  "blocked": ["G1", "G2", "G6", "G7", "G8", "G9"],
  "unverified": [],
  "not_applicable": [],
  "missing_optional": [],
  "reasons": [
    "G1: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G2: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G3: verified",
    "G4: verified",
    "G5: verified",
    "G6: blocked by environment (MISSING_EXECUTABLE)",
    "G7: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G8: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G9: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "overall: mandatory gate(s) blocked by environment"
  ]
}
```

Mandatory gates verified: G3, G4, G5.
Mandatory gates blocked: G1, G2, G6, G7, G8, G9.
Optional gates blocked: none (all gates are mandatory).
Overall status: `BLOCKED BY ENVIRONMENT`, produced because at least one mandatory gate is blocked and none is unverified/partial/not-applicable.

To improve the result, install `httpx`, `streamlit`, `playwright` and `ruff` and restore the missing evidence artifacts, then re-run G1, G2, G6, G7, G8 and G9. TASK 7.8.4 is not fully accepted.
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md` (restored ENV findings)

````
# TASK 7.8.4-R4 - Findings Register

Statuses use the approved vocabulary only. Historical IDs are preserved; no finding was renamed or merged.

## 1. Consolidated findings

| ID | Severity | Description and impact | Affected files / locations | Remediation | Evidence | Status | Residual risk | Independent acceptance |
|----|----------|------------------------|----------------------------|-------------|----------|--------|---------------|------------------------|
| F-AUD-1 | High | Project uniqueness could be bypassed by case/whitespace variants | `db/models.py`, `services/project_service.py` | TASK 7.8.1 | `tests/unit/services/test_project_service.py`, `tests/integration/services/test_project_integrity.py` | VERIFIED | None known | Required |
| F-AUD-2 | High | Migration 14 index/constraint mismatch | `db/migrations.py` | TASK 7.8.1 | migration tests | VERIFIED | None known | Required |
| F-AUD-3 | Medium | Duplicate integrity error not distinguished | `services/project_service.py` | TASK 7.8.1 | service tests | VERIFIED | None known | Required |
| F-AUD-4 | Medium | Self-approval of risk acceptance | `services/*` | TASK 7.8.1 | risk tests | VERIFIED | None known | Required |
| F-AUD-5 | Medium | Audit log lost previous state | `AuditLogger.log_action` | TASK 7.8.1 | audit tests | VERIFIED | None known | Required |
| F-AUD-6 | Low | Evidence taxonomy incomplete | Milestone 7.7 evidence | Accepted in 7.7.6 | `MASTER_ACCEPTANCE_MATRIX.md` | VERIFIED WITH LIMITATIONS | Taxonomy accepted, not extended | Required |
| F-AUD-7 | Medium | Project archive provenance | `src.zip` | TASK 7.8.1 | R1 appendices | VERIFIED WITH LIMITATIONS | Archive incomplete | Required |
| F-782-01 | High | UI runtime error handling | `ui/runtime.py` | TASK 7.8.2 / R1 | `tests/unit/ui/test_runtime.py` | VERIFIED | Browser runtime not executed | Required |
| F-782-02 | High | Project/document context isolation | `ui/context.py` | TASK 7.8.2 / R1 | `test_context.py`, `test_context_isolation.py` | VERIFIED | AppTest not executed | Required |
| F-782-03 | Medium | Navigation targets | `ui/navigation.py` | TASK 7.8.2 / R1 | `test_navigation_targets.py` | VERIFIED | None known | Required |
| F-782-04 | Medium | Trusted session resolution | `ui/auth.py` | TASK 7.8.2 / R1 | `test_context.py` | VERIFIED | None known | Required |
| F-782-05 | Low | Widget key collisions | `ui/context.py` | TASK 7.8.2 / R1 | `test_context.py` | VERIFIED | None known | Required |
| F-782-06 | Medium | Project switch cleanup | `ui/auth.py` | TASK 7.8.2 / R1 | `test_context_isolation.py` | VERIFIED | AppTest skipped | Required |
| F-784-01 | High | `ErrorCategory` strings not classified | `verification/regression.py` | R2 | `test_regression.py::test_string_collection_category_classifies_like_enum`, `test_string_setup_category_classifies_like_enum` | VERIFIED | None known | Required |
| F-784-02 | High | `CommandSpec.workdir` not redacted | `verification/commands.py` | R2 | `test_result.py::test_secret_only_in_workdir_is_redacted_in_command_and_workdir` | VERIFIED | Caller-supplied secrets only | Required |
| F-784-03 | High | Declaration state conflated | `verification/capabilities.py` | R2 | `test_capabilities.py::test_declaration_source_without_mention_is_package_not_declared` | VERIFIED | None known | Required |
| F-784-04 | High | Artifact path escape | `verification/capabilities.py` | R2 | `test_capabilities.py::test_absolute_path_outside_root_is_rejected`, `test_parent_traversal_outside_root_is_rejected` | VERIFIED | Symlink test platform-dependent | Required |
| F-784-05 | High | Missing optional became NOT_APPLICABLE | `verification/evaluator.py` | R2 | `test_evaluator.py::test_optional_gate_missing_is_not_not_applicable` | VERIFIED | None known | Required |
| F-784-06 | Medium | Substring declaration matching | `verification/capabilities.py` | R2 (limitation), R4 (PEP 508) | `test_capabilities.py::test_pep508_*`, `test_pep508_malformed_is_unknown` | VERIFIED WITH LIMITATIONS | Non-TOML/requirements formats still substring | Required |
| F-784-07 | Medium | Optional status coverage | `verification/evaluator.py` | R2 | `test_evaluator.py::test_optional_gate_status_policy` | VERIFIED | None known | Required |
| F-784-08 | Medium | Cross-component contract drift | `verification/*` | R2 | targeted suite | VERIFIED | None known | Required |
| F-784-09 | High | Capability name not redacted | `verification/result.py` | R3 | `test_result.py::test_secret_in_capability_requirement_name_is_redacted` | VERIFIED | Caller-supplied secrets only | Required |
| AUDIT-05 | Medium | Missing error records read as zero | `verification/regression.py` | R2 | `test_regression.py::test_declared_errors_without_records_are_rejected` | VERIFIED | None known | Required |
| AUDIT-12 | High | Evaluator hid negative mandatory result | `verification/evaluator.py` | R2 | `test_evaluator.py::test_critical_failure_cannot_be_hidden` | VERIFIED | None known | Required |
| AUDIT-16 | High | Mandatory NOT_APPLICABLE treated as satisfying | `verification/evaluator.py` | R2 | `test_evaluator.py::test_mandatory_not_applicable_is_not_verified` | VERIFIED | None known | Required |
| AUDIT-17 | Medium | Duplicate gate ids accepted | `verification/evaluator.py` | R2 | `test_evaluator.py::test_duplicate_gate_id_rejected` | VERIFIED | None known | Required |
| AUDIT-18 | Medium | Unknown gate ids accepted | `verification/evaluator.py` | R2 | `test_evaluator.py::test_unknown_gate_id_rejected` | VERIFIED | None known | Required |
| AUDIT-19 | High | Missing result conflated with NOT_APPLICABLE | `verification/evaluator.py` | R2 | `test_evaluator.py::test_optional_gate_missing_is_not_not_applicable` | VERIFIED | None known | Required |
| R3-01 | High | Declaration path not confined | `verification/capabilities.py` | R3 | `test_capabilities.py::test_declaration_parent_traversal_is_rejected` | VERIFIED | None known | Required |
| R3-02 | High | Malformed TOML raised or read as absence | `verification/capabilities.py` | R3 | `test_capabilities.py::test_toml_*_wrong_type_is_unknown` | VERIFIED | None known | Required |
| R3-03 | High | Capability name not redacted | `verification/result.py` | R3 | `test_result.py::test_secret_in_capability_requirement_name_is_redacted` | VERIFIED | Caller-supplied secrets only | Required |
| R3-04 | Low | R2 line counts wrong | R2 reports | R3 | `TASK_7_8_4_R3_SOURCE_INVENTORY.md` | VERIFIED | Historical report not rewritten | Required |
| R3-05 | Medium | R1/R2 regression risk | `verification/*` | R3 | targeted suite | VERIFIED | Full gates env-blocked | Required |
| R4-01 | High | PEP 735 `include-group` treated as invalid | `verification/capabilities.py` | R4 | `test_capabilities.py::test_dependency_group_nested_include_group`, `test_dependency_group_cycle_is_unknown` | VERIFIED | None known | Required |
| R4-02 | High | Simplified requirement regex false positives | `verification/capabilities.py` | R4 | `test_capabilities.py::test_pep508_malformed_is_unknown`, `test_pep508_option_is_not_a_package_name` | VERIFIED | Fallback parser if `packaging` absent | Required |
| R4-03 | Low | Historical line-count discrepancy | R2/R3 reports | R4 | `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md` | VERIFIED | Original logs preserved | Required |
| ENV-01 | High | Ruff unavailable | environment | Not remediable in R4 | `F3_ruff.log` | BLOCKED BY ENVIRONMENT | Lint gate unverified | Required |
| ENV-02 | High | UI AppTest / browser E2E unavailable | environment | Not remediable in R4 | `F2_integration.log`, `F2_full.log` | BLOCKED BY ENVIRONMENT | UI/browser gates unverified | Required |
| ENV-03 | Medium | No verified baseline | environment | Not remediable in R4 | Git history | NOT VERIFIED | Pre-existing status unproven | Required |
| R4-04 | High | Full regression and lint gates blocked | environment | Not remediable in R4 | `F2_full.log`, `F3_ruff.log` | BLOCKED BY ENVIRONMENT | Missing `httpx`, `streamlit`, `ruff`, artifacts | Required |
| R4-05 | Medium | No baseline for failure attribution | environment | Not remediable in R4 | this register | NOT VERIFIED | Pre-existing status unproven | Required |

### Historical ENV mapping

| Historical ID | R4 reference | Meaning |
|---------------|--------------|---------|
| ENV-01 | R4-04 (lint component) | Ruff unavailable |
| ENV-02 | R4-04 (UI/browser component) | UI/browser environment limitations |
| ENV-03 | R4-05 | No verified baseline |

## 2. R4 explicit checks (D2)

| Check | Source location | Test | Status |
|-------|-----------------|------|--------|
| PEP 735 valid group | `capabilities.py::_toml_declares` | `test_dependency_group_valid` | VERIFIED |
| PEP 735 nested include-group | `capabilities.py::_collect_group` | `test_dependency_group_nested_include_group` | VERIFIED |
| PEP 735 missing group | `capabilities.py::_collect_group` | `test_dependency_group_missing_include_group_is_unknown` | VERIFIED |
| PEP 735 cycle protection | `capabilities.py::_collect_group` | `test_dependency_group_cycle_is_unknown` | VERIFIED |
| PEP 735 wrong include-group type | `capabilities.py::_collect_group` | `test_dependency_group_wrong_include_group_type_is_unknown` | VERIFIED |
| PEP 735 wrong group type | `capabilities.py::_toml_declares` | `test_dependency_group_wrong_group_type_is_unknown` | VERIFIED |
| PEP 735 mixed valid/invalid | `capabilities.py::_collect_group` | `test_dependency_group_mixed_valid_and_invalid_is_unknown` | VERIFIED |
| PEP 735 empty group | `capabilities.py::_collect_group` | `test_dependency_group_empty_is_not_declared` | VERIFIED |
| PEP 508 specifier/extras/marker | `capabilities.py::_requirement_name` | `test_pep508_specifier_is_recognized`, `test_pep508_extras_are_recognized`, `test_pep508_marker_is_recognized` | VERIFIED |
| PEP 508 options not names | `capabilities.py::_requirement_name` | `test_pep508_option_is_not_a_package_name`, `test_pep508_requirement_file_option_is_skipped` | VERIFIED |
| PEP 508 malformed | `capabilities.py::_requirement_name` | `test_pep508_malformed_is_unknown` | VERIFIED |
| Declaration path containment | `capabilities.py::_resolve_within_root` | `test_declaration_parent_traversal_is_rejected`, `test_declaration_absolute_outside_root_is_rejected`, `test_declaration_symlink_escape_is_rejected` | VERIFIED |
| No read outside root | `capabilities.py::_declaration_mentions` | `test_declaration_parent_traversal_is_rejected` (read spy) | VERIFIED |
| Malformed TOML no exception | `capabilities.py::_toml_declares` | `test_check_capability_does_not_raise_on_malformed_toml` | VERIFIED |
| Redaction of all listed fields | `result.py::to_dict` | `test_secret_in_capability_name_and_other_fields_is_redacted` | VERIFIED |
| No mutation on serialization | `result.py::to_dict` | `test_repeated_serialization_does_not_mutate_capability` | VERIFIED |
| Regression count rejection | `regression.py::validate` | `test_declared_errors_without_records_are_rejected`, `test_unknown_category_is_reported_and_not_reclassified` | VERIFIED |
| Mandatory/optional conservatism | `evaluator.py::evaluate` | `test_optional_gate_status_policy`, `test_mandatory_not_applicable_is_not_verified` | VERIFIED |
| Duplicate/unknown gate ids | `evaluator.py::evaluate` | `test_duplicate_gate_id_rejected`, `test_unknown_gate_id_rejected` | VERIFIED |
| Mandatory NOT_APPLICABLE not verified | `evaluator.py::evaluate` | `test_mandatory_not_applicable_is_not_verified` | VERIFIED |
| VWL requires evidence + limitation | `result.py::__post_init__` | `test_verified_with_limitations_requires_execution`, `..._requires_zero_exit`, `..._requires_concrete_limitation` | VERIFIED |

## 3. Open critical/high findings

- R4-04 (BLOCKED BY ENVIRONMENT): full regression, lint, UI and browser gates cannot pass without `httpx`, `streamlit`, `ruff` and missing evidence artifacts.
- R4-05 (NOT VERIFIED): no baseline exists to prove the 8 failures and 27 errors are pre-existing.

No critical or high implementation finding remains open within R4 scope.
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md` (corrected source manifest)

````
# TASK 7.8.4-R4 - Source Manifest

All values recomputed from the final working tree.

| # | Repository-relative path | Status | Lines | Bytes | SHA-256 |
|---|--------------------------|--------|------:|------:|---------|
| 1 | `src/iso_assistant/verification/capabilities.py` | modified | 478 | 16223 | `8ED6AB1BF8A22B1FB1F70FB8A33D5DF2E3A91C83CEC78F2C834D8120EB93E8EC` |
| 2 | `tests/unit/verification/test_capabilities.py` | modified | 497 | 19480 | `0588174FE10BBDFC41ECFDACFACAAE6F5DC31C3359AB27BDD5374DD825BDCAD6` |
| 3 | `src/iso_assistant/verification/result.py` | unchanged | 181 | 7356 | `998FE8205565819AC87B9F8DA6EED6A8DDE249CB39747803CE58F1442C1BA7D0` |
| 4 | `src/iso_assistant/verification/regression.py` | unchanged | 299 | 10308 | `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E` |
| 5 | `src/iso_assistant/verification/commands.py` | unchanged | 61 | 2250 | `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149` |
| 6 | `src/iso_assistant/verification/evaluator.py` | unchanged | 170 | 7299 | `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281` |
| 7 | `src/iso_assistant/verification/__init__.py` | unchanged | 89 | 2499 | `0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800` |
| 8 | `tests/unit/verification/test_result.py` | unchanged | 330 | 11705 | `CABC6A7D954E5EF595F75AB22577891D53622C8A2E5DD50C42EBE08C507FC5BD` |
| 9 | `tests/unit/verification/test_regression.py` | unchanged | 386 | 14732 | `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213` |
| 10 | `tests/unit/verification/test_evaluator.py` | unchanged | 260 | 9108 | `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520` |
| 11 | `tests/unit/verification/test_catalog.py` | unchanged | 108 | 3267 | `B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4` |
| 12 | `tests/unit/verification/test_classifier.py` | unchanged | 95 | 3175 | `DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248` |

## Artifacts

| # | Artifact | Bytes | SHA-256 |
|---|----------|------:|---------|
| 23 | `TASK_7_8_4_R4_COMPLETION_REPORT.md` | 6951 | `48E5434C2A4E052A115FFC02C1000D1C96A80E3B444E2EB14852CA1F03A85F43` |
| 24 | `TASK_7_8_4_R4_FINDINGS_REGISTER.md` | 11244 | `A2B5CD793F30CA56088DC2E08DDAE0F36C6D5341216F3D4E3A1A1224C2EA01DA` |
| 25 | `TASK_7_8_4_R4_GATE_ASSESSMENT.md` | 3691 | `AED7CE1E361BD8382B43BEB880C4A0DC7051E805005BEDE8497E59F124FE470E` |
| 26 | `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md` | 6517 | `B90B1C9D67226F54A55F51CE265589E32F4C588DC4600ADA0E7AB907D2CA506A` |
| 27 | `TASK_7_8_4_R4_COMMAND_LOG.md` | 1503 | `1EFBC28C0AF2407F1208E126BE9B1254D9C28D174BCC5DD14E2B7FD989344E07` |
| 28 | `TASK_7_8_4_R4_TEST_EVIDENCE.md` | 1781 | `653C1CD908B1F7917BDCD09AD42F2A18CD10CB911DB23DE7E69EDA436D17D76C` |
| 29 | `TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md` | 1256 | `A88C78FFE3D3BA736E7F0F8C0CC6E33EF05F2CBA8A61EDED8BA3ACA00C4E3988` |
| 30 | `TASK_7_8_4_R4_GIT_STATE.md` | 2393 | `88F3BF20277B137E65424FD860E2F53448C3DFCD9C5F8D0509E2ADCD2D727D91` |
| 31 | `TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md` | 37092 | `8FF081BF2DBBF12FCC1A430514F87662D6DBE5EA44E406773479254ED1622522` |
| 32 | `F1_targeted.log` | 552 | `3483DA73A4FB6F78E660E50AF8A731456A3B8CF0FDE257C9398270E5DC499B3C` |
| 33 | `F2_unit.log` | 15338 | `3A76D1556BC702607F60336A45B4D99D024110B1A7E5D46401A4DADECBE9CA33` |
| 34 | `F2_integration.log` | 14334 | `7939676BF4A28416FEAEDF4A2F1614199D91CE115C29CC4CCA2D6695BC2DEC16` |
| 35 | `F2_full.log` | 54796 | `013F74B5A8CBA09A0FE55D5BE3A2C1806E5FD59449542A5D4D611709938C9FC9` |
| 36 | `F3_diffcheck.log` | 3638 | `ADDBC1F9AAA57A9811546DF7E2BC3FE070F16DB7E5ECCB59444CA039C034E9BE` |
| 37 | `F3_ruff.log` | 874 | `9A6ED2AF7B174B6B08EF099286CABB7DFED8AB7F3F01F5E736B8DEE6457FF82D` |
| 38 | `E2_evaluator.json` | 9034 | `49BB43D8CB8C983490E8039ECAA6E28E65C517ED0BF4FC36E6B361D12F0312DD` |

## Corrected artifact inventory (R4-AUD-04)

The manifest lists every R4 artifact except `SHA256_MANIFEST.txt` and `TASK_7_8_4_R4_COMPLETE_AUDIT_BUNDLE.md`. Those two are excluded to avoid recursive self-hashing. The bundle SHA-256 and size are recorded in `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_REPORT.md` and in the remediation manifest.

All R4 artifacts: completion report, findings register, gate assessment, regression reconciliation, command log, test evidence, environment limitations, Git state, source code appendix, source manifest, 7 logs/JSON, manifest, bundle.
````

## Artifact: `docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_MANIFEST.txt` (manifest)

````
75995AD18DDA89C8F73224432DCF9500BED2621D47D2C0DF2CF6E31305B3CC69  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_REPORT.md
16B6C1CA0028ED6EE1D84FCE65BE8C710B4DCA42B74EF714AF1B707A26FDA0E4  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_DIFFS.md
86A287AB86F86A9A79F1ECEA1B8C963AF1679EED85E1B8F4C8EF3FBD52076270  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_TESTS.md
AFE375FB5F356A89F89F45A499D6D429C439BA268552A0054B84377020D6DEA5  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/TASK_7_8_4_R4_REMEDIATION_GIT_STATE.md
30CE8E44DE919A40C89345A5EDB091F0CFF601DC28F54B0EE29816123BEECC53  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T1_targeted.log
ED816F3715D8C3C7DE9695BA7898184C73FDE64C2D5BE0F42BA1A65785E23F84  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_unit.log
ECF9185DD3EC7483E4CE7A8FF713259ECF800C0A765D9242B23822EB9A642836  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_integration.log
AF74D8639F6FD166F497EFB8FBCA06FA649DC28E0F88FF015A0C81C65925B8C1  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T2_full.log
ADDBC1F9AAA57A9811546DF7E2BC3FE070F16DB7E5ECCB59444CA039C034E9BE  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_diffcheck.log
DB29778875213EEE2C078ACCCF8DED389469540C1985D4BBEB75E843D15DAC0A  docs/reports/milestone_7_8/task_7_8_4_r4_remediation/T3_ruff.log
697AE5A60D4EFACC14F61E75D22BC04C424979D0DF6BF10AD586410AC5A27320  docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md
044397D342E814CB256D5B070E61D3A57094E4AC85E23D04371DEF9486D082EF  docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md
5E16944FA2D17373627B0DFA78F2CFBDB4999F3A4ED24A0BBC7B8BDEF19A8EBC  docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md
````

