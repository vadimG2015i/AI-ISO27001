"""Unit tests for startup readiness checks (Milestone 6.4.6)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from iso_assistant.config import settings
from iso_assistant.constants import AuthMethod, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.migrations import SCHEMA_VERSION, Migration, apply_migrations
from iso_assistant.db.models import LocalUser
from iso_assistant.services.readiness_service import (
    NOT_READY,
    READY,
    READY_WITH_WARNINGS,
    ReadinessService,
)


def _engine():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return engine


@pytest.fixture()
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")
    monkeypatch.setattr(settings, "backup_operations_dir", tmp_path / "backups")
    return settings


def _add_admin(engine):
    from sqlalchemy.orm import sessionmaker

    session = sessionmaker(bind=engine)()
    try:
        session.add(
            LocalUser(
                username="admin",
                display_name="Admin",
                global_role=UserRole.ADMINISTRATOR.value,
                auth_method=AuthMethod.LOCAL_PASSWORD.value,
                password_hash="x",
                is_active=True,
            )
        )
        session.commit()
    finally:
        session.close()


def test_ready_when_schema_current_and_admin_exists(isolated_settings):
    engine = _engine()
    apply_migrations(engine)
    _add_admin(engine)

    report = ReadinessService(engine, isolated_settings).check()

    assert report.status == READY
    assert all(c.status == READY for c in report.checks)


def test_warning_when_no_admin(isolated_settings):
    engine = _engine()
    apply_migrations(engine)

    report = ReadinessService(engine, isolated_settings).check()

    assert report.status == READY_WITH_WARNINGS
    assert any(c.name == "bootstrap" for c in report.checks)


def test_warning_when_schema_behind(isolated_settings):
    engine = _engine()
    _add_admin(engine)

    report = ReadinessService(engine, isolated_settings).check()

    assert report.status == READY_WITH_WARNINGS
    assert any(c.name == "schema" for c in report.checks)


def test_not_ready_when_schema_newer(isolated_settings):
    engine = _engine()
    apply_migrations(
        engine,
        target=SCHEMA_VERSION + 1,
        migrations=(Migration(SCHEMA_VERSION + 1, "vnext", lambda _c: None),),
    )
    _add_admin(engine)

    report = ReadinessService(engine, isolated_settings).check()

    assert report.status == NOT_READY


def test_not_ready_when_config_missing(isolated_settings, monkeypatch):
    engine = _engine()
    apply_migrations(engine)
    monkeypatch.setattr(settings, "database_url", "")

    report = ReadinessService(engine, isolated_settings).check()

    assert report.status == NOT_READY
    assert any(c.name == "config" and c.status == NOT_READY for c in report.checks)