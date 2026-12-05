# TASK 7.8.4-R5 Remediation Complete Bundle

## Purpose

Audit package for TASK 7.8.4-R5 remediation: implementation report, diffs,
test evidence, Git snapshots, logs, verification script and manifest.

## Included artifacts

- `docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_REPORT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_DIFFS.md`
- `docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_TESTS.md`
- `docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r5/T1_targeted.log`
- `docs/reports/milestone_7_8/task_7_8_4_r5/T2_unit.log`
- `docs/reports/milestone_7_8/task_7_8_4_r5/T3_integration.log`
- `docs/reports/milestone_7_8/task_7_8_4_r5/T4_full.log`
- `docs/reports/milestone_7_8/task_7_8_4_r5/T5_diffcheck.log`
- `docs/reports/milestone_7_8/task_7_8_4_r5/T6_ruff.log`
- `docs/reports/milestone_7_8/task_7_8_4_r5/T7_verify_package.py`
- `docs/reports/milestone_7_8/task_7_8_4_r5/TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt`

## External files (not embedded, listed in manifest)

- `BUNDLE_SHA256.txt` (bundle SHA-256 and size; recursive to embed)
- `T7_result.txt` (T7 stdout/stderr and exit code; contains bundle SHA-256)

- Generated (UTC): 2026-12-02T09:31:25.187241+00:00
- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`

## Status

- Implementation: VERIFIED (R5-01, R5-02).
- Audit package completion: VERIFIED WITH LIMITATIONS.
- Overall task: BLOCKED BY ENVIRONMENT (lint, UI AppTest, browser E2E).

## Environment constraints

- Missing: `httpx`, `streamlit`, `playwright`, `ruff`.
- Missing repository artifacts cause 27 collection/setup errors.
- No baseline: pre-existing status NOT VERIFIED.
- No independent acceptance claimed.

## Artifact: `TASK_7_8_4_R5_REMEDIATION_REPORT.md`

````
# TASK 7.8.4-R5 Remediation Report

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| R5 status | BLOCKED BY ENVIRONMENT |
| Independent acceptance | NOT VERIFIED (not claimed) |

## Findings

| ID | Finding | Fix | Evidence | Status |
|----|---------|-----|----------|--------|
| AUD-R5-01 | Fallback accepted arbitrary marker text | Marker grammar restricted to known variables/operators/strings with `and`/`or`; version token restricted | `test_r5_fallback_*` (10) | VERIFIED |
| AUD-R5-02 | Constraint files treated as declarations | `-c`/`--constraint` parsed but never prove declaration; malformed → `UNKNOWN` | `test_r5_requirement_*`, `test_r5_constraint_*`, `test_r5_*include*` | VERIFIED |
| AUD-R5-03 | Test changes only listed by name | Full BEFORE→AFTER per test in `TASK_7_8_4_R5_REMEDIATION_DIFFS.md` | that file | VERIFIED |
| AUD-R5-04 | No final Git snapshot | Three snapshots; final after artifacts | `TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md` | VERIFIED |
| AUD-R5-05 | Checksum/integrity not verifiable | Manifest + `BUNDLE_SHA256.txt` sidecar + independent recompute | `T7_manifest_check.txt` | VERIFIED |

## Command results

| Command | Exit | Result |
|---------|-----:|--------|
| `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 179 passed, 2 skipped |
| `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors |
| `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors |
| `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2175 passed, 24 skipped, 27 errors |
| `git diff --check` | 0 | clean |
| `python -m ruff check ...` | 1 | BLOCKED BY ENVIRONMENT |
| `python -m ruff --version` | 1 | BLOCKED BY ENVIRONMENT |

## Failure/error attribution

All 8 failures and 27 errors are `httpx`/`streamlit`/missing-artifact caused. Attribution to R5: not attributable (no R5 code path involved). Pre-existing status: NOT VERIFIED (no baseline).

## G1-G9

G3/G4 VERIFIED on R2 evidence; G1/G2/G6/G7/G8/G9 BLOCKED BY ENVIRONMENT; G5 VERIFIED. Overall: BLOCKED BY ENVIRONMENT.

## Blockers

`httpx`, `streamlit`, `playwright`, `ruff` absent; evidence artifacts missing. No dependency installed, no test weakened.

## Changed files

- `src/iso_assistant/verification/capabilities.py`
- `tests/unit/verification/test_capabilities.py`
````

## Artifact: `TASK_7_8_4_R5_REMEDIATION_DIFFS.md`

````
# TASK 7.8.4-R5 Remediation Diffs

## R5-01. Marker grammar

File: `src/iso_assistant/verification/capabilities.py`

BEFORE (R4, lines 98-119):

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
```

