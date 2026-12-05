"""Regression tests for the R6-A package integrity verifier."""

from __future__ import annotations

import base64
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
R5_PACKAGE = ROOT / "docs" / "reports" / "milestone_7_8" / "task_7_8_4_r5"
VERIFIER = (
    ROOT
    / "docs"
    / "reports"
    / "milestone_7_8"
    / "task_7_8_4_r6_a"
    / "T7_verify_package_r6_a.py"
)
MANIFEST = "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt"
BUNDLE = "TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md"
FORMAT_HEADER = "# T7-A bundle format 1"


def _package(tmp_path: Path) -> Path:
    target = tmp_path / "package"
    shutil.copytree(R5_PACKAGE, target)
    return target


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
            *extra,
        ],
        capture_output=True,
        text=True,
    )


def _manifest(root: Path) -> str:
    return (root / MANIFEST).read_text(encoding="utf-8")


def _write_manifest(root: Path, text: str) -> None:
    (root / MANIFEST).write_text(text, encoding="utf-8")


def _line_index(text: str, name: str) -> int:
    for index, line in enumerate(text.splitlines()):
        if line.rsplit("  ", 1)[-1] == name:
            return index
    raise AssertionError(f"manifest entry not found: {name}")


def _set_manifest_path(root: Path, old_name: str, new_name: str) -> None:
    lines = _manifest(root).splitlines()
    index = _line_index("\n".join(lines), old_name)
    parts = lines[index].split("  ", 3)
    parts[3] = new_name
    lines[index] = "  ".join(parts)
    _write_manifest(root, "\n".join(lines) + "\n")


def _write_sidecar(root: Path, bundle: bytes) -> None:
    (root / "BUNDLE_SHA256.txt").write_text(
        f"bundle={BUNDLE}\n"
        f"sha256={hashlib.sha256(bundle).hexdigest().upper()}\n"
        f"bytes={len(bundle)}\n",
        encoding="utf-8",
    )


def _section(path: str, data: bytes) -> list[str]:
    encoded_path = base64.urlsafe_b64encode(path.encode("utf-8")).decode("ascii").rstrip("=")
    payload = base64.b64encode(data).decode("ascii")
    return [
        f"<!-- T7A1-BEGIN path={encoded_path} bytes={len(data)} "
        f"sha256={hashlib.sha256(data).hexdigest().upper()} -->",
        payload,
        f"<!-- T7A1-END path={encoded_path} -->",
    ]


