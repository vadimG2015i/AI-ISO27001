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