"""Verify audit packages with strict R8 T7 result provenance."""

from __future__ import annotations

import argparse
import base64
import binascii
import datetime as dt
import hashlib
import ntpath
import os
import re
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

EXTERNAL = "EXTERNAL"
EMBEDDED = "EMBEDDED"
RESULT_NAME = "T7_result.txt"
SIDECAR_NAME = "BUNDLE_SHA256.txt"
FORMAT_HEADER = "# T7-A bundle format 1"
BEGIN_RE = re.compile(
    r"<!-- T7A1-BEGIN path=([A-Za-z0-9_-]+) bytes=([0-9]+) "
    r"sha256=([0-9A-Fa-f]{64}) -->"
)
END_RE = re.compile(r"<!-- T7A1-END path=([A-Za-z0-9_-]+) -->")
LEGACY_HEADER_RE = re.compile(rb"(?m)^## Artifact: `([^`\r\n]+)`\r?\n")
SHA_RE = re.compile(r"[0-9A-Fa-f]{64}\Z")
RESULT_FORMAT = "TASK_7_8_4_R8_T7_RESULT_V1"
RESULT_TASK = "TASK_7.8.4-R8"
VERIFIER_VERSION = "r8-provenance-1"
RESULT_FIELDS = frozenset(
    {
        "format",
        "task",
        "STATUS",
        "exit_code",
        "problems",
        "manifest_sha256",
        "bundle_sha256",
        "verifier",
        "verifier_version",
        "command",
        "checked_at_utc",
        "checked_components",
    }
)
RESULT_COMPONENTS = frozenset({"manifest", "embedded_files", "bundle", "sidecar"})
LEGACY_RESULT_FORMATS = {
    "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt": "r5",
    "TASK_7_8_4_R6_MANIFEST.txt": "r6",
    "TASK_7_8_4_R6_A_MANIFEST.txt": "r6a",
    "TASK_7_8_4_R7_MANIFEST.txt": "r7",
}
SUPPORTED_RESULT_FORMATS = ("r5", "r6", "r6a", "r7", "r8")
R8_MANIFEST_NAME = "TASK_7_8_4_R8_MANIFEST.txt"
LEGACY_COUNT_RE = re.compile(
    r"(?m)^embedded=([0-9]+) external=([0-9]+) problems=([0-9]+)\r?$"
)
LEGACY_EXIT_RE = re.compile(r"(?m)^exit=([0-9]+)\r?$")

R5_REQUIRED = frozenset(
    {
        "TASK_7_8_4_R5_REMEDIATION_REPORT.md",
        "TASK_7_8_4_R5_REMEDIATION_DIFFS.md",
        "TASK_7_8_4_R5_REMEDIATION_TESTS.md",
        "TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md",
        "T1_targeted.log",
        "T2_unit.log",
        "T3_integration.log",
        "T4_full.log",
        "T5_diffcheck.log",
        "T6_ruff.log",
        "T7_verify_package.py",
        SIDECAR_NAME,
        RESULT_NAME,
    }
)
R6_REQUIRED = frozenset(
    {
        "TASK_7_8_4_R6_REMEDIATION_REPORT.md",
        "TASK_7_8_4_R6_REMEDIATION_DIFFS.md",
        "TASK_7_8_4_R6_REMEDIATION_TESTS.md",
        "TASK_7_8_4_R6_GIT_STATE.md",
        "T1_targeted.log",
        "T2_capabilities.log",
        "T3_unit.log",
        "T4_integration.log",
        "T5_full.log",
        "T6_diffcheck.log",
        "T7_r5.log",
        "T8_negative.log",
        "T9_ruff.log",
        "T7_verify_package_r6.py",
        SIDECAR_NAME,
        RESULT_NAME,
    }
)
R6A_REQUIRED = frozenset(
    {
        "TASK_7_8_4_R6_A_REPORT.md",
        "INITIAL_GIT_STATE.md",
        "TASK_7_8_4_R6_A_DIFFS.md",
        "TASK_7_8_4_R6_A_TESTS.md",
        "FINAL_GIT_STATE.md",
        "T7_verify_package_r6_a.py",
        "test_t7_verifier_r6.py",
        *(f"T{i}_{name}.log" for i, name in enumerate(
            (
                "verifier",
                "verification_package",
                "capabilities",
                "unit",
                "integration",
                "full_regression",
                "diff_check",
                "ruff",
                "actual_r6",
                "actual_r5",
            ),
            start=1,
        )),
        SIDECAR_NAME,
        RESULT_NAME,
    }
)
R7_REQUIRED = frozenset(
    {
        "TASK_7_8_4_R7_INITIAL_INSPECTION.md",
        "TASK_7_8_4_R7_COMPLETION_REPORT.md",
        "TASK_7_8_4_R7_DIFFS.md",
        "TASK_7_8_4_R7_TESTS.md",
        "TASK_7_8_4_R7_G1_G9_MATRIX.md",
        "TASK_7_8_4_R7_GIT_STATE.md",
        "T7_verify_package_r7.py",
        "tests/unit/verification/test_t7_verifier_r7_security.py",
        "logs/T1_verifier.log",
        "logs/T2_verification_package.log",
        "logs/T3_capabilities.log",
        "logs/T4_unit.log",
        "logs/T5_integration.log",
        "logs/T6_full_regression.log",
        "logs/full_regression_workstream_b.log",
        "logs/T7_symlink_regression.log",
        "logs/T7_final_package_verification.log",
        "logs/R7_assembly_integrity.log",
        "logs/ruff_check.log",
        "logs/ruff_check_final.log",
        "logs/ruff_r7_files.log",
        "logs/ruff_r7_files_final.log",
        "logs/Pylance_syntax.log",
        "logs/git_diff_check.log",
        SIDECAR_NAME,
        RESULT_NAME,
    }
)
@dataclass(frozen=True)
class ManifestEntry:
    digest: str
    size: str
    kind: str
    name: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def decode_text(data: bytes) -> str:
    if b"\x00" in data[:4]:
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", data, 0, len(data), "unsupported encoding")


