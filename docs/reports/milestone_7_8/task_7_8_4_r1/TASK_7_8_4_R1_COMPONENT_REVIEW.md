# TASK 7.8.4-R1 - Component Review (single file)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Generated (UTC) | 2026-12-01T18:43:22.499654+00:00 |
| Scope | regression.py, result.py, capabilities.py, commands.py + related tests |
| Task status | VERIFIED WITH LIMITATIONS |
| Acceptance | No acceptance decision; independent reviewer decides |

## Contents

1. Review summary and finding status
2. regression.py - F-784-01 / AUDIT-05 closure
3. result.py - contract and redaction
4. capabilities.py - dependencies and paths
5. commands.py - command and workdir leaks
6. Full source and test listings
7. Residual limitations

## 1. Review summary and finding status

| Item | Claim | Evidence | Status |
|---|---|---|---|
| F-784-01 | Reconciliation rejects incomplete/inconsistent counts | `regression.py` validate/reconcile; `test_regression.py` | CLOSED |
| AUDIT-05 | Missing error records cannot be read as zero | `unexpected_error_records`, `error_count_mismatch` | CLOSED |
| result contract | VWL requires execution+exit0+evidence+limitation | `result.py` 110-121 | CLOSED |
| result redaction | All serialized strings redacted | `result.py` 145-176 | CLOSED |
| capabilities paths | Artifact checks anchored to project_root | `capabilities.py` 168-181 | CLOSED |
| capabilities declaration | `declared_in` not treated as proof | `capabilities.py` 96-152 | CLOSED |
| commands leaks | argv only, no shell, redaction | `commands.py` | CLOSED WITH LIMITATION |

Residual limitation: artifact requirement names are joined without a containment
check, so an absolute path or `..` can escape `project_root` (documented, not fixed).

## 2. regression.py - F-784-01 / AUDIT-05 closure

- Count semantics are documented in the module docstring.
- `RegressionSummary.validate` enforces: errors = collection + setup; skipped = module + in_test; collected = passed + failed + in_test + setup.
- Duplicate error/skip ids, invalid or missing categories, and records with zero declared counts produce diagnostics.
- `reconcile` never repairs input; it returns `Reconciliation.ok` plus `diagnostics`.
- Negative tests cover 27-vs-8 errors, 22-vs-18 skips, swapped categories, wrong collected, duplicates, missing/contradictory category, negatives and zero scenarios.

## 3. result.py - contract and redaction

- `VERIFIED`: executed, exit 0, evidence, valid id.
- `VERIFIED WITH LIMITATIONS`: executed, exit 0, evidence, at least one limitation.
- `NOT APPLICABLE`: not executed, root cause `OUT_OF_SCOPE`.
- `to_dict` redacts command, workdir, explanation, evidence refs, limitations and capability details.

## 4. capabilities.py - dependencies and paths

- Package declaration is never installation; `declaration_verified` is True/False/None.
- Declaration check is a substring match against the declaration file, not metadata parsing.
- Missing vs inaccessible artifact paths: absent -> `ARTIFACT_ABSENT`; `OSError` -> `UNKNOWN`.
- No project root -> `UNKNOWN` (no CWD fallback).
- Limitation: no path containment check (absolute/`..` can escape root).

## 5. commands.py - command and workdir leaks

- Commands are argument vectors; no shell invocation exists in the module.
- `redact(secrets)` replaces any argument containing a secret.
- `render()` includes `workdir`; callers must redact before rendering untrusted output.
- `GateResult.to_dict` redacts `workdir` and command rendering.

## 6. Full source and test listings

### C-REG - src/iso_assistant/verification/regression.py

