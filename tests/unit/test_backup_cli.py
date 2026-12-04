"""Unit tests for the administrative backup/restore CLI adapter."""

from __future__ import annotations

import argparse

import pytest

from iso_assistant import backup_cli
from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="s")
_ANALYST = UserContext(user_id="u", role=UserRole.ANALYST, session_id="s")


def _args(**overrides) -> argparse.Namespace:
    values = {
        "destination": "dest",
        "upload_dir": None,
        "export_dir": None,
        "offline_confirmed": False,
        "backup_set": "bs",
        "database_target": "db",
        "upload_target": "up",
        "export_target": "ex",
        "staging_parent": "st",
        "operator_confirmed": False,
        "backup_set_id": "set-1",
        "staged_restore_path": "staged",
        "safety_backup_parent": "sf",
        "journal_path": "j",
        "correlation_id": None,
        "maintenance_confirmed": False,
        "confirmation": "RESTORE set-1",
        "operation_id": "op",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def test_create_requires_offline_confirmation():
    with pytest.raises(backup_cli.BackupCLIError) as exc:
        backup_cli.create_backup(None, _ADMIN, _args())
    assert exc.value.exit_code == 1


def test_stage_requires_operator_confirmation():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.stage_restore(None, _ADMIN, _args())


def test_activate_requires_maintenance_confirmation():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.activate_restore(None, _ADMIN, _args(confirmation="RESTORE set-1"))


def test_activate_requires_exact_confirmation():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.activate_restore(
            None,
            _ADMIN,
            _args(maintenance_confirmed=True, confirmation="RESTORE wrong"),
        )


def test_non_admin_is_rejected():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.verify_backup(None, _ANALYST, _args())


def test_verify_returns_nonzero_when_not_verified(monkeypatch, capsys):
    class Result:
        status = "backup_set_invalid"
        checks: tuple = ()
        warnings = ("w",)

    class Service:
        def verify(self, _path, user_context=None):
            return Result()

    monkeypatch.setattr(backup_cli, "BackupSetVerificationService", lambda: Service())
    code = backup_cli.verify_backup(None, _ADMIN, _args())
    assert code == 1
    assert "backup_set_invalid" in capsys.readouterr().out


def test_create_prints_no_secret(capsys, monkeypatch):
    class Result:
        backup_set_id = "set-1"
        status = "backup_set_verified"
        file_count = 1
        total_size_bytes = 10
        checks = ("ok",)
        warnings: tuple = ()

    class Service:
        def create(self, **_kwargs):
            return Result()

    monkeypatch.setattr(backup_cli, "BackupSetService", lambda: Service())
    monkeypatch.setattr(backup_cli, "_engine", lambda: object())
    code = backup_cli.create_backup(None, _ADMIN, _args(offline_confirmed=True))
    out = capsys.readouterr().out
    assert code == 0
    assert "set-1" in out
    assert "password" not in out.lower()


def test_inspect_is_read_only_and_returns_zero(monkeypatch, capsys):
    class Inspection:
        state = "incomplete_activation"
        journal_status = "ok"
        last_event = "activation_started"
        completed_renames = 0
        unresolved_renames = ()
        next_safe_step = "investigate"

    monkeypatch.setattr(backup_cli, "inspect_recovery", lambda *a, **k: Inspection())
    code = backup_cli.inspect_restore(None, _ADMIN, _args())
    assert code == 0
    assert "incomplete_activation" in capsys.readouterr().out


def test_parser_exposes_backup_and_restore():
    from iso_assistant.cli import build_parser

    parser = build_parser()
    args = parser.parse_args(
        ["backup", "create", "--destination", "d", "--offline-confirmed"]
    )
    assert args.func is not None
    args2 = parser.parse_args(
        [
            "restore",
            "inspect",
            "--journal-path",
            "j",
            "--operation-id",
            "o",
            "--backup-set-id",
            "b",
            "--staging-parent",
            "s",
            "--safety-backup-parent",
            "f",
        ]
    )
    assert args2.func is not None
