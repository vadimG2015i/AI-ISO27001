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
