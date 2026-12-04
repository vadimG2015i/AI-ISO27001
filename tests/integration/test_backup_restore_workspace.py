"""Integration tests for the Backup & Restore web workspace application service."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from iso_assistant.constants import UserRole
from iso_assistant.db import models  # noqa: F401
from iso_assistant.db.connection import Base
from iso_assistant.db.models import Document, Project
from iso_assistant.domain_config import UserContext
from iso_assistant.services import backup_restore_app_service as app
from iso_assistant.services.restore_activation_service import RestoreActivationRequest
from iso_assistant.services.restore_staging_service import RestoreRequest

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="s")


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


def test_full_backup_restore_cycle(tmp_path, monkeypatch):
    from iso_assistant.services.restore_activation_service import (
        RestoreActivationService,
    )

    monkeypatch.setattr(
        RestoreActivationService, "_authorize", lambda self, request: _ADMIN
    )
    live_db, uploads, exports = _prepare(tmp_path)
    engine = create_engine(f"sqlite:///{live_db}")
    backup = tmp_path / "backups" / "set-1"
    result = app.create_backup(
        _ADMIN,
        engine,
        backup,
        offline_confirmed=True,
        upload_dir=uploads,
        export_dir=exports,
    )
    assert result.status == "backup_set_verified"

    verified = app.verify_backup(_ADMIN, backup)
    assert verified.status == "backup_set_verified"

    summaries = app.list_backups(_ADMIN, tmp_path / "backups")
    assert [s.backup_set_id for s in summaries] == [result.backup_set_id]

    staging_parent = tmp_path / "staging"
    staged = app.stage_restore(
        _ADMIN,
        RestoreRequest(
            source_backup_set=backup,
            database_target=live_db,
            upload_target=uploads,
            export_target=exports,
            staging_parent=staging_parent,
            operator_confirmed=True,
        ),
    )
    assert staged.status == "restore_staged_verified"

    activation = app.activate_restore(
        _ADMIN,
        RestoreActivationRequest(
            source_backup_set=backup,
            staged_restore_path=Path(staged.staging_path),
            database_target=live_db,
            upload_target=uploads,
            export_target=exports,
            staging_parent=staging_parent,
            safety_backup_parent=tmp_path / "safety",
            journal_path=tmp_path / "journal.jsonl",
            user_context=_ADMIN,
            maintenance_confirmed=True,
            confirmation_text=app.confirmation_phrase(result.backup_set_id),
            backup_set_id=result.backup_set_id,
        ),
        engine,
    )
    assert activation.status == "restore_completed"
    assert (tmp_path / "journal.jsonl").is_file()
    engine.dispose()


def test_activation_rejects_non_admin(tmp_path):
    live_db, uploads, exports = _prepare(tmp_path)
    engine = create_engine(f"sqlite:///{live_db}")
    with pytest.raises(app.BackupRestoreAccessError):
        app.create_backup(
            UserContext(user_id="u", role=UserRole.ANALYST, session_id="s"),
            engine,
            tmp_path / "backups" / "set-1",
            offline_confirmed=True,
            upload_dir=uploads,
            export_dir=exports,
        )
    engine.dispose()


def test_inspect_is_read_only(tmp_path):
    journal = tmp_path / "journal.jsonl"
    journal.write_text(
        '{"event":"activation_started","phase":"activation","operation_id":"op"}\n',
        encoding="utf-8",
    )
    inspection = app.inspect_recovery_state(
        _ADMIN,
        journal,
        "op",
        tmp_path / "staging" / "rollback-op",
        tmp_path / "safety" / "safety-backup-set-1-op",
    )
    assert inspection.state == "incomplete_activation"
    assert not (tmp_path / "staging").exists()
