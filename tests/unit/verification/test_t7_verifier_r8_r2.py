"""R8-R2 edge-case regressions for the T7 verifier."""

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
BUNDLE = "bundle.md"
ARTIFACT = "artifact.bin"
FORMAT_HEADER = "# T7-A bundle format 1"
R5 = "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt"
R6 = "TASK_7_8_4_R6_MANIFEST.txt"
R6A = "TASK_7_8_4_R6_A_MANIFEST.txt"
R7 = "TASK_7_8_4_R7_MANIFEST.txt"
R8 = "TASK_7_8_4_R8_MANIFEST.txt"

_spec = importlib.util.spec_from_file_location("t7_verify_package_r8_r2", VERIFIER)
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


def _package(
    root: Path,
    manifest_name: str,
    result_name: str,
    result_text: str | None,
    *,
    artifact: bytes = b"fixture\n",
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / ARTIFACT).write_bytes(artifact)
    names = sorted(
        verifier.required_entries(manifest_name)
        - {SIDECAR, result_name, "T7_result.txt"}
    )
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture\n")
    entries = [f"{_sha(artifact)}  {len(artifact)}  EMBEDDED  {ARTIFACT}"]
    for name in names:
        data = (root / name).read_bytes()
        entries.append(f"{_sha(data)}  {len(data)}  EMBEDDED  {name}")
    entries.append(f"EXTERNAL  -  NOT-EMBEDDED  {SIDECAR}")
    entries.append(f"EXTERNAL  -  NOT-EMBEDDED  {result_name}")
    manifest = ("\n".join(entries) + "\n").encode("utf-8")
    (root / manifest_name).write_bytes(manifest)
    sections = [FORMAT_HEADER]
    sections.extend(_section(ARTIFACT, artifact))
    for name in names:
        sections.extend(_section(name, (root / name).read_bytes()))
    sections.extend(_section(manifest_name, manifest))
    bundle = ("\n".join(sections) + "\n").encode("ascii")
    (root / BUNDLE).write_bytes(bundle)
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={_sha(bundle)}\nbytes={len(bundle)}\n",
        encoding="utf-8",
    )
    if result_text is not None:
        (root / result_name).write_text(result_text, encoding="utf-8")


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
            "--require",
            ARTIFACT,
            *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_r5_legacy_result_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R5, "T7_result.txt", "embedded=11 external=2 problems=0\n")
    result = _run(root, R5)
    assert result.returncode == 0, result.stdout + result.stderr


def test_r6_legacy_result_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R6, "T7_result.txt", "embedded=14 external=2 problems=0\nexit=0\n")
    assert _run(root, R6).returncode == 0


def test_r6a_legacy_result_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(
        root,
        R6A,
        "T7_result.txt",
        "Command: python verifier.py\nembedded=29 external=2 problems=0\nexit=0\n",
    )
    assert _run(root, R6A).returncode == 0


def test_r7_not_run_is_not_pass(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R7, "T7_result.txt", "STATUS=NOT RUN\nprovenance=record\n")
    result = _run(root, R7)
    assert result.returncode == 1
    assert "cannot establish final provenance" in result.stdout


def test_r8_result_accepted(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", None)
    generated = _run(root, R8, "--generate-result")
    assert generated.returncode == 0, generated.stdout + generated.stderr
    assert "final_result=PASS" in generated.stdout


def test_unknown_manifest_rejected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, "custom.txt", "T7_result.txt", None)
    generated = _run(root, "custom.txt", "--generate-result")
    assert generated.returncode == 1
    assert "unsupported manifest format" in generated.stdout
    assert not (root / "T7_result.txt").exists()


def test_unknown_format_never_pass(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, "custom.txt", "T7_result.txt", "embedded=1 external=2 problems=0\n")
    result = _run(root, "custom.txt")
    assert result.returncode == 1
    assert "PASS" not in result.stdout


def test_r8_manifest_with_legacy_result_rejected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", "embedded=1 external=2 problems=0\n")
    result = _run(root, R8)
    assert result.returncode == 1
    assert "unknown previous T7 result field" in result.stdout


def test_legacy_manifest_with_r8_result_rejected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", None)
    assert _run(root, R8, "--generate-result").returncode == 0
    r8_result = (root / "T7_result.txt").read_text(encoding="utf-8")
    _package(root, R5, "T7_result.txt", r8_result)
    result = _run(root, R5)
    assert result.returncode == 1
    assert "malformed legacy T7 result counts" in result.stdout


def test_custom_result_path_is_used(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "custom_result.txt", None)
    generated = _run(
        root,
        R8,
        "--result",
        "custom_result.txt",
        "--generate-result",
    )
    assert generated.returncode == 0, generated.stdout + generated.stderr
    assert (root / "custom_result.txt").is_file()
    assert not (root / "T7_result.txt").exists()
    assert "result_written=custom_result.txt" in generated.stdout


def test_bootstrap_failure_does_not_pass(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", None)
    (root / ARTIFACT).write_bytes(b"tampered\n")
    result = _run(root, R8, "--generate-result")
    assert result.returncode == 1
    assert "result_written=NO" in result.stdout
    assert not (root / "T7_result.txt").exists()


def test_atomic_write_failure_leaves_no_partial(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "missing/result.txt", None)
    result = _run(
        root,
        R8,
        "--result",
        "missing/result.txt",
        "--generate-result",
    )
    assert result.returncode == 1
    assert "result write failed" in result.stdout
    assert not (root / "missing" / "result.txt").exists()


def test_final_failure_rolls_back_previous_result(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", None)
    assert _run(root, R8, "--generate-result").returncode == 0
    previous = (root / "T7_result.txt").read_bytes()
    original = verifier.verify_package
    calls: list[bool] = []

    def failing(*args, **kwargs):
        calls.append(kwargs.get("allow_missing_result", False))
        if kwargs.get("allow_missing_result") is False:
            return ["MISMATCH injected final failure"], 0, 0, False
        return original(*args, **kwargs)

    verifier.verify_package = failing
    try:
        code = verifier.main(
            [
                str(root),
                "--manifest",
                R8,
                "--bundle",
                BUNDLE,
                "--require",
                ARTIFACT,
                "--generate-result",
            ]
        )
    finally:
        verifier.verify_package = original
    assert code == 1
    assert calls.count(False) == 1
    assert (root / "T7_result.txt").read_bytes() == previous


def test_stale_manifest_hash_detected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", None)
    assert _run(root, R8, "--generate-result").returncode == 0
    manifest = root / R8
    manifest.write_bytes(manifest.read_bytes() + b"# stale\n")
    result = _run(root, R8)
    assert result.returncode == 1
    assert "manifest_sha256" in result.stdout


def test_stale_bundle_hash_detected(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", None)
    assert _run(root, R8, "--generate-result").returncode == 0
    bundle = root / BUNDLE
    bundle.write_bytes(bundle.read_bytes() + b"\n")
    (root / SIDECAR).write_text(
        f"bundle={BUNDLE}\nsha256={_sha(bundle.read_bytes())}\nbytes={bundle.stat().st_size}\n",
        encoding="utf-8",
    )
    result = _run(root, R8)
    assert result.returncode == 1
    assert "bundle_sha256" in result.stdout


def test_repeated_generation_succeeds(tmp_path: Path) -> None:
    root = tmp_path / "p"
    _package(root, R8, "T7_result.txt", None)
    assert _run(root, R8, "--generate-result").returncode == 0
    second = _run(root, R8, "--generate-result")
    assert second.returncode == 0, second.stdout + second.stderr
    assert "final_result=PASS" in second.stdout