"""Runtime smoke tests for the diagnostics CLI on an isolated temporary database."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run_cli(tmp_path: Path, *args: str, provider: str = "mock"):
    db_path = tmp_path / "diagnostics-smoke.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path}"
    env["AI_PROVIDER"] = provider
    env["OLLAMA_BASE_URL"] = "http://127.0.0.1:1"
    env["OLLAMA_MODEL"] = "qwen3"
    env["LOG_LEVEL"] = "WARNING"
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(ROOT / "src")
        if not existing_pythonpath
        else str(ROOT / "src") + os.pathsep + existing_pythonpath
    )
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from iso_assistant.cli import main; raise SystemExit(main())",
        ]
        if not args
        else [
            sys.executable,
            "-c",
            (
                "import sys; from iso_assistant.cli import main; "
                "raise SystemExit(main(sys.argv[1:]))"
            ),
            *args,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_cli_help_lists_diagnostics(tmp_path):
    result = _run_cli(tmp_path, "--help")

    assert result.returncode == 0
    assert "diagnostics" in result.stdout


def test_cli_default_run_does_not_request_ai_connectivity(tmp_path):
    result = _run_cli(tmp_path, "diagnostics")

    assert result.returncode == 0
    assert "Overall: WARNING" in result.stdout
    assert "ai.connectivity" not in result.stdout
    assert "Traceback" not in result.stdout
    assert "Traceback" not in result.stderr


def test_cli_explicit_connectivity_flag_is_visible_without_network(tmp_path):
    result = _run_cli(tmp_path, "diagnostics", "--check-ai-connectivity")

    assert result.returncode == 0
    assert "ai.connectivity" in result.stdout
    assert "Traceback" not in result.stdout


def test_cli_failure_returns_nonzero(tmp_path):
    result = _run_cli(tmp_path, "diagnostics", provider="openai")

    assert result.returncode == 1
    assert "Overall: FAIL" in result.stdout
    assert "Traceback" not in result.stdout


def test_cli_diagnostics_do_not_create_schema(tmp_path):
    db_path = tmp_path / "diagnostics-smoke.db"
    result = _run_cli(tmp_path, "diagnostics")

    assert result.returncode == 0
    with sqlite3.connect(db_path) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    assert tables == []
