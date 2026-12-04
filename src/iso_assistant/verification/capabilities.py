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
    DEFAULT_CATALOG,
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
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


_MARKER_VARIABLE = (
    r"(?:python_version|python_full_version|os_name|sys_platform|platform_machine|"
    r"platform_python_implementation|platform_release|platform_system|platform_version|"
    r"implementation_name|implementation_version|extra)"
)
_MARKER_OPERATOR = r"(?:===|==|!=|<=|>=|<|>|~=|in|not\s+in)"
_MARKER_STRING = r"(?:\"[^\"]*\"|'[^']*')"
_MARKER_ATOM = (
    rf"(?:{_MARKER_VARIABLE}\s*{_MARKER_OPERATOR}\s*{_MARKER_STRING}"
    rf"|{_MARKER_STRING}\s*{_MARKER_OPERATOR}\s*{_MARKER_VARIABLE})"
)
_MARKER = rf"{_MARKER_ATOM}(?:\s*(?:and|or)\s*{_MARKER_ATOM})*"
_FALLBACK_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_FALLBACK_EXTRAS = (
    rf"\[\s*(?:{_FALLBACK_NAME}(?:\s*,\s*{_FALLBACK_NAME})*)?\s*\]"
)
_FALLBACK_PUBLIC_VERSION = (
    r"(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*"
    r"(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?"
    r"(?:\.dev[0-9]+)?"
)
_FALLBACK_VERSION = rf"{_FALLBACK_PUBLIC_VERSION}(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?"
_FALLBACK_WILDCARD = r"[0-9]+(?:\.[0-9]+)*\.\*"
_FALLBACK_TILDE = r"[0-9]+(?:\.[0-9]+)+"
_FALLBACK_SPECIFIER = (
    rf"(?:(?:==|!=)\s*(?:{_FALLBACK_WILDCARD}|{_FALLBACK_VERSION})"
    rf"|~=\s*(?:{_FALLBACK_TILDE}|{_FALLBACK_PUBLIC_VERSION})"
    rf"|(?:<=|>=|<|>)\s*{_FALLBACK_PUBLIC_VERSION})"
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


def normalize_package_name(name: str) -> str:
    """Normalize a distribution name per PEP 503."""

    return re.sub(r"[-_.]+", "-", name).lower()


def _fallback_requirement_name(text: str) -> str | None:
    """Conservative PEP 508 subset used only when ``packaging`` is unavailable.

    The whole string must match; a name-like prefix with trailing garbage is
    rejected and reported as unverifiable rather than as a valid requirement.
    """

    match = _FALLBACK_REQUIREMENT.match(text)
    return normalize_package_name(match.group("name")) if match else None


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
        from packaging.requirements import InvalidRequirement, Requirement
    except ImportError:
        return _fallback_requirement_name(text)
    try:
        return normalize_package_name(Requirement(text).name)
    except InvalidRequirement:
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


def _requirements_declares(
    name: str,
    *,
    project_root: Path,
    declared_in: str,
    seen: set[Path] | None = None,
    constraint: bool = False,
) -> bool | None:
    """Return whether a requirements file declares ``name``.

    ``None`` means the file or an include is missing, unreadable, cyclic,
    outside the project root, or contains an unsupported or malformed entry.
    A malformed entry is never reported as proven absence. Constraint files
    (``-c``/``--constraint``) are parsed for validity but never prove that a
    package is a declared dependency.
    """

    if seen is None:
        seen = set()
    current, _ = _resolve_within_root(project_root, declared_in)
    if current is None or current in seen:
        return None
    seen.add(current)
    try:
        content = current.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    target = normalize_package_name(name)
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("-"):
            parts = line.split(None, 1)
            option = parts[0]
            if option not in {"-r", "--requirement", "-c", "--constraint"}:
                return None
            if len(parts) < 2:
                return None
            nested, _ = _resolve_within_root(
                project_root, str(current.parent / parts[1].strip())
            )
            if nested is None:
                return None
            outcome = _requirements_declares(
                name,
                project_root=project_root,
                declared_in=str(nested),
                seen=seen,
                constraint=constraint or option in {"-c", "--constraint"},
            )
            if outcome is None:
                return None
            if outcome:
                return True
            continue
        parsed = _requirement_name(line)
        if parsed is None:
            return None
        if parsed == target and not constraint:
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
        verified = _requirements_declares(
            name, project_root=project_root, declared_in=declared_in
        )
        if verified is None:
            return None, f"{suffix} (requirement parser; unverifiable)"
        return verified, f"{suffix} (requirement parser)"
    return None, f"{suffix} (unsupported declaration format; unverifiable)"


def _artifact_candidate(project_root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve an artifact path inside ``project_root`` (see helper)."""

    return _resolve_within_root(project_root, name)


def check_capability(
    requirement: CapabilityRequirement,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] | None = None,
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
    which: Callable[[str], str | None] | None = None,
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
    which: Callable[[str], str | None] | None = None,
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