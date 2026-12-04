"""UI tests for the Backup & Restore web workspace (Stage 5.2 + 5.3)."""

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

    def metric(self, *a, **k):
        pass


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

    def columns(self, spec):
        count = spec if isinstance(spec, int) else len(spec)
        return [_Ctx() for _ in range(count)]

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


def _patch_reads(monkeypatch):
    monkeypatch.setattr(backup_restore.app, "list_backups", lambda *a, **k: [])
    monkeypatch.setattr(
        backup_restore.app,
        "operational_snapshot",
        lambda *a, **k: SimpleNamespace(
            scheduler_enabled=False,
            scheduler_admin_enabled=False,
            scheduler_status=None,
            next_run_at=None,
            last_run_at=None,
            success_count=0,
            failure_count=0,
            total_backups=0,
            verified_backups=0,
            last_backup_at=None,
            last_verified_backup_id=None,
            last_drill_status=None,
            last_drill_at=None,
            total_size_bytes=0,
            free_bytes=None,
            retention_enabled=False,
            retention_candidate_count=0,
            warnings=("scheduler_admin_disabled",),
        ),
    )
    monkeypatch.setattr(
        backup_restore.app,
        "retention_preview",
        lambda *a, **k: SimpleNamespace(
            enabled=False, count=0, freed_bytes=0, retained=(), candidates=(),
            warnings=("retention_disabled",),
        ),
    )
    monkeypatch.setattr(backup_restore.app, "list_notifications", lambda *a, **k: [])


def test_non_admin_is_denied(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    backup_restore.render_backup_restore(_trusted(UserRole.ANALYST), None)
    assert fake.errors


def test_admin_sees_workspace(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    _patch_reads(monkeypatch)
    backup_restore.render_backup_restore(_trusted(UserRole.ADMINISTRATOR), None)
    assert any("No Backup Sets" in m for m in fake.infos)
    # Scheduling/retention disabled warnings are surfaced.
    assert any("Retention is not configured" in m for m in fake.warnings) or any(
        "Automatic Backup is disabled" in m for m in fake.warnings
    )


def test_admin_sees_operational_tabs(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    _patch_reads(monkeypatch)
    backup_restore.render_backup_restore(_trusted(UserRole.ADMINISTRATOR), None)
    # No errors raised while rendering the operational tabs.
    assert fake.errors == []