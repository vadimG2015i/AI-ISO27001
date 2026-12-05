# TASK 7.8.4-R8 — Audit Extract

## A. Краткая сводка

**Назначение R8:** привязать запись T7 к точным байтам текущего manifest и bundle, чтобы успешный результат от старой версии пакета нельзя было принять за результат текущей сборки.

**Что выявил R7:** R7 verifier проверял только наличие в тексте предыдущего результата `problems=0` и, если поле присутствовало, `exit=0`; эти сведения не связывали запись с хешами manifest/bundle. Фактический R7 `T7_result.txt` указывал `STATUS=NOT RUN` (строка 2), поэтому он не являлся успешным результатом финальной проверки.

**Изменения R8 относительно R7:** строгая UTF-8 запись с обязательными полями; проверки статуса, кода завершения, счётчика проблем, формата SHA-256, verifier/version, UTC-времени и перечня компонентов; сравнение `manifest_sha256` и `bundle_sha256` с хешами текущих байтов; запрет хеширования/размера `T7_result.txt` в manifest; явная маркировка bootstrap как неполной provenance-проверки. Существующие descriptor-based reads и проверки точных bundle sections сохранены.

**Ограничения:** 28 тестов созданы, но НЕ запускались по требованию. AST parsing выполнен статически; T7 verifier, pytest, Ruff и runtime-проверки не запускались. Не сформированы R8 manifest/bundle/sidecar/result, поэтому финальная provenance-проверка R8 не подтверждена. Независимая приёмка не заявляется.

**Несогласованность предыдущего отчёта:** в `TASK_7_8_4_R8_IMPLEMENTATION_REPORT.md` осталась фраза “For R8 (and custom non-legacy manifests)”; текущий исходник строже и применяет R8 schema ко всем переданным manifest names. Это extract отражает фактический текущий исходник; implementation report не изменялся в этой read-only задаче.

## B. Полный исходный код verifier

Путь: `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`
Размер: 30,053 байта. SHA-256: `5B3AD30A9FCCBED336E7E52CB369610D24D7B10DEB5270F31D350E677789F168`.
Ниже приведён полный исходный файл без сокращений.

`````python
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
        parsed_time = dt.datetime.fromisoformat(checked_at[:-1] + "+00:00")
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
            problems.extend(
                _validate_r8_result(
                    result_data,
                    manifest_sha256=sha256_bytes(manifest_data),
                    bundle_sha256=sha256_bytes(bundle_data),
                )
            )

    return problems, embedded_count, external_count, bootstrap_used


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_root")
    parser.add_argument("--manifest", default="TASK_7_8_4_R8_MANIFEST.txt")
    parser.add_argument("--bundle", default="TASK_7_8_4_R8_COMPLETE_BUNDLE.md")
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
    problems, embedded, external, bootstrap_used = verify_package(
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
    if bootstrap_used:
        print("mode=BOOTSTRAP_ONLY final_provenance=NOT_VERIFIED")
    print("exit=0" if not problems else "exit=1")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
`````

## C. Полный исходный код тестов

