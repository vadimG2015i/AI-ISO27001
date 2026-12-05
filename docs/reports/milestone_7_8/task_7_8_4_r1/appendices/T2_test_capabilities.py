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