"""Focused tests for the diagnostics CLI command."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from iso_assistant.cli import main
from iso_assistant.services.diagnostics_service import (
    FAIL,
    PASS,
    WARNING,
    DiagnosticCheckResult,
    DiagnosticReport,
    OperationalDiagnosticsService,
)


def _report(status: str, details: dict | None = None) -> DiagnosticReport:
    check = DiagnosticCheckResult(
        check_id="config.settings",
        status=status,
        summary=f"synthetic {status.lower()} summary",
        details=details or {},
        duration_ms=1,
    )
    return DiagnosticReport(
        checks=(check,),
        overall_status=status,
        generated_at=datetime.now(UTC),
    )


def test_cli_diagnostics_pass_returns_zero(monkeypatch, capsys):
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(PASS),
    )

    assert main(["diagnostics"]) == 0
    out = capsys.readouterr().out
    assert "[PASS]" in out
    assert "Overall: PASS" in out


def test_cli_diagnostics_warning_returns_zero(monkeypatch, capsys):
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(WARNING),
    )

    assert main(["diagnostics"]) == 0
    out = capsys.readouterr().out
    assert "[WARNING]" in out
    assert "Overall: WARNING" in out


def test_cli_diagnostics_failure_returns_nonzero(monkeypatch, capsys):
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(FAIL),
    )

    assert main(["diagnostics"]) == 1
    captured = capsys.readouterr()
    assert "[FAIL]" in captured.out
    assert "Overall: FAIL" in captured.out
    assert captured.err == ""


def test_cli_diagnostics_does_not_request_connectivity_by_default(monkeypatch):
    seen = {}

    def collect(self, check_ai_connectivity=False):
        seen["check_ai_connectivity"] = check_ai_connectivity
        return _report(PASS)

    monkeypatch.setattr(OperationalDiagnosticsService, "collect", collect)

    assert main(["diagnostics"]) == 0
    assert seen["check_ai_connectivity"] is False


def test_cli_diagnostics_requests_connectivity_with_explicit_flag(monkeypatch):
    seen = {}

    def collect(self, check_ai_connectivity=False):
        seen["check_ai_connectivity"] = check_ai_connectivity
        return _report(PASS)

    monkeypatch.setattr(OperationalDiagnosticsService, "collect", collect)

    assert main(["diagnostics", "--check-ai-connectivity"]) == 0
    assert seen["check_ai_connectivity"] is True


def test_cli_database_error_does_not_print_secret_or_traceback(
    monkeypatch, capsys, caplog
):
    secret = "SYNTHETIC_CLI_DB_SECRET_DO_NOT_PRINT"
    monkeypatch.setattr(
        "iso_assistant.services.diagnostics_service.get_database_diagnostics",
        lambda _engine: {
            "dialect": "sqlite",
            "issues": [f"pragma_check_failed:{secret}"],
            "integrity_check": [secret],
            "foreign_key_check": [],
            "tables": [],
        },
    )
    caplog.set_level(logging.INFO)

    assert main(["diagnostics"]) == 1
    captured = capsys.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
    assert secret not in caplog.text
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err
    assert "database_issue_unrecognized" not in captured.out
    assert "pragma_check_failed" in captured.out


def test_cli_diagnostics_output_is_safe_and_has_no_traceback(monkeypatch, capsys):
    secret = "SYNTHETIC_CLI_SECRET_DO_NOT_PRINT"
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(
            FAIL, {"safe_detail": "value", "secret": secret}
        ),
    )

    assert main(["diagnostics"]) == 1
    captured = capsys.readouterr()
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err
    assert secret not in captured.out
    assert secret not in captured.err
