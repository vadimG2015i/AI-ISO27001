# TASK 7.8.4-R4 - Source Code Appendix

Complete contents of every source and test file created or modified by R4.

## `src/iso_assistant/verification/capabilities.py`

- Repository-relative path: `src/iso_assistant/verification/capabilities.py`
- Status: modified
- Lines: 478
- Bytes: 16223
- SHA-256: `8ED6AB1BF8A22B1FB1F70FB8A33D5DF2E3A91C83CEC78F2C834D8120EB93E8EC`
- Purpose: PEP 735 dependency groups with include-group and cycle protection; PEP 508 requirement parsing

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


def _requirement_name(entry: object) -> str | None:
    """Extract the distribution name from a PEP 508 requirement string.

    Returns ``None`` for non-strings, options (``-e``, ``-r``, ``--index-url``),
    bare specifiers and malformed text. ``packaging`` is used when importable;
    otherwise a conservative subset parser is used. No dependency is added.
    """

    if not isinstance(entry, str):
        return None
    text = entry.strip()
    if not text:
        return None
    try:
        from packaging.requirements import Requirement
    except ImportError:
        return _fallback_requirement_name(text)
    try:
        return normalize_package_name(Requirement(text).name)
    except Exception:
        return None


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

    def _collect_group(group_name: str, groups: dict, visiting: set[str]) -> bool:
        if group_name in visiting or group_name not in groups:
            return False
        entries = groups[group_name]
        if not isinstance(entries, list):
            return False
        visiting.add(group_name)
        for entry in entries:
            if isinstance(entry, str):
                parsed = _requirement_name(entry)
                if parsed is None:
                    return False
                names.add(parsed)
            elif isinstance(entry, dict):
                if set(entry) != {"include-group"}:
                    return False
                reference = entry["include-group"]
                if not isinstance(reference, str):
                    return False
                if not _collect_group(reference, groups, visiting):
                    return False
            else:
                return False
        visiting.discard(group_name)
        return True

    groups = data.get("dependency-groups")
    if groups is not None:
        if not isinstance(groups, dict):
            return None
        for group_name in groups:
            if not _collect_group(group_name, groups, set()):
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

## `tests/unit/verification/test_capabilities.py`

- Repository-relative path: `tests/unit/verification/test_capabilities.py`
- Status: modified
- Lines: 497
- Bytes: 19480
- SHA-256: `0588174FE10BBDFC41ECFDACFACAAE6F5DC31C3359AB27BDD5374DD825BDCAD6`
- Purpose: PEP 735 and PEP 508 positive and negative tests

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
    (tmp_path / "requirements-dev.txt").write_text(
        "-r requirements.txt\nsynthetic-req==1.0\n", encoding="utf-8"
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
```python

## Inspected but unchanged

The following files were inspected and are not R4 modifications:

- `src/iso_assistant/verification/result.py`
- `src/iso_assistant/verification/regression.py`
- `src/iso_assistant/verification/commands.py`
- `src/iso_assistant/verification/evaluator.py`
- `src/iso_assistant/verification/__init__.py`
- `tests/unit/verification/test_result.py`
- `tests/unit/verification/test_regression.py`
- `tests/unit/verification/test_evaluator.py`
- `tests/unit/verification/test_catalog.py`
- `tests/unit/verification/test_classifier.py`