- Scope: F-784-01, AUDIT-05
- Git state: untracked
- Size: 8845 bytes
- SHA-256: `446078A135DEF0238AF9200D65C9E297744D33B43642DC177323388D5A69D7E8`
- Line endings: LF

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
        return tuple(e for e in self.errors if e.category is ErrorCategory.COLLECTION_ERROR)

    @property
    def setup_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(e for e in self.errors if e.category is ErrorCategory.SETUP_ERROR)

    def validate(self) -> tuple[str, ...]:
        """Return diagnostics for every violated invariant (empty when valid)."""

        diagnostics: list[str] = []
        counts = self.counts

        if counts.errors != len(self.errors):
            diagnostics.append(
                f"error_count_mismatch: declared={counts.errors} records={len(self.errors)}"
            )
        if counts.skipped != len(self.module_level_skips) + len(self.in_test_skips):
            diagnostics.append(
                "skip_count_mismatch: "
                f"declared={counts.skipped} "
                f"module={len(self.module_level_skips)} "
                f"in_test={len(self.in_test_skips)}"
            )

        setup = len(self.setup_errors)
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
            if error.category not in set(ErrorCategory):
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

### C-RES - src/iso_assistant/verification/result.py

- Scope: contract, redaction
- Git state: untracked
- Size: 7267 bytes
- SHA-256: `8CB3631BCBA4D43D2D2319D40B45258C680D0163C9A7E2F9E3203694EAEAFB5A`
- Line endings: LF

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

### C-CAP - src/iso_assistant/verification/capabilities.py

- Scope: dependencies, paths
- Git state: untracked
- Size: 7886 bytes
- SHA-256: `8BF2C738E220A2B74A1BB85C8375AEAE9D5B58A466D9569FACCDB6DC977F458C`
- Line endings: LF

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
import shutil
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


