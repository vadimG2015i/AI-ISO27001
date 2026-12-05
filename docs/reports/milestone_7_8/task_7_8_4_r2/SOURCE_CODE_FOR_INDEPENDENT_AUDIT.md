# Source Code for Independent Audit - TASK 7.8.4-R2

## A. Metadata

| Field | Value |
|-------|-------|
| Task ID | TASK 7.8.4-R2 |
| Collected (UTC) | 2026-12-02T06:12:21.032359+00:00 |
| Branch | `feature/document-ingestion` |
| HEAD commit | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Mode | READ-ONLY (no source, test, configuration or documentation file was modified) |

Included files:

- `src/iso_assistant/verification/regression.py`
- `src/iso_assistant/verification/capabilities.py`
- `src/iso_assistant/verification/commands.py`
- `src/iso_assistant/verification/result.py`
- `src/iso_assistant/verification/evaluator.py`

## B. Source inventory

| # | Repository-relative path | Bytes | Lines | SHA-256 | Read status |
|---|--------------------------|------:|------:|---------|-------------|
| 1 | `src/iso_assistant/verification/regression.py` | 10308 | 299 | `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E` | SUCCESS |
| 2 | `src/iso_assistant/verification/capabilities.py` | 12376 | 369 | `3852B32570452D1FD30C3E58C3452D29523FFC5986F432528145103C8AD42B76` | SUCCESS |
| 3 | `src/iso_assistant/verification/commands.py` | 2250 | 61 | `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149` | SUCCESS |
| 4 | `src/iso_assistant/verification/result.py` | 7267 | 179 | `8CB3631BCBA4D43D2D2319D40B45258C680D0163C9A7E2F9E3203694EAEAFB5A` | SUCCESS |
| 5 | `src/iso_assistant/verification/evaluator.py` | 7299 | 170 | `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281` | SUCCESS |

## C. Complete source code

### C1. `src/iso_assistant/verification/regression.py`

- Size: 10308 bytes
- Lines: 299
- SHA-256: `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E`

