"""Regression tests for TASK 05.5 database integrity, schema evolution safety,
audit durability diagnostics, and SQLite backup/restore helpers."""

import sqlite3

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.connection import (
    Base,
    backup_sqlite_database,
    get_audit_logs_fk_ondelete,
    get_database_diagnostics,
    restore_sqlite_database_backup,
)
from iso_assistant.db.models import AuditLog, GapAssessment, ISOControl, Project, RiskItem
from iso_assistant.db.repository import GapAssessmentRepository, ProjectRepository, RiskRepository
from iso_assistant.domain_config import DomainValidationError, UserContext
from iso_assistant.security.audit_logger import AuditLogger
from tests.conftest import make_user_context


def _admin_ctx(db, project_id: str) -> UserContext:
    return make_user_context(db, "admin-user", UserRole.ADMINISTRATOR, project_id)


class TestDatabaseDiagnostics:
    def test_diagnostics_report_integrity_and_audit_fk_for_current_schema(self):
        eng = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(eng)

        report = get_database_diagnostics(eng)

        assert report["dialect"] == "sqlite"
        assert report["integrity_check"] == ["ok"]
        assert report["foreign_key_check"] == []
        assert report["foreign_keys_enabled"] in (1, "1")
        assert report["busy_timeout_ms"] == 5000
        assert "audit_logs" in report["tables"]
        # ORM declares RESTRICT for audit history durability.
        assert report["audit_logs_project_fk_ondelete"] == "RESTRICT"
        assert not any("CASCADE" in issue for issue in report["issues"])
        assert "sqlite_integrity_check_failed" not in report["issues"]

    def test_detects_legacy_audit_logs_cascade_fk(self, tmp_path):
        db_path = tmp_path / "legacy.db"
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute(
                "CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, organization_name TEXT NOT NULL, "
                "scope_description TEXT, created_at DATETIME, updated_at DATETIME)"
            )
            conn.execute(
                "CREATE TABLE audit_logs (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, "
                "action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, performed_by TEXT NOT NULL, "
                "previous_state TEXT, new_state TEXT, comment TEXT, timestamp DATETIME)"
            )
            conn.commit()
        finally:
            conn.close()

        eng = create_engine(f"sqlite:///{db_path}")
        try:
            assert get_audit_logs_fk_ondelete(eng) == "CASCADE"
            report = get_database_diagnostics(eng)
            assert report["audit_logs_project_fk_ondelete"] == "CASCADE"
            assert any("ON DELETE CASCADE" in issue for issue in report["issues"])
        finally:
            eng.dispose()


class TestProjectDeletionAuditDurability:
    def test_delete_project_refuses_when_legacy_audit_fk_is_cascade(self, tmp_path):
        db_path = tmp_path / "legacy_delete.db"
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute(
                "CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, organization_name TEXT NOT NULL, "
                "scope_description TEXT, created_at DATETIME, updated_at DATETIME)"
            )
            conn.execute(
                "CREATE TABLE audit_logs (id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, "
                "action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, performed_by TEXT NOT NULL, "
                "previous_state TEXT, new_state TEXT, comment TEXT, timestamp DATETIME)"
            )
            conn.execute(
                "INSERT INTO projects (id, name, organization_name) VALUES ('p1', 'Legacy', 'Org')"
            )
            conn.commit()
        finally:
            conn.close()

        eng = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        db = Session()
        try:
            with pytest.raises(DomainValidationError, match="audit history durability|ON DELETE CASCADE|legacy audit_logs"):
                ProjectRepository.delete_project(db, "p1", user_context=_admin_ctx(db, "p1"))

            # No destructive repair/deletion performed.
            db.rollback()
            remaining = db.execute(text("SELECT COUNT(*) FROM projects WHERE id='p1'")).scalar_one()
            assert remaining == 1
        finally:
            db.close()
            eng.dispose()


