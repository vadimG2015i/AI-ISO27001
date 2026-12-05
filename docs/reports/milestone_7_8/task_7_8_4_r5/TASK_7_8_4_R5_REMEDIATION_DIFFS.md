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