```python
"""Full-regression result classification and count reconciliation.

Count semantics (all fields are technical counts, never evidence statuses):

- ``passed``: collected test items that passed.
- ``failed``: collected test items that failed.
- ``skipped``: collected test items skipped in-test, plus module-level skipped
  modules (each module-level skip contributes exactly one skipped outcome).
- ``errors``: collection errors plus setup/runtime errors.
- ``deselected``: collected items removed by selection options.
- ``collected``: collected test items. A collection error is not a collected
  item; a setup error is associated with a collected item.

Required invariants, enforced by :meth:`RegressionSummary.validate` and
:func:`reconcile`::

    counts.errors   == len(collection_errors) + len(setup_errors)
    counts.skipped  == len(module_level_skips) + len(in_test_skips)
    counts.collected == counts.passed + counts.failed
                        + len(in_test_skips) + len(setup_errors)

Contradictory or incomplete input is never repaired. It produces an explicit
failed reconciliation with diagnostic details.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from iso_assistant.verification.result import TestCounts

_SUMMARY_PATTERNS = {
    "passed": re.compile(r"(\d+) passed"),
    "failed": re.compile(r"(\d+) failed"),
    "skipped": re.compile(r"(\d+) skipped"),
    "errors": re.compile(r"(\d+) errors?"),
    "deselected": re.compile(r"(\d+) deselected"),
}


class ErrorCategory(str, Enum):
    """Category of a pytest error entry."""

    COLLECTION_ERROR = "COLLECTION_ERROR"
    SETUP_ERROR = "SETUP_ERROR"


class SkipKind(str, Enum):
    """Kind of skip."""

    MODULE_LEVEL = "MODULE_LEVEL"
    IN_TEST = "IN_TEST"


def normalize_error_category(category: object) -> ErrorCategory | None:
    """Normalize a category value to an :class:`ErrorCategory`.

    ``ErrorCategory`` members and their exact string values normalize to the
    corresponding member. ``None``, unknown strings and unsupported types
    normalize to ``None`` and are reported as invalid by
    :meth:`RegressionSummary.validate`; they are never silently reclassified.
    """

    if isinstance(category, ErrorCategory):
        return category
    if isinstance(category, str):
        try:
            return ErrorCategory(category)
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class ErrorRecord:
    """One error entry with its category and cause.

    Construction is permissive so that callers can build an inconsistent
    summary and have :func:`reconcile` reject it with diagnostics.
    """

    node_id: str
    category: ErrorCategory | str | None
    cause: str

    def to_dict(self) -> dict[str, str]:
        category = self.category.value if isinstance(self.category, ErrorCategory) else str(self.category)
        return {"node_id": self.node_id, "category": category, "cause": self.cause}


@dataclass(frozen=True)
class RegressionSummary:
    """Technical regression counts plus classified errors and skips."""

    counts: TestCounts
    errors: tuple[ErrorRecord, ...] = ()
    module_level_skips: tuple[str, ...] = ()
    in_test_skips: tuple[str, ...] = ()

    @property
    def collection_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(
            error
            for error in self.errors
            if normalize_error_category(error.category) is ErrorCategory.COLLECTION_ERROR
        )

    @property
    def setup_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(
            error
            for error in self.errors
            if normalize_error_category(error.category) is ErrorCategory.SETUP_ERROR
        )

    @property
    def uncategorized_errors(self) -> tuple[ErrorRecord, ...]:
        """Errors whose category is missing, unknown or of an unsupported type."""

        return tuple(
            error for error in self.errors if normalize_error_category(error.category) is None
        )

    def validate(self) -> tuple[str, ...]:
        """Return diagnostics for every violated invariant (empty when valid)."""

        diagnostics: list[str] = []
        counts = self.counts

        if counts.errors != len(self.errors):
            diagnostics.append(
                f"error_count_mismatch: declared={counts.errors} records={len(self.errors)}"
            )

        collection = len(self.collection_errors)
        setup = len(self.setup_errors)
        if counts.errors != collection + setup:
            diagnostics.append(
                "category_count_mismatch: "
                f"declared={counts.errors} collection={collection} setup={setup}"
            )

        if counts.skipped != len(self.module_level_skips) + len(self.in_test_skips):
            diagnostics.append(
                "skip_count_mismatch: "
                f"declared={counts.skipped} "
                f"module={len(self.module_level_skips)} "
                f"in_test={len(self.in_test_skips)}"
            )

        in_test = len(self.in_test_skips)
        expected_collected = counts.passed + counts.failed + in_test + setup
        if counts.collected != expected_collected:
            diagnostics.append(
                "collected_count_mismatch: "
                f"declared={counts.collected} expected={expected_collected}"
            )

        seen_errors: set[str] = set()
        for error in self.errors:
            if not error.node_id:
                diagnostics.append("invalid_error: empty node_id")
            if normalize_error_category(error.category) is None:
                diagnostics.append(
                    f"invalid_category: {error.node_id!r} -> {error.category!r}"
                )
            if error.node_id in seen_errors:
                diagnostics.append(f"duplicate_error_id: {error.node_id}")
            seen_errors.add(error.node_id)

        seen_skips: set[str] = set()
        for skip in (*self.module_level_skips, *self.in_test_skips):
            if not skip:
                diagnostics.append("invalid_skip: empty identifier")
            if skip in seen_skips:
                diagnostics.append(f"duplicate_skip_id: {skip}")
            seen_skips.add(skip)

        if counts.errors == 0 and self.errors:
            diagnostics.append("unexpected_error_records: declared zero errors")
        if counts.skipped == 0 and (self.module_level_skips or self.in_test_skips):
            diagnostics.append("unexpected_skip_records: declared zero skips")

        return tuple(diagnostics)

    def to_dict(self) -> dict[str, object]:
        return {
            "counts": self.counts.to_dict(),
            "collection_errors": len(self.collection_errors),
            "setup_errors": len(self.setup_errors),
            "uncategorized_errors": len(self.uncategorized_errors),
            "module_level_skips": len(self.module_level_skips),
            "in_test_skips": len(self.in_test_skips),
            "errors": [error.to_dict() for error in self.errors],
            "diagnostics": list(self.validate()),
        }


@dataclass(frozen=True)
class Reconciliation:
    """Arithmetic reconciliation of collected items and outcomes."""

    collected: int
    outcomes: int
    module_level_skips: int
    setup_errors: int
    collection_errors: int
    accounted: int
    difference: int
    expected_difference: int
    diagnostics: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return (
            not self.diagnostics
            and self.accounted == self.collected
            and self.difference == self.expected_difference
        )

    @property
    def balanced(self) -> bool:
        """Backward-compatible alias for :attr:`ok`."""

        return self.ok

    def to_dict(self) -> dict[str, object]:
        return {
            "collected": self.collected,
            "outcomes": self.outcomes,
            "module_level_skips": self.module_level_skips,
            "setup_errors": self.setup_errors,
            "collection_errors": self.collection_errors,
            "accounted": self.accounted,
            "difference": self.difference,
            "expected_difference": self.expected_difference,
            "diagnostics": list(self.diagnostics),
            "ok": self.ok,
        }


def parse_summary_line(line: str) -> TestCounts | None:
    """Parse a pytest summary line into technical counts."""

    if not any(token in line for token in ("passed", "failed", "error", "skipped")):
        return None
    counts = {}
    for field, pattern in _SUMMARY_PATTERNS.items():
        match = pattern.search(line)
        counts[field] = int(match.group(1)) if match else 0
    if not any(counts.values()):
        return None
    return TestCounts(**counts)


def classify_error(
    node_id: str,
    cause: str,
    *,
    category: ErrorCategory | str | None = ErrorCategory.COLLECTION_ERROR,
) -> ErrorRecord:
    return ErrorRecord(node_id=node_id, category=category, cause=cause)


def reconcile(summary: RegressionSummary, *, collected: int | None = None) -> Reconciliation:
    """Reconcile collected items against outcomes, skips and setup errors.

    Never repairs contradictory input; returns diagnostics instead.
    """

    counts = summary.counts
    diagnostics = list(summary.validate())

    declared_collected = counts.collected if collected is None else collected
    if collected is not None and collected != counts.collected:
        diagnostics.append(
            f"collected_argument_mismatch: argument={collected} counts={counts.collected}"
        )

    in_test = len(summary.in_test_skips)
    setup = len(summary.setup_errors)
    module = len(summary.module_level_skips)
    accounted = counts.passed + counts.failed + in_test + setup
    difference = declared_collected - counts.outcomes
    expected = setup - module

    return Reconciliation(
        collected=declared_collected,
        outcomes=counts.outcomes,
        module_level_skips=module,
        setup_errors=setup,
        collection_errors=len(summary.collection_errors),
        accounted=accounted,
        difference=difference,
        expected_difference=expected,
        diagnostics=tuple(diagnostics),
    )
```