Путь: `tests/unit/verification/test_t7_verifier_r8_provenance.py`
Размер: 14,895 байт. SHA-256: `766E2D8EF9EE3CEB7C8AB00D5C28E9F98A6A74D0CDB5177889529C3D51342AED`.
Ниже приведён полный тестовый модуль без сокращений. В нём 28 функций `test_*`; весь модуль не запускался.
`````python
"""Provenance-binding regressions for the R8 T7 package verifier."""

from __future__ import annotations

import base64
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VERIFIER = (
    ROOT
    / "docs"
    / "reports"
    / "milestone_7_8"
    / "task_7_8_4_r8"
    / "T7_verify_package_r8.py"
)
MANIFEST = "manifest.txt"
BUNDLE = "bundle.md"
SIDECAR = "BUNDLE_SHA256.txt"
RESULT = "T7_result.txt"
ARTIFACT = "artifact.bin"
FORMAT_HEADER = "# T7-A bundle format 1"
RESULT_FIELDS = [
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
]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _section(name: str, data: bytes) -> list[str]:
    path = base64.urlsafe_b64encode(name.encode("utf-8")).decode("ascii").rstrip("=")
    payload = base64.b64encode(data).decode("ascii")
    return [
        f"<!-- T7A1-BEGIN path={path} bytes={len(data)} sha256={_sha256(data)} -->",
        payload,
        f"<!-- T7A1-END path={path} -->",
    ]


def _rebuild_package(root: Path) -> None:
    artifact = (root / ARTIFACT).read_bytes()
    manifest = (
        f"{_sha256(artifact)}  {len(artifact)}  EMBEDDED  {ARTIFACT}\n"
        f"EXTERNAL  -  NOT-EMBEDDED  {SIDECAR}\n"
        f"EXTERNAL  -  NOT-EMBEDDED  {RESULT}\n"
    ).encode("utf-8")
    (root / MANIFEST).write_bytes(manifest)

    sections = [FORMAT_HEADER]
    sections.extend(_section(ARTIFACT, artifact))
    sections.extend(_section(MANIFEST, manifest))
    bundle = ("\n".join(sections) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={_sha256(bundle)}\nbytes={len(bundle)}\n",
        encoding="utf-8",
    )


def _package(tmp_path: Path, *, with_result: bool = True) -> Path:
    root = tmp_path / "package"
    root.mkdir()
    (root / ARTIFACT).write_bytes(b"fixture artifact bytes\n")
    _rebuild_package(root)
    if with_result:
        _write_result(root)
    return root


def _result_values(root: Path) -> dict[str, str]:
    return {
        "format": "TASK_7_8_4_R8_T7_RESULT_V1",
        "task": "TASK_7.8.4-R8",
        "STATUS": "PASS",
        "exit_code": "0",
        "problems": "0",
        "manifest_sha256": _sha256((root / MANIFEST).read_bytes()),
        "bundle_sha256": _sha256((root / BUNDLE).read_bytes()),
        "verifier": "T7_verify_package_r8.py",
        "verifier_version": "r8-provenance-1",
        "command": "python T7_verify_package_r8.py package --manifest manifest.txt",
        "checked_at_utc": "2026-01-02T03:04:05Z",
        "checked_components": "manifest,embedded_files,bundle,sidecar",
    }


def _render_result(root: Path, **overrides: str) -> bytes:
    values = _result_values(root)
    values.update(overrides)
    return "".join(f"{key}={values[key]}\n" for key in RESULT_FIELDS).encode("utf-8")


def _write_result(root: Path, **overrides: str) -> None:
    (root / RESULT).write_bytes(_render_result(root, **overrides))


def _run(root: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(VERIFIER),
            str(root),
            "--manifest",
            MANIFEST,
            "--bundle",
            BUNDLE,
            "--sidecar",
            SIDECAR,
            "--result",
            RESULT,
            "--require",
            ARTIFACT,
            *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_accepts_result_bound_to_current_manifest_and_bundle(tmp_path: Path) -> None:
    result = _run(_package(tmp_path))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "problems=0" in result.stdout


def test_rejects_successful_result_from_previous_manifest(tmp_path: Path) -> None:
    root = _package(tmp_path)
    old_result = (root / RESULT).read_bytes()
    (root / ARTIFACT).write_bytes(b"updated artifact bytes\n")
    _rebuild_package(root)
    (root / RESULT).write_bytes(old_result)

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result manifest_sha256" in result.stdout


def test_rejects_successful_result_from_previous_bundle(tmp_path: Path) -> None:
    root = _package(tmp_path)
    old_result = (root / RESULT).read_bytes()
    bundle_path = root / BUNDLE
    bundle_path.write_bytes(bundle_path.read_bytes() + b"\n")
    bundle = bundle_path.read_bytes()
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={_sha256(bundle)}\nbytes={len(bundle)}\n",
        encoding="utf-8",
    )
    (root / RESULT).write_bytes(old_result)

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result bundle_sha256" in result.stdout


def test_rejects_well_formed_but_wrong_manifest_sha256(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, manifest_sha256="A" * 64)

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result manifest_sha256" in result.stdout


def test_rejects_well_formed_but_wrong_bundle_sha256(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, bundle_sha256="B" * 64)

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result bundle_sha256" in result.stdout


def test_rejects_missing_manifest_sha256(tmp_path: Path) -> None:
    root = _package(tmp_path)
    values = _result_values(root)
    del values["manifest_sha256"]
    (root / RESULT).write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="utf-8",
    )

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH missing previous T7 result field: manifest_sha256" in result.stdout


def test_rejects_missing_bundle_sha256(tmp_path: Path) -> None:
    root = _package(tmp_path)
    values = _result_values(root)
    del values["bundle_sha256"]
    (root / RESULT).write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="utf-8",
    )

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH missing previous T7 result field: bundle_sha256" in result.stdout


def test_rejects_malformed_sha256(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, manifest_sha256="not-a-sha256")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result manifest_sha256 format" in result.stdout


def test_rejects_wrong_result_format_identifier(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, format="UNRECOGNIZED_FORMAT")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result format" in result.stdout


def test_rejects_wrong_result_task_identifier(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, task="TASK_7.8.4-R7")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result task" in result.stdout


def test_rejects_fail_status(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, STATUS="FAIL")

    result = _run(root)

    assert result.returncode == 1
    assert "STATUS must be PASS" in result.stdout


def test_rejects_nonzero_exit_code(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, exit_code="1")

    result = _run(root)

    assert result.returncode == 1
    assert "exit_code must be 0" in result.stdout


def test_rejects_nonzero_problem_count(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, problems="2")

    result = _run(root)

    assert result.returncode == 1
    assert "problems must be 0" in result.stdout


def test_rejects_duplicate_fields(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / RESULT).write_bytes(_render_result(root) + b"STATUS=PASS\n")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH duplicate previous T7 result field: STATUS" in result.stdout


def test_rejects_unknown_fields(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / RESULT).write_bytes(_render_result(root) + b"unexpected=value\n")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH unknown previous T7 result field: unexpected" in result.stdout


def test_rejects_non_utc_timestamp(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, checked_at_utc="2026-01-02T03:04:05+02:00")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result checked_at_utc" in result.stdout


def test_rejects_incomplete_checked_components(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, checked_components="manifest,bundle")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result checked_components" in result.stdout


def test_rejects_arbitrary_text_containing_problems_zero(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / RESULT).write_text("arbitrary text problems=0\n", encoding="utf-8")

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH unknown previous T7 result field" in result.stdout


def test_rejects_missing_result_in_normal_mode(tmp_path: Path) -> None:
    result = _run(_package(tmp_path, with_result=False))

    assert result.returncode == 1
    assert "MISMATCH previous T7 result missing: T7_result.txt" in result.stdout


def test_bootstrap_accepts_missing_result_but_is_not_final_verification(
    tmp_path: Path,
) -> None:
    result = _run(_package(tmp_path, with_result=False), "--allow-missing-result")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "mode=BOOTSTRAP_ONLY final_provenance=NOT_VERIFIED" in result.stdout


def test_bootstrap_flag_does_not_skip_an_existing_invalid_result(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _write_result(root, STATUS="FAIL")

    result = _run(root, "--allow-missing-result")

    assert result.returncode == 1
    assert "STATUS must be PASS" in result.stdout


def test_bootstrap_still_rejects_corrupted_embedded_artifact(tmp_path: Path) -> None:
    root = _package(tmp_path, with_result=False)
    (root / ARTIFACT).write_bytes(b"tampered artifact\n")

    result = _run(root, "--allow-missing-result")

    assert result.returncode == 1
    assert f"MISMATCH sha256 {ARTIFACT}" in result.stdout


def test_bootstrap_still_rejects_wrong_sidecar(tmp_path: Path) -> None:
    root = _package(tmp_path, with_result=False)
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={'0' * 64}\nbytes=0\n",
        encoding="utf-8",
    )

    result = _run(root, "--allow-missing-result")

    assert result.returncode == 1
    assert "MISMATCH bundle sha256" in result.stdout
    assert "MISMATCH bundle bytes" in result.stdout


def test_manifest_change_after_result_creation_breaks_binding(tmp_path: Path) -> None:
    root = _package(tmp_path)
    old_result = (root / RESULT).read_bytes()
    manifest_path = root / MANIFEST
    manifest_path.write_bytes(manifest_path.read_bytes() + b"# changed after result\n")
    _rebuild_bundle_and_sidecar_for_current_manifest(root)
    (root / RESULT).write_bytes(old_result)

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result manifest_sha256" in result.stdout


def _rebuild_bundle_and_sidecar_for_current_manifest(root: Path) -> None:
    artifact = (root / ARTIFACT).read_bytes()
    manifest = (root / MANIFEST).read_bytes()
    sections = [FORMAT_HEADER]
    sections.extend(_section(ARTIFACT, artifact))
    sections.extend(_section(MANIFEST, manifest))
    bundle = ("\n".join(sections) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={_sha256(bundle)}\nbytes={len(bundle)}\n",
        encoding="utf-8",
    )


def test_bundle_change_after_result_creation_breaks_binding(tmp_path: Path) -> None:
    root = _package(tmp_path)
    old_result = (root / RESULT).read_bytes()
    _rebuild_bundle_and_sidecar_for_current_manifest(root)
    bundle_path = root / BUNDLE
    bundle_path.write_bytes(bundle_path.read_bytes() + b"\n")
    bundle = bundle_path.read_bytes()
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={_sha256(bundle)}\nbytes={len(bundle)}\n",
        encoding="utf-8",
    )
    (root / RESULT).write_bytes(old_result)

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH previous T7 result bundle_sha256" in result.stdout


def test_changing_only_result_does_not_change_manifest_or_bundle_hashes(
    tmp_path: Path,
) -> None:
    root = _package(tmp_path)
    manifest_before = _sha256((root / MANIFEST).read_bytes())
    bundle_before = _sha256((root / BUNDLE).read_bytes())

    (root / RESULT).write_bytes(b"changed result bytes only\n")

    assert _sha256((root / MANIFEST).read_bytes()) == manifest_before
    assert _sha256((root / BUNDLE).read_bytes()) == bundle_before


def test_rejects_manifest_entry_that_hashes_the_result(tmp_path: Path) -> None:
    root = _package(tmp_path)
    result_data = (root / RESULT).read_bytes()
    manifest_path = root / MANIFEST
    manifest = manifest_path.read_text(encoding="utf-8")
    manifest = manifest.replace(
        f"EXTERNAL  -  NOT-EMBEDDED  {RESULT}",
        f"{_sha256(result_data)}  {len(result_data)}  EXTERNAL  {RESULT}",
    )
    manifest_path.write_text(manifest, encoding="utf-8")
    _rebuild_bundle_and_sidecar_for_current_manifest(root)

    result = _run(root)

    assert result.returncode == 1
    assert "MISMATCH T7 result hash/size cannot be self-referenced" in result.stdout


def test_rejects_result_section_in_bundle(tmp_path: Path) -> None:
    root = _package(tmp_path)
    artifact = (root / ARTIFACT).read_bytes()
    manifest = (root / MANIFEST).read_bytes()
    result_data = (root / RESULT).read_bytes()
    sections = [FORMAT_HEADER]
    sections.extend(_section(ARTIFACT, artifact))
    sections.extend(_section(MANIFEST, manifest))
    sections.extend(_section(RESULT, result_data))
    bundle = ("\n".join(sections) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={_sha256(bundle)}\nbytes={len(bundle)}\n",
        encoding="utf-8",
    )

    result = _run(root)

    assert result.returncode == 1
    assert f"MISMATCH unaccounted bundle section: {RESULT}" in result.stdout
`````

