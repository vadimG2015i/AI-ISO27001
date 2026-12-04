"""Integration tests for deployment and upgrade readiness (Milestone 6.4.6).

All work happens on temporary SQLite files; no user or production data is touched.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text

from iso_assistant.config import settings
from iso_assistant.db import connection
from iso_assistant.db.connection import (
    Base,
    DatabaseSchemaError,
    _check_schema_compatibility,
)
from iso_assistant.db.migrations import (
    MIGRATIONS,
    SCHEMA_VERSION,
    Migration,
    MigrationError,
    apply_migrations,
    get_schema_version,
)
from iso_assistant.services.readiness_service import NOT_READY, ReadinessService
from iso_assistant.services.upgrade_service import UPGRADE_BLOCKED, UpgradeService


def _file_engine(tmp_path, name="app.db"):
    return create_engine(f"sqlite:///{tmp_path / name}")


@pytest.fixture()
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")
    monkeypatch.setattr(settings, "backup_operations_dir", tmp_path / "backups")
    return settings


def test_clean_install(tmp_path, isolated_settings):
    engine = _file_engine(tmp_path)
    Base.metadata.create_all(bind=engine)
    result = apply_migrations(engine)
    assert result.applied == tuple(m.version for m in MIGRATIONS)
    assert get_schema_version(engine) == SCHEMA_VERSION


def test_repeated_initialization_is_safe(tmp_path, isolated_settings, monkeypatch):
    engine = _file_engine(tmp_path)
    monkeypatch.setattr(connection, "engine", engine)

    connection.init_db()
    connection.init_db()

    assert get_schema_version(engine) == SCHEMA_VERSION


def test_upgrade_from_pre_versioning_schema(tmp_path, isolated_settings):
    engine = _file_engine(tmp_path)
    Base.metadata.create_all(bind=engine)  # tables exist, no schema_migrations
    assert get_schema_version(engine) == 0

    result = apply_migrations(engine)

    assert result.applied == tuple(m.version for m in MIGRATIONS)
    assert get_schema_version(engine) == SCHEMA_VERSION


def test_upgrade_on_current_schema_is_noop(tmp_path, isolated_settings):
    engine = _file_engine(tmp_path)
    apply_migrations(engine)

    result = apply_migrations(engine)

    assert result.applied == ()
    assert result.pending == ()


def test_migration_failure_is_explicit(tmp_path, isolated_settings):
    engine = _file_engine(tmp_path)

    def _boom(_conn):
        raise RuntimeError("boom")

    with pytest.raises(MigrationError):
        apply_migrations(engine, target=2, migrations=(Migration(2, "bad", _boom),))
    assert get_schema_version(engine) == 0


def test_incompatible_schema_blocks_startup(tmp_path, isolated_settings):
    engine = _file_engine(tmp_path)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE documents ("
                "id TEXT PRIMARY KEY, project_id TEXT NOT NULL, filename TEXT NOT NULL, "
                "file_type TEXT NOT NULL, file_hash TEXT NOT NULL, "
                "file_size_bytes INTEGER NOT NULL, raw_text TEXT, "
                "extracted_metadata TEXT, uploaded_at DATETIME)"
            )
        )

    with pytest.raises(DatabaseSchemaError):
        _check_schema_compatibility(engine)


def test_upgrade_blocked_without_backup(tmp_path, isolated_settings):
    engine = _file_engine(tmp_path)
    apply_migrations(engine, dry_run=True)

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=False)

    assert report.status == UPGRADE_BLOCKED


def test_backup_and_restore_roundtrip(tmp_path, isolated_settings):
    from iso_assistant.db.connection import (
        backup_sqlite_database,
        restore_sqlite_database_backup,
    )

    engine = _file_engine(tmp_path)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO projects (id, name, organization_name, created_at, updated_at) "
                "VALUES ('p1', 'P', 'Org', datetime('now'), datetime('now'))"
            )
        )

    backup_path = backup_sqlite_database(tmp_path / "backup.db", engine)
    assert backup_path.exists()

    restored = restore_sqlite_database_backup(
        backup_path, tmp_path / "restored.db", overwrite=True
    )
    restored_engine = create_engine(f"sqlite:///{restored}")
    with restored_engine.connect() as conn:
        row = conn.execute(text("SELECT name FROM projects WHERE id = 'p1'")).first()
    assert row is not None and row[0] == "P"
    assert get_schema_version(restored_engine) == 0


def test_startup_after_upgrade(tmp_path, isolated_settings, monkeypatch):
    engine = _file_engine(tmp_path)
    monkeypatch.setattr(connection, "engine", engine)

    apply_migrations(engine)
    connection.init_db()

    assert get_schema_version(engine) == SCHEMA_VERSION


def test_old_version_on_new_schema_is_rejected(tmp_path, isolated_settings):
    from iso_assistant.db.migrations import IncompatibleSchemaError

    engine = _file_engine(tmp_path)
    apply_migrations(engine, target=3, migrations=(Migration(3, "v3", lambda _c: None),))

    with pytest.raises(IncompatibleSchemaError):
        apply_migrations(engine, target=1)


def test_bad_configuration_reports_not_ready(tmp_path, isolated_settings, monkeypatch):
    engine = _file_engine(tmp_path)
    Base.metadata.create_all(bind=engine)
    apply_migrations(engine)
    monkeypatch.setattr(settings, "database_url", "")

    report = ReadinessService(engine, isolated_settings).check()

    assert report.status == NOT_READY