### C2. `src/iso_assistant/verification/capabilities.py`

- Size: 12376 bytes
- Lines: 369
- SHA-256: `3852B32570452D1FD30C3E58C3452D29523FFC5986F432528145103C8AD42B76`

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


def _toml_declares(text: str, name: str) -> bool:
    """Return whether a parsed ``pyproject.toml`` declares ``name``."""

    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return False

    names: set[str] = set()
    project = data.get("project") or {}
    for entry in project.get("dependencies") or []:
        parsed = _requirement_name(entry)
        if parsed:
            names.add(parsed)
    for group in (project.get("optional-dependencies") or {}).values():
        for entry in group or []:
            parsed = _requirement_name(entry)
            if parsed:
                names.add(parsed)
    for group in (data.get("dependency-groups") or {}).values():
        for entry in group or []:
            parsed = _requirement_name(entry)
            if parsed:
                names.add(parsed)
    poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
    for key in poetry:
        names.add(normalize_package_name(str(key)))
    build_system = data.get("build-system") or {}
    for entry in build_system.get("requires") or []:
        parsed = _requirement_name(entry)
        if parsed:
            names.add(parsed)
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


def _declaration_mentions(
    project_root: Path | None, declared_in: str | None, name: str
) -> tuple[bool | None, str]:
    """Return whether the declaration source declares ``name`` and how it was read.

    The second element describes the verification method. ``None`` means the
    declaration could not be verified (no root, missing or unreadable file).
    A non-empty ``declared_in`` alone is never proof.
    """

    if not declared_in or project_root is None:
        return None, "no declaration source"
    candidate = project_root / declared_in
    try:
        if not candidate.is_file():
            return None, "declaration file missing"
        text = candidate.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, f"declaration unreadable ({type(exc).__name__})"

    suffix = Path(declared_in).name.lower()
    if suffix == "pyproject.toml":
        return _toml_declares(text, name), "pyproject.toml (tomllib)"
    if suffix.endswith(".txt") or "requirements" in suffix:
        return _requirements_declares(text, name), f"{suffix} (requirement parser)"
    return name in text, f"{suffix} (substring fallback)"