## D. BEFORE → AFTER

Номера строк относятся к фактически проверенным файлам. Фрагменты до/после короткие и дословные; полный новый verifier и тесты приведены выше.

### D1. Формат и проверка предыдущего T7 result

**BEFORE — `docs/reports/milestone_7_8/task_7_8_4_r7/T7_verify_package_r7.py`, строки 486–497:**

```python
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
```

Старая CLI-печать R7 (строки 712–713) была `embedded=... external=... problems=...` и `exit=0|exit=1`; это не содержало binding к текущей сборке. Сам R7 result сейчас — NOT RUN, не пример успешной проверки.

**AFTER — `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`, строки 30–49 и 505–546; fixture формата в `tests/unit/verification/test_t7_verifier_r8_provenance.py`, строки 86–100:**

```python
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
```

Конкретные значения fixture (test file, строки 86–100):

```python
return {
    "format": "TASK_7_8_4_R8_T7_RESULT_V1",
    "task": "TASK_7.8.4-R8",
    "STATUS": "PASS",
    "exit_code": "0",
    "problems": "0",
    "manifest_sha256": _sha256((root / MANIFEST).read_bytes()),
    "bundle_sha256": _sha256((root / BUNDLE).read_bytes()),
    "verifier": "T7_verify_package_r8.py",
    "verifier_version": "r8-provenance-1",
    "command": "python T7_verify_package_r8.py package --manifest manifest.txt",
    "checked_at_utc": "2026-01-02T03:04:05Z",
    "checked_components": "manifest,embedded_files,bundle,sidecar",
}
```

