# TASK 6.4.7 — Full Sources Part 2 (Tests)

## Operational acceptance
`C:/projects/backup/1511/AI-ISO27001/tests/integration/test_operational_acceptance.py`

```text
"""End-to-end operational acceptance scenarios (Milestone 6.4.7).

Every scenario runs on isolated temporary SQLite databases and directories. No
user or production data is touched. The tests exercise real services (Backup &
Restore, Data Integrity, Upgrade, Readiness, RBAC) rather than re-testing units.
"""

from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from iso_assistant.config import settings
from iso_assistant.constants import AuditAction, MembershipStatus, UserRole
from iso_assistant.db import connection
from iso_assistant.db.connection import Base
from iso_assistant.db.migrations import (
    Migration,
    MigrationError,
    apply_migrations,
    get_schema_version,
)
from iso_assistant.db.models import (
    AuditLog,
    Document,
    Project,
    ProjectMembership,
)
from iso_assistant.domain_config import (
    UnauthorizedActionError as DomainUnauthorizedActionError,
)
from iso_assistant.domain_config import UserContext, require_admin_permission
from iso_assistant.security.authentication import UnauthorizedActionError
from iso_assistant.services.backup_operations_service import (
    RetentionError,
    RetentionPolicy,
    RetentionService,
    confirmation_phrase_for_retention,
)
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
    BackupSetService,
    BackupSetVerificationService,
)
from iso_assistant.services.data_integrity_service import (
    DataIntegrityService,
    IntegrityIssueCode,
)
from iso_assistant.services.data_lifecycle_service import DataLifecycleService
from iso_assistant.services.diagnostics_service import OperationalDiagnosticsService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.readiness_service import ReadinessService
from iso_assistant.services.restore_staging_service import (
    RestoreRequest,
    RestoreStagingService,
)
from iso_assistant.services.upgrade_service import (
    UPGRADE_BLOCKED,
    UPGRADE_COMPLETED,
    UPGRADE_COMPLETED_WITH_WARNINGS,
    UPGRADE_FAILED,
    UPGRADE_RECOVERY_REQUIRED,
    UpgradeService,
)
from tests.conftest import make_user_context


def _pdf_bytes() -> bytes:
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 750, "Acceptance policy content")
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.fixture()
def ws(tmp_path, monkeypatch):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    backups = tmp_path / "backups"
    quarantine = tmp_path / "quarantine"
    standards = tmp_path / "standards"
    for path in (upload, export, backups, quarantine, standards):
        path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "upload_dir", upload)
    monkeypatch.setattr(settings, "export_dir", export)
    monkeypatch.setattr(settings, "backup_operations_dir", backups)
    monkeypatch.setattr(settings, "data_integrity_quarantine_dir", quarantine)
    monkeypatch.setattr(settings, "standards_dir", standards)

    engine = create_engine(f"sqlite:///{tmp_path / 'app.db'}")
    Base.metadata.create_all(bind=engine)
    apply_migrations(engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    project = Project(name="Acceptance", organization_name="Org")
    session.add(project)
    session.flush()
    admin = make_user_context(session, "admin", UserRole.ADMINISTRATOR, project.id)
    yield SimpleNamespace(
        engine=engine,
        session=session,
        project=project,
        admin=admin,
        upload=upload,
        export=export,
        backups=backups,
        quarantine=quarantine,
        tmp_path=tmp_path,
    )
    session.close()
    engine.dispose()


def _ingest(ws, filename="policy.pdf") -> Document:
    return DocumentService.ingest_document(
        db=ws.session,
        project_id=ws.project.id,
        filename=filename,
        content=_pdf_bytes(),
        upload_dir=ws.upload,
        user_context=ws.admin,
    )


def _create_backup(ws, name: str) -> str:
    result = BackupSetService().create(
        engine=ws.engine,
        destination=ws.backups / name,
        offline_confirmed=True,
        upload_dir=ws.upload,
        export_dir=ws.export,
        user_context=ws.admin,
    )
    return result.backup_set_id


# ---------------------------------------------------------------------------
# Scenario 1 — Clean installation
# ---------------------------------------------------------------------------

def test_ac01_clean_installation(tmp_path, monkeypatch):
    db_path = tmp_path / "clean.db"
    engine = create_engine(f"sqlite:///{db_path}")
    monkeypatch.setattr(connection, "engine", engine)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "u")
    monkeypatch.setattr(settings, "export_dir", tmp_path / "e")

    connection.init_db()
    assert get_schema_version(engine) == 1

    session = sessionmaker(bind=engine)()
    try:
        report = ReadinessService(engine, settings).check()
        assert report.status in ("READY_WITH_WARNINGS", "READY")
        # No default credentials exist.
        assert session.query(ProjectMembership).count() == 0
    finally:
        session.close()
        engine.dispose()


# ---------------------------------------------------------------------------
# Scenario 2 — Normal operations
# ---------------------------------------------------------------------------

def test_ac02_normal_operations_and_audit(ws):
    doc = _ingest(ws)
    assert doc.id

    actions = {row.action for row in ws.session.query(AuditLog).all()}
    assert AuditAction.DOCUMENT_UPLOAD.value in actions

    report = OperationalDiagnosticsService(engine=ws.engine).collect(
        check_ai_connectivity=False
    )
    rendered = str(report).lower()
    for marker in ("password", "api_key", "secret", "token"):
        assert marker not in rendered


# ---------------------------------------------------------------------------
# Scenario 3 — Backup and verification
# ---------------------------------------------------------------------------

def test_ac03_backup_and_verification(ws):
    _ingest(ws)
    backup_id = _create_backup(ws, "set-1")
    assert backup_id

    result = BackupSetVerificationService().verify(ws.backups / "set-1")
    assert result.status == BACKUP_SET_VERIFIED

    # Re-verification is stable.
    assert (
        BackupSetVerificationService().verify(ws.backups / "set-1").status
        == BACKUP_SET_VERIFIED
    )

    # Tampering must fail verification.
    target = next(
        p for p in (ws.backups / "set-1" / "files").rglob("*") if p.is_file()
    )
    target.write_bytes(b"tampered")
    tampered = BackupSetVerificationService().verify(ws.backups / "set-1")
    assert tampered.status != BACKUP_SET_VERIFIED


def test_ac03_backup_rejects_unsafe_components(ws):
    _ingest(ws)
    _create_backup(ws, "set-1")
    (ws.backups / "set-1" / "unexpected.txt").write_text("x", encoding="utf-8")

    result = BackupSetVerificationService().verify(ws.backups / "set-1")

    assert result.status != BACKUP_SET_VERIFIED


# ---------------------------------------------------------------------------
# Scenario 4 — Restore drill
# ---------------------------------------------------------------------------

def test_ac04_restore_drill(ws):
    doc = _ingest(ws)
    backup_id = _create_backup(ws, "set-1")
    original_before = ws.session.query(Document).filter(Document.id == doc.id).first()

    staging_parent = ws.tmp_path / "staging"
    staging_parent.mkdir(parents=True, exist_ok=True)
    request = RestoreRequest(
        source_backup_set=ws.backups / "set-1",
        database_target=ws.tmp_path / "app.db",
        upload_target=ws.upload,
        export_target=ws.export,
        staging_parent=staging_parent,
        operator_confirmed=True,
    )
    staged = RestoreStagingService().stage(request, user_context=ws.admin)
    assert staged.status == "restore_staged_verified", staged.checks
    assert staged.backup_set_id == backup_id

    staged_dbs = list(Path(staged.staging_path).rglob("*.sqlite3"))
    assert staged_dbs, sorted(p.name for p in Path(staged.staging_path).rglob("*"))
    restored_engine = create_engine(f"sqlite:///{staged_dbs[0]}")
    with restored_engine.connect() as conn:
        row = conn.execute(
            text("SELECT id FROM documents WHERE id = :id"), {"id": doc.id}
        ).first()
    assert row is not None and row[0] == doc.id
    restored_engine.dispose()

    # The source database is unchanged.
    ws.session.expire_all()
    assert (
        ws.session.query(Document).filter(Document.id == doc.id).first().id
        == original_before.id
    )


# ---------------------------------------------------------------------------
# Scenario 5 — Retention and quarantine
# ---------------------------------------------------------------------------

def test_ac05_retention_and_quarantine(ws):
    _ingest(ws)
    _create_backup(ws, "old")
    newest_id = _create_backup(ws, "new")

    service = RetentionService(operations_dir=ws.backups)
    plan = service.plan(
        ws.backups,
        RetentionPolicy(enabled=True, min_count=1, max_age_days=0, max_storage_bytes=None),
    )
    assert plan.enabled and plan.candidates

    with pytest.raises(RetentionError):
        service.execute(plan, ws.admin, "wrong", root=ws.backups)

    result = service.execute(
        plan, ws.admin, confirmation_phrase_for_retention(plan.count), root=ws.backups
    )
    assert result["status"] == "succeeded"
    assert result["deleted"], "retention deleted no Backup Sets"
    assert not (ws.backups / "old").exists()

    # The newest verified set is protected and still present.
    assert (ws.backups / "new").exists()
    assert newest_id


# ---------------------------------------------------------------------------
# Scenario 6 — Data integrity and lifecycle
# ---------------------------------------------------------------------------

def test_ac06_data_integrity_and_rbac(ws):
    _ingest(ws)
    (ws.upload / "orphan.bin").write_bytes(b"orphan")
    # Missing file.
    missing = Document(
        project_id=ws.project.id,
        filename="missing.pdf",
        stored_path=str(ws.upload / "nope.bin"),
        file_type="PDF",
        file_extension=".pdf",
        file_hash="0" * 64,
        file_size_bytes=1,
        extraction_status="SUCCESS",
    )
    ws.session.add(missing)
    ws.session.commit()

    inventory = DataIntegrityService(ws.upload, ws.export).inventory(
        ws.session, ws.admin, ws.project.id
    )
    codes = {issue.code for issue in inventory.issues}
    assert IntegrityIssueCode.MISSING_FILE in codes
    assert IntegrityIssueCode.ORPHAN_FILE in codes

    analyst = make_user_context(ws.session, "analyst", UserRole.ANALYST, ws.project.id)
    with pytest.raises(DomainUnauthorizedActionError):
        DataIntegrityService(ws.upload, ws.export).inventory(
            ws.session, analyst, ws.project.id
        )

    lifecycle = DataLifecycleService(ws.upload, ws.export, ws.quarantine)
    with pytest.raises(ValueError):
        lifecycle.plan_deletion(ws.session, ws.admin, "finding", "f1")


# ---------------------------------------------------------------------------
# Scenario 7 — Upgrade
# ---------------------------------------------------------------------------

def test_ac07_upgrade_with_verified_backup(ws, tmp_path):
    # Simulate a pre-versioning database (version 0).
    engine = create_engine(f"sqlite:///{tmp_path / 'upgrade.db'}")
    Base.metadata.create_all(bind=engine)
    assert get_schema_version(engine) == 0

    # A real Backup Set of the current database.
    backup_id = BackupSetService().create(
        engine=engine,
        destination=ws.backups / "pre-upgrade",
        offline_confirmed=True,
        upload_dir=ws.upload,
        export_dir=ws.export,
        user_context=ws.admin,
    ).backup_set_id

    service = UpgradeService(engine, settings)
    assert service.preflight(backup_verified=False).status == UPGRADE_BLOCKED
    assert (
        service.preflight(backup_verified=True).status == UPGRADE_BLOCKED
    )  # boolean alone is not enough

    ready = service.preflight(
        backup_verified=True, backup_set_dir=ws.backups / "pre-upgrade"
    )
    assert ready.status != UPGRADE_BLOCKED

    report = service.run(
        backup_verified=True, backup_set_dir=ws.backups / "pre-upgrade"
    )
    assert report.status in (UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS)
    assert report.backup_set_id == backup_id
    assert get_schema_version(engine) == 1

    # Re-run is idempotent.
    again = service.run(
        backup_verified=True, backup_set_dir=ws.backups / "pre-upgrade"
    )
    assert again.status in (UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS)
    engine.dispose()


def test_ac07_upgrade_blocks_incompatible_version(ws, tmp_path):
    from iso_assistant.db.migrations import IncompatibleSchemaError

    engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    apply_migrations(engine, target=3, migrations=(Migration(3, "v3", lambda _c: None),))
    with pytest.raises(IncompatibleSchemaError):
        apply_migrations(engine, target=1)
    engine.dispose()


# ---------------------------------------------------------------------------
# Scenario 8 — Failed upgrade recovery
# ---------------------------------------------------------------------------

def test_ac08_failed_upgrade_and_recovery(ws, tmp_path, monkeypatch):
    from iso_assistant.services import upgrade_service as upgrade_module

    engine = create_engine(f"sqlite:///{tmp_path / 'fail.db'}")
    Base.metadata.create_all(bind=engine)
    backup_id = BackupSetService().create(
        engine=engine,
        destination=ws.backups / "pre",
        offline_confirmed=True,
        upload_dir=ws.upload,
        export_dir=ws.export,
        user_context=ws.admin,
    ).backup_set_id

    monkeypatch.setattr(
        upgrade_module,
        "apply_migrations",
        lambda *a, **k: (_ for _ in ()).throw(MigrationError("boom")),
    )
    failed = UpgradeService(engine, settings).run(
        backup_verified=True, backup_set_dir=ws.backups / "pre"
    )
    assert failed.status == UPGRADE_FAILED
    assert failed.backup_set_id == backup_id

    # Recovery uses the existing file-level restore helper.
    from iso_assistant.db.connection import (
        backup_sqlite_database,
        restore_sqlite_database_backup,
    )

    backup_file = backup_sqlite_database(tmp_path / "safety.db", engine)
    restored = restore_sqlite_database_backup(
        backup_file, tmp_path / "recovered.db", overwrite=True
    )
    recovered_engine = create_engine(f"sqlite:///{restored}")
    report = ReadinessService(recovered_engine, settings).check()
    assert report.status in ("READY", "READY_WITH_WARNINGS", "NOT_READY")
    recovered_engine.dispose()
    engine.dispose()


def test_ac08_recovery_required_on_integrity_failure(ws, tmp_path, monkeypatch):
    from iso_assistant.services import upgrade_service as upgrade_module

    engine = create_engine(f"sqlite:///{tmp_path / 'integrity.db'}")
    Base.metadata.create_all(bind=engine)
    BackupSetService().create(
        engine=engine,
        destination=ws.backups / "pre",
        offline_confirmed=True,
        upload_dir=ws.upload,
        export_dir=ws.export,
        user_context=ws.admin,
    )
    state = {"failed": False}
    real_apply = upgrade_module.apply_migrations

    def _apply(engine):
        result = real_apply(engine)
        state["failed"] = True
        return result

    monkeypatch.setattr(upgrade_module, "apply_migrations", _apply)
    monkeypatch.setattr(
        upgrade_module, "verify_integrity", lambda _e: {"ok": not state["failed"]}
    )
    report = UpgradeService(engine, settings).run(
        backup_verified=True, backup_set_dir=ws.backups / "pre"
    )
    assert report.status == UPGRADE_RECOVERY_REQUIRED, report.checks
    engine.dispose()


# ---------------------------------------------------------------------------
# Scenario 9 — Security and RBAC
# ---------------------------------------------------------------------------

def test_ac09_rbac_and_forged_context(ws):
    analyst = make_user_context(ws.session, "analyst", UserRole.ANALYST, ws.project.id)
    viewer = make_user_context(ws.session, "viewer", UserRole.AUDITOR, ws.project.id)

    with pytest.raises(DomainUnauthorizedActionError):
        require_admin_permission(analyst, ws.admin.role, db=ws.session)
    with pytest.raises(DomainUnauthorizedActionError):
        DataLifecycleService(ws.upload, ws.export, ws.quarantine).plan_deletion(
            ws.session, viewer, "document", "d1"
        )

    forged = UserContext(
        user_id="forged", role=UserRole.ADMINISTRATOR, session_id=None
    )
    with pytest.raises(DomainUnauthorizedActionError):
        require_admin_permission(forged, ws.admin.role, db=ws.session)

    other = Project(name="Other", organization_name="Org")
    ws.session.add(other)
    ws.session.flush()
    with pytest.raises(DomainUnauthorizedActionError):
        DataIntegrityService(ws.upload, ws.export).inventory(
            ws.session, ws.admin, other.id
        )


def test_ac09_revoked_membership_denied(ws):
    membership = (
        ws.session.query(ProjectMembership)
        .filter(ProjectMembership.user_id == "admin")
        .first()
    )
    membership.status = MembershipStatus.REVOKED.value
    ws.session.commit()
    with pytest.raises(UnauthorizedActionError):
        make_user_context(ws.session, "admin", UserRole.ADMINISTRATOR, ws.project.id)


# ---------------------------------------------------------------------------
# Scenario 10 — Single-host operational profile
# ---------------------------------------------------------------------------

def test_ac10_single_host_readiness_is_read_only(ws):
    before = get_schema_version(ws.engine)
    report = ReadinessService(ws.engine, settings).check()
    after = get_schema_version(ws.engine)
    assert before == after
    assert report.status in ("READY", "READY_WITH_WARNINGS")
    assert report.ok
```