def _modernize_bundle(root: Path) -> None:
    sections: list[str] = [FORMAT_HEADER]
    for line in _manifest(root).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("  ", 3)
        if len(parts) != 4:
            continue
        if parts[0] == "EXTERNAL":
            continue
        if parts[2] == "EMBEDDED":
            sections.extend(_section(parts[3], (root / parts[3]).read_bytes()))
    sections.extend(_section(MANIFEST, (root / MANIFEST).read_bytes()))
    bundle = ("\n".join(sections) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    _write_sidecar(root, bundle)


def _replace_modern_payload(root: Path, name: str, data: bytes) -> None:
    lines = (root / BUNDLE).read_text(encoding="ascii").splitlines()
    encoded_path = base64.urlsafe_b64encode(name.encode("utf-8")).decode("ascii").rstrip("=")
    begin = f"<!-- T7A1-BEGIN path={encoded_path} "
    end = f"<!-- T7A1-END path={encoded_path} -->"
    start = next(index for index, line in enumerate(lines) if line.startswith(begin))
    finish = next(index for index in range(start + 1, len(lines)) if lines[index] == end)
    lines[start + 1 : finish] = [base64.b64encode(data).decode("ascii")]
    bundle = ("\n".join(lines) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    _write_sidecar(root, bundle)


def _remove_modern_section(root: Path, name: str) -> None:
    lines = (root / BUNDLE).read_text(encoding="ascii").splitlines()
    encoded_path = base64.urlsafe_b64encode(name.encode("utf-8")).decode("ascii").rstrip("=")
    begin = f"<!-- T7A1-BEGIN path={encoded_path} "
    end = f"<!-- T7A1-END path={encoded_path} -->"
    start = next(index for index, line in enumerate(lines) if line.startswith(begin))
    finish = next(index for index in range(start + 1, len(lines)) if lines[index] == end)
    del lines[start : finish + 1]
    bundle = ("\n".join(lines) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    _write_sidecar(root, bundle)


def test_t7_accepts_legacy_r5_package(tmp_path: Path) -> None:
    result = _run(_package(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "embedded=11 external=2 problems=0" in result.stdout


def test_t7_accepts_exact_modern_bundle(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _modernize_bundle(root)
    result = _run(root)
    assert result.returncode == 0, result.stdout + result.stderr


def test_t7_missing_required_file(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / "T1_targeted.log").unlink()
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH missing embedded file: T1_targeted.log" in result.stdout


def test_t7_modified_file(tmp_path: Path) -> None:
    root = _package(tmp_path)
    with (root / "T1_targeted.log").open("ab") as handle:
        handle.write(b"tampered\n")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH sha256 T1_targeted.log" in result.stdout


def test_t7_wrong_sha256(tmp_path: Path) -> None:
    root = _package(tmp_path)
    lines = _manifest(root).splitlines()
    index = _line_index("\n".join(lines), "T1_targeted.log")
    parts = lines[index].split("  ", 3)
    parts[0] = "0" * 64
    lines[index] = "  ".join(parts)
    _write_manifest(root, "\n".join(lines) + "\n")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH sha256 T1_targeted.log" in result.stdout


def test_t7_wrong_size(tmp_path: Path) -> None:
    root = _package(tmp_path)
    lines = _manifest(root).splitlines()
    index = _line_index("\n".join(lines), "T1_targeted.log")
    parts = lines[index].split("  ", 3)
    parts[1] = str(int(parts[1]) + 1)
    lines[index] = "  ".join(parts)
    _write_manifest(root, "\n".join(lines) + "\n")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH size T1_targeted.log" in result.stdout


@pytest.mark.parametrize(
    "path",
    [
        "C:\\outside.txt",
        "\\\\server\\share\\outside.txt",
    ],
)
def test_t7_rejects_windows_absolute_paths(tmp_path: Path, path: str) -> None:
    root = _package(tmp_path)
    _set_manifest_path(root, "T1_targeted.log", path)
    result = _run(root)
    assert result.returncode == 1
    assert f"MISMATCH path {path}: absolute path" in result.stdout


@pytest.mark.parametrize("path", ["../outside.txt", "nested/../T1_targeted.log"])
def test_t7_rejects_parent_traversal(tmp_path: Path, path: str) -> None:
    root = _package(tmp_path)
    _set_manifest_path(root, "T1_targeted.log", path)
    result = _run(root)
    assert result.returncode == 1
    assert f"MISMATCH path {path}: path contains dot traversal" in result.stdout


def test_t7_symlink_escape_is_rejected_or_reported_unavailable(
    tmp_path: Path,
) -> None:
    root = _package(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"external secret\n")
    link = root / "link.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"NOT AVAILABLE: platform denied symlink creation: {exc}")
    _set_manifest_path(root, "T1_targeted.log", "link.txt")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH path link.txt: path escapes package root" in result.stdout


def test_t7_duplicate_manifest_entry(tmp_path: Path) -> None:
    root = _package(tmp_path)
    text = _manifest(root)
    _write_manifest(root, text + text.splitlines()[-1] + "\n")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH duplicate manifest entry" in result.stdout


def test_t7_required_manifest_entry_cannot_be_omitted(tmp_path: Path) -> None:
    root = _package(tmp_path)
    lines = _manifest(root).splitlines()
    index = _line_index("\n".join(lines), "T1_targeted.log")
    del lines[index]
    _write_manifest(root, "\n".join(lines) + "\n")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH required manifest entry missing: T1_targeted.log" in result.stdout


def test_t7_missing_embedded_section(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _modernize_bundle(root)
    _remove_modern_section(root, "T1_targeted.log")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH missing embedded section: T1_targeted.log" in result.stdout


def test_t7_partial_embedded_section_is_rejected(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _modernize_bundle(root)
    data = (root / "T1_targeted.log").read_bytes()[:-2]
    _replace_modern_payload(root, "T1_targeted.log", data)
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH bundle section size: T1_targeted.log" in result.stdout


def test_t7_duplicate_bundle_section_is_rejected(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _modernize_bundle(root)
    lines = (root / BUNDLE).read_text(encoding="ascii").splitlines()
    encoded = base64.urlsafe_b64encode(b"T1_targeted.log").decode("ascii").rstrip("=")
    start = next(i for i, line in enumerate(lines) if line.startswith(f"<!-- T7A1-BEGIN path={encoded} "))
    finish = next(i for i in range(start + 1, len(lines)) if lines[i] == f"<!-- T7A1-END path={encoded} -->")
    lines.extend(lines[start : finish + 1])
    bundle = ("\n".join(lines) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    _write_sidecar(root, bundle)
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH duplicate bundle section: T1_targeted.log" in result.stdout


def test_t7_unaccounted_bundle_section_is_rejected(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _modernize_bundle(root)
    lines = (root / BUNDLE).read_text(encoding="ascii").splitlines()
    lines.extend(_section("ghost.txt", b"unlisted"))
    bundle = ("\n".join(lines) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    _write_sidecar(root, bundle)
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH unaccounted bundle section: ghost.txt" in result.stdout


def test_t7_missing_sidecar_is_rejected(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / "BUNDLE_SHA256.txt").unlink()
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH missing external file: BUNDLE_SHA256.txt" in result.stdout
    assert "MISMATCH sidecar missing: BUNDLE_SHA256.txt" in result.stdout


def test_t7_wrong_bundle_hash_is_rejected(tmp_path: Path) -> None:
    root = _package(tmp_path)
    sidecar = root / "BUNDLE_SHA256.txt"
    sidecar.write_text(
        sidecar.read_text(encoding="utf-8").replace("sha256=", "sha256=0"),
        encoding="utf-8",
    )
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH bundle sha256" in result.stdout


def test_t7_previous_result_is_required_by_default(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / "T7_result.txt").unlink()
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH missing external file: T7_result.txt" in result.stdout
    assert "MISMATCH previous T7 result missing: T7_result.txt" in result.stdout


def test_t7_missing_result_is_allowed_only_during_explicit_bootstrap(
    tmp_path: Path,
) -> None:
    root = _package(tmp_path)
    (root / "T7_result.txt").unlink()
    result = _run(root, "--allow-missing-result")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "embedded=11 external=2 problems=0" in result.stdout


def test_t7_previous_result_hash_is_checked(tmp_path: Path) -> None:
    root = _package(tmp_path)
    result_path = root / "T7_result.txt"
    original = result_path.read_bytes()
    digest = hashlib.sha256(original).hexdigest().upper()
    lines = _manifest(root).splitlines()
    index = _line_index("\n".join(lines), "T7_result.txt")
    lines[index] = f"{digest}  {len(original)}  EXTERNAL  T7_result.txt"
    _write_manifest(root, "\n".join(lines) + "\n")
    _modernize_bundle(root)
    result_path.write_bytes(original + b"tampered")
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH sha256 T7_result.txt" in result.stdout


def test_t7_previous_result_failure_is_rejected(tmp_path: Path) -> None:
    root = _package(tmp_path)
    (root / "T7_result.txt").write_text(
        "embedded=11 external=2 problems=1 exit=1\n", encoding="utf-8"
    )
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH previous T7 result does not record problems=0" in result.stdout


def test_t7_substring_cannot_stand_in_for_full_artifact(tmp_path: Path) -> None:
    root = _package(tmp_path)
    _modernize_bundle(root)
    original = (root / "T1_targeted.log").read_bytes()
    fragment = original[len(original) // 3 : len(original) // 2]
    _replace_modern_payload(root, "T1_targeted.log", fragment)
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH bundle section size: T1_targeted.log" in result.stdout
    assert "MISMATCH bundle content differs from disk: T1_targeted.log" in result.stdout


def test_t7_malformed_manifest_entry_is_rejected(tmp_path: Path) -> None:
    root = _package(tmp_path)
    lines = _manifest(root).splitlines()
    lines[4] = "not a complete manifest entry"
    _write_manifest(root, "\n".join(lines) + "\n")
    _modernize_bundle(root)
    result = _run(root)
    assert result.returncode == 1
    assert "MISMATCH malformed manifest entry on line 5" in result.stdout


def test_t7_missing_required_cli_entry_has_specific_error(tmp_path: Path) -> None:
    result = _run(_package(tmp_path), "--require", "does-not-exist.txt")
    assert result.returncode == 1
    assert "MISMATCH required manifest entry missing: does-not-exist.txt" in result.stdout
