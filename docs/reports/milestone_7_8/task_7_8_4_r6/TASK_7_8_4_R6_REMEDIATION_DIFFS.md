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