## Upgrade unit tests
`C:/projects/backup/1511/AI-ISO27001/tests/unit/test_upgrade_service.py`

```text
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
    assert report.to_version == 1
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
```

## Database backup unit tests
`C:/projects/backup/1511/AI-ISO27001/tests/unit/test_database_backup_service.py`

```text
"""Focused tests for verified SQLite database snapshot directories."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from iso_assistant.services.database_backup_service import (
    ARTIFACT_NAME,
    DATABASE_SNAPSHOT_INVALID,
    DATABASE_SNAPSHOT_VERIFIED,
    FORMAT_VERSION,
    METADATA_NAME,
    SIDECAR_NAME,
    BackupIntegrityError,
    BackupPathError,
    BackupPublishError,
    DatabaseSnapshotService,
    DatabaseSnapshotVerificationResult,
    OfflineConfirmationRequiredError,
    UnsupportedDatabaseError,
)


def _source_engine(path: Path):
    from iso_assistant.db import models  # noqa: F401
    from iso_assistant.db.connection import Base

    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return engine


def _metadata_path(snapshot: Path) -> Path:
    return snapshot / METADATA_NAME


def _read_metadata(snapshot: Path) -> dict:
    return json.loads(_metadata_path(snapshot).read_text(encoding="utf-8"))


def _write_metadata(snapshot: Path, metadata: dict) -> None:
    raw = json.dumps(
        metadata, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    _metadata_path(snapshot).write_bytes(raw)
    (snapshot / SIDECAR_NAME).write_text(
        hashlib.sha256(raw).hexdigest() + "\n", encoding="ascii"
    )


def _refresh_metadata(snapshot: Path) -> None:
    artifact = snapshot / ARTIFACT_NAME
    connection = sqlite3.connect(artifact)
    try:
        integrity = [
            str(row[0]) for row in connection.execute("PRAGMA integrity_check")
        ]
    finally:
        connection.close()
    metadata = _read_metadata(snapshot)
    metadata["size_bytes"] = artifact.stat().st_size
    metadata["sha256"] = hashlib.sha256(artifact.read_bytes()).hexdigest()
    metadata["integrity_check"] = integrity
    _write_metadata(snapshot, metadata)


def _create_snapshot(tmp_path: Path, engine) -> tuple[Path, object]:
    destination = tmp_path / "snapshot"
    result = DatabaseSnapshotService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
    )
    return destination, result


def test_successful_complete_snapshot_publication(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    assert destination.is_dir()
    assert {entry.name for entry in destination.iterdir()} == {
        ARTIFACT_NAME,
        METADATA_NAME,
        SIDECAR_NAME,
    }
    assert result.status == DATABASE_SNAPSHOT_VERIFIED
    assert result.snapshot_name == "snapshot"
    assert result.integrity_check == ["ok"]
    metadata = _read_metadata(destination)
    assert metadata["format_version"] == FORMAT_VERSION
    assert metadata["status"] == DATABASE_SNAPSHOT_VERIFIED
    assert metadata["artifact_name"] == ARTIFACT_NAME
    with sqlite3.connect(source) as source_db:
        source_rows = source_db.execute("SELECT COUNT(*) FROM evidence").fetchall()
    with sqlite3.connect(destination / ARTIFACT_NAME) as snapshot_db:
        snapshot_rows = snapshot_db.execute("SELECT COUNT(*) FROM evidence").fetchall()
    assert source_rows == snapshot_rows == [(0,)]
    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_VERIFIED
    )


def test_snapshot_uses_wal_mode_and_verifies(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with engine.connect() as connection:
            assert (
                connection.execute(text("PRAGMA journal_mode")).scalar().lower()
                == "wal"
            )
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    assert _read_metadata(destination)["wal_mode"] == "wal"
    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_VERIFIED
    )


def test_open_source_connection_does_not_establish_quiescence(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    connection = engine.connect()
    try:
        assert connection.execute(text("SELECT 1")).scalar() == 1
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        connection.close()
        engine.dispose()

    assert result.status == DATABASE_SNAPSHOT_VERIFIED
    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_VERIFIED
    )


def test_memory_database_is_rejected(tmp_path):
    engine = create_engine("sqlite:///:memory:")
    try:
        with pytest.raises(UnsupportedDatabaseError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()


def test_same_source_and_destination_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with pytest.raises(BackupPathError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=source,
                offline_confirmed=True,
            )
    finally:
        engine.dispose()


def test_existing_destination_is_never_overwritten(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    destination = tmp_path / "snapshot"
    destination.mkdir()
    sentinel = destination / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=destination,
                offline_confirmed=True,
            )
    finally:
        engine.dispose()

    assert sentinel.read_text(encoding="utf-8") == "keep"
    assert not (destination / ARTIFACT_NAME).exists()


def test_offline_confirmation_is_required(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with pytest.raises(OfflineConfirmationRequiredError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=False,
            )
    finally:
        engine.dispose()


def test_checksum_and_integrity_are_verified(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_VERIFIED
    assert result.integrity_check == ["ok"]
    assert any(check.name == "artifact_checksum" for check in verification.checks)


def test_corrupted_artifact_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / ARTIFACT_NAME).write_bytes(b"not a sqlite database")

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_changed_artifact_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    with (destination / ARTIFACT_NAME).open("ab") as handle:
        handle.write(b"changed")

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "artifact_checksum" and check.status == "FAIL"
        for check in verification.checks
    )


def test_corrupted_metadata_sidecar_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    _metadata_path(destination).write_text(
        _metadata_path(destination).read_text(encoding="utf-8") + " ",
        encoding="utf-8",
    )

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "metadata_checksum" and check.status == "FAIL"
        for check in verification.checks
    )


def test_interrupted_creation_before_publication_leaves_no_snapshot(
    tmp_path, monkeypatch
):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_backup(artifact_path, _engine, *, overwrite=False):
        Path(artifact_path).write_bytes(b"partial")
        raise RuntimeError("synthetic interruption")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service.backup_sqlite_database",
        fail_backup,
    )
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()

    assert not (tmp_path / "snapshot").exists()
    assert not list(tmp_path.glob(".snapshot.part"))


def test_failure_during_publication_leaves_no_snapshot(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_rename(_source, _destination):
        raise OSError("synthetic rename failure")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service._rename_no_overwrite",
        fail_rename,
    )
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()

    assert not (tmp_path / "snapshot").exists()
    assert not list(tmp_path.glob(".snapshot.part"))


def test_unsupported_format_version_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["format_version"] = FORMAT_VERSION - 1
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_metadata_artifact_name_mismatch_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["artifact_name"] = "other.sqlite3"
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


@pytest.mark.parametrize(
    "artifact_name", ["../database.sqlite3", "nested/database.sqlite3"]
)
def test_unsafe_artifact_names_are_rejected(tmp_path, artifact_name):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["artifact_name"] = artifact_name
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_absolute_artifact_name_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["artifact_name"] = str(tmp_path / ARTIFACT_NAME)
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("database_type", "postgresql"),
        ("status", "completed"),
        ("offline_confirmed", False),
    ],
)
def test_invalid_database_type_status_or_offline_flag_is_rejected(
    tmp_path, field, value
):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata[field] = value
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_missing_checksum_sidecar_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / SIDECAR_NAME).unlink()

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "snapshot_components" and check.status == "FAIL"
        for check in verification.checks
    )


def test_invalid_sha256_metadata_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["sha256"] = "not-a-sha256"
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_invalid_integrity_metadata_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["integrity_check"] = ["failed"]
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_symbolic_link_artifact_is_rejected_where_supported(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    target = tmp_path / "target.sqlite3"
    target.write_bytes(b"target")
    artifact = destination / ARTIFACT_NAME
    artifact.unlink()
    try:
        os.symlink(target, artifact)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not supported on this platform")

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_verification_does_not_modify_snapshot(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    before = {path.name: path.read_bytes() for path in destination.iterdir()}

    DatabaseSnapshotService().verify(destination)

    after = {path.name: path.read_bytes() for path in destination.iterdir()}
    assert after == before


def test_malformed_metadata_returns_structured_invalid_result(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    raw = b"{"
    _metadata_path(destination).write_bytes(raw)
    (destination / SIDECAR_NAME).write_text(
        hashlib.sha256(raw).hexdigest() + "\n", encoding="ascii"
    )

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "metadata_supported" and check.status == "FAIL"
        for check in verification.checks
    )


def test_unexpected_extra_component_is_not_verified(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / "unexpected.txt").write_text("extra", encoding="utf-8")

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert "unexpected_components" in verification.warnings


def test_missing_component_is_not_verified(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / SIDECAR_NAME).unlink()

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert "missing_components" in verification.warnings


def test_public_result_and_logs_do_not_leak_paths_or_secrets(tmp_path, caplog):
    secret = "SYNTHETIC_DB_BACKUP_SECRET_DO_NOT_LOG"
    source_dir = tmp_path / secret
    source_dir.mkdir()
    source = source_dir / "source.sqlite3"
    engine = _source_engine(source)
    caplog.set_level(logging.INFO)
    try:
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    rendered = result.model_dump_json() + caplog.text + str(_read_metadata(destination))
    assert secret not in rendered
    assert str(source) not in rendered
    assert str(destination) not in rendered


def test_missing_parent_directory_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with pytest.raises(BackupPathError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "missing" / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()


def test_snapshot_does_not_call_init_db(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_init_db():
        raise AssertionError("snapshot creation must not initialize the database")

    monkeypatch.setattr("iso_assistant.db.connection.init_db", fail_init_db)
    try:
        _, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    assert result.status == DATABASE_SNAPSHOT_VERIFIED


@pytest.mark.parametrize(
    "statement",
    [
        "DROP TABLE projects",
        "ALTER TABLE projects DROP COLUMN name",
        "ALTER TABLE projects RENAME COLUMN id TO project_id",
        "ALTER TABLE audit_logs RENAME COLUMN project_id TO project_ref",
    ],
)
def test_snapshot_schema_mismatch_is_rejected(tmp_path, statement):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    connection = sqlite3.connect(destination / ARTIFACT_NAME)
    try:
        connection.execute(statement)
        connection.commit()
    finally:
        connection.close()
    _refresh_metadata(destination)

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "schema_matches_application" and check.status == "FAIL"
        for check in verification.checks
    )


def test_metadata_extra_field_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["unexpected_field"] = "value"
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("size_bytes", "1"),
        ("created_at", "not-a-date"),
        ("created_at", "2026-01-01T00:00:00"),
        ("offline_confirmed", 1),
    ],
)
def test_metadata_strict_types_are_rejected(tmp_path, field, value):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata[field] = value
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def _symlink_or_skip(target: Path, link: Path) -> None:
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not supported on this platform")


def test_symlink_metadata_is_rejected_without_reading_target(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    target = tmp_path / "metadata-target"
    secret = "SYNTHETIC_SYMLINK_SECRET"
    target.write_text(secret, encoding="utf-8")
    metadata_path = destination / METADATA_NAME
    metadata_path.unlink()
    _symlink_or_skip(target, metadata_path)

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert target.read_text(encoding="utf-8") == secret
    assert secret not in verification.model_dump_json()


def test_symlink_sidecar_is_rejected_without_reading_target(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    target = tmp_path / "sidecar-target"
    secret = "SYNTHETIC_SIDECAR_SECRET"
    target.write_text(secret, encoding="utf-8")
    sidecar_path = destination / SIDECAR_NAME
    sidecar_path.unlink()
    _symlink_or_skip(target, sidecar_path)

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert target.read_text(encoding="utf-8") == secret


def test_symlink_snapshot_directory_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    real = tmp_path / "real-snapshot"
    destination.rename(real)
    _symlink_or_skip(real, destination)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_directory_instead_of_component_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    sidecar_path = destination / SIDECAR_NAME
    sidecar_path.unlink()
    sidecar_path.mkdir()

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_temp_directory_creation_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_mkdtemp(*_args, **_kwargs):
        raise OSError("synthetic mkdtemp failure")

    monkeypatch.setattr("tempfile.mkdtemp", fail_mkdtemp)
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_checkpoint_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_finalize(_path):
        raise BackupIntegrityError("synthetic checkpoint failure")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service._finalize_snapshot_file",
        fail_finalize,
    )
    try:
        with pytest.raises(BackupIntegrityError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_metadata_write_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_write(_path, _data):
        raise BackupPublishError("synthetic metadata write failure")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service._write_bytes_fsync",
        fail_write,
    )
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_post_publication_verification_failure_removes_new_snapshot(
    tmp_path, monkeypatch
):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    original_verify = DatabaseSnapshotService.verify
    calls = {"count": 0}

    def verify(self, path):
        calls["count"] += 1
        if calls["count"] == 2:
            return DatabaseSnapshotVerificationResult(
                backup_artifact_id=None,
                status=DATABASE_SNAPSHOT_INVALID,
            )
        return original_verify(self, path)

    monkeypatch.setattr(DatabaseSnapshotService, "verify", verify)
    try:
        with pytest.raises(BackupIntegrityError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_verification_does_not_call_init_db_or_create_schema(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    def fail_init_db():
        raise AssertionError("verification must not initialize the database")

    monkeypatch.setattr("iso_assistant.db.connection.init_db", fail_init_db)
    before = {path.name: path.read_bytes() for path in destination.iterdir()}

    verification = DatabaseSnapshotService().verify(destination)

    after = {path.name: path.read_bytes() for path in destination.iterdir()}
    assert verification.status == DATABASE_SNAPSHOT_VERIFIED
    assert after == before
```

