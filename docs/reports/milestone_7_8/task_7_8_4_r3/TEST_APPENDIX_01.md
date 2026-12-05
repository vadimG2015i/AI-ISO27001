# TASK 7.8.4-R3 - Test Appendix 01

Full text of every modified test file.

## `tests/unit/verification/test_capabilities.py`

- Repository-relative path: `tests/unit/verification/test_capabilities.py`
- Status: modified
- Lines: 377
- Bytes: 14428
- SHA-256: `4542465C5E2F982775CBF75C4D280967D9C969A2CD4972CB4E405DE2A0C86064`
- Purpose: R3-01/R3-02 tests

```python
"""Tests for read-only capability detection (TASK 7.8.4-R2)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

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


def _artifact(name: str) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, name)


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
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None


def test_declaration_source_without_mention_is_package_not_declared() -> None:
    check = check_capability(
        _package("definitely-not-declared", declared_in="pyproject.toml"),
        project_root=ROOT,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declared_package_absent_from_environment(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['synthetic-declared-only']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-declared-only", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_package_absent_from_checked_declaration(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['other-package']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-absent", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declaration_file_missing_is_unknown(tmp_path: Path) -> None:
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "missing" in check.detail


def test_declaration_file_unreadable_is_unknown(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\ndependencies = []\n", encoding="utf-8")

    def _raise(*args: object, **kwargs: object) -> str:
        raise OSError("denied")

    monkeypatch.setattr(Path, "read_text", _raise)
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "unreadable" in check.detail


def test_declaration_substring_fallback_is_not_exact(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "synthetic-package-extra==1.0\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-package", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_missing_executable() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "definitely-not-real-exe")
    check = check_capability(requirement)
    assert check.state is CapabilityState.EXECUTABLE_MISSING


def test_missing_repository_artifact_with_root() -> None:
    check = check_capability(
        _artifact("docs/reports/does-not-exist-7-8-4-r2"), project_root=ROOT
    )
    assert check.state is CapabilityState.ARTIFACT_ABSENT


def test_repository_artifact_without_root_is_unknown() -> None:
    check = check_capability(_artifact("docs/reports/anything"))
    assert check.state is CapabilityState.UNKNOWN
    assert "project root" in check.detail


def test_absolute_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "inside.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact(str(tmp_path / "inside.txt")), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_absolute_path_outside_root_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-7-8-4-r2.txt"
    check = check_capability(_artifact(str(outside)), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_relative_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "file.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact("docs/file.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_parent_traversal_outside_root_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_multi_level_parent_traversal_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_symlink_escape_is_rejected_when_supported(tmp_path: Path) -> None:
    outside_dir = tmp_path.parent / "outside-dir-7-8-4-r2"
    outside_dir.mkdir(exist_ok=True)
    (outside_dir / "secret.txt").write_text("x", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported on this platform")
    check = check_capability(_artifact("link/secret.txt"), project_root=root)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_filesystem_access_error_is_unknown(tmp_path: Path) -> None:
    def _denied(value: str) -> bool:
        raise OSError("denied")

    check = check_capability(_artifact("anything.txt"), project_root=tmp_path, exists=_denied)
    assert check.state is CapabilityState.UNKNOWN
    assert "could not be inspected" in check.detail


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
    first = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    monkeypatch.chdir(tmp_path)
    second = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    assert first.state is second.state is CapabilityState.ARTIFACT_ABSENT


def test_declaration_is_not_installation() -> None:
    declared = check_capability(_package("httpx", declared_in="pyproject.toml"))
    installed = check_capability(_package("httpx"))
    assert declared.state is not CapabilityState.INSTALLED
    assert installed.state is CapabilityState.PACKAGE_NOT_DECLARED
def test_declaration_parent_traversal_is_rejected(tmp_path: Path, monkeypatch) -> None:
    outside = tmp_path.parent / "outside-declaration-7-8-4-r3.toml"
    outside.write_text("[project]\ndependencies = ['synthetic']\n", encoding="utf-8")
    calls: list[str] = []
    original = Path.read_text

    def _spy(self, *args, **kwargs):
        calls.append(str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _spy)
    check = check_capability(
        _package("synthetic", declared_in="../outside-declaration-7-8-4-r3.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "escapes project root" in check.detail
    assert calls == []


def test_declaration_absolute_outside_root_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-absolute-7-8-4-r3.toml"
    outside.write_text("[project]\ndependencies = ['synthetic']\n", encoding="utf-8")
    check = check_capability(
        _package("synthetic", declared_in=str(outside)),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_declaration_absolute_inside_root_is_accepted(tmp_path: Path) -> None:
    inside = tmp_path / "pyproject.toml"
    inside.write_text("[project]\ndependencies = ['synthetic-inside']\n", encoding="utf-8")
    check = check_capability(
        _package("synthetic-inside", declared_in=str(inside)),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_declaration_symlink_escape_is_rejected(tmp_path: Path) -> None:
    outside_dir = tmp_path.parent / "outside-decl-dir-7-8-4-r3"
    outside_dir.mkdir(exist_ok=True)
    (outside_dir / "pyproject.toml").write_text(
        "[project]\ndependencies = ['synthetic']\n", encoding="utf-8"
    )
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported on this platform")
    check = check_capability(
        _package("synthetic", declared_in="link/pyproject.toml"),
        project_root=root,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_declaration_read_error_is_unknown(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\ndependencies = []\n", encoding="utf-8")

    def _raise(*args: object, **kwargs: object) -> str:
        raise OSError("denied")

    monkeypatch.setattr(Path, "read_text", _raise)
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "unreadable" in check.detail


def _declaration_check(tmp_path: Path, body: str) -> object:
    (tmp_path / "pyproject.toml").write_text(body, encoding="utf-8")
    return check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )


def test_toml_project_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, 'project = "not-a-table"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
    assert "structure invalid" in check.detail  # type: ignore[attr-defined]


def test_toml_dependencies_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[project]\ndependencies = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_optional_dependencies_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, "[project]\noptional-dependencies = []\n")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_dependency_groups_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, 'dependency-groups = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_poetry_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[tool]\npoetry = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_build_system_requires_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[build-system]\nrequires = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_valid_toml_is_still_recognized(tmp_path: Path) -> None:
    check = _declaration_check(
        tmp_path, "[project]\ndependencies = ['synthetic']\n"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]
    assert check.declaration_verified is True  # type: ignore[attr-defined]


def test_check_capability_does_not_raise_on_malformed_toml(tmp_path: Path) -> None:
    bodies = [
        'project = "x"\n',
        "[project]\ndependencies = 1\n",
        "[project]\noptional-dependencies = 1\n",
        "dependency-groups = 1\n",
        "[tool]\npoetry = 1\n",
        "[build-system]\nrequires = 1\n",
    ]
    for body in bodies:
        check = _declaration_check(tmp_path, body)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
```python