Это тестовый fixture, не созданный R8 result и не runtime evidence.

### D2. Binding к точному manifest SHA-256

**BEFORE — R7 verifier, строка 672:**

```python
problems.extend(_validate_previous_result(result_data))
```

The call did not pass the current manifest or compare any result hash against it.

**AFTER — R8 verifier, строки 769–773:**

```python
_validate_r8_result(
    result_data,
    manifest_sha256=sha256_bytes(manifest_data),
    bundle_sha256=sha256_bytes(bundle_data),
)
```

`manifest_data` is read as bytes through the retained descriptor-based reader; `sha256_bytes` hashes bytes directly, without text decoding/re-encoding.

### D3. Binding к точному bundle SHA-256

**BEFORE — R7, строка 672:**

```python
problems.extend(_validate_previous_result(result_data))
```

Validator получал только `result_data`.

**AFTER:** R8 строки 769–773 выше передают фактический digest `bundle_data`; сравнение выполняется в R8 строках 554–565:

```python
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
```

### D4. Строгий разбор полей, duplicates и unknown fields

**BEFORE — R7 строки 491–497:** простые регулярные выражения искали `problems=0` и ошибки; обязательная структура полей отсутствовала.

```python
if not re.search(r"\bproblems=0\b", text):
    return ["MISMATCH previous T7 result does not record problems=0"]
if re.search(r"\b(?:problems=[1-9]\d*|exit=[1-9]\d*)\b", text):
    return ["MISMATCH previous T7 result records a failed run"]
```

