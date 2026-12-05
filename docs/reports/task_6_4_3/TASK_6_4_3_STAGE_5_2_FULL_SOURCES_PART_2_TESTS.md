# TASK 6.4.3 Stage 5.2 Full Sources — PART_2_TESTS

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`

Complete tests contents for Stage 5.2. No abbreviations or ellipses.

## Tests 1: `tests/unit/test_backup_restore_app_service.py`

```text
"""Unit tests for the fail-closed Backup & Restore application adapter."""

from __future__ import annotations

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.services import backup_restore_app_service as app

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="s")
_ANALYST = UserContext(user_id="u", role=UserRole.ANALYST, session_id="s")


def test_require_admin_rejects_none():
    with pytest.raises(app.BackupRestoreAccessError):
        app.require_admin(None)


def test_require_admin_rejects_untrusted():
    with pytest.raises(app.BackupRestoreAccessError):
        app.require_admin(UserContext(user_id="a", role=UserRole.ADMINISTRATOR))


def test_require_admin_rejects_non_admin():
    with pytest.raises(app.BackupRestoreAccessError):
        app.require_admin(_ANALYST)


def test_require_admin_accepts_admin():
    assert app.require_admin(_ADMIN) is _ADMIN


def test_confirmation_phrase_exact():
    assert app.confirmation_phrase("set-1") == "RESTORE set-1"
    assert app.is_valid_confirmation("set-1", "RESTORE set-1")
    assert not app.is_valid_confirmation("set-1", "RESTORE set-1 ")
    assert not app.is_valid_confirmation("set-1", "RESTORE set-2")
    assert not app.is_valid_confirmation("set-1", "")


def test_list_backups_missing_root(tmp_path):
    assert app.list_backups(_ADMIN, tmp_path / "missing") == []


def test_list_backups_skips_invalid(tmp_path):
    root = tmp_path / "backups"
    (root / "bad").mkdir(parents=True)
    (root / "bad" / "manifest.json").write_text("{not json", encoding="utf-8")
    assert app.list_backups(_ADMIN, root) == []


def test_double_activation_guard(tmp_path):
    lock = app._activation_lock("set-1")
    assert lock.acquire(blocking=False)
    second = app._activation_lock("set-1")
    assert not second.acquire(blocking=False)
    lock.release()
    assert second.acquire(blocking=False)
    second.release()


def test_activation_lock_is_per_backup_set():
    first = app._activation_lock("a")
    other = app._activation_lock("b")
    assert first is not other
```

## Tests 2: `tests/integration/test_backup_restore_workspace.py`

```text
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
```

## Tests 3: `tests/integration/test_backup_restore_ui.py`

```text
"""UI tests for the Backup & Restore web workspace."""

from __future__ import annotations

from types import SimpleNamespace

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from ui import backup_restore


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSt:
    def __init__(self):
        self.errors = []
        self.infos = []
        self.warnings = []
        self.session_state = {}

    def title(self, *a, **k):
        pass

    def caption(self, *a, **k):
        pass

    def subheader(self, *a, **k):
        pass

    def write(self, *a, **k):
        pass

    def markdown(self, *a, **k):
        pass

    def info(self, message):
        self.infos.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def error(self, message):
        self.errors.append(message)

    def success(self, message):
        pass

    def divider(self, *a, **k):
        pass

    def tabs(self, labels):
        return [_Ctx() for _ in labels]

    def form(self, *a, **k):
        return _Ctx()

    def text_input(self, label, value="", **k):
        return value

    def checkbox(self, label, **k):
        return False

    def selectbox(self, label, options, **k):
        return options[0] if options else None

    def button(self, *a, **k):
        return False

    def form_submit_button(self, *a, **k):
        return False


def _trusted(role: UserRole):
    context = UserContext(user_id="u", role=role, session_id="s")
    return SimpleNamespace(context=context)


def test_non_admin_is_denied(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    backup_restore.render_backup_restore(_trusted(UserRole.ANALYST), None)
    assert fake.errors


def test_admin_sees_workspace(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    monkeypatch.setattr(backup_restore.app, "list_backups", lambda *a, **k: [])
    backup_restore.render_backup_restore(_trusted(UserRole.ADMINISTRATOR), None)
    assert any("No Backup Sets" in m for m in fake.infos)
```