def _artifact_candidate(project_root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve ``name`` inside ``project_root`` or explain why it escapes.

    Both the root and the candidate are resolved (following existing symlinks)
    before a containment check. Absolute paths and ``..`` segments that leave
    the root are rejected.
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
```

### C3. `src/iso_assistant/verification/commands.py`

- Size: 2250 bytes
- Lines: 61
- SHA-256: `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149`

```python
"""Safe, non-shell command representation for verification gates.

Commands are stored as an argument vector and are never executed through a
shell. This prevents user-controlled command construction and makes redaction
of sensitive arguments deterministic.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable
from dataclasses import dataclass, replace

REDACTED = "***REDACTED***"


@dataclass(frozen=True)
class CommandSpec:
    """An executable invocation represented as an argument vector."""

    argv: tuple[str, ...]
    workdir: str | None = None

    def __post_init__(self) -> None:
        if not self.argv:
            raise ValueError("CommandSpec requires at least one argument")
        if any(not isinstance(part, str) or part == "" for part in self.argv):
            raise ValueError("CommandSpec arguments must be non-empty strings")
        if self.workdir is not None and self.workdir == "":
            raise ValueError("CommandSpec workdir must be non-empty when provided")

    def render(self) -> str:
        """Return a human-readable, shell-quoted rendering (never executed)."""

        rendered = shlex.join(self.argv)
        if self.workdir:
            return f"{rendered} (workdir={self.workdir})"
        return rendered

    def redact(self, secrets: Iterable[str]) -> CommandSpec:
        """Return a copy with sensitive values replaced in every output field.

        Redaction covers both ``argv`` and ``workdir`` because both appear in
        :meth:`render`. The original immutable instance is never mutated.
        """

        needles = tuple(secret for secret in secrets if secret)
        if not needles:
            return self

        def _redact(value: str) -> str:
            return REDACTED if any(needle in value for needle in needles) else value

        redacted_argv = tuple(_redact(part) for part in self.argv)
        redacted_workdir = _redact(self.workdir) if self.workdir else self.workdir
        return replace(self, argv=redacted_argv, workdir=redacted_workdir)

    def contains(self, needle: str) -> bool:
        if any(needle in part for part in self.argv):
            return True
        return bool(self.workdir) and needle in self.workdir
```

### C4. `src/iso_assistant/verification/result.py`

- Size: 7267 bytes
- Lines: 179
- SHA-256: `8CB3631BCBA4D43D2D2319D40B45258C680D0163C9A7E2F9E3203694EAEAFB5A`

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
                            "name": check.requirement.name,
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
```

### C5. `src/iso_assistant/verification/evaluator.py`

- Size: 7299 bytes
- Lines: 170
- SHA-256: `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281`

```python
"""Deterministic milestone acceptance evaluation.

The evaluator reports an overall status without hiding individual gate
statuses. It never invents a numeric score and never treats an unexecuted
mandatory gate as passed.

A missing optional result is reported as ``missing_optional`` and is never
silently converted into an explicit ``NOT_APPLICABLE``. Because optional
coverage is then incomplete, the overall status becomes
``VERIFIED WITH LIMITATIONS`` rather than ``VERIFIED``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from iso_assistant.verification.catalog import DEFAULT_CATALOG, GateCatalog
from iso_assistant.verification.result import GateResult
from iso_assistant.verification.status import (
    EvidenceStatus,
    SATISFYING_STATUSES,
)


@dataclass(frozen=True)
class AcceptanceDecision:
    """Overall decision plus the per-status gate breakdown."""

    overall: EvidenceStatus
    verified: tuple[str, ...]
    verified_with_limitations: tuple[str, ...]
    blocked: tuple[str, ...]
    unverified: tuple[str, ...]
    partial: tuple[str, ...]
    not_applicable: tuple[str, ...]
    missing_optional: tuple[str, ...]
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "overall": self.overall.value,
            "verified": list(self.verified),
            "verified_with_limitations": list(self.verified_with_limitations),
            "blocked": list(self.blocked),
            "unverified": list(self.unverified),
            "partial": list(self.partial),
            "not_applicable": list(self.not_applicable),
            "missing_optional": list(self.missing_optional),
            "reasons": list(self.reasons),
        }


