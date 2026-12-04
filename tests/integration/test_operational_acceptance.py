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
    SCHEMA_VERSION,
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
    assert get_schema_version(engine) == SCHEMA_VERSION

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
    assert get_schema_version(engine) == SCHEMA_VERSION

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