def _declaration_mentions(
    project_root: Path | None, declared_in: str | None, name: str
) -> bool | None:
    """Return whether the declaration source mentions ``name``.

    Returns ``None`` when declaration cannot be verified (no root, missing or
    unreadable file). A non-empty ``declared_in`` alone is never proof.
    """

    if not declared_in or project_root is None:
        return None
    candidate = project_root / declared_in
    try:
        if not candidate.is_file():
            return None
        text = candidate.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return name in text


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
    path_exists = exists or (lambda value: Path(value).exists())

    if requirement.kind is CapabilityKind.PYTHON_PACKAGE:
        try:
            spec = find_spec(requirement.name)
        except (ImportError, ValueError):
            spec = None
        if spec is not None:
            return CapabilityCheck(requirement, CapabilityState.INSTALLED, "import spec found")
        verified = _declaration_mentions(project_root, requirement.declared_in, requirement.name)
        if requirement.declared_in:
            detail = f"declared in {requirement.declared_in} but not importable"
            if verified is False:
                detail += "; declaration source does not mention the package"
            elif verified is None:
                detail += "; declaration not independently verified"
            return CapabilityCheck(
                requirement,
                CapabilityState.DECLARED_NOT_INSTALLED,
                detail,
                declaration_verified=verified,
            )
        return CapabilityCheck(
            requirement,
            CapabilityState.PACKAGE_NOT_DECLARED,
            "not importable and not declared",
            declaration_verified=False,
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
        candidate = project_root / requirement.name
        try:
            if path_exists(str(candidate)):
                return CapabilityCheck(
                    requirement, CapabilityState.ARTIFACT_PRESENT, "path exists"
                )
            return CapabilityCheck(
                requirement, CapabilityState.ARTIFACT_ABSENT, "path does not exist"
            )
        except OSError as exc:
            return CapabilityCheck(
                requirement,
                CapabilityState.UNKNOWN,
                f"path could not be inspected: {type(exc).__name__}",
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

### C-CMD - src/iso_assistant/verification/commands.py

- Scope: command/workdir leaks
- Git state: untracked
- Size: 1831 bytes
- SHA-256: `C3B3CA62DDC798054D9E9CE4EB3717B526CF768608322227332DF37F663547E6`
- Line endings: LF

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
        """Return a copy with sensitive argument values replaced."""

        needles = tuple(secret for secret in secrets if secret)
        if not needles:
            return self
        redacted = tuple(
            REDACTED if any(needle in part for needle in needles) else part
            for part in self.argv
        )
        return replace(self, argv=redacted)

    def contains(self, needle: str) -> bool:
        return any(needle in part for part in self.argv)
```

### T-REG - tests/unit/verification/test_regression.py

- Scope: negative cases
- Git state: untracked
- Size: 9851 bytes
- SHA-256: `EE606D675D1DC5D0959441ABCB641BC74C701C5EE38494E17FB4FEC5086C4D4F`
- Line endings: LF

```python
"""Tests for regression classification and reconciliation (TASK 7.8.4-R1)."""

from __future__ import annotations

import pytest

from iso_assistant.verification.regression import (
    ErrorCategory,
    RegressionSummary,
    SkipKind,
    classify_error,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import TestCounts

COLLECTION_FILES = [
    "tests/unit/llm/test_ollama_adapter.py",
    "tests/unit/test_ai_provider_selection.py",
    "tests/unit/test_config.py",
    "tests/unit/test_e2e08_cleanup_helpers.py",
    "tests/unit/test_e2e08_runtime_context.py",
    "tests/unit/test_e2e08_smoke.py",
    "tests/unit/test_e2e_harness_integrity.py",
    "tests/unit/test_ollama_provider.py",
    "tests/unit/test_task_05_4_ai_integrity.py",
    "tests/unit/test_workflow_correlation.py",
    "tests/integration/test_assessment_reports_ui.py",
    "tests/integration/test_backup_restore_ui.py",
    "tests/integration/test_data_integrity_ui.py",
    "tests/integration/test_findings_review_ui.py",
    "tests/integration/test_risk_register_ui.py",
    "tests/integration/test_task_05_6a_streamlit_shell.py",
    "tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py",
    "tests/integration/test_task_05_6b_evidence_ui.py",
    "tests/integration/test_ui_rbac.py",
]

SETUP_NODES = [
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey",
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls",
    "tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios",
]

MODULE_SKIPS = [
    "tests/integration/ui/test_compliance_workspace.py",
    "tests/integration/ui/test_create_project_ui.py",
    "tests/integration/ui/test_navigation_ui.py",
    "tests/integration/ui/test_project_switch_isolation_apptest.py",
]

IN_TEST_SKIPS = [f"tests/unit/test_skip_{index}.py::test_case" for index in range(18)]


def _historical_summary() -> RegressionSummary:
    errors = tuple(
        classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
        for node in COLLECTION_FILES
    ) + tuple(
        classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
        for node in SETUP_NODES
    )
    return RegressionSummary(
        counts=TestCounts(
            passed=1996, failed=8, skipped=22, errors=27, collected=2030
        ),
        errors=errors,
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )


def test_historical_fixture_reconciles() -> None:
    summary = _historical_summary()
    assert len(summary.errors) == 27
    assert len(summary.collection_errors) == 19
    assert len(summary.setup_errors) == 8
    assert len(summary.module_level_skips) == 4
    assert len(summary.in_test_skips) == 18

    result = reconcile(summary, collected=2030)
    assert result.ok
    assert result.diagnostics == ()
    assert result.collection_errors == 19
    assert result.setup_errors == 8
    assert result.module_level_skips == 4
    assert result.accounted == 2030
    assert result.difference == 4
    assert result.expected_difference == 4


def test_declared_errors_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "error_count_mismatch" in item and "declared=27" in item and "records=8" in item
        for item in result.diagnostics
    )


def test_declared_skips_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES
        )
        + tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS[:14]),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "skip_count_mismatch" in item
        and "declared=22" in item
        and "module=4" in item
        and "in_test=14" in item
        for item in result.diagnostics
    )


def test_collection_errors_represented_as_setup_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 0
    assert result.setup_errors == 27
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_setup_errors_represented_as_collection_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 27
    assert result.setup_errors == 0
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_incorrect_collected_argument_rejected() -> None:
    result = reconcile(_historical_summary(), collected=2031)
    assert not result.ok
    assert any(
        "collected_argument_mismatch" in item and "argument=2031" in item
        for item in result.diagnostics
    )


def test_duplicate_error_ids_rejected() -> None:
    summary = _historical_summary()
    duplicate = summary.errors[0]
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors + (duplicate,),
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips,
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_error_id" in item for item in result.diagnostics)


def test_duplicate_skip_ids_rejected() -> None:
    summary = _historical_summary()
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors,
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips + (summary.in_test_skips[0],),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_skip_id" in item for item in result.diagnostics)


