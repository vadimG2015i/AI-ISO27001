"""Security regressions for the R7 package verifier's descriptor-based reads."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
VERIFIER_PATH = ROOT / "T7_verify_package_r7.py"
if not VERIFIER_PATH.is_file():
    VERIFIER_PATH = (
        ROOT
        / "docs"
        / "reports"
        / "milestone_7_8"
        / "task_7_8_4_r7"
        / "T7_verify_package_r7.py"
    )
SPEC = importlib.util.spec_from_file_location("t7_verify_package_r7", VERIFIER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"cannot load R7 verifier: {VERIFIER_PATH}")
VERIFIER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = VERIFIER
SPEC.loader.exec_module(VERIFIER)


def _create_symlink(link: Path, target: Path, *, is_directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=is_directory)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"NOT AVAILABLE: platform denied symlink creation: {exc}")


def test_r7_rejects_file_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "package"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"outside")
    _create_symlink(root / "link.txt", outside)

    data, reason = VERIFIER.read_entry_bytes(root.resolve(), "link.txt")

    assert data is None
    assert reason == "path escapes package root"


def test_r7_rejects_directory_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "package"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(b"outside")
    _create_symlink(root / "linked", outside, is_directory=True)

    data, reason = VERIFIER.read_entry_bytes(root.resolve(), "linked/secret.txt")

    assert data is None
    assert reason == "path escapes package root"


def test_r7_rejects_symlink_swap_after_path_resolution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "package"
    root.mkdir()
    target = root / "artifact.txt"
    target.write_bytes(b"inside")
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"outside")
    original_open = os.open
    swapped = False

    def racing_open(path: str | os.PathLike[str], flags: int, *args: object, **kwargs: object) -> int:
        nonlocal swapped
        if Path(path) == target and not swapped:
            target.unlink()
            _create_symlink(target, outside)
            swapped = True
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(VERIFIER.os, "open", racing_open)
    data, reason = VERIFIER.read_entry_bytes(root.resolve(), "artifact.txt")

    assert swapped
    assert data is None
    assert reason == "path escapes package root"