## `tests/unit/verification/test_result.py`

- Repository-relative path: `tests/unit/verification/test_result.py`
- Status: modified
- Lines: 330
- Bytes: 11705
- SHA-256: `CABC6A7D954E5EF595F75AB22577891D53622C8A2E5DD50C42EBE08C507FC5BD`
- Purpose: R3-03 tests

```python
"""Tests for the gate result contract (TASK 7.8.4)."""

from __future__ import annotations

import json

import pytest

from iso_assistant.verification.capabilities import CapabilityCheck, CapabilityReport, CapabilityState
from iso_assistant.verification.catalog import CapabilityKind, CapabilityRequirement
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


def _capability(detail: str) -> CapabilityReport:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "synthetic-tool")
    return CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING, detail),),
    )


def test_secret_in_every_field_is_absent_from_whole_payload() -> None:
    secret = "sk-synthetic-0001"
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        command=CommandSpec(("python", "-m", "pytest", secret), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        explanation=f"failed with {secret}",
        evidence_refs=(f"appendices/{secret}.txt",),
        limitations=(f"token {secret} leaked",),
        capability=_capability(f"missing {secret}"),
        secrets=(secret,),
    )
    payload = result.to_dict()
    serialized = json.dumps(payload, sort_keys=True)
    assert secret not in serialized
    assert "***REDACTED***" in serialized


def test_secret_only_in_workdir_is_redacted_in_command_and_workdir() -> None:
    secret = "sk-synthetic-0002"
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        secrets=(secret,),
    )
    payload = result.to_dict()
    assert secret not in payload["command"]
    assert secret not in payload["workdir"]
    assert "***REDACTED***" in payload["command"]
    assert "***REDACTED***" in payload["workdir"]


def test_command_spec_redact_covers_workdir_without_mutating_original() -> None:
    secret = "sk-synthetic-0003"
    original = CommandSpec(("python", secret), workdir=f"C:\\tmp\\{secret}")
    redacted = original.redact((secret,))
    assert original.argv == ("python", secret)
    assert original.workdir == f"C:\\tmp\\{secret}"
    assert secret not in redacted.render()
    assert "***REDACTED***" in redacted.render()


def test_multiple_secrets_are_all_redacted() -> None:
    first = "sk-synthetic-0004"
    second = "sk-synthetic-0005"
    result = _result(
        command=CommandSpec(("python", first, second), workdir=f"C:\\{first}\\{second}"),
        explanation=f"{first} and {second}",
        secrets=(first, second),
    )
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert first not in serialized
    assert second not in serialized


def test_empty_secret_list_leaves_payload_unchanged() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir="C:\\tmp"),
        explanation="plain text",
        secrets=(),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest (workdir=C:\\tmp)"
    assert payload["explanation"] == "plain text"


def test_strings_without_secrets_are_not_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest")),
        explanation="all good",
        secrets=("sk-synthetic-0006",),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest"
    assert payload["explanation"] == "all good"
def test_secret_in_capability_requirement_name_is_redacted() -> None:
    secret = "sk-synthetic-0101"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"docs/{secret}/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, "missing"),),
    )
    result = _result(capability=capability, secrets=(secret,))
    payload = result.to_dict()
    serialized = json.dumps(payload, sort_keys=True)
    assert secret not in serialized
    assert "***REDACTED***" in serialized
    assert requirement.name == f"docs/{secret}/file.toml"


def test_secret_in_capability_name_and_other_fields_is_redacted() -> None:
    secret = "sk-synthetic-0102"
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, secret)
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING, secret),),
    )
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        command=CommandSpec(("python", secret), workdir=f"C:\\{secret}"),
        workdir=f"C:\\{secret}",
        explanation=secret,
        evidence_refs=(f"appendices/{secret}.txt",),
        limitations=(secret,),
        capability=capability,
        secrets=(secret,),
    )
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert secret not in serialized


def test_multiple_secrets_including_capability_name_are_redacted() -> None:
    first = "sk-synthetic-0103"
    second = "sk-synthetic-0104"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"{first}/{second}")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability, secrets=(first, second))
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert first not in serialized
    assert second not in serialized


def test_no_secrets_leaves_capability_name_unchanged() -> None:
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, "docs/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability, secrets=())
    payload = result.to_dict()
    assert payload["capability"]["checks"][0]["name"] == "docs/file.toml"


def test_empty_secret_list_with_capability_name() -> None:
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, "docs/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability)
    first = result.to_dict()
    second = result.to_dict()
    assert first == second
    assert first["capability"]["checks"][0]["name"] == "docs/file.toml"


def test_repeated_serialization_does_not_mutate_capability() -> None:
    secret = "sk-synthetic-0105"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"docs/{secret}")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, secret),),
    )
    result = _result(capability=capability, secrets=(secret,))
    first = result.to_dict()
    second = result.to_dict()
    assert first == second
    assert capability.checks[0].requirement.name == f"docs/{secret}"
    assert capability.checks[0].detail == secret
```python