AFTER (lines 98-119):

```python
_MARKER_VARIABLE = (
    r"(?:python_version|python_full_version|os_name|sys_platform|platform_machine|"
    r"platform_python_implementation|platform_release|platform_system|platform_version|"
    r"implementation_name|implementation_version|extra)"
)
_MARKER_OPERATOR = r"(?:===|==|!=|<=|>=|<|>|~=|in|not\s+in)"
_MARKER_STRING = r"(?:\"[^\"]*\"|'[^']*')"
_MARKER_ATOM = (
    rf"(?:{_MARKER_VARIABLE}\s*{_MARKER_OPERATOR}\s*{_MARKER_STRING}"
    rf"|{_MARKER_STRING}\s*{_MARKER_OPERATOR}\s*{_MARKER_VARIABLE})"
)
_MARKER = rf"{_MARKER_ATOM}(?:\s*(?:and|or)\s*{_MARKER_ATOM})*"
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

Reason: arbitrary marker text and malformed extras/specifiers must be `UNKNOWN`; version tokens must start with a digit or `*`.

## R5-02. Constraint semantics

File: `src/iso_assistant/verification/capabilities.py`

BEFORE (R4, lines 252-304): `_requirements_declares(name, *, project_root, declared_in, seen=None)` treated `-c`/`--constraint` like `-r`/`--requirement`.

AFTER (lines 264-327): added `constraint: bool = False`; option branch passes `constraint=option in {"-c", "--constraint"}` (line 314); match branch requires `not constraint` (line 324).

```python
            outcome = _requirements_declares(
                name,
                project_root=project_root,
                declared_in=str(nested),
                seen=seen,
                constraint=option in {"-c", "--constraint"},
            )
...
        if parsed == target and not constraint:
            return True
```

Reason: constraints constrain versions but do not declare dependencies; malformed content still yields `UNKNOWN`.

## R5-03. Test evidence

File: `tests/unit/verification/test_capabilities.py`

### Modified test

`test_pep508_requirement_file_option_is_skipped`

BEFORE:

```python
def test_pep508_requirement_file_option_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "-r requirements.txt\nsynthetic-req==1.0\n", encoding="utf-8"
    )
```

AFTER:

```python
def test_pep508_requirement_file_option_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("synthetic-req==1.0\n", encoding="utf-8")
    (tmp_path / "requirements-dev.txt").write_text(
        "-r requirements.txt\n", encoding="utf-8"
    )
