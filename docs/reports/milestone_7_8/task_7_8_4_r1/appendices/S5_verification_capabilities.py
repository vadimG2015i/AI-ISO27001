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