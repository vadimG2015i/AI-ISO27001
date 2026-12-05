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
