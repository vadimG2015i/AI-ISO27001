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
).encode()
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
            "--manifest-format",
            "r8",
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