def _canonical_name(name: str) -> str:
    normalized = name.replace("\\", "/")
    return normalized.casefold() if os.name == "nt" else normalized


def resolve_entry(root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve a relative package path and reject traversal on either platform."""

    if not name or name != name.strip() or "\x00" in name:
        return None, "empty, padded, or invalid path"

    posix = PurePosixPath(name.replace("\\", "/"))
    windows = PureWindowsPath(name)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        return None, "absolute path"

    raw_parts = re.split(r"[\\/]+", name)
    if any(part in {"..", "."} for part in raw_parts):
        return None, "path contains dot traversal"
    if any(not part for part in raw_parts):
        return None, "path contains an empty component"

    try:
        resolved_root = root
        candidate = (resolved_root / Path(*raw_parts)).resolve(strict=False)
    except FileNotFoundError:
        return None, "package root does not exist"
    except OSError:
        return None, "path cannot be resolved"
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        return None, "path escapes package root"
    return candidate, ""


def _final_path_for_fd(fd: int) -> Path:
    if os.name == "nt":
        import ctypes
        import msvcrt

        get_final_path = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
        get_final_path.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_wchar),
            ctypes.c_uint32,
            ctypes.c_uint32,
        ]
        get_final_path.restype = ctypes.c_uint32
        buffer = ctypes.create_unicode_buffer(32768)
        length = get_final_path(
            msvcrt.get_osfhandle(fd),
            buffer,
            len(buffer),
            0,
        )
        if not length or length >= len(buffer):
            raise OSError(ctypes.get_last_error(), "cannot resolve opened package file")
        final_path = buffer.value
        if final_path.startswith("\\\\?\\UNC\\"):
            final_path = "\\\\" + final_path[8:]
        elif final_path.startswith("\\\\?\\"):
            final_path = final_path[4:]
        return Path(final_path)

    descriptor_path = Path("/proc/self/fd") / str(fd)
    return Path(os.readlink(descriptor_path)).resolve(strict=True)


def _fd_is_within_root(root: Path, fd: int) -> bool:
    final_path = _final_path_for_fd(fd)
    if os.name == "nt":
        root_name = ntpath.normcase(ntpath.normpath(str(root)))
        final_name = ntpath.normcase(ntpath.normpath(str(final_path)))
        try:
            return ntpath.commonpath((root_name, final_name)) == root_name
        except ValueError:
            return False
    try:
        final_path.relative_to(root)
    except ValueError:
        return False
    return True


def read_entry_bytes(root: Path, name: str) -> tuple[bytes | None, str]:
    path, reason = resolve_entry(root, name)
    if path is None:
        return None, reason

    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None, "file missing"
    except OSError:
        return None, "file cannot be safely opened"

    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None, "not a regular file"
        if not _fd_is_within_root(root, fd):
            return None, "path escapes package root"
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            return stream.read(), ""
    except OSError:
        return None, "file cannot be safely read"
    finally:
        if fd >= 0:
            os.close(fd)


def parse_manifest(text: str) -> tuple[list[ManifestEntry], list[str]]:
    entries: list[ManifestEntry] = []
    errors: list[str] = []

    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("  ", 3)
        if len(parts) != 4 or any(part == "" for part in parts):
            errors.append(f"MISMATCH malformed manifest entry on line {number}")
            continue

        if parts[0] == EXTERNAL:
            if parts[1] != "-" or parts[2] != "NOT-EMBEDDED":
                errors.append(f"MISMATCH malformed external manifest entry on line {number}")
                continue
            entry = ManifestEntry("-", "-", EXTERNAL, parts[3])
        else:
            digest, size, kind, name = parts
            if kind not in {EMBEDDED, EXTERNAL}:
                errors.append(f"MISMATCH invalid manifest status on line {number}")
                continue
            if digest != "-" and not SHA_RE.fullmatch(digest):
                errors.append(f"MISMATCH invalid SHA-256 on manifest line {number}")
                continue
            if size != "-" and not size.isdecimal():
                errors.append(f"MISMATCH invalid size on manifest line {number}")
                continue
            if (digest == "-") != (size == "-"):
                errors.append(f"MISMATCH incomplete hash/size pair on manifest line {number}")
                continue
            if kind == EMBEDDED and (digest == "-" or size == "-"):
                errors.append(f"MISMATCH embedded entry lacks hash/size on line {number}")
                continue
            entry = ManifestEntry(digest.upper(), size, kind, name)

        if not entry.name or entry.name != entry.name.strip():
            errors.append(f"MISMATCH invalid path on manifest line {number}")
            continue
        entries.append(entry)

    return entries, errors


def required_entries(manifest_name: str) -> frozenset[str]:
    if manifest_name == "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt":
        return R5_REQUIRED
    if manifest_name == "TASK_7_8_4_R6_MANIFEST.txt":
        return R6_REQUIRED
    if manifest_name == "TASK_7_8_4_R6_A_MANIFEST.txt":
        return R6A_REQUIRED
    if manifest_name == "TASK_7_8_4_R7_MANIFEST.txt":
        return R7_REQUIRED
    return frozenset({SIDECAR_NAME, RESULT_NAME})


def resolve_result_format(manifest_name: str, override: str = "auto") -> str | None:
    """Resolve the result grammar explicitly; unknown manifests are rejected."""

    if override != "auto":
        return override if override in SUPPORTED_RESULT_FORMATS else None
    name = Path(manifest_name).name
    if name in LEGACY_RESULT_FORMATS:
        return LEGACY_RESULT_FORMATS[name]
    if name == R8_MANIFEST_NAME:
        return "r8"
    return None


def _decode_modern_bundle(data: bytes) -> tuple[dict[str, bytes], list[str]]:
    sections: dict[str, bytes] = {}
    errors: list[str] = []
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeDecodeError:
        return {}, ["MISMATCH bundle is not valid ASCII T7-A format"]
    if not lines or lines[0] != FORMAT_HEADER:
        return {}, ["MISMATCH invalid T7-A bundle header"]

    index = 1
    while index < len(lines):
        if lines[index] == "":
            index += 1
            continue
        match = BEGIN_RE.fullmatch(lines[index])
        if match is None:
            errors.append(f"MISMATCH unexpected bundle data on line {index + 1}")
            break
        encoded_path, size_text, expected_digest = match.groups()
        try:
            name_bytes = base64.b64decode(
                encoded_path + "=" * (-len(encoded_path) % 4),
                altchars=b"-_",
                validate=True,
            )
            name = name_bytes.decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            errors.append(f"MISMATCH invalid artifact path encoding on line {index + 1}")
            break
        canonical_path = base64.urlsafe_b64encode(name_bytes).decode("ascii").rstrip("=")
        if canonical_path != encoded_path:
            errors.append(f"MISMATCH non-canonical artifact path encoding: {name}")
        index += 1
        payload: list[str] = []
        end_match = None
        while index < len(lines):
            end_match = END_RE.fullmatch(lines[index])
            if end_match is not None:
                break
            if BEGIN_RE.fullmatch(lines[index]):
                errors.append(f"MISMATCH nested bundle section: {name}")
                return sections, errors
            payload.append(lines[index])
            index += 1
        if end_match is None:
            errors.append(f"MISMATCH unterminated bundle section: {name}")
            break
        if end_match.group(1) != encoded_path:
            errors.append(f"MISMATCH bundle section end path: {name}")
            index += 1
            continue
        try:
            artifact = base64.b64decode("".join(payload), validate=True)
        except (ValueError, binascii.Error):
            errors.append(f"MISMATCH invalid base64 artifact section: {name}")
            index += 1
            continue
        if len(artifact) != int(size_text):
            errors.append(f"MISMATCH bundle section size: {name}")
        if sha256_bytes(artifact) != expected_digest.upper():
            errors.append(f"MISMATCH bundle section sha256: {name}")
        key = _canonical_name(name)
        if key in sections:
            errors.append(f"MISMATCH duplicate bundle section: {name}")
        else:
            sections[key] = artifact
        index += 1

    return sections, errors


def _decode_legacy_bundle(
    data: bytes, artifact_bytes: dict[str, bytes]
) -> tuple[dict[str, bytes], list[str]]:
    """Decode old four-backtick Markdown sections by their exact boundaries."""

    sections: dict[str, bytes] = {}
    errors: list[str] = []
    headers = list(LEGACY_HEADER_RE.finditer(data))
    for position, header in enumerate(headers):
        name = header.group(1).decode("utf-8")
        key = _canonical_name(name)
        if key in sections:
            errors.append(f"MISMATCH duplicate bundle section: {name}")
            continue
        block_end = headers[position + 1].start() if position + 1 < len(headers) else len(data)
        block = data[header.end():block_end]
        opening = re.match(rb"(?:\r?\n)*````\r?\n", block)
        if opening is None:
            errors.append(f"MISMATCH malformed legacy bundle section: {name}")
            continue
        body_start = opening.end()
        expected = artifact_bytes.get(key)
        if expected is None:
            errors.append(f"MISMATCH unaccounted bundle section: {name}")
            continue
        allowed_payloads = {expected}
        try:
            allowed_payloads.add(decode_text(expected).encode("utf-8"))
        except UnicodeError:
            pass

        close_positions = [
            match.start()
            for match in re.finditer(rb"(?m)^````(?=\r?$)", block[body_start:])
        ]
        matches: list[bytes] = []
        for close in close_positions:
            raw_payload = block[body_start:body_start + close]
            candidates = [raw_payload]
            if raw_payload.endswith(b"\r\n"):
                candidates.append(raw_payload[:-2])
            elif raw_payload.endswith(b"\n"):
                candidates.append(raw_payload[:-1])
            if any(candidate in allowed_payloads for candidate in candidates):
                matches.append(expected)
        if len(matches) != 1:
            errors.append(f"MISMATCH legacy bundle content is incomplete or ambiguous: {name}")
            continue
        sections[key] = expected

    return sections, errors


def decode_bundle(
    data: bytes, artifact_bytes: dict[str, bytes]
) -> tuple[dict[str, bytes], list[str]]:
    if data.startswith((FORMAT_HEADER + "\n").encode("ascii")):
        return _decode_modern_bundle(data)
    sections, errors = _decode_legacy_bundle(data, artifact_bytes)
    return sections, errors


def _bundle_display_names(data: bytes) -> dict[str, str]:
    """Map canonical section keys back to the names used in the bundle."""

    display: dict[str, str] = {}
    if data.startswith((FORMAT_HEADER + "\n").encode("ascii")):
        for match in BEGIN_RE.finditer(data.decode("ascii", errors="replace")):
            encoded = match.group(1)
            try:
                name = base64.b64decode(
                    encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True
                ).decode("utf-8")
            except (binascii.Error, UnicodeDecodeError):
                continue
            display[_canonical_name(name)] = name
        return display
    for match in LEGACY_HEADER_RE.finditer(data):
        name = match.group(1).decode("utf-8")
        display[_canonical_name(name)] = name
    return display


def _read_sidecar(data: bytes, bundle_name: str, bundle_data: bytes) -> list[str]:
    errors: list[str] = []
    try:
        lines = decode_text(data).splitlines()
    except UnicodeError:
        return ["MISMATCH sidecar unreadable: UnicodeError"]
    values: dict[str, str] = {}
    for line in lines:
        if not line:
            continue
        if "=" not in line:
            errors.append("MISMATCH malformed sidecar line")
            continue
        key, value = line.split("=", 1)
        if key in values:
            errors.append(f"MISMATCH duplicate sidecar field: {key}")
        values[key] = value
    if set(values) != {"bundle", "sha256", "bytes"}:
        errors.append("MISMATCH sidecar must contain bundle, sha256, and bytes")
    if values.get("bundle") != bundle_name:
        errors.append(f"MISMATCH sidecar bundle name: {values.get('bundle')} disk={bundle_name}")
    actual_digest = sha256_bytes(bundle_data)
    if values.get("sha256") != actual_digest:
        errors.append(
            f"MISMATCH bundle sha256: sidecar={values.get('sha256')} disk={actual_digest}"
        )
    if values.get("bytes") != str(len(bundle_data)):
        errors.append(
            f"MISMATCH bundle bytes: sidecar={values.get('bytes')} disk={len(bundle_data)}"
        )
    return errors


def _validate_legacy_result(data: bytes, result_format: str) -> tuple[list[str], bool]:
    """Validate a historical R5/R6/R6-A/R7 result record.

    Returns ``(errors, is_pass)``. A well-formed record is not necessarily a
    successful final verification: the R7 record is explicitly NOT RUN and can
    never establish final provenance.
    """

    try:
        text = decode_text(data)
    except UnicodeError:
        return ["MISMATCH previous T7 result unreadable: expected UTF-8"], False

    if result_format == "r7":
        fields: dict[str, str] = {}
        for number, line in enumerate(text.splitlines(), start=1):
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key in fields:
                return [f"MISMATCH duplicate legacy R7 result field: {key}"], False
            fields[key] = value
        if fields.get("STATUS") != "NOT RUN":
            return ["MISMATCH legacy R7 result STATUS must be NOT RUN"], False
        if "provenance" not in fields:
            return ["MISMATCH missing legacy R7 result field: provenance"], False
        return ["MISMATCH legacy R7 result cannot establish final provenance"], False

    counts = LEGACY_COUNT_RE.findall(text)
    if len(counts) != 1:
        return ["MISMATCH malformed legacy T7 result counts"], False
    embedded, external, problems = (int(value) for value in counts[0])
    errors: list[str] = []
    if problems != 0:
        errors.append("MISMATCH legacy T7 result problems must be 0")
    if result_format in {"r6", "r6a"}:
        exits = LEGACY_EXIT_RE.findall(text)
        if not exits:
            errors.append("MISMATCH legacy T7 result exit code missing")
        elif any(int(value) != 0 for value in exits):
            errors.append("MISMATCH legacy T7 result exit code must be 0")
    if result_format == "r6a" and not text.startswith("Command: "):
        errors.append("MISMATCH legacy R6-A result command line missing")
    if embedded < 0 or external < 0:
        errors.append("MISMATCH legacy T7 result counts invalid")
    return errors, not errors


def _validate_r8_result(
    data: bytes,
    *,
    manifest_sha256: str,
    bundle_sha256: str,
) -> list[str]:
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return ["MISMATCH previous T7 result unreadable: expected UTF-8"]

    fields: dict[str, str] = {}
    errors: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line or "=" not in line:
            errors.append(f"MISMATCH malformed previous T7 result line {number}")
            continue
        key, value = line.split("=", 1)
        if key in fields:
            errors.append(f"MISMATCH duplicate previous T7 result field: {key}")
            continue
        if key not in RESULT_FIELDS:
            errors.append(f"MISMATCH unknown previous T7 result field: {key}")
            continue
        fields[key] = value

    missing = RESULT_FIELDS - fields.keys()
    for key in sorted(missing):
        errors.append(f"MISMATCH missing previous T7 result field: {key}")
    if missing:
        return errors

    if fields["format"] != RESULT_FORMAT:
        errors.append("MISMATCH previous T7 result format")
    if fields["task"] != RESULT_TASK:
        errors.append("MISMATCH previous T7 result task")
    if fields["STATUS"] != "PASS":
        errors.append("MISMATCH previous T7 result STATUS must be PASS")
    if fields["exit_code"] != "0":
        errors.append("MISMATCH previous T7 result exit_code must be 0")
    if fields["problems"] != "0":
        errors.append("MISMATCH previous T7 result problems must be 0")
    if fields["verifier"] != "T7_verify_package_r8.py":
        errors.append("MISMATCH previous T7 result verifier")
    if fields["verifier_version"] != VERIFIER_VERSION:
        errors.append("MISMATCH previous T7 result verifier_version")
    if not fields["command"] or fields["command"] != fields["command"].strip():
        errors.append("MISMATCH previous T7 result command")

    for key, actual in (
        ("manifest_sha256", manifest_sha256),
        ("bundle_sha256", bundle_sha256),
    ):
        recorded = fields[key]
        if not SHA_RE.fullmatch(recorded):
            errors.append(f"MISMATCH previous T7 result {key} format")
        elif recorded.upper() != actual:
            errors.append(
                f"MISMATCH previous T7 result {key}: "
                f"recorded={recorded.upper()} actual={actual}"
            )

    checked_at = fields["checked_at_utc"]
    try:
        if not checked_at.endswith("Z"):
            raise ValueError("UTC Z suffix required")
        parsed_time = dt.datetime.fromisoformat(checked_at)
        if parsed_time.utcoffset() != dt.timedelta(0):
            raise ValueError("timestamp is not UTC")
    except ValueError:
        errors.append("MISMATCH previous T7 result checked_at_utc")

    components = fields["checked_components"].split(",")
    if (
        len(components) != len(set(components))
        or set(components) != RESULT_COMPONENTS
    ):
        errors.append("MISMATCH previous T7 result checked_components")

    return errors


def verify_package(
    root: Path,
    *,
    manifest_name: str,
    bundle_name: str,
    sidecar_name: str,
    result_name: str,
    required: list[str] | None = None,
    allow_missing_result: bool = False,
    manifest_format: str | None = None,
) -> tuple[list[str], int, int, bool]:
    problems: list[str] = []
    try:
        root = root.resolve(strict=True)
    except OSError:
        return [f"MISMATCH package root missing: {root}"], 0, 0, False
    paths: dict[str, Path] = {}
    for label, name in (
        ("manifest", manifest_name),
        ("bundle", bundle_name),
        ("sidecar", sidecar_name),
        ("result", result_name),
    ):
        path, reason = resolve_entry(root, name)
        if path is None:
            problems.append(f"MISMATCH invalid {label} path {name}: {reason}")
        else:
            paths[label] = path
    if len(paths) != 4:
        return problems, 0, 0, False

    manifest_data, manifest_error = read_entry_bytes(root, manifest_name)
    if manifest_data is None and manifest_error == "file missing":
        return [f"MISMATCH manifest missing: {manifest_name}"], 0, 0, False
    if manifest_data is None:
        return [f"MISMATCH manifest unreadable: {manifest_error}"], 0, 0, False
    try:
        manifest_text = decode_text(manifest_data)
    except UnicodeError:
        return ["MISMATCH manifest unreadable: UnicodeError"], 0, 0, False

    entries, parse_errors = parse_manifest(manifest_text)
    problems.extend(parse_errors)
    seen: dict[str, ManifestEntry] = {}
    artifact_bytes: dict[str, bytes] = {}
    embedded_count = 0
    external_count = 0
    result_key = _canonical_name(result_name)
    resolved_format = resolve_result_format(manifest_name, manifest_format or "auto")
    if resolved_format is None:
        return [f"MISMATCH unsupported manifest format: {manifest_name}"], 0, 0, False
    result_format = resolved_format
    bootstrap_used = False

    for entry in entries:
        key = _canonical_name(entry.name)
        if key in seen:
            problems.append(f"MISMATCH duplicate manifest entry: {entry.name}")
            continue
        seen[key] = entry
        path, reason = resolve_entry(root, entry.name)
        if path is None:
            problems.append(f"MISMATCH path {entry.name}: {reason}")
            continue
        data, read_error = read_entry_bytes(root, entry.name)
        if data is None:
            if (
                allow_missing_result
                and key == result_key
                and entry.kind == EXTERNAL
                and read_error == "file missing"
            ):
                external_count += 1
                bootstrap_used = True
                continue
            if read_error == "file missing":
                problems.append(f"MISMATCH missing {entry.kind.lower()} file: {entry.name}")
            elif read_error == "path escapes package root":
                problems.append(f"MISMATCH path {entry.name}: {read_error}")
            else:
                problems.append(f"MISMATCH unreadable {entry.name}: {read_error}")
            continue
        if entry.kind == EMBEDDED:
            embedded_count += 1
            artifact_bytes[key] = data
        else:
            external_count += 1
        if entry.digest != "-" and sha256_bytes(data) != entry.digest:
            problems.append(
                f"MISMATCH sha256 {entry.name}: manifest={entry.digest} disk={sha256_bytes(data)}"
            )
        if entry.size != "-" and str(len(data)) != entry.size:
            problems.append(
                f"MISMATCH size {entry.name}: manifest={entry.size} disk={len(data)}"
            )

    required_names = set(required_entries(Path(manifest_name).name))
    if result_key != _canonical_name(RESULT_NAME):
        required_names.discard(RESULT_NAME)
        required_names.add(result_name)
    for name in sorted(required_names):
        key = _canonical_name(name)
        if key not in seen:
            problems.append(f"MISMATCH required manifest entry missing: {name}")
            continue
        expected_kind = (
            EXTERNAL
            if key
            in {
                _canonical_name(SIDECAR_NAME),
                result_key,
            }
            else EMBEDDED
        )
        if seen[key].kind != expected_kind:
            problems.append(
                f"MISMATCH required manifest entry has wrong status: "
                f"{name} expected={expected_kind} actual={seen[key].kind}"
            )
    for name in required or []:
        if _canonical_name(name) not in seen:
            problems.append(f"MISMATCH required manifest entry missing: {name}")

    sidecar_key = _canonical_name(sidecar_name)
    manifest_key = _canonical_name(manifest_name)
    bundle_key = _canonical_name(bundle_name)
    if result_format == "r8":
        if sidecar_key in seen and (
            seen[sidecar_key].digest != "-" or seen[sidecar_key].size != "-"
        ):
            problems.append("MISMATCH sidecar hash/size cannot be self-referenced")
        if result_key in seen and (
            seen[result_key].digest != "-" or seen[result_key].size != "-"
        ):
            problems.append("MISMATCH T7 result hash/size cannot be self-referenced")
        if manifest_key in seen:
            problems.append("MISMATCH manifest cannot hash itself")
        if bundle_key in seen:
            problems.append("MISMATCH bundle cannot be embedded or self-hashed")

    if sidecar_key not in seen:
        problems.append(f"MISMATCH required external entry missing: {SIDECAR_NAME}")
    elif seen[sidecar_key].kind != EXTERNAL:
        problems.append(f"MISMATCH sidecar must be EXTERNAL: {SIDECAR_NAME}")
    if result_key not in seen:
        problems.append(f"MISMATCH required previous T7 result entry missing: {result_name}")
    elif seen[result_key].kind != EXTERNAL:
        problems.append(f"MISMATCH previous T7 result must be EXTERNAL: {result_name}")

    bundle_data, bundle_error = read_entry_bytes(root, bundle_name)
    bundle_available = bundle_data is not None
    if bundle_data is None:
        if bundle_error == "file missing":
            problems.append(f"MISMATCH bundle missing: {bundle_name}")
        else:
            problems.append(f"MISMATCH bundle unreadable: {bundle_error}")
        bundle_data = b""

    artifact_bytes[manifest_key] = manifest_data
    sections, section_errors = decode_bundle(bundle_data, artifact_bytes)
    problems.extend(section_errors)
    display_names = _bundle_display_names(bundle_data)
    entry_display = {_canonical_name(entry.name): entry.name for entry in entries}
    expected_sections = set(artifact_bytes)
    for name in sorted(expected_sections - set(sections)):
        label = "manifest" if name == manifest_key else "embedded"
        problems.append(
            f"MISMATCH missing {label} section: "
            f"{display_names.get(name, entry_display.get(name, name))}"
        )
    for name in sorted(set(sections) - expected_sections):
        problems.append(
            f"MISMATCH unaccounted bundle section: {display_names.get(name, name)}"
        )
    for name in sorted(expected_sections & set(sections)):
        if sections[name] != artifact_bytes[name]:
            problems.append(f"MISMATCH bundle content differs from disk: {name}")

    sidecar_data, sidecar_error = read_entry_bytes(root, sidecar_name)
    if sidecar_data is None:
        if sidecar_error == "file missing":
            problems.append(f"MISMATCH sidecar missing: {sidecar_name}")
        else:
            problems.append(f"MISMATCH sidecar unreadable: {sidecar_error}")
    elif bundle_available:
        problems.extend(_read_sidecar(sidecar_data, paths["bundle"].name, bundle_data))

    if not bootstrap_used:
        result_data, result_error = read_entry_bytes(root, result_name)
        if result_data is None:
            if result_error == "path escapes package root":
                problems.append(f"MISMATCH path {result_name}: {result_error}")
            elif result_error == "file missing":
                problems.append(f"MISMATCH previous T7 result missing: {result_name}")
            else:
                problems.append(f"MISMATCH previous T7 result unreadable: {result_error}")
        else:
            if result_format == "r8":
                problems.extend(
                    _validate_r8_result(
                        result_data,
                        manifest_sha256=sha256_bytes(manifest_data),
                        bundle_sha256=sha256_bytes(bundle_data),
                    )
                )
            else:
                legacy_errors, _ = _validate_legacy_result(result_data, result_format)
                problems.extend(legacy_errors)

    return problems, embedded_count, external_count, bootstrap_used


def _atomic_write_result(root: Path, result_name: str, text: str) -> None:
    target, reason = resolve_entry(root, result_name)
    if target is None:
        raise ValueError(reason)
    descriptor, temporary = tempfile.mkstemp(
        dir=target.parent, prefix=".T7_result.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _render_r8_result(manifest_sha256: str, bundle_sha256: str, command: str) -> str:
    values = {
        "format": RESULT_FORMAT,
        "task": RESULT_TASK,
        "STATUS": "PASS",
        "exit_code": "0",
        "problems": "0",
        "manifest_sha256": manifest_sha256,
        "bundle_sha256": bundle_sha256,
        "verifier": Path(__file__).name,
        "verifier_version": VERIFIER_VERSION,
        "command": command,
        "checked_at_utc": dt.datetime.now(dt.UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "checked_components": ",".join(sorted(RESULT_COMPONENTS)),
    }
    return "".join(f"{key}={values[key]}\n" for key in sorted(RESULT_FIELDS))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_root")
    parser.add_argument("--manifest", default="TASK_7_8_4_R8_MANIFEST.txt")
    parser.add_argument("--bundle", default="TASK_7_8_4_R8_COMPLETE_BUNDLE.md")
    parser.add_argument("--sidecar", default=SIDECAR_NAME)
    parser.add_argument("--result", default=RESULT_NAME)
    parser.add_argument(
        "--manifest-format",
        default="auto",
        choices=("auto", *SUPPORTED_RESULT_FORMATS),
        help="explicit result grammar; auto resolves only known manifest names",
    )
    parser.add_argument("--require", action="append", default=[])
    parser.add_argument(
        "--allow-missing-result",
        action="store_true",
        help="bootstrap-only exception before the first result is generated",
    )
    parser.add_argument(
        "--require-result",
        action="store_true",
        help="deprecated compatibility flag; the previous result is required by default",
    )
    parser.add_argument(
        "--generate-result",
        action="store_true",
        help=(
            "standard result-generation cycle: bootstrap verification, atomic "
            "result write, then final verification without the bootstrap exception"
        ),
    )
    args = parser.parse_args(argv)

    root = Path(args.package_root)
    if not root.is_dir():
        print(f"MISMATCH package root missing: {args.package_root}")
        return 1
    root = root.resolve(strict=True)

    if args.generate_result:
        if args.allow_missing_result:
            print("MISMATCH --generate-result cannot be combined with --allow-missing-result")
            return 1
        target, target_reason = resolve_entry(root, args.result)
        if target is None:
            print(f"MISMATCH invalid result path {args.result}: {target_reason}")
            return 1
        problems, embedded, external, bootstrap_used = verify_package(
            root,
            manifest_name=args.manifest,
            bundle_name=args.bundle,
            sidecar_name=args.sidecar,
            result_name=args.result,
            required=args.require,
            allow_missing_result=True,
            manifest_format=args.manifest_format,
        )
        for problem in problems:
            print(problem)
        print(f"embedded={embedded} external={external} problems={len(problems)}")
        print("mode=BOOTSTRAP_ONLY final_provenance=NOT_VERIFIED")
        if problems:
            print("result_written=NO")
            print("exit=1")
            return 1
        manifest_data, manifest_error = read_entry_bytes(root, args.manifest)
        bundle_data, bundle_error = read_entry_bytes(root, args.bundle)
        if manifest_data is None or bundle_data is None:
            print(f"MISMATCH result inputs unreadable: {manifest_error or bundle_error}")
            print("result_written=NO")
            print("exit=1")
            return 1
        backup = target.read_bytes() if target.is_file() else None
        command = (
            f"python {Path(__file__).name} {args.package_root} "
            f"--manifest {args.manifest} --bundle {args.bundle} "
            f"--result {args.result} --manifest-format {args.manifest_format} "
            "--generate-result"
        )
        try:
            _atomic_write_result(
                root,
                args.result,
                _render_r8_result(
                    sha256_bytes(manifest_data), sha256_bytes(bundle_data), command
                ),
            )
        except (OSError, ValueError) as exc:
            print(f"MISMATCH result write failed: {type(exc).__name__}: {exc}")
            print("result_written=NO")
            print("exit=1")
            return 1
        print(f"result_written={args.result}")
        final_problems, final_embedded, final_external, final_bootstrap = verify_package(
            root,
            manifest_name=args.manifest,
            bundle_name=args.bundle,
            sidecar_name=args.sidecar,
            result_name=args.result,
            required=args.require,
            allow_missing_result=False,
            manifest_format=args.manifest_format,
        )
        for problem in final_problems:
            print(problem)
        print(
            f"embedded={final_embedded} external={final_external} "
            f"problems={len(final_problems)}"
        )
        print(
            "mode=BOOTSTRAP_ONLY final_provenance=NOT_VERIFIED"
            if final_bootstrap
            else "mode=FINAL"
        )
        if final_problems:
            if backup is None:
                try:
                    target.unlink(missing_ok=True)
                except OSError as exc:
                    print(f"MISMATCH rollback unlink failed: {type(exc).__name__}: {exc}")
            else:
                try:
                    _atomic_write_result(
                        root, args.result, backup.decode("utf-8")
                    )
                except (OSError, ValueError, UnicodeError) as exc:
                    print(f"MISMATCH rollback failed: {type(exc).__name__}: {exc}")
            print("final_result=ROLLED_BACK")
            print("exit=1")
            return 1
        print("final_result=PASS")
        print("exit=0")
        return 0

    problems, embedded, external, bootstrap_used = verify_package(
        root,
        manifest_name=args.manifest,
        bundle_name=args.bundle,
        sidecar_name=args.sidecar,
        result_name=args.result,
        required=args.require,
        allow_missing_result=args.allow_missing_result,
        manifest_format=args.manifest_format,
    )
    for problem in problems:
        print(problem)
    print(f"embedded={embedded} external={external} problems={len(problems)}")
    resolved = resolve_result_format(args.manifest, args.manifest_format)
    print(f"result_format={resolved or 'UNSUPPORTED'}")
    if bootstrap_used:
        print("mode=BOOTSTRAP_ONLY final_provenance=NOT_VERIFIED")
    print("exit=0" if not problems else "exit=1")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