class TestRepositoryTransactionOwnership:
    def test_save_risk_defaults_to_flush_without_commit(self):
        eng = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(eng)
        Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        db = Session()
        try:
            project = Project(name="P", organization_name="O")
            db.add(project)
            db.commit()
            db.refresh(project)

            risk = RiskItem(
                project_id=project.id,
                risk_title="R",
                asset_or_process="A",
                threat="T",
                vulnerability="V",
                impacted_cia="C",
                inherent_likelihood=1,
                inherent_impact=1,
                inherent_risk_score=1,
                inherent_risk_level="Low",
                treatment_strategy="Mitigate",
            )
            saved = RiskRepository.save_risk(db, risk)
            assert saved.id is not None

            db.rollback()
            count = db.query(RiskItem).filter(RiskItem.project_id == project.id).count()
            assert count == 0
        finally:
            db.close()
            eng.dispose()

    def test_upsert_ai_assessment_defaults_to_flush_without_commit(self):
        eng = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(eng)
        Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        db = Session()
        try:
            project = Project(name="P", organization_name="O")
            db.add(project)
            db.flush()
            control = ISOControl(id="A.5.1", category="Annex A", theme="T", title="Control")
            db.add(control)
            db.commit()

            assessment = GapAssessment(project_id=project.id, control_id="A.5.1", ai_status="Compliant")
            saved = GapAssessmentRepository.upsert_ai_assessment(db, assessment)
            assert saved.id is not None

            db.rollback()
            count = db.query(GapAssessment).filter(GapAssessment.project_id == project.id).count()
            assert count == 0
        finally:
            db.close()
            eng.dispose()


class TestSQLiteBackupRestore:
    def test_backup_and_restore_preserve_data_and_audit_records(self, tmp_path):
        src_path = tmp_path / "source.db"
        eng = create_engine(f"sqlite:///{src_path}")
        Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        db = Session()
        try:
            Base.metadata.create_all(eng)
            project = Project(name="P", organization_name="O")
            db.add(project)
            db.commit()
            db.refresh(project)

            AuditLogger.log_action(
                db=db,
                project_id=project.id,
                action=AuditAction.DOCUMENT_UPLOAD,
                entity_type="Project",
                entity_id=project.id,
                performed_by="admin-user",
                new_state={"name": project.name},
            )
            db.commit()

            project_count = db.query(Project).count()
            audit_count = db.query(AuditLog).count()
            assert project_count == 1
            assert audit_count == 1
        finally:
            db.close()
            eng.dispose()

        backup_path = tmp_path / "backup.db"
        created = backup_sqlite_database(backup_path, create_engine(f"sqlite:///{src_path}"))
        assert created == backup_path.resolve()
        assert backup_path.exists()

        restored_path = tmp_path / "restored.db"
        restore_sqlite_database_backup(backup_path, restored_path)
        assert restored_path.exists()

        eng2 = create_engine(f"sqlite:///{restored_path}")
        Session2 = sessionmaker(bind=eng2, autoflush=False, autocommit=False)
        db2 = Session2()
        try:
            assert db2.query(Project).count() == 1
            assert db2.query(AuditLog).count() == 1
            report = get_database_diagnostics(eng2)
            assert report["integrity_check"] == ["ok"]
        finally:
            db2.close()
            eng2.dispose()

    def test_backup_rejects_same_path_memory_and_existing_destination(self, tmp_path):
        mem = create_engine("sqlite:///:memory:")
        with pytest.raises(ValueError):
            backup_sqlite_database(tmp_path / "x.db", mem)

        src = tmp_path / "db.db"
        eng = create_engine(f"sqlite:///{src}")
        Base.metadata.create_all(eng)
        eng.dispose()

        with pytest.raises(ValueError):
            backup_sqlite_database(src, create_engine(f"sqlite:///{src}"))

        dest = tmp_path / "b.db"
        backup_sqlite_database(dest, create_engine(f"sqlite:///{src}"))
        with pytest.raises(FileExistsError):
            backup_sqlite_database(dest, create_engine(f"sqlite:///{src}"))

    def test_restore_validates_inputs(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            restore_sqlite_database_backup(tmp_path / "missing.db", tmp_path / "out.db")

        src = tmp_path / "db.db"
        src.write_bytes(b"x")
        dest = tmp_path / "out.db"
        dest.write_bytes(b"y")
        with pytest.raises(FileExistsError):
            restore_sqlite_database_backup(src, dest)
        with pytest.raises(ValueError):
            restore_sqlite_database_backup(src, src)

        # overwrite=True must not bypass same-path safety
        src2 = tmp_path / "db2.db"
        src2.write_bytes(b"x")
        with pytest.raises(ValueError):
            restore_sqlite_database_backup(src2, src2, overwrite=True)
