"""Verify R5, R6, R6-A, and R7 audit packages without trusting their manifests."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import ntpath
import os
import re
import stat
import sys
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


def _validate_previous_result(data: bytes) -> list[str]:
    try:
        text = decode_text(data).strip()
    except UnicodeError:
        return ["MISMATCH previous T7 result unreadable: UnicodeError"]
    if not re.search(r"\bproblems=0\b", text):
        return ["MISMATCH previous T7 result does not record problems=0"]
    if re.search(r"\b(?:problems=[1-9]\d*|exit=[1-9]\d*)\b", text):
        return ["MISMATCH previous T7 result records a failed run"]
    if "exit=" in text and not re.search(r"\bexit=0\b", text):
        return ["MISMATCH previous T7 result does not record exit=0"]
    return []


def verify_package(
    root: Path,
    *,
    manifest_name: str,
    bundle_name: str,
    sidecar_name: str,
    result_name: str,
    required: list[str] | None = None,
    allow_missing_result: bool = False,
) -> tuple[list[str], int, int]:
    problems: list[str] = []
    try:
        root = root.resolve(strict=True)
    except OSError:
        return [f"MISMATCH package root missing: {root}"], 0, 0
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
        return problems, 0, 0

    manifest_data, manifest_error = read_entry_bytes(root, manifest_name)
    if manifest_data is None and manifest_error == "file missing":
        return [f"MISMATCH manifest missing: {manifest_name}"], 0, 0
    if manifest_data is None:
        return [f"MISMATCH manifest unreadable: {manifest_error}"], 0, 0
    try:
        manifest_text = decode_text(manifest_data)
    except UnicodeError:
        return ["MISMATCH manifest unreadable: UnicodeError"], 0, 0

    entries, parse_errors = parse_manifest(manifest_text)
    problems.extend(parse_errors)
    seen: dict[str, ManifestEntry] = {}
    artifact_bytes: dict[str, bytes] = {}
    embedded_count = 0
    external_count = 0
    result_key = _canonical_name(result_name)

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
        if allow_missing_result and key == result_key and entry.kind == EXTERNAL:
            external_count += 1
            continue
        data, read_error = read_entry_bytes(root, entry.name)
        if data is None:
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

    required_names = required_entries(Path(manifest_name).name)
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
                _canonical_name(RESULT_NAME),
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
    if sidecar_key in seen and (
        seen[sidecar_key].digest != "-" or seen[sidecar_key].size != "-"
    ):
        problems.append("MISMATCH sidecar hash/size cannot be self-referenced")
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

    result_missing_allowed = allow_missing_result and result_key in seen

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
    expected_sections = set(artifact_bytes)
    for name in sorted(expected_sections - set(sections)):
        label = "manifest" if name == manifest_key else "embedded"
        problems.append(f"MISMATCH missing {label} section: {name}")
    for name in sorted(set(sections) - expected_sections):
        problems.append(f"MISMATCH unaccounted bundle section: {name}")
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

    if not result_missing_allowed:
        result_data, result_error = read_entry_bytes(root, result_name)
        if result_data is None:
            if result_error == "path escapes package root":
                problems.append(f"MISMATCH path {result_name}: {result_error}")
            elif result_error == "file missing":
                problems.append(f"MISMATCH previous T7 result missing: {result_name}")
            else:
                problems.append(f"MISMATCH previous T7 result unreadable: {result_error}")
        else:
            problems.extend(_validate_previous_result(result_data))

    return problems, embedded_count, external_count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_root")
    parser.add_argument("--manifest", default="TASK_7_8_4_R7_MANIFEST.txt")
    parser.add_argument("--bundle", default="TASK_7_8_4_R7_COMPLETE_BUNDLE.md")
    parser.add_argument("--sidecar", default=SIDECAR_NAME)
    parser.add_argument("--result", default=RESULT_NAME)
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
    args = parser.parse_args(argv)

    root = Path(args.package_root)
    if not root.is_dir():
        print(f"MISMATCH package root missing: {args.package_root}")
        return 1
    problems, embedded, external = verify_package(
        root,
        manifest_name=args.manifest,
        bundle_name=args.bundle,
        sidecar_name=args.sidecar,
        result_name=args.result,
        required=args.require,
        allow_missing_result=args.allow_missing_result,
    )
    for problem in problems:
        print(problem)
    print(f"embedded={embedded} external={external} problems={len(problems)}")
    print("exit=0" if not problems else "exit=1")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