def test_missing_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=None),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_contradictory_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="BOGUS"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_negative_counts_rejected() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)


def test_zero_error_and_zero_skip_scenario() -> None:
    summary = RegressionSummary(counts=TestCounts(collected=0))
    result = reconcile(summary)
    assert result.ok
    assert result.diagnostics == ()


def test_zero_declared_errors_with_records_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("unexpected_error_records" in item for item in result.diagnostics)


def test_skip_kind_values_are_distinct() -> None:
    assert SkipKind.MODULE_LEVEL.value == "MODULE_LEVEL"
    assert SkipKind.IN_TEST.value == "IN_TEST"


def test_parse_summary_line() -> None:
    counts = parse_summary_line(
        "8 failed, 1996 passed, 22 skipped, 1 warning, 27 errors in 582.79s"
    )
    assert counts is not None
    assert counts.failed == 8
    assert counts.passed == 1996
    assert counts.skipped == 22
    assert counts.errors == 27


def test_parse_summary_line_returns_none_without_counts() -> None:
    assert parse_summary_line("no tests ran in 0.01s") is None
```

### T-RES - tests/unit/verification/test_result.py

- Scope: VWL, NOT_APPLICABLE, redaction
- Git state: untracked
- Size: 4763 bytes
- SHA-256: `E2D4C44F6C72922D875C82C7A72D15E2A350AA0764F6B46C0CF8A89F0F89F1BD`
- Line endings: LF

```python
"""Tests for the gate result contract (TASK 7.8.4)."""

from __future__ import annotations

import pytest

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
```

### T-CAP - tests/unit/verification/test_capabilities.py

- Scope: root anchoring
- Git state: untracked
- Size: 3789 bytes
- SHA-256: `7B28A79CE8F31F362F3CDA85FF3CCAB7F595B662DB1373128E85F8694D8C5C79`
- Line endings: LF

```python
"""Tests for read-only capability detection (TASK 7.8.4-R1)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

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
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is None


def test_declaration_source_without_mention_is_reported() -> None:
    check = check_capability(
        _package("definitely-not-declared", declared_in="pyproject.toml"),
        project_root=ROOT,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is False


def test_missing_executable() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "definitely-not-real-exe")
    check = check_capability(requirement)
    assert check.state is CapabilityState.EXECUTABLE_MISSING


def test_missing_repository_artifact_with_root() -> None:
    requirement = CapabilityRequirement(
        CapabilityKind.REPOSITORY_ARTIFACT, "docs/reports/does-not-exist-7-8-4-r1"
    )
    check = check_capability(requirement, project_root=ROOT)
    assert check.state is CapabilityState.ARTIFACT_ABSENT


def test_repository_artifact_without_root_is_unknown() -> None:
    requirement = CapabilityRequirement(
        CapabilityKind.REPOSITORY_ARTIFACT, "docs/reports/anything"
    )
    check = check_capability(requirement)
    assert check.state is CapabilityState.UNKNOWN
    assert "project root" in check.detail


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
    requirement = CapabilityRequirement(
        CapabilityKind.REPOSITORY_ARTIFACT, "docs/reports/anything"
    )
    first = check_capability(requirement, project_root=ROOT)
    monkeypatch.chdir(tmp_path)
    second = check_capability(requirement, project_root=ROOT)
    assert first.state is second.state is CapabilityState.ARTIFACT_ABSENT


def test_declaration_is_not_installation() -> None:
    declared = check_capability(_package("httpx", declared_in="pyproject.toml"))
    installed = check_capability(_package("httpx"))
    assert declared.state is not CapabilityState.INSTALLED
    assert installed.state is CapabilityState.PACKAGE_NOT_DECLARED
```

## 7. Residual limitations

- Path containment for artifact requirements is not enforced (absolute or `..` names).
- Declaration verification is substring-based and treats missing/unreadable files as unverified.
- `CommandSpec.render()` does not redact `workdir`; redaction is the caller's responsibility.
- Git provenance remains NOT VERIFIED (no pre-task baseline commit).
- No production source or test file was modified by this review.

