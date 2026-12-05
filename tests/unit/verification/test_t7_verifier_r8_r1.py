"""R8-R1 legacy dispatch and result-generation tests."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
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
SIDECAR = "BUNDLE_SHA256.txt"
RESULT = "T7_result.txt"
BUNDLE = "bundle.md"
ARTIFACT = "artifact.bin"
FORMAT_HEADER = "# T7-A bundle format 1"

_spec = importlib.util.spec_from_file_location("t7_verify_package_r8", VERIFIER)
assert _spec and _spec.loader
verifier = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = verifier
_spec.loader.exec_module(verifier)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _section(name: str, data: bytes) -> list[str]:
    path = base64.urlsafe_b64encode(name.encode("utf-8")).decode("ascii").rstrip("=")
    return [
        f"<!-- T7A1-BEGIN path={path} bytes={len(data)} sha256={_sha(data)} -->",
        base64.b64encode(data).decode("ascii"),
        f"<!-- T7A1-END path={path} -->",
    ]


def _write_package(
    root: Path,
    manifest_name: str,
    result_text: str | None,
    *,
    artifact: bytes = b"fixture artifact\n",
    sidecar_ok: bool = True,
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / ARTIFACT).write_bytes(artifact)
    names = sorted(verifier.required_entries(manifest_name) - {SIDECAR, RESULT})
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture\n")
    entries = [f"{_sha(artifact)}  {len(artifact)}  EMBEDDED  {ARTIFACT}"]
    for name in names:
        data = (root / name).read_bytes()
        entries.append(f"{_sha(data)}  {len(data)}  EMBEDDED  {name}")
    entries.append(f"EXTERNAL  -  NOT-EMBEDDED  {SIDECAR}")
    entries.append(f"EXTERNAL  -  NOT-EMBEDDED  {RESULT}")
    manifest = ("\n".join(entries) + "\n").encode("utf-8")
    (root / manifest_name).write_bytes(manifest)

    sections = [FORMAT_HEADER]
    sections.extend(_section(ARTIFACT, artifact))
    for name in names:
        sections.extend(_section(name, (root / name).read_bytes()))
    sections.extend(_section(manifest_name, manifest))
    bundle = ("\n".join(sections) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    digest = _sha(bundle) if sidecar_ok else "0" * 64
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={digest}\nbytes={len(bundle)}\n",
        encoding="utf-8",
    )
    if result_text is not None:
        (root / RESULT).write_text(result_text, encoding="utf-8")


def _run(root: Path, manifest: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(VERIFIER),
            str(root),
            "--manifest",
            manifest,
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


R5_MANIFEST = "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt"
R6_MANIFEST = "TASK_7_8_4_R6_MANIFEST.txt"
R6A_MANIFEST = "TASK_7_8_4_R6_A_MANIFEST.txt"
R7_MANIFEST = "TASK_7_8_4_R7_MANIFEST.txt"
R8_MANIFEST = "TASK_7_8_4_R8_MANIFEST.txt"


def test_r5_legacy_result_is_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R5_MANIFEST, "embedded=11 external=2 problems=0\n")
    result = _run(root, R5_MANIFEST)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "result_format=r5" in result.stdout


def test_r6_legacy_result_is_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R6_MANIFEST, "embedded=14 external=2 problems=0\nexit=0\n")
    result = _run(root, R6_MANIFEST)
    assert result.returncode == 0, result.stdout + result.stderr


def test_r6a_legacy_result_is_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(
        root,
        R6A_MANIFEST,
        "Command: python verifier.py package\n"
        "embedded=29 external=2 problems=0\nexit=0\nexit=0\n",
    )
    result = _run(root, R6A_MANIFEST)
    assert result.returncode == 0, result.stdout + result.stderr


def test_r7_not_run_record_is_not_a_pass(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(
        root,
        R7_MANIFEST,
        "STATUS=NOT RUN\nprovenance=explicit non-execution record\n",
    )
    result = _run(root, R7_MANIFEST)
    assert result.returncode == 1
    assert "cannot establish final provenance" in result.stdout


def test_invalid_r5_legacy_result_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R5_MANIFEST, "embedded=11 external=2 problems=1\n")
    result = _run(root, R5_MANIFEST)
    assert result.returncode == 1
    assert "problems must be 0" in result.stdout


def test_r8_manifest_with_r8_result_is_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, None)
    generated = _run(root, R8_MANIFEST, "--generate-result")
    assert generated.returncode == 0, generated.stdout + generated.stderr
    assert "mode=FINAL" in generated.stdout


def test_legacy_manifest_with_r8_result_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, None)
    assert _run(root, R8_MANIFEST, "--generate-result").returncode == 0
    r8_result = (root / RESULT).read_text(encoding="utf-8")
    _write_package(root, R5_MANIFEST, r8_result)
    result = _run(root, R5_MANIFEST)
    assert result.returncode == 1
    assert "malformed legacy T7 result counts" in result.stdout


def test_r8_manifest_with_legacy_result_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, "embedded=1 external=2 problems=0\n")
    result = _run(root, R8_MANIFEST)
    assert result.returncode == 1
    assert "unknown previous T7 result field" in result.stdout


def test_unknown_manifest_with_legacy_result_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, "custom.txt", "embedded=1 external=2 problems=0\n")
    result = _run(root, "custom.txt")
    assert result.returncode == 1


def test_missing_result_is_rejected_in_normal_mode(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, None)
    result = _run(root, R8_MANIFEST)
    assert result.returncode == 1
    assert "previous T7 result missing" in result.stdout


def test_generate_result_writes_bound_result_and_final_passes(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, None)
    generated = _run(root, R8_MANIFEST, "--generate-result")
    assert generated.returncode == 0, generated.stdout + generated.stderr
    assert "mode=BOOTSTRAP_ONLY" in generated.stdout
    assert "mode=FINAL" in generated.stdout
    text = (root / RESULT).read_text(encoding="utf-8")
    assert f"manifest_sha256={_sha((root / R8_MANIFEST).read_bytes())}" in text
    assert f"bundle_sha256={_sha((root / BUNDLE).read_bytes())}" in text
    assert "STATUS=PASS" in text
    assert _run(root, R8_MANIFEST).returncode == 0


def test_generate_result_refuses_on_corrupted_artifact(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, None)
    (root / ARTIFACT).write_bytes(b"tampered\n")
    result = _run(root, R8_MANIFEST, "--generate-result")
    assert result.returncode == 1
    assert "result_written=NO" in result.stdout
    assert not (root / RESULT).exists()


def test_generate_result_refuses_on_wrong_sidecar(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, None, sidecar_ok=False)
    result = _run(root, R8_MANIFEST, "--generate-result")
    assert result.returncode == 1
    assert "result_written=NO" in result.stdout
    assert not (root / RESULT).exists()


def test_generated_result_breaks_after_manifest_change(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _write_package(root, R8_MANIFEST, None)
    assert _run(root, R8_MANIFEST, "--generate-result").returncode == 0
    manifest = root / R8_MANIFEST
    manifest.write_bytes(manifest.read_bytes() + b"# changed\n")
    result = _run(root, R8_MANIFEST)
    assert result.returncode == 1
    assert "manifest_sha256" in result.stdout