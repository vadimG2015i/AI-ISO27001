"""Unit tests for the controlled upgrade manager (Milestone 6.4.6)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from iso_assistant.config import settings
from iso_assistant.db.migrations import SCHEMA_VERSION, Migration, apply_migrations
from iso_assistant.services.upgrade_service import (
    UPGRADE_BLOCKED,
    UPGRADE_COMPLETED,
    UPGRADE_COMPLETED_WITH_WARNINGS,
    UPGRADE_READY,
    UpgradeService,
)


def _engine():
    return create_engine("sqlite:///:memory:")


@pytest.fixture()
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")
    monkeypatch.setattr(settings, "backup_operations_dir", tmp_path / "backups")
    return settings


def _allow_backup(monkeypatch):
    monkeypatch.setattr(
        UpgradeService,
        "_verify_backup_set",
        lambda self, _dir: (True, "bs-1", None),
    )


def test_preflight_blocked_without_verified_backup(isolated_settings):
    engine = _engine()
    apply_migrations(engine, dry_run=True)  # create table, keep version 0

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=False)

    assert report.status == UPGRADE_BLOCKED
    assert any(c.name == "backup" and c.status == "FAIL" for c in report.checks)


def test_preflight_ready_with_verified_backup(isolated_settings, tmp_path, monkeypatch):
    engine = _engine()
    apply_migrations(engine, dry_run=True)
    _allow_backup(monkeypatch)

    report = UpgradeService(engine, isolated_settings).preflight(
        backup_verified=True, backup_set_dir=tmp_path
    )

    assert report.status == UPGRADE_READY


def test_run_applies_baseline_and_completes(isolated_settings, tmp_path, monkeypatch):
    engine = _engine()
    _allow_backup(monkeypatch)

    report = UpgradeService(engine, isolated_settings).run(
        backup_verified=True, backup_set_dir=tmp_path
    )

    assert report.status in (UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS)
    assert report.to_version == SCHEMA_VERSION
    assert report.report_path is not None


def test_run_dry_run_does_not_apply(isolated_settings, tmp_path, monkeypatch):
    engine = _engine()
    _allow_backup(monkeypatch)

    report = UpgradeService(engine, isolated_settings).run(
        backup_verified=True, backup_set_dir=tmp_path, dry_run=True
    )

    assert report.status == UPGRADE_READY
    from iso_assistant.db.migrations import get_schema_version

    assert get_schema_version(engine) == 0


def test_downgrade_is_blocked(isolated_settings):
    engine = _engine()
    apply_migrations(
        engine,
        target=SCHEMA_VERSION + 1,
        migrations=(Migration(SCHEMA_VERSION + 1, "vnext", lambda _c: None),),
    )

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=True)

    assert report.status == UPGRADE_BLOCKED
    assert any(c.name == "schema_downgrade" for c in report.checks)


def test_missing_config_blocks_upgrade(isolated_settings, monkeypatch):
    engine = _engine()
    monkeypatch.setattr(settings, "app_name", "")

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=True)

    assert report.status == UPGRADE_BLOCKED
    assert any(c.name == "config" and c.status == "FAIL" for c in report.checks)

def test_boolean_without_backup_set_is_blocked(isolated_settings):
    """A bare --backup-verified flag must not bypass the concrete-set check."""

    engine = _engine()
    apply_migrations(engine, dry_run=True)

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=True)

    assert report.status == UPGRADE_BLOCKED
    assert any(c.name == "backup" and c.status == "FAIL" for c in report.checks)


def test_failed_backup_verification_blocks(isolated_settings, tmp_path, monkeypatch):
    engine = _engine()
    apply_migrations(engine, dry_run=True)
    monkeypatch.setattr(
        UpgradeService,
        "_verify_backup_set",
        lambda self, _dir: (False, "bs-1", "status backup_set_invalid"),
    )

    report = UpgradeService(engine, isolated_settings).preflight(
        backup_verified=True, backup_set_dir=tmp_path
    )

    assert report.status == UPGRADE_BLOCKED
