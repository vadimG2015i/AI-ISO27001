"""Canonical registry of the nine verification gates (G1–G9).

The catalog is the single authoritative definition. It is immutable, validates
its own consistency and never executes anything. Availability is decided by the
capability layer, not by this module.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum

from iso_assistant.verification.commands import CommandSpec

GATE_ID_PATTERN = re.compile(r"^G[1-9]$")


class CapabilityKind(str, Enum):
    """Kinds of prerequisite a gate may require."""

    PYTHON_PACKAGE = "PYTHON_PACKAGE"
    EXECUTABLE = "EXECUTABLE"
    REPOSITORY_ARTIFACT = "REPOSITORY_ARTIFACT"


@dataclass(frozen=True)
class CapabilityRequirement:
    """A single prerequisite required to execute a gate."""

    kind: CapabilityKind
    name: str
    required: bool = True
    declared_in: str | None = None
    detail: str = ""
    rationale: str = ""

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("CapabilityRequirement requires a name")
        if self.declared_in is not None and not self.declared_in:
            raise ValueError("declared_in must be non-empty when provided")

    @property
    def key(self) -> tuple[str, str]:
        return (self.kind.value, self.name)


@dataclass(frozen=True)
class GateDefinition:
    """Immutable metadata for one verification gate."""

    gate_id: str
    name: str
    purpose: str
    procedure: str
    command: CommandSpec
    acceptance_criteria: tuple[str, ...]
    required_capabilities: tuple[CapabilityRequirement, ...] = ()
    workdir: str | None = None
    mandatory: bool = True
    environment_sensitive: bool = False
    test_paths: tuple[str, ...] = ()
    expected_evidence: tuple[str, ...] = ()
    known_limitations: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        if not GATE_ID_PATTERN.match(self.gate_id):
            raise ValueError(f"Invalid gate id: {self.gate_id!r}")
        for label, value in (
            ("name", self.name),
            ("purpose", self.purpose),
            ("procedure", self.procedure),
        ):
            if not value.strip():
                raise ValueError(f"Gate {self.gate_id} requires a non-empty {label}")
        if not self.acceptance_criteria:
            raise ValueError(f"Gate {self.gate_id} requires acceptance criteria")
        if not self.command.argv:
            raise ValueError(f"Gate {self.gate_id} requires a command")
        seen: set[tuple[str, str]] = set()
        for requirement in self.required_capabilities:
            if requirement.key in seen:
                raise ValueError(
                    f"Gate {self.gate_id} has duplicate capability {requirement.key}"
                )
            seen.add(requirement.key)

    @property
    def is_environment_sensitive(self) -> bool:
        return self.environment_sensitive


@dataclass(frozen=True)
class GateCatalog:
    """Immutable, deterministically ordered collection of gate definitions."""

    gates: tuple[GateDefinition, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "gates", tuple(self.gates))
        self.validate()

    def validate(self) -> None:
        ids = [gate.gate_id for gate in self.gates]
        if len(ids) != len(set(ids)):
            raise ValueError("Gate catalog contains duplicate gate ids")
        if ids != sorted(ids, key=lambda value: int(value[1:])):
            raise ValueError("Gate catalog is not in deterministic order")
        if set(ids) != {f"G{index}" for index in range(1, 10)}:
            raise ValueError("Gate catalog must contain exactly G1 through G9")

    def get(self, gate_id: str) -> GateDefinition:
        for gate in self.gates:
            if gate.gate_id == gate_id:
                return gate
        raise KeyError(gate_id)

    def ids(self) -> tuple[str, ...]:
        return tuple(gate.gate_id for gate in self.gates)

    def __iter__(self) -> Iterator[GateDefinition]:
        return iter(self.gates)

    def __len__(self) -> int:
        return len(self.gates)


def _package(
    name: str,
    *,
    declared_in: str | None = None,
    required: bool = True,
    rationale: str = "",
) -> CapabilityRequirement:
    return CapabilityRequirement(
        kind=CapabilityKind.PYTHON_PACKAGE,
        name=name,
        required=required,
        declared_in=declared_in,
        rationale=rationale,
    )


def _executable(
    name: str, *, declared_in: str | None = None, rationale: str = ""
) -> CapabilityRequirement:
    return CapabilityRequirement(
        kind=CapabilityKind.EXECUTABLE,
        name=name,
        declared_in=declared_in,
        rationale=rationale,
    )


def _artifact(name: str, *, rationale: str = "") -> CapabilityRequirement:
    return CapabilityRequirement(
        kind=CapabilityKind.REPOSITORY_ARTIFACT,
        name=name,
        rationale=rationale,
    )


def build_default_catalog() -> GateCatalog:
    """Build the canonical G1–G9 catalog.

    Gate identities and commands follow MILESTONE_7_8_VERIFICATION_STRATEGY.md
    section 2. Commands are argument vectors and are never run through a shell.
    """

    gates = (
        GateDefinition(
            gate_id="G1",
            name="Unit tests",
            purpose="Verify unit-level behaviour of application modules.",
            procedure="python -m pytest tests/unit",
            command=CommandSpec(("python", "-m", "pytest", "tests/unit")),
            acceptance_criteria=("All collected unit tests pass; no failures or errors.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/unit.",
                ),
                _artifact(
                    "tests/unit",
                    rationale="The gate executes the unit test tree at this path.",
                ),
            ),
            test_paths=("tests/unit",),
            expected_evidence=("pytest summary line", "exit code"),
        ),
        GateDefinition(
            gate_id="G2",
            name="Integration tests",
            purpose="Verify component interaction against temporary SQLite databases.",
            procedure="python -m pytest tests/integration",
            command=CommandSpec(("python", "-m", "pytest", "tests/integration")),
            acceptance_criteria=("All collected integration tests pass; no failures or errors.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/integration.",
                ),
                _artifact(
                    "tests/integration",
                    rationale="The gate executes the integration test tree at this path.",
                ),
            ),
            test_paths=("tests/integration",),
            expected_evidence=("pytest summary line", "exit code"),
            known_limitations=("Subject to optional UI dependencies being installed.",),
        ),
        GateDefinition(
            gate_id="G3",
            name="Migration tests",
            purpose="Verify schema migrations are additive and idempotent.",
            procedure="python -m pytest tests/unit/test_migrations.py",
            command=CommandSpec(("python", "-m", "pytest", "tests/unit/test_migrations.py")),
            acceptance_criteria=("All migration tests pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/unit/test_migrations.py.",
                ),
                _artifact(
                    "tests/unit/test_migrations.py",
                    rationale="The gate executes this migration test module.",
                ),
            ),
            test_paths=("tests/unit/test_migrations.py",),
            expected_evidence=("pytest summary line", "exit code"),
        ),
        GateDefinition(
            gate_id="G4",
            name="Concurrency / project integrity",
            purpose="Verify project uniqueness and integrity under concurrent access.",
            procedure="python -m pytest tests/integration/services/test_project_integrity.py",
            command=CommandSpec(
                ("python", "-m", "pytest", "tests/integration/services/test_project_integrity.py")
            ),
            acceptance_criteria=("All project integrity tests pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest.",
                ),
                _package(
                    "sqlalchemy",
                    declared_in="pyproject.toml",
                    rationale="The integrity tests use SQLAlchemy sessions and engines.",
                ),
                _artifact(
                    "tests/integration/services/test_project_integrity.py",
                    rationale="The gate executes this project integrity test module.",
                ),
            ),
            test_paths=("tests/integration/services/test_project_integrity.py",),
            expected_evidence=("pytest summary line", "exit code"),
        ),
        GateDefinition(
            gate_id="G5",
            name="Whitespace / patch integrity",
            purpose="Detect whitespace errors and conflict markers in the working tree.",
            procedure="git diff --check",
            command=CommandSpec(("git", "diff", "--check")),
            acceptance_criteria=("No whitespace errors are reported.",),
            required_capabilities=(
                _executable("git", rationale="The gate command is git diff --check."),
            ),
            expected_evidence=("git output", "exit code"),
        ),
        GateDefinition(
            gate_id="G6",
            name="Lint",
            purpose="Static analysis with Ruff.",
            procedure="ruff check .",
            command=CommandSpec(("ruff", "check", ".")),
            acceptance_criteria=("Ruff reports no violations.",),
            required_capabilities=(
                _executable(
                    "ruff",
                    declared_in="pyproject.toml",
                    rationale="The gate command is ruff check .",
                ),
            ),
            environment_sensitive=True,
            expected_evidence=("ruff output", "exit code"),
            known_limitations=("Ruff is a declared development dependency, not a runtime one.",),
        ),
        GateDefinition(
            gate_id="G7",
            name="UI AppTest",
            purpose="Exercise Streamlit pages through the AppTest harness.",
            procedure="python -m pytest tests/integration/ui",
            command=CommandSpec(("python", "-m", "pytest", "tests/integration/ui")),
            acceptance_criteria=("All AppTest cases execute and pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/integration/ui.",
                ),
                _package(
                    "streamlit",
                    declared_in="pyproject.toml",
                    rationale="AppTest requires the Streamlit runtime and its testing harness.",
                ),
                _artifact(
                    "tests/integration/ui",
                    rationale="The gate executes the UI test tree at this path.",
                ),
            ),
            environment_sensitive=True,
            test_paths=("tests/integration/ui",),
            expected_evidence=("pytest summary line", "exit code"),
            known_limitations=("Module-level skips are not evidence of runtime success.",),
        ),
        GateDefinition(
            gate_id="G8",
            name="Browser E2E",
            purpose="Run Playwright-based browser journeys.",
            procedure="python -m pytest tests/integration/browser",
            command=CommandSpec(("python", "-m", "pytest", "tests/integration/browser")),
            acceptance_criteria=("All browser journeys execute and pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/integration/browser.",
                ),
                _package(
                    "playwright",
                    rationale=(
                        "Mandatory browser E2E gate: Playwright drives the browser journeys. "
                        "Absence blocks the gate and must never make it satisfiable."
                    ),
                ),
                _package(
                    "streamlit",
                    declared_in="pyproject.toml",
                    rationale="The browser journeys start the Streamlit application under test.",
                ),
                _artifact(
                    "tests/integration/browser",
                    rationale="The gate executes the browser test tree at this path.",
                ),
            ),
            environment_sensitive=True,
            test_paths=("tests/integration/browser",),
            expected_evidence=("pytest summary line", "exit code"),
            known_limitations=("Playwright is not declared in pyproject.toml.",),
        ),
        GateDefinition(
            gate_id="G9",
            name="HTTP-related verification",
            purpose="Verify HTTP client behaviour used by AI providers.",
            procedure="python -m pytest tests/unit/llm tests/unit/test_ollama_provider.py",
            command=CommandSpec(
                ("python", "-m", "pytest", "tests/unit/llm", "tests/unit/test_ollama_provider.py")
            ),
            acceptance_criteria=("All HTTP-related tests pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest.",
                ),
                _package(
                    "httpx",
                    declared_in="pyproject.toml",
                    rationale="The Ollama adapter and provider tests import httpx at module load.",
                ),
            ),
            environment_sensitive=True,
            test_paths=("tests/unit/llm", "tests/unit/test_ollama_provider.py"),
            expected_evidence=("pytest summary line", "exit code"),
        ),
    )
    return GateCatalog(gates=gates)


DEFAULT_CATALOG = build_default_catalog()