def evaluate(
    results: Iterable[GateResult],
    catalog: GateCatalog = DEFAULT_CATALOG,
) -> AcceptanceDecision:
    """Evaluate a set of gate results against the catalog."""

    by_id: dict[str, GateResult] = {}
    for result in results:
        if result.gate_id in by_id:
            raise ValueError(f"Duplicate gate result: {result.gate_id}")
        if result.gate_id not in set(catalog.ids()):
            raise ValueError(f"Unknown gate id: {result.gate_id}")
        by_id[result.gate_id] = result

    verified: list[str] = []
    verified_with_limitations: list[str] = []
    blocked: list[str] = []
    unverified: list[str] = []
    partial: list[str] = []
    not_applicable: list[str] = []
    missing_optional: list[str] = []
    reasons: list[str] = []

    for gate in catalog:
        result = by_id.get(gate.gate_id)
        if result is None:
            if gate.mandatory:
                unverified.append(gate.gate_id)
                reasons.append(f"{gate.gate_id}: no execution evidence (mandatory)")
            else:
                missing_optional.append(gate.gate_id)
                reasons.append(
                    f"{gate.gate_id}: no result provided "
                    "(optional; not treated as NOT APPLICABLE)"
                )
            continue

        status = result.status
        if status is EvidenceStatus.VERIFIED:
            verified.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: verified")
        elif status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
            verified_with_limitations.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: verified with limitations")
        elif status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
            blocked.append(gate.gate_id)
            reasons.append(
                f"{gate.gate_id}: blocked by environment ({result.root_cause.value})"
            )
        elif status is EvidenceStatus.PARTIAL:
            partial.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: partial coverage")
        elif status is EvidenceStatus.NOT_APPLICABLE:
            not_applicable.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: not applicable (out of scope)")
        else:
            unverified.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: {status.value}")

    mandatory_ids = [gate.gate_id for gate in catalog if gate.mandatory]
    mandatory_unverified = [gid for gid in unverified if gid in mandatory_ids]
    mandatory_partial = [gid for gid in partial if gid in mandatory_ids]
    mandatory_blocked = [gid for gid in blocked if gid in mandatory_ids]
    mandatory_not_applicable = [gid for gid in not_applicable if gid in mandatory_ids]
    mandatory_missing_optional = [gid for gid in missing_optional if gid in mandatory_ids]

    if mandatory_unverified or mandatory_partial or mandatory_not_applicable:
        overall = EvidenceStatus.NOT_VERIFIED
        reasons.append("overall: mandatory gate(s) not verified")
    elif mandatory_blocked:
        overall = EvidenceStatus.BLOCKED_BY_ENVIRONMENT
        reasons.append("overall: mandatory gate(s) blocked by environment")
    elif verified_with_limitations or blocked or missing_optional or unverified or partial:
        overall = EvidenceStatus.VERIFIED_WITH_LIMITATIONS
        reasons.append("overall: all mandatory gates satisfied with limitations")
        if missing_optional:
            reasons.append(
                "overall: optional gate result(s) missing (coverage limitation)"
            )
        if unverified or partial:
            reasons.append(
                "overall: optional gate(s) not fully verified (coverage limitation)"
            )
    else:
        overall = EvidenceStatus.VERIFIED
        reasons.append("overall: all mandatory gates verified")

    # Defensive invariants: a satisfying status is never produced while a
    # mandatory gate is in a non-satisfying state, and a missing optional result
    # never becomes an explicit NOT_APPLICABLE.
    if overall in SATISFYING_STATUSES and overall is not EvidenceStatus.NOT_APPLICABLE:
        if mandatory_unverified or mandatory_partial or mandatory_not_applicable:
            raise AssertionError("evaluator produced a satisfying status incorrectly")
        if mandatory_missing_optional:
            raise AssertionError("evaluator hid a missing mandatory result")
    if overall is EvidenceStatus.VERIFIED and mandatory_blocked:
        raise AssertionError("evaluator hid a blocked mandatory gate")
    if mandatory_unverified and overall is EvidenceStatus.VERIFIED:
        raise AssertionError("evaluator hid an unverified mandatory gate")
    if overall is EvidenceStatus.VERIFIED and missing_optional:
        raise AssertionError("evaluator hid a missing optional result")
    if overall is EvidenceStatus.VERIFIED and (unverified or partial):
        raise AssertionError("evaluator hid a non-satisfying optional result")
    if set(missing_optional) & set(not_applicable):
        raise AssertionError("missing optional result was misreported as NOT APPLICABLE")

    return AcceptanceDecision(
        overall=overall,
        verified=tuple(verified),
        verified_with_limitations=tuple(verified_with_limitations),
        blocked=tuple(blocked),
        unverified=tuple(unverified),
        partial=tuple(partial),
        not_applicable=tuple(not_applicable),
        missing_optional=tuple(missing_optional),
        reasons=tuple(reasons),
    )
```

## D. Collection integrity

Verification is performed after the document is written (see completion report).

