"""UI tests for the Data Integrity dashboard (Milestone 6.4.4)."""

from __future__ import annotations

from types import SimpleNamespace

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from ui import data_integrity


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSt:
    def __init__(self, buttons: dict[str, bool] | None = None):
        self.errors = []
        self.warnings = []
        self.infos = []
        self.session_state = {}
        self._buttons = buttons or {}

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
        self.infos.append(message)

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

    def button(self, label, *a, **k):
        return self._buttons.get(label, False)

    def form_submit_button(self, *a, **k):
        return False


class _FakeDb:
    def close(self):
        pass


def _trusted(role: UserRole):
    context = UserContext(user_id="u", role=role, session_id="s")
    return SimpleNamespace(context=context)


def _patch_db(monkeypatch):
    monkeypatch.setattr(data_integrity, "_open_db", lambda: _FakeDb())
    monkeypatch.setattr(data_integrity.app, "get_lifecycle_map", lambda *a, **k: ())


def test_non_admin_is_denied(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(data_integrity, "st", fake)
    data_integrity.render_data_integrity(_trusted(UserRole.ANALYST), None)
    assert fake.errors


def test_admin_sees_dashboard_without_errors(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(data_integrity, "st", fake)
    _patch_db(monkeypatch)
    data_integrity.render_data_integrity(_trusted(UserRole.ADMINISTRATOR), None)
    assert fake.errors == []


def test_admin_inventory_renders_issues(monkeypatch):
    fake = FakeSt(buttons={"Run integrity inventory": True})
    monkeypatch.setattr(data_integrity, "st", fake)
    _patch_db(monkeypatch)

    from iso_assistant.services.data_integrity_service import (
        IntegrityInventory,
        IntegrityIssue,
        IntegrityIssueCode,
    )

    inventory = IntegrityInventory(
        run_id="run-1",
        checked_at="2026-01-01T00:00:00+00:00",
        project_id="p",
        issues=(
            IntegrityIssue(
                code=IntegrityIssueCode.MISSING_FILE,
                category="document",
                entity_type="Document",
                entity_id="d1",
                project_id="p",
                path="document/x.bin",
                detail="missing",
            ),
        ),
        files_scanned=1,
        references_checked=1,
        counts={"MISSING_FILE": 1},
    )
    monkeypatch.setattr(data_integrity.app, "inventory", lambda *a, **k: inventory)

    data_integrity.render_data_integrity(_trusted(UserRole.ADMINISTRATOR), None)
    assert fake.errors == []
    assert any("Inventory run-1" in m for m in fake.infos)