## Backup CLI unit tests
`C:/projects/backup/1511/AI-ISO27001/tests/unit/test_backup_cli.py`

```text
"""Unit tests for the administrative backup/restore CLI adapter."""

from __future__ import annotations

import argparse

import pytest

from iso_assistant import backup_cli
from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="s")
_ANALYST = UserContext(user_id="u", role=UserRole.ANALYST, session_id="s")


def _args(**overrides) -> argparse.Namespace:
    values = {
        "destination": "dest",
        "upload_dir": None,
        "export_dir": None,
        "offline_confirmed": False,
        "backup_set": "bs",
        "database_target": "db",
        "upload_target": "up",
        "export_target": "ex",
        "staging_parent": "st",
        "operator_confirmed": False,
        "backup_set_id": "set-1",
        "staged_restore_path": "staged",
        "safety_backup_parent": "sf",
        "journal_path": "j",
        "correlation_id": None,
        "maintenance_confirmed": False,
        "confirmation": "RESTORE set-1",
        "operation_id": "op",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def test_create_requires_offline_confirmation():
    with pytest.raises(backup_cli.BackupCLIError) as exc:
        backup_cli.create_backup(None, _ADMIN, _args())
    assert exc.value.exit_code == 1


def test_stage_requires_operator_confirmation():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.stage_restore(None, _ADMIN, _args())


def test_activate_requires_maintenance_confirmation():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.activate_restore(None, _ADMIN, _args(confirmation="RESTORE set-1"))


def test_activate_requires_exact_confirmation():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.activate_restore(
            None,
            _ADMIN,
            _args(maintenance_confirmed=True, confirmation="RESTORE wrong"),
        )


def test_non_admin_is_rejected():
    with pytest.raises(backup_cli.BackupCLIError):
        backup_cli.verify_backup(None, _ANALYST, _args())


def test_verify_returns_nonzero_when_not_verified(monkeypatch, capsys):
    class Result:
        status = "backup_set_invalid"
        checks: tuple = ()
        warnings = ("w",)

    class Service:
        def verify(self, _path, user_context=None):
            return Result()

    monkeypatch.setattr(backup_cli, "BackupSetVerificationService", lambda: Service())
    code = backup_cli.verify_backup(None, _ADMIN, _args())
    assert code == 1
    assert "backup_set_invalid" in capsys.readouterr().out


def test_create_prints_no_secret(capsys, monkeypatch):
    class Result:
        backup_set_id = "set-1"
        status = "backup_set_verified"
        file_count = 1
        total_size_bytes = 10
        checks = ("ok",)
        warnings: tuple = ()

    class Service:
        def create(self, **_kwargs):
            return Result()

    monkeypatch.setattr(backup_cli, "BackupSetService", lambda: Service())
    monkeypatch.setattr(backup_cli, "_engine", lambda: object())
    code = backup_cli.create_backup(None, _ADMIN, _args(offline_confirmed=True))
    out = capsys.readouterr().out
    assert code == 0
    assert "set-1" in out
    assert "password" not in out.lower()


def test_inspect_is_read_only_and_returns_zero(monkeypatch, capsys):
    class Inspection:
        state = "incomplete_activation"
        journal_status = "ok"
        last_event = "activation_started"
        completed_renames = 0
        unresolved_renames = ()
        next_safe_step = "investigate"

    monkeypatch.setattr(backup_cli, "inspect_recovery", lambda *a, **k: Inspection())
    code = backup_cli.inspect_restore(None, _ADMIN, _args())
    assert code == 0
    assert "incomplete_activation" in capsys.readouterr().out


def test_parser_exposes_backup_and_restore():
    from iso_assistant.cli import build_parser

    parser = build_parser()
    args = parser.parse_args(
        ["backup", "create", "--destination", "d", "--offline-confirmed"]
    )
    assert args.func is not None
    args2 = parser.parse_args(
        [
            "restore",
            "inspect",
            "--journal-path",
            "j",
            "--operation-id",
            "o",
            "--backup-set-id",
            "b",
            "--staging-parent",
            "s",
            "--safety-backup-parent",
            "f",
        ]
    )
    assert args2.func is not None
```

## Backup CLI integration tests
`C:/projects/backup/1511/AI-ISO27001/tests/integration/test_backup_cli.py`

```text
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
```