```

Reason: `-r` now resolves the included file; the dependency must live in `requirements.txt`.

### R4 remediation tests (BEFORE: отсутствовал)

Each asserts the stated requirement; all pass.

```python
def test_fallback_parser_accepts_valid_requirement(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx>=0.27"]\n', "httpx"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: valid requirement without packaging. Expected/actual: declared.

```python
def test_fallback_parser_rejects_trailing_garbage(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx arbitrary-text"]\n', "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: trailing garbage. Expected/actual: UNKNOWN.

```python
def test_fallback_parser_rejects_malformed_extras(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx["]\n', "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: malformed extras. Expected/actual: UNKNOWN.

```python
def test_fallback_parser_rejects_malformed_marker(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx;"]\n', "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: empty marker. Expected/actual: UNKNOWN.

```python
def test_requirements_nested_include_is_declared(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-r requirements.txt\n",
            "requirements.txt": "synthetic-req==1.0\n",
        },
        "synthetic-req",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True
```

Requirement: nested include declares. Expected/actual: declared.

```python
def test_requirements_missing_include_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "-r missing.txt\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
```

Requirement: missing include. Expected/actual: UNKNOWN.

```python
def test_requirements_cyclic_include_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-r b.txt\n",
            "b.txt": "-r requirements-dev.txt\n",
        },
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: cycle. Expected/actual: UNKNOWN.

```python
def test_requirements_unsupported_option_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--index-url https://example.invalid/simple\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: unsupported option. Expected/actual: UNKNOWN.

```python
def test_requirements_malformed_entry_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "httpx arbitrary-text\n"}, "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: malformed entry. Expected/actual: UNKNOWN.

```python
def test_requirements_include_outside_root_is_unknown(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-requirements-7-8-4-r4.txt"
    outside.write_text("synthetic\n", encoding="utf-8")
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "-r ../outside-requirements-7-8-4-r4.txt\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: containment. Expected/actual: UNKNOWN.

### R5 tests (BEFORE: отсутствовал)

```python
def test_r5_fallback_plain_name(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: plain name. Expected/actual: declared.

```python
def test_r5_fallback_valid_extras(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx[http2]")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: valid extras. Expected/actual: declared.

```python
def test_r5_fallback_valid_specifiers(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx>=0.27,<1")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: valid specifiers. Expected/actual: declared.

```python
def test_r5_fallback_valid_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(
        tmp_path, monkeypatch, 'httpx; python_version >= "3.10"'
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: valid marker. Expected/actual: declared.

```python
def test_r5_fallback_invalid_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx; python_version ===")
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: invalid marker. Expected/actual: UNKNOWN.

```python
def test_r5_fallback_empty_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx;")
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: empty marker. Expected/actual: UNKNOWN.

```python
def test_r5_fallback_invalid_extras(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx[a,]")
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: invalid extras. Expected/actual: UNKNOWN.

```python
def test_r5_fallback_invalid_specifier(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx>=>1")
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: invalid specifier. Expected/actual: UNKNOWN.

```python
def test_r5_fallback_trailing_text(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx>=1.0 garbage")
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: trailing text. Expected/actual: UNKNOWN.

```python
def test_r5_fallback_without_packaging_malformed(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "not a valid requirement")
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: packaging absent + malformed. Expected/actual: UNKNOWN.

```python
def test_r5_requirement_short_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-r child.txt\n", "child.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: `-r` declares. Expected/actual: declared.

```python
def test_r5_requirement_long_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--requirement child.txt\n", "child.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: `--requirement` declares. Expected/actual: declared.

```python
def test_r5_constraint_short_does_not_declare(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-c constraints.txt\n", "constraints.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False
```

Requirement: `-c` does not declare. Expected/actual: not declared.

```python
def test_r5_constraint_long_does_not_declare(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--constraint constraints.txt\n", "constraints.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
```

Requirement: `--constraint` does not declare. Expected/actual: not declared.

```python
def test_r5_nested_requirements_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-r child.txt\n",
            "child.txt": "-r grand.txt\n",
            "grand.txt": "synthetic==1.0\n",
        },
        "synthetic",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
```

Requirement: nested include. Expected/actual: declared.

```python
def test_r5_cyclic_requirements_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-r child.txt\n", "child.txt": "-r requirements-dev.txt\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: cycle. Expected/actual: UNKNOWN.

```python
def test_r5_missing_requirements_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "-r absent.txt\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: missing include. Expected/actual: UNKNOWN.

```python
def test_r5_include_outside_root(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-r5-requirements.txt"
    outside.write_text("synthetic==1.0\n", encoding="utf-8")
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-r ../outside-r5-requirements.txt\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: containment. Expected/actual: UNKNOWN.

```python
def test_r5_unknown_directive(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--index-url https://example.invalid/simple\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: unknown directive. Expected/actual: UNKNOWN.

```python
def test_r5_malformed_requirements_line(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "synthetic arbitrary-text\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN
```

Requirement: malformed line. Expected/actual: UNKNOWN.
````

## Artifact: `TASK_7_8_4_R5_REMEDIATION_TESTS.md`

````
# TASK 7.8.4-R5 Remediation Tests

Working directory: `C:\projects\backup\1511\AI-ISO27001`.

| # | Command | Exit | Result | Log |
|---|---------|-----:|--------|-----|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 179 passed, 2 skipped | `T1_targeted.log` |
| T2 | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors | `T2_unit.log` |
| T3 | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors | `T3_integration.log` |
| T4 | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2175 passed, 24 skipped, 27 errors | `T4_full.log` |
| T5 | `git diff --check` | 0 | clean | `T5_diffcheck.log` |
| T6 | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT | `T6_ruff.log` |
| T6b | `python -m ruff --version` | 1 | BLOCKED BY ENVIRONMENT | `T6_ruff.log` |

## R5 test mapping

| Requirement | Tests |
|-------------|-------|
| R5-01 valid plain/extras/specifier/marker | `test_r5_fallback_plain_name`, `..._valid_extras`, `..._valid_specifiers`, `..._valid_marker` |
| R5-01 invalid marker/empty marker/extras/specifier/trailing | `test_r5_fallback_invalid_marker`, `..._empty_marker`, `..._invalid_extras`, `..._invalid_specifier`, `..._trailing_text` |
| R5-01 packaging absent | `test_r5_fallback_without_packaging_malformed`, `test_fallback_parser_*` |
| R5-02 `-r`/`--requirement` | `test_r5_requirement_short_include`, `test_r5_requirement_long_include`, `test_r5_nested_requirements_include` |
| R5-02 `-c`/`--constraint` | `test_r5_constraint_short_does_not_declare`, `test_r5_constraint_long_does_not_declare` |
| R5-02 cycle/missing/outside/unknown/malformed | `test_r5_cyclic_requirements_include`, `test_r5_missing_requirements_include`, `test_r5_include_outside_root`, `test_r5_unknown_directive`, `test_r5_malformed_requirements_line` |

## Classification

- T2/T3: collection errors only.
- T4: 19 collection + 8 setup = 27 errors; 8 execution failures (`httpx`); 24 skipped (4 module + 20 in-test). Not attributable to R5; pre-existing status NOT VERIFIED.
- T6: genuine missing module, not a PowerShell artefact.

## T7 - independent integrity check

| ID | Command | Result |
|----|---------|--------|
| T7 | `python T7_verify_package.py` | see `T7_result.txt` and `T7_manifest_check.txt` |

T7 recomputes SHA-256 and size from disk for every embedded manifest entry, checks that each embedded artifact appears verbatim in the bundle, verifies the manifest is embedded verbatim, and verifies the sidecar bundle name, SHA-256 and byte size. Exit code 0 only on full match; any mismatch prints a separate `MISMATCH ...` line and exits 1.

Structural note: the sidecar and the T7 result contain the bundle SHA-256, so they cannot be embedded in the bundle without a recursive checksum. They are listed in the manifest as `EXTERNAL` entries (path and role, no hash) and their values are self-evident in `BUNDLE_SHA256.txt` and `T7_result.txt`. The manifest itself is excluded from its own hash calculation.

## Environment blockers

`httpx`, `streamlit`, `playwright` and `ruff` are absent; UI AppTest, browser E2E and lint were not executed. Missing repository artifacts (`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`, `harness.py`) cause the remaining collection/setup errors. No baseline exists, so pre-existing status is NOT VERIFIED. No test was skipped, xfailed or modified to obtain a green result.
````

## Artifact: `TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md`

````
# TASK 7.8.4-R5 Remediation Git State

## Snapshot 1 - before R5 (end of R4 remediation)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged | 0 |
| Modified tracked | 40 (pre-existing) |
| `git status --short` lines | 229 |
| Untracked | 1,408 |
| `git diff --stat` | 40 files, +7,314/-3,812 |

## Snapshot 2 - after R5 code changes

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged | 0 |
| Modified tracked | 40 (pre-existing) |
| `git status --short` lines | 229 |
| Untracked | 1,416 |
| `git diff --stat` | 40 files, +7,314/-3,812 |
| `git diff --check` | exit 0 |

## Snapshot 3 - final (after logs and report files, before manifest/bundle/sidecar)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged | 0 |
| Modified tracked | 40 (pre-existing) |
| `git status --short` lines | 229 |
| Untracked | 1,419 |
| `git diff --stat` | 40 files, +7,314/-3,812 |
| `git diff --check` | exit 0 |

The manifest, bundle and sidecar are created after snapshot 3 and add exactly three untracked files. No tracked file changes.

## R5-created files

`docs/reports/milestone_7_8/task_7_8_4_r5/` (this package).

## R5-modified files

- `src/iso_assistant/verification/capabilities.py`
- `tests/unit/verification/test_capabilities.py`

## Pre-existing user changes (not R5)

The 40 tracked modifications/deletions and all untracked files present in snapshot 1. They are preserved; nothing was staged, committed, reverted or deleted.

## Prohibited operations

No commit, push, branch switch, `git reset`, `git clean`, `git checkout`, `git restore` or `git stash`. No dependency or lock file changed.

## Baseline

BASELINE NOT AVAILABLE - pre-existing status of the 8 failures and 27 errors is NOT VERIFIED.

## Snapshot S3-Final - after all reports, logs and T7 script (last Git check before manifest/bundle/sidecar/T7 result)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged files | 0 |
| Modified tracked files | 40 (pre-existing) |
| Untracked files | 1,425 |
| `git status --short` lines | 229 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| Changed files in diff | 40 |
| `git diff --check` | exit 0 |

The manifest, complete bundle and sidecar already existed and were regenerated after this snapshot; only `T7_result.txt` is newly created. Untracked count therefore moves 1,425 -> 1,426 (verified by the final Git check). No tracked file changes. This is the final Git check of the task; the later files are enumerated here so the delta is auditable.
````

## Artifact: `T1_targeted.log`

````
.................s........s............................................. [ 39%]
........................................................................ [ 79%]
.....................................                                    [100%]
179 passed, 2 skipped in 0.68s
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
10 errors in 3.53s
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
4 skipped, 9 errors in 2.88s
````

## Artifact: `T4_full.log`

````
........................................................................ [  3%]
........................................................................ [  6%]
........................................................................ [  9%]
........................................................................ [ 13%]
........................................................................ [ 16%]
........................................................................ [ 19%]
........................................................................ [ 22%]
........................................................................ [ 26%]
........................................................................ [ 29%]
........................................................................ [ 32%]
.....................................................................FFF [ 35%]
FFF..................................................................... [ 39%]
........................................................................ [ 42%]
.....................................s..............sss......s.......... [ 45%]
.................................F...................................... [ 48%]
.........................................s................sss........... [ 52%]
.....................F.................................................. [ 55%]
...................................................................ss... [ 58%]
........................................................................ [ 61%]
........................................................................ [ 65%]
........................................................................ [ 68%]
........................................................................ [ 71%]
....................................s........s.......................... [ 74%]
........................................................................ [ 78%]
........................................................................ [ 81%]
............................EEEEEEEEs................................... [ 84%]
................ssss.................................................... [ 87%]
........................................................................ [ 91%]
........................................................................ [ 94%]
.....................................s...........................s...... [ 97%]
...................................................                      [100%]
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
8 failed, 2175 passed, 24 skipped, 1 warning, 27 errors in 577.99s (0:09:37)
````

## Artifact: `T5_diffcheck.log`

````
git : warning: in the working copy of '.env.example', LF will be replaced by CRLF the next time Git touches it
At line:4 char:251
+ ... bject -Last 2; "T1_EXIT=$LASTEXITCODE"; git diff --check 2>&1 | Tee-O ...
+                                             ~~~~~~~~~~~~~~~~~~~~~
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
At line:4 char:380
+ ... TEXITCODE"; python -m ruff check src/iso_assistant/verification tests ...
+                 ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (C:\Users\home\A...dule named ruff:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
````

## Artifact: `T7_verify_package.py`

````
"""T7 - independent R5 package integrity check.

Recomputes every hash and size from the files on disk, verifies bundle
completeness and the sidecar. Exits 1 on any mismatch.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
MANIFEST = BASE / "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt"
BUNDLE = BASE / "TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md"
SIDECAR = BASE / "BUNDLE_SHA256.txt"
SELF_RESULT = BASE / "T7_result.txt"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if b"\x00" in data[:4]:
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"cannot decode {path}")


def main() -> int:
    problems: list[str] = []
    if not MANIFEST.is_file():
        print("MISMATCH manifest missing")
        return 1
    lines = [line for line in read_text(MANIFEST).splitlines() if line.strip()]
    embedded: list[tuple[str, str]] = []
    external: list[str] = []
    for line in lines:
        parts = line.split("  ", 3)
        if parts[0] == "EXTERNAL":
            external.append(parts[3])
            continue
        digest, size, status, name = parts
        embedded.append((name, digest))
        path = BASE / name
        if not path.is_file():
            problems.append(f"MISMATCH missing {name}")
            continue
        actual = sha(path)
        actual_size = path.stat().st_size
        if actual != digest:
            problems.append(f"MISMATCH sha256 {name}: manifest={digest} disk={actual}")
        if str(actual_size) != size:
            problems.append(f"MISMATCH size {name}: manifest={size} disk={actual_size}")
        if status != "EMBEDDED":
            problems.append(f"MISMATCH status {name}: {status}")
    for name in external:
        if not (BASE / name).is_file():
            if name != SELF_RESULT.name:
                problems.append(f"MISMATCH external missing {name}")
    bundle_text = read_text(BUNDLE)
    for name, _ in embedded:
        if read_text(BASE / name) not in bundle_text:
            problems.append(f"MISMATCH not-in-bundle {name}")
    manifest_text = read_text(MANIFEST)
    if manifest_text not in bundle_text:
        problems.append("MISMATCH manifest not embedded verbatim")
    sidecar = read_text(SIDECAR)
    values = dict(
        line.split("=", 1) for line in sidecar.splitlines() if "=" in line
    )
    if values.get("sha256") != sha(BUNDLE):
        problems.append(
            f"MISMATCH bundle sha256 sidecar={values.get('sha256')} disk={sha(BUNDLE)}"
        )
    if values.get("bytes") != str(BUNDLE.stat().st_size):
        problems.append(
            f"MISMATCH bundle bytes sidecar={values.get('bytes')} disk={BUNDLE.stat().st_size}"
        )
    if values.get("bundle") != BUNDLE.name:
        problems.append("MISMATCH sidecar bundle name")
    for problem in problems:
        print(problem)
    print(
        f"embedded={len(embedded)} external={len(external)} "
        f"problems={len(problems)}"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
````

## Artifact: `TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt`

````
B80C4323E4E41DF3056821B66431821352B3ED6CA9957A7D74A667BF2FCFAD7B  2537  EMBEDDED  TASK_7_8_4_R5_REMEDIATION_REPORT.md
6DE3A9BFD6212FD57CAE518D52F808D012DAB716CC9DDE4ADE2F876F65F79653  13899  EMBEDDED  TASK_7_8_4_R5_REMEDIATION_DIFFS.md
DC9C1B717EACADD3E351C050620761D9DB644D8C4F88D86F5918A5852A152CC3  3609  EMBEDDED  TASK_7_8_4_R5_REMEDIATION_TESTS.md
57F06C179888611A853B621C9BD456D0BA1AFE75D780BB8FB03E3802F3E694DF  2851  EMBEDDED  TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md
0239A8D4DD267D1A3A0E42254406983E0A5858EC0C06AE40E664EC8DA2698F93  552  EMBEDDED  T1_targeted.log
FFCD5F768FA53AE3D5C1F0D8C1FF4ECEA775BED7A3FC8996B675FBA614CD8568  15338  EMBEDDED  T2_unit.log
5E1D967A0607D83404FDD12B510DF2E3CD95C85C5DCF27DBA39BBE25A4959FD5  14334  EMBEDDED  T3_integration.log
AA3A46E594BFF1EB7E733F87480BDC970231C4659A1E1984D27AFA3F4E064C08  54796  EMBEDDED  T4_full.log
09661868309302A3092276DDD7C84D37074CA6B8E354001D9728AD7B8561B34F  3656  EMBEDDED  T5_diffcheck.log
E78D7D99E03806EFF28898A081251969D0B5866B79DFDA29DA9246626CBF8FE1  874  EMBEDDED  T6_ruff.log
9611B368F345F0C8A2252D0D6FD15875594673872A9DB6B7967E78054B47D8BF  3334  EMBEDDED  T7_verify_package.py
EXTERNAL  -  NOT-EMBEDDED  BUNDLE_SHA256.txt
EXTERNAL  -  NOT-EMBEDDED  T7_result.txt
````

