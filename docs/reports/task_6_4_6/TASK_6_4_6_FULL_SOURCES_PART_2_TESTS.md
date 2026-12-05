# Source appendix: TASK_6_4_6_FULL_SOURCES_PART_2_TESTS.md


## `tests/unit/test_migrations.py`

````markdown
"""Unit tests for the versioned migration mechanism (Milestone 6.4.6)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text

from iso_assistant.db.migrations import (
    SCHEMA_VERSION,
    IncompatibleSchemaError,
    Migration,
    MigrationError,
    apply_migrations,
    get_applied_migrations,
    get_schema_version,
    pending_migrations,
    verify_integrity,
)


def _engine():
    return create_engine("sqlite:///:memory:")


def test_fresh_database_reports_version_zero():
    engine = _engine()
    assert get_schema_version(engine) == 0


def test_apply_migrations_records_baseline():
    engine = _engine()
    result = apply_migrations(engine)
    assert result.applied == (1,)
    assert result.to_version == SCHEMA_VERSION
    assert get_schema_version(engine) == SCHEMA_VERSION
    assert result.integrity["ok"] is True


def test_reapply_is_idempotent():
    engine = _engine()
    apply_migrations(engine)
    second = apply_migrations(engine)
    assert second.applied == ()
    assert second.pending == ()
    assert get_schema_version(engine) == SCHEMA_VERSION


def test_migrations_apply_in_ascending_order():
    engine = _engine()
    order: list[int] = []

    def make(version: int):
        def _fn(_conn):
            order.append(version)

        return Migration(version=version, name=f"m{version}", func=_fn)

    result = apply_migrations(
        engine,
        target=3,
        migrations=(make(3), make(1), make(2)),
    )
    assert result.applied == (1, 2, 3)
    assert order == [1, 2, 3]


def test_failed_migration_leaves_no_record():
    engine = _engine()

    def _boom(_conn):
        raise RuntimeError("boom")

    bad = Migration(version=2, name="bad", func=_boom)
    with pytest.raises(MigrationError):
        apply_migrations(engine, target=2, migrations=(bad,))
    assert 2 not in get_applied_migrations(engine)


def test_downgrade_is_rejected():
    engine = _engine()
    apply_migrations(engine, target=2, migrations=(Migration(2, "v2", lambda _c: None),))
    with pytest.raises(IncompatibleSchemaError):
        apply_migrations(engine, target=1)


def test_dry_run_does_not_apply():
    engine = _engine()
    result = apply_migrations(engine, dry_run=True)
    assert result.dry_run is True
    assert result.pending == (1,)
    assert get_schema_version(engine) == 0


def test_duplicate_versions_rejected():
    engine = _engine()
    with pytest.raises(MigrationError):
        apply_migrations(
            engine,
            migrations=(
                Migration(1, "a", lambda _c: None),
                Migration(1, "b", lambda _c: None),
            ),
        )


def test_pending_migrations_listing():
    engine = _engine()
    assert [m.version for m in pending_migrations(engine)] == [1]
    apply_migrations(engine)
    assert pending_migrations(engine) == ()


def test_verify_integrity_ok_on_fresh_database():
    engine = _engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE t (id INTEGER PRIMARY KEY)"))
    result = verify_integrity(engine)
    assert result["ok"] is True
    assert result["integrity_check"] == ["ok"]
````


## `tests/unit/test_upgrade_service.py`

````markdown
"""Unit tests for the controlled upgrade manager (Milestone 6.4.6)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from iso_assistant.config import settings
from iso_assistant.db.migrations import Migration, apply_migrations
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


def test_preflight_blocked_without_verified_backup(isolated_settings):
    engine = _engine()
    apply_migrations(engine, dry_run=True)  # create table, keep version 0

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=False)

    assert report.status == UPGRADE_BLOCKED
    assert any(c.name == "backup" and c.status == "FAIL" for c in report.checks)


def test_preflight_ready_with_verified_backup(isolated_settings):
    engine = _engine()
    apply_migrations(engine, dry_run=True)

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=True)

    assert report.status == UPGRADE_READY


def test_run_applies_baseline_and_completes(isolated_settings):
    engine = _engine()

    report = UpgradeService(engine, isolated_settings).run(backup_verified=True)

    assert report.status in (UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS)
    assert report.to_version == 1
    assert report.report_path is not None


def test_run_dry_run_does_not_apply(isolated_settings):
    engine = _engine()

    report = UpgradeService(engine, isolated_settings).run(
        backup_verified=True, dry_run=True
    )

    assert report.status == UPGRADE_READY
    from iso_assistant.db.migrations import get_schema_version

    assert get_schema_version(engine) == 0


def test_downgrade_is_blocked(isolated_settings):
    engine = _engine()
    apply_migrations(engine, target=2, migrations=(Migration(2, "v2", lambda _c: None),))

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=True)

    assert report.status == UPGRADE_BLOCKED
    assert any(c.name == "schema_downgrade" for c in report.checks)


def test_missing_config_blocks_upgrade(isolated_settings, monkeypatch):
    engine = _engine()
    monkeypatch.setattr(settings, "app_name", "")

    report = UpgradeService(engine, isolated_settings).preflight(backup_verified=True)

    assert report.status == UPGRADE_BLOCKED
    assert any(c.name == "config" and c.status == "FAIL" for c in report.checks)
````


## `tests/unit/test_readiness_service.py`

````markdown
"""Unit tests for startup readiness checks (Milestone 6.4.6)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from iso_assistant.config import settings
from iso_assistant.constants import AuthMethod, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.migrations import Migration, apply_migrations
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
    apply_migrations(engine, target=2, migrations=(Migration(2, "v2", lambda _c: None),))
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
````


## `tests/integration/test_deployment_upgrade.py`

````markdown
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
    assert result.applied == (1,)
    assert get_schema_version(engine) == 1


def test_repeated_initialization_is_safe(tmp_path, isolated_settings, monkeypatch):
    engine = _file_engine(tmp_path)
    monkeypatch.setattr(connection, "engine", engine)

    connection.init_db()
    connection.init_db()

    assert get_schema_version(engine) == 1


def test_upgrade_from_pre_versioning_schema(tmp_path, isolated_settings):
    engine = _file_engine(tmp_path)
    Base.metadata.create_all(bind=engine)  # tables exist, no schema_migrations
    assert get_schema_version(engine) == 0

    result = apply_migrations(engine)

    assert result.applied == (1,)
    assert get_schema_version(engine) == 1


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

    assert get_schema_version(engine) == 1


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
````