**AFTER — R8 строки 518–533:**

```python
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
```

В R8 также проверяются обязательные `STATUS=PASS`, `exit_code=0`, `problems=0`, format/task/verifier/version, UTC timestamp и компоненты (строки 536–585). Arbitrary text с `problems=0` не проходит разбор как полная запись.

### D5. Bootstrap — только отсутствующий result

**BEFORE — R7 строки 558–560:** external result entry пропускался всякий раз, когда был задан флаг:

```python
if allow_missing_result and key == result_key and entry.kind == EXTERNAL:
    external_count += 1
    continue
```

Также R7 строки 629 и 662 строили `result_missing_allowed` из флага и наличия manifest entry, а не фактического отсутствия файла:

```python
result_missing_allowed = allow_missing_result and result_key in seen
if not result_missing_allowed:
```

**AFTER — R8 строки 647–656:** пропуск разрешён только при фактической ошибке `file missing`:

```python
if (
    allow_missing_result
    and key == result_key
    and entry.kind == EXTERNAL
    and read_error == "file missing"
):
    external_count += 1
    bootstrap_used = True
    continue
```

R8 проверяет result, если он присутствует (строки 758–773), а CLI сообщает `mode=BOOTSTRAP_ONLY final_provenance=NOT_VERIFIED` (строки 814–817). Bootstrap продолжает проверять manifest, embedded files, bundle и sidecar.

### D6. Запрет циклических зависимостей

**BEFORE — R7 строки 611–618:** проверялись sidecar, manifest и bundle; отдельного запрета на hash/size для external `T7_result.txt` не было:

```python
if sidecar_key in seen and (
    seen[sidecar_key].digest != "-" or seen[sidecar_key].size != "-"
):
    problems.append("MISMATCH sidecar hash/size cannot be self-referenced")
if manifest_key in seen:
    problems.append("MISMATCH manifest cannot hash itself")
if bundle_key in seen:
    problems.append("MISMATCH bundle cannot be embedded or self-hashed")
```

**AFTER — R8 строки 708–712:**

```python
if result_key in seen and (
    seen[result_key].digest != "-" or seen[result_key].size != "-"
):
    problems.append("MISMATCH T7 result hash/size cannot be self-referenced")
```

Bundle section set строится из реально требуемых embedded artifacts и manifest; лишняя секция отклоняется как `MISMATCH unaccounted bundle section` (строки 737–745). Поэтому result остаётся EXTERNAL и не входит в bundle; manifest/bundle не зависят от его hash.

## E. Матрица тестового покрытия

Все перечисленные тесты **созданы, но НЕ запускались**. Ожидаемые результаты ниже извлечены из assertions исходного тестового модуля; это не наблюдавшиеся runtime outcomes.

