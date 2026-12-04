"""Integration tests for the administrative backup/restore CLI adapter."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from iso_assistant import backup_cli
from iso_assistant.constants import UserRole
from iso_assistant.db import models  # noqa: F401
from iso_assistant.db.connection import Base
from iso_assistant.db.models import Document, Project
from iso_assistant.domain_config import UserContext
from iso_assistant.services.backup_set_service import BackupSetService

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="s")
_ANALYST = UserContext(user_id="u", role=UserRole.ANALYST, session_id="s")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _seed(path: Path, upload: Path, export: Path) -> None:
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        project = Project(name="P", organization_name="P")
        db.add(project)
        db.flush()
        db.add(
            Document(
                project_id=project.id,
                filename="a.pdf",
                stored_path=str(upload),
                file_type="PDF",
                file_extension=".pdf",
                file_hash=_sha(upload),
                file_size_bytes=upload.stat().st_size,
            )
        )
        db.commit()
    engine.dispose()


def _namespace(**overrides) -> argparse.Namespace:
    values = {
        "destination": "",
        "upload_dir": None,
        "export_dir": None,
        "offline_confirmed": True,
        "backup_set": "",
        "database_target": "",
        "upload_target": "",
        "export_target": "",
        "staging_parent": "",
        "operator_confirmed": True,
        "backup_set_id": "",
        "staged_restore_path": "",
        "safety_backup_parent": "",
        "journal_path": "",
        "correlation_id": "cli",
        "maintenance_confirmed": True,
        "confirmation": "",
        "operation_id": "",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _prepare(tmp_path: Path):
    live_db = tmp_path / "live.db"
    uploads = tmp_path / "uploads"
    exports = tmp_path / "exports"
    uploads.mkdir()
    exports.mkdir()
    (uploads / "a.pdf").write_bytes(b"old")
    (exports / "r.pdf").write_bytes(b"old-export")
    _seed(live_db, uploads / "a.pdf", exports / "r.pdf")
    return live_db, uploads, exports


def test_cli_backup_create_and_verify(tmp_path, monkeypatch, capsys):
    live_db, uploads, exports = _prepare(tmp_path)
    engine = create_engine(f"sqlite:///{live_db}")
    monkeypatch.setattr(backup_cli, "_engine", lambda: engine)
    destination = tmp_path / "backup"
    code = backup_cli.create_backup(
        None,
        _ADMIN,
        _namespace(
            destination=str(destination),
            upload_dir=str(uploads),
            export_dir=str(exports),
            offline_confirmed=True,
        ),
    )
    engine.dispose()
    assert code == 0
    assert destination.is_dir()
    assert "Backup Set created" in capsys.readouterr().out

    code = backup_cli.verify_backup(
        None, _ADMIN, _namespace(backup_set=str(destination))
    )
    assert code == 0


def test_cli_stage_restore(tmp_path, monkeypatch, capsys):
    live_db, uploads, exports = _prepare(tmp_path)
    engine = create_engine(f"sqlite:///{live_db}")
    monkeypatch.setattr(backup_cli, "_engine", lambda: engine)
    backup = tmp_path / "backup"
    backup_cli.create_backup(
        None,
        _ADMIN,
        _namespace(
            destination=str(backup),
            upload_dir=str(uploads),
            export_dir=str(exports),
            offline_confirmed=True,
        ),
    )
    engine.dispose()

    (tmp_path / "staging").mkdir()
    code = backup_cli.stage_restore(
        None,
        _ADMIN,
        _namespace(
            backup_set=str(backup),
            database_target=str(live_db),
            upload_target=str(uploads),
            export_target=str(exports),
            staging_parent=str(tmp_path / "staging"),
            operator_confirmed=True,
        ),
    )
    assert code == 0
    assert "Restore staging" in capsys.readouterr().out


def test_cli_activation_requires_confirmation(tmp_path, monkeypatch):
    live_db, uploads, exports = _prepare(tmp_path)
    engine = create_engine(f"sqlite:///{live_db}")
    monkeypatch.setattr(backup_cli, "_engine", lambda: engine)
    backup = tmp_path / "backup"
    backup_cli.create_backup(
        None,
        _ADMIN,
        _namespace(
            destination=str(backup),
            upload_dir=str(uploads),
            export_dir=str(exports),
            offline_confirmed=True,
        ),
    )
    engine.dispose()

    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.activate_restore(
            None,
            _ADMIN,
            _namespace(
                backup_set=str(backup),
                backup_set_id="set-1",
                staged_restore_path=str(tmp_path / "staged"),
                database_target=str(live_db),
                upload_target=str(uploads),
                export_target=str(exports),
                staging_parent=str(tmp_path / "staging"),
                safety_backup_parent=str(tmp_path / "safety"),
                journal_path=str(tmp_path / "journal.jsonl"),
                maintenance_confirmed=True,
                confirmation="RESTORE wrong",
            ),
        )


def test_cli_rejects_non_admin():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.verify_backup(None, _ANALYST, _namespace(backup_set="bs"))


def test_service_level_rbac_rejects_non_admin(tmp_path):
    live_db, uploads, exports = _prepare(tmp_path)
    engine = create_engine(f"sqlite:///{live_db}")
    with pytest.raises(PermissionError):
        BackupSetService().create(
            engine=engine,
            destination=tmp_path / "backup",
            offline_confirmed=True,
            upload_dir=uploads,
            export_dir=exports,
            user_context=_ANALYST,
        )
    engine.dispose()


def test_cli_inspect_reports_evidence(tmp_path, capsys):
    journal = tmp_path / "journal.jsonl"
    journal.write_text(
        '{"event":"activation_started","phase":"activation","operation_id":"op"}\n',
        encoding="utf-8",
    )
    code = backup_cli.inspect_restore(
        None,
        _ADMIN,
        _namespace(
            journal_path=str(journal),
            operation_id="op",
            backup_set_id="set-1",
            staging_parent=str(tmp_path / "staging"),
            safety_backup_parent=str(tmp_path / "safety"),
        ),
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "incomplete_activation" in out
    # Inspection must not create directories.
    assert not (tmp_path / "staging").exists()
