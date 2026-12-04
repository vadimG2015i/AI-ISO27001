"""Startup-focused tests for the CLI entry point."""

import pytest

from iso_assistant.cli import main


def test_cli_help_exits_successfully(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "usage: iso-assistant" in out
    assert "list-users" in out


def test_cli_invalid_argument_exits_with_usage_error(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--definitely-invalid"])

    assert exc_info.value.code == 2
    err = capsys.readouterr().err
    assert "usage: iso-assistant" in err


def test_cli_missing_required_argument_exits_with_usage_error(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["show-user"])

    assert exc_info.value.code == 2
    err = capsys.readouterr().err
    assert "--username" in err
