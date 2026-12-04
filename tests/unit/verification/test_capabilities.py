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
    DEFAULT_CATALOG,
    CapabilityKind,
    CapabilityRequirement,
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
        _package("httpx", declared_in="pyproject.toml"),
        project_root=ROOT,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True
    assert check.blocking


def test_declaration_is_not_proof_without_project_root() -> None:
    check = check_capability(
        _package("httpx", declared_in="pyproject.toml"), finder=lambda name: None
    )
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


def test_package_mention_in_requirements_comment_is_not_declaration(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "# synthetic-package is mentioned here\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-package", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_unknown_declaration_format_is_unverifiable(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text(
        "synthetic-package is mentioned in arbitrary Markdown\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-package", declared_in="README.md"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "unsupported declaration format" in check.detail


def test_malformed_pep508_is_unverifiable_not_absent(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "synthetic-package arbitrary-text\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-package", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None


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
    declared = check_capability(
        _package("httpx", declared_in="pyproject.toml"),
        project_root=ROOT,
        finder=lambda name: None,
    )
    installed = check_capability(_package("httpx"), finder=lambda name: object())
    assert declared.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert installed.state is CapabilityState.INSTALLED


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

def _declaration_check_named(tmp_path: Path, body: str, name: str) -> object:
    (tmp_path / "pyproject.toml").write_text(body, encoding="utf-8")
    return check_capability(
        _package(name, declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda value: None,
    )


def test_dependency_group_valid(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[dependency-groups]\ntest = ["synthetic-group"]\n', "synthetic-group"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]
    assert check.declaration_verified is True  # type: ignore[attr-defined]


def test_dependency_group_nested_include_group(tmp_path: Path) -> None:
    body = (
        "[dependency-groups]\n"
        'test = ["synthetic-nested"]\n'
        'dev = [{ include-group = "test" }]\n'
    )
    check = _declaration_check_named(tmp_path, body, "synthetic-nested")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_dependency_group_missing_include_group_is_unknown(tmp_path: Path) -> None:
    body = '[dependency-groups]\ndev = [{ include-group = "missing" }]\n'
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
    assert "structure invalid" in check.detail  # type: ignore[attr-defined]


def test_dependency_group_cycle_is_unknown(tmp_path: Path) -> None:
    body = (
        "[dependency-groups]\n"
        'a = [{ include-group = "b" }]\n'
        'b = [{ include-group = "a" }]\n'
    )
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_wrong_include_group_type_is_unknown(tmp_path: Path) -> None:
    body = "[dependency-groups]\ndev = [{ include-group = 1 }]\n"
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_wrong_group_type_is_unknown(tmp_path: Path) -> None:
    body = '[dependency-groups]\ntest = "synthetic"\n'
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_mixed_valid_and_invalid_is_unknown(tmp_path: Path) -> None:
    body = '[dependency-groups]\ntest = ["synthetic", 1]\n'
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_empty_is_not_declared(tmp_path: Path) -> None:
    check = _declaration_check_named(tmp_path, "[dependency-groups]\ntest = []\n", "synthetic")
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED  # type: ignore[attr-defined]
    assert check.declaration_verified is False  # type: ignore[attr-defined]


def test_pep508_specifier_is_recognized(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx>=0.27"]\n', "httpx"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_pep508_extras_are_recognized(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx[http2]>=0.27"]\n', "httpx"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_pep508_marker_is_recognized(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path,
        '[project]\ndependencies = ["httpx; python_version >= \'3.10\'"]\n',
        "httpx",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_pep508_option_is_not_a_package_name(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["-e ."]\n', "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_pep508_requirement_file_option_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("synthetic-req==1.0\n", encoding="utf-8")
    (tmp_path / "requirements-dev.txt").write_text(
        "-r requirements.txt\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-req", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda value: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_pep508_malformed_is_unknown(tmp_path: Path) -> None:
    for body in (
        '[project]\ndependencies = ["httpx arbitrary-text"]\n',
        '[project]\ndependencies = [">=1.0"]\n',
        '[project]\ndependencies = ["not a valid requirement"]\n',
    ):
        check = _declaration_check_named(tmp_path, body, "httpx")
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]

def test_fallback_parser_accepts_valid_requirement(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx>=0.27"]\n', "httpx"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_fallback_parser_rejects_trailing_garbage(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx arbitrary-text"]\n', "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_fallback_parser_rejects_malformed_extras(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx["]\n', "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_fallback_parser_rejects_malformed_marker(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx;"]\n', "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def _requirements_check(tmp_path: Path, files: dict, name: str) -> object:
    for filename, body in files.items():
        (tmp_path / filename).write_text(body, encoding="utf-8")
    return check_capability(
        _package(name, declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda value: None,
    )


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


def test_requirements_missing_include_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "-r missing.txt\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None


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


def test_requirements_unsupported_option_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--index-url https://example.invalid/simple\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN


def test_requirements_malformed_entry_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "httpx arbitrary-text\n"}, "httpx"
    )
    assert check.state is CapabilityState.UNKNOWN


def test_requirements_include_outside_root_is_unknown(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-requirements-7-8-4-r4.txt"
    outside.write_text("synthetic\n", encoding="utf-8")
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "-r ../outside-requirements-7-8-4-r4.txt\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN

def _fallback_check(tmp_path: Path, monkeypatch, requirement: str) -> object:
    monkeypatch.setitem(sys.modules, "packaging.requirements", None)
    return _declaration_check_named(
        tmp_path, f"[project]\ndependencies = ['{requirement}']\n", "httpx"
    )


def test_r5_fallback_plain_name(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r5_fallback_valid_extras(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx[http2]")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r5_fallback_valid_specifiers(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx>=0.27,<1")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r5_fallback_valid_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(
        tmp_path, monkeypatch, 'httpx; python_version >= "3.10"'
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r5_fallback_invalid_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx; python_version ===")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r5_fallback_empty_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx;")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r5_fallback_invalid_extras(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx[a,]")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r5_fallback_invalid_specifier(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx>=>1")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r5_fallback_trailing_text(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx>=1.0 garbage")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r5_fallback_without_packaging_malformed(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "not a valid requirement")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r5_requirement_short_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-r child.txt\n", "child.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED


def test_r5_requirement_long_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--requirement child.txt\n", "child.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED


def test_r5_constraint_short_does_not_declare(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-c constraints.txt\n", "constraints.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_r5_constraint_long_does_not_declare(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--constraint constraints.txt\n", "constraints.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED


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


def test_r5_cyclic_requirements_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-r child.txt\n", "child.txt": "-r requirements-dev.txt\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r5_missing_requirements_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "-r absent.txt\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r5_include_outside_root(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-r5-requirements.txt"
    outside.write_text("synthetic==1.0\n", encoding="utf-8")
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-r ../outside-r5-requirements.txt\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r5_unknown_directive(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--index-url https://example.invalid/simple\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r5_malformed_requirements_line(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "synthetic arbitrary-text\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r6_fallback_valid_simple(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r6_fallback_valid_extras(tmp_path: Path, monkeypatch) -> None:
    for requirement in ("httpx[http2,socks]", "httpx[]"):
        check = _fallback_check(tmp_path, monkeypatch, requirement)
        assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r6_fallback_valid_specifiers(tmp_path: Path, monkeypatch) -> None:
    for requirement in (
        "httpx>=0.27,<1",
        "httpx==1.0.*",
        "httpx~=1.0.0",
        "httpx>=1!2.0rc1.post2.dev3",
        "httpx==1!2.0rc1.post2.dev3+local.1",
    ):
        check = _fallback_check(tmp_path, monkeypatch, requirement)
        assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r6_fallback_valid_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(
        tmp_path,
        monkeypatch,
        'httpx; python_version >= "3.10" and os_name == "nt"',
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_r6_fallback_invalid_versions(tmp_path: Path, monkeypatch) -> None:
    for requirement in ("httpx==1..2", "httpx==1+", "httpx==1.0+", "httpx==1.0-1"):
        check = _fallback_check(tmp_path, monkeypatch, requirement)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_fallback_invalid_operators(tmp_path: Path, monkeypatch) -> None:
    for requirement in ("httpx>=>1", "httpx===1.0"):
        check = _fallback_check(tmp_path, monkeypatch, requirement)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_fallback_rejects_local_versions_in_non_equality_specifiers(
    tmp_path: Path, monkeypatch
) -> None:
    for requirement in (
        "httpx>1.0+local",
        "httpx>=1.0+local",
        "httpx<1.0+local",
        "httpx<=1.0+local",
        "httpx~=1.0+local",
    ):
        check = _fallback_check(tmp_path, monkeypatch, requirement)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_fallback_invalid_extras(tmp_path: Path, monkeypatch) -> None:
    for requirement in ("httpx[a,]", "httpx[a b]"):
        check = _fallback_check(tmp_path, monkeypatch, requirement)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_fallback_empty_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx;")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_fallback_invalid_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(tmp_path, monkeypatch, "httpx; python_version ===")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_fallback_text_after_marker(tmp_path: Path, monkeypatch) -> None:
    check = _fallback_check(
        tmp_path, monkeypatch, 'httpx; python_version >= "3.10" garbage'
    )
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_fallback_unsupported_syntax_is_unknown(tmp_path: Path, monkeypatch) -> None:
    for requirement in ('httpx; (python_version >= "3.10")', "httpx (>=1.0)"):
        check = _fallback_check(tmp_path, monkeypatch, requirement)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_r6_requirement_plain_include(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-r child.txt\n", "child.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED


def test_r6_constraint_plain_does_not_declare(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-c child.txt\n", "child.txt": "synthetic==1.0\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED


def test_r6_nested_requirement_inside_requirement(tmp_path: Path) -> None:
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


def test_r6_nested_requirement_inside_constraint_stays_constraint(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-c child.txt\n",
            "child.txt": "-r grand.txt\n",
            "grand.txt": "synthetic==1.0\n",
        },
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False  # type: ignore[attr-defined]


def test_r6_nested_constraint_inside_requirement_switches_branch(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-r child.txt\n",
            "child.txt": "-c grand.txt\n",
            "grand.txt": "synthetic==1.0\n",
        },
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED


def test_r6_constraint_context_survives_multiple_levels(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-c a.txt\n",
            "a.txt": "-r b.txt\n",
            "b.txt": "-c c.txt\n",
            "c.txt": "-r d.txt\n",
            "d.txt": "synthetic==1.0\n",
        },
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED


def test_r6_constraint_chain_with_nested_requirement(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-c constraints.txt\n",
            "constraints.txt": "-r nested.txt\n",
            "nested.txt": "synthetic==1.0\n",
        },
        "synthetic",
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False  # type: ignore[attr-defined]


def test_r6_cyclic_includes_are_safe(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {
            "requirements-dev.txt": "-c a.txt\n",
            "a.txt": "-r requirements-dev.txt\n",
        },
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r6_missing_include_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path, {"requirements-dev.txt": "-c absent.txt\n"}, "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r6_traversal_include_is_unknown(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-r6-requirements.txt"
    outside.write_text("synthetic==1.0\n", encoding="utf-8")
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "-c ../outside-r6-requirements.txt\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN


def test_r6_unknown_directive_is_unknown(tmp_path: Path) -> None:
    check = _requirements_check(
        tmp_path,
        {"requirements-dev.txt": "--frobnicate child.txt\n"},
        "synthetic",
    )
    assert check.state is CapabilityState.UNKNOWN