| # | Имя теста | Проверка | Ожидаемый результат |
|---:|---|---|---|
| 1 | `test_accepts_result_bound_to_current_manifest_and_bundle` | Валидная запись с текущими hash | exit 0, `problems=0` |
| 2 | `test_rejects_successful_result_from_previous_manifest` | Устаревший result после полного пересоздания manifest/bundle | exit 1, manifest SHA `MISMATCH` |
| 3 | `test_rejects_successful_result_from_previous_bundle` | Устаревший result и новая bundle/sidecar | exit 1, bundle SHA `MISMATCH` |
| 4 | `test_rejects_well_formed_but_wrong_manifest_sha256` | Неверный, но форматно корректный manifest digest | exit 1, manifest SHA `MISMATCH` |
| 5 | `test_rejects_well_formed_but_wrong_bundle_sha256` | Неверный bundle digest | exit 1, bundle SHA `MISMATCH` |
| 6 | `test_rejects_missing_manifest_sha256` | Поле manifest hash отсутствует | exit 1, missing-field `MISMATCH` |
| 7 | `test_rejects_missing_bundle_sha256` | Поле bundle hash отсутствует | exit 1, missing-field `MISMATCH` |
| 8 | `test_rejects_malformed_sha256` | Невалидный формат SHA-256 | exit 1, hash-format `MISMATCH` |
| 9 | `test_rejects_wrong_result_format_identifier` | Неизвестный format identifier | exit 1, format `MISMATCH` |
| 10 | `test_rejects_wrong_result_task_identifier` | Неверный task identifier | exit 1, task `MISMATCH` |
| 11 | `test_rejects_fail_status` | `STATUS=FAIL` | exit 1, status `MISMATCH` |
| 12 | `test_rejects_nonzero_exit_code` | `exit_code=1` | exit 1, exit-code `MISMATCH` |
| 13 | `test_rejects_nonzero_problem_count` | `problems=2` | exit 1, problems `MISMATCH` |
| 14 | `test_rejects_duplicate_fields` | Дублирован `STATUS` | exit 1, duplicate-field `MISMATCH` |
| 15 | `test_rejects_unknown_fields` | Добавлено неизвестное поле | exit 1, unknown-field `MISMATCH` |
| 16 | `test_rejects_non_utc_timestamp` | Время с offset `+02:00`, не UTC `Z` | exit 1, timestamp `MISMATCH` |
| 17 | `test_rejects_incomplete_checked_components` | Недостаточный список компонентов | exit 1, components `MISMATCH` |
| 18 | `test_rejects_arbitrary_text_containing_problems_zero` | Произвольный текст содержит `problems=0` | exit 1, unknown/missing fields `MISMATCH` |
| 19 | `test_rejects_missing_result_in_normal_mode` | Result отсутствует без bootstrap flag | exit 1, missing-result `MISMATCH` |
| 20 | `test_bootstrap_accepts_missing_result_but_is_not_final_verification` | Bootstrap с отсутствующим result | exit 0 по fixture; вывод явно `BOOTSTRAP_ONLY`, не финальная проверка |
| 21 | `test_bootstrap_flag_does_not_skip_an_existing_invalid_result` | Существующий `STATUS=FAIL` при bootstrap flag | exit 1, status `MISMATCH` |
| 22 | `test_bootstrap_still_rejects_corrupted_embedded_artifact` | Embedded файл повреждён в bootstrap | exit 1, artifact SHA `MISMATCH` |
| 23 | `test_bootstrap_still_rejects_wrong_sidecar` | Неверный sidecar в bootstrap | exit 1, bundle SHA/size `MISMATCH` |
| 24 | `test_manifest_change_after_result_creation_breaks_binding` | Manifest изменён после создания result, bundle/sidecar обновлены | exit 1, manifest SHA `MISMATCH` |
| 25 | `test_bundle_change_after_result_creation_breaks_binding` | Bundle изменён после создания result, sidecar обновлён | exit 1, bundle SHA `MISMATCH` |
| 26 | `test_changing_only_result_does_not_change_manifest_or_bundle_hashes` | Изменяется только T7 result | hashes manifest/bundle остаются прежними |
| 27 | `test_rejects_manifest_entry_that_hashes_the_result` | Manifest содержит hash/size самого result | exit 1, self-reference `MISMATCH` |
| 28 | `test_rejects_result_section_in_bundle` | В bundle добавлена секция external result | exit 1, unaccounted-section `MISMATCH` |

## F. Статические проверки и непроверенное

- **AST parsing:** PowerShell передал следующие два абсолютных пути через `$files` в указанную команду; exit code **0**, выведено `AST_OK` для обоих файлов:

  ```powershell
  $files=@('C:\projects\backup\1511\AI-ISO27001\docs\reports\milestone_7_8\task_7_8_4_r8\T7_verify_package_r8.py','C:\projects\backup\1511\AI-ISO27001\tests\unit\verification\test_t7_verifier_r8_provenance.py')
  python -c "import ast,pathlib,sys; paths=[pathlib.Path(p) for p in sys.argv[1:]]; [(ast.parse(p.read_text(encoding='utf-8'), filename=str(p)), print('AST_OK='+str(p))) for p in paths]" @files
  ```
- **Pylance:** `pylanceFileSyntaxErrors` для R8 verifier — `No syntax errors found`. Для нового test-файла tool ответил `No user file ... found`; поэтому Pylance-результат для теста NOT AVAILABLE.
- **Trailing whitespace:** PowerShell scan выражением `[ \t]+$` по R8 verifier, тесту, implementation report и initial Git-state record — `TRAILING_WHITESPACE=NONE`.
- **SHA/полнота:** размеры и SHA-256 сверены с оригиналами; после создания extract точные тексты verifier и теста были проверены на полное включение без обрезки.
- **НЕ выполнялись:** pytest, T7 verifier, Ruff, runtime-тесты и проверка реального R8 пакета. Для этих запусков нет exit codes или pass/fail чисел.
- **Сведения из ранее созданного implementation report:** он говорит, что тесты не запускались; одна фраза про scope (`R8 (and custom non-legacy manifests)`) устарела относительно текущего исходника. Смотрите раздел A.

## G. Git state и сохранность исторических материалов

| Снимок | Branch | HEAD | Staged | Modified tracked | Untracked |
|---|---|---|---:|---:|---:|
| До R8 implementation (из `INITIAL_GIT_STATE.txt`) | `feature/document-ingestion` | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` | 0 | 40 | 1,511 |
| После R8 implementation / до этого extract (из implementation report и read-only pre-extract status) | `feature/document-ingestion` | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` | 0 | 40 | 1,515 |
| После создания этого extract | `feature/document-ingestion` | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` | 0 | 40 | 1,516 |

Commit/push не выполнялись. Этот extract — единственный новый файл этой задачи. Исторические R6/R6-A/R7 файлы не редактировались. Перед созданием extract повторно совпали записанные ранее SHA-256 R7 verifier, manifest, bundle, sidecar и T7 result (см. таблицу ниже); новых R7 запусков не было.

| Исторический R7 файл | SHA-256 при сверке |
|---|---|
| `T7_verify_package_r7.py` | `40C61AE5B63C59DCB60BC0ACC74ACBA3B23E478014C4F5ABB088B4AAF3198B74` |
| `TASK_7_8_4_R7_MANIFEST.txt` | `AFC8008BB9AA0CC03A60808816D42177D6A82C7B82D09FE4C74C7457E7288CEC` |
| `TASK_7_8_4_R7_COMPLETE_BUNDLE.md` | `66E50ECDCC8AFDBDA877859AC86038D7C905A4CFFDB84BD46419C2DB092D0BFE` |
| `BUNDLE_SHA256.txt` | `69D28B26026B69546A210D6733FCF126DFAD2A6286DAD5829588603F0BBAD09A` |
| `T7_result.txt` | `5CA913FCAB24F35EAEBB146D812A8C3CB252CF5CACEE1BDB3B28B60D6E392CE5` |

## H. Размеры и SHA-256

| Файл, полный repository-relative path | Размер | SHA-256 |
|---|---:|---|
| R7 comparison source: `docs/reports/milestone_7_8/task_7_8_4_r7/T7_verify_package_r7.py` | 26,401 bytes | `40C61AE5B63C59DCB60BC0ACC74ACBA3B23E478014C4F5ABB088B4AAF3198B74` |
| Included full R8 source: `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py` | 30,053 bytes | `5B3AD30A9FCCBED336E7E52CB369610D24D7B10DEB5270F31D350E677789F168` |
| Included full R8 tests: `tests/unit/verification/test_t7_verifier_r8_provenance.py` | 14,895 bytes | `766E2D8EF9EE3CEB7C8AB00D5C28E9F98A6A74D0CDB5177889529C3D51342AED` |
| Referenced implementation report: `docs/reports/milestone_7_8/task_7_8_4_r8/TASK_7_8_4_R8_IMPLEMENTATION_REPORT.md` | 5,426 bytes | `C865F44984BD1ED5B777BFF2619F463B1D11A69380CD0E0D2C8295E615E9685B` |
| This extract: `docs/reports/milestone_7_8/task_7_8_4_r8/TASK_7_8_4_R8_AUDIT_EXTRACT.md` | 66,888 bytes | SHA-256 intentionally not embedded; see explanation below |

A file cannot contain its own final SHA-256 without changing the bytes being hashed. The final extract SHA-256 is therefore provided in the completion response, after writing and verifying this file. The byte size above is written with a fixed-width field so it can be recorded without changing the file length.

## I. Ограничения / NOT VERIFIED

- Все 28 pytest cases созданы, но не запускались; их assertions — только ожидаемые результаты.
- Pylance не предоставил результат для test module, хотя AST parsing этого файла прошло.
- Нет runtime-доказательств, что verifier корректно исполняется на Windows/POSIX или проверяет пакет end-to-end.
- Не создан действующий R8 result с зафиксированными фактическими manifest/bundle SHA-256; финальная provenance verification остаётся NOT VERIFIED.
- Нет независимой приёмки R8.