"""ProjectService tests (TASK 7.7.2).

Covers creation, RBAC, validation, duplicate handling, membership grant, audit and
the caller-owned transaction contract (no commit).
"""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from iso_assistant.constants import AuditAction, MembershipStatus, UserRole
from iso_assistant.db.models import AuditLog, Project, ProjectMembership
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.project_service import ProjectService
from tests.conftest import make_user_context


def _ctx(db, project_id, user_id="u-admin", role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def test_create_project_grants_membership_and_audits(in_memory_db, sample_project):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    view = ProjectService.create_project(
        db, admin, name="Acme", organization_name="Acme Inc", scope_description="Scope"
    )
    assert view.name == "Acme"
    membership = (
        db.query(ProjectMembership)
        .filter(
            ProjectMembership.project_id == view.id,
            ProjectMembership.user_id == "u-admin",
        )
        .one()
    )
    assert membership.status == MembershipStatus.ACTIVE.value
    actions = {
        row.action
        for row in db.query(AuditLog)
        .filter(AuditLog.entity_id == view.id)
        .all()
    }
    assert AuditAction.PROJECT_CREATED.value in actions
    assert db.query(Project).filter(Project.id == view.id).one().name == "Acme"


def test_create_project_requires_admin(in_memory_db, sample_project):
    db = in_memory_db
    analyst = _ctx(db, sample_project.id, user_id="u-analyst", role=UserRole.ANALYST)
    with pytest.raises(UnauthorizedActionError):
        ProjectService.create_project(
            db, analyst, name="X", organization_name="Y"
        )


@pytest.mark.parametrize(
    "name,org",
    [
        ("", "Org"),
        ("Name", ""),
        ("   ", "Org"),
        ("N" * 129, "Org"),
        ("Name", "O" * 129),
    ],
)
def test_create_project_validation(in_memory_db, sample_project, name, org):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    with pytest.raises(DomainValidationError):
        ProjectService.create_project(db, admin, name=name, organization_name=org)


def test_create_project_rejects_duplicate(in_memory_db, sample_project):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    ProjectService.create_project(db, admin, name="Dup", organization_name="Org")
    with pytest.raises(DomainValidationError, match="already exists"):
        ProjectService.create_project(db, admin, name="Dup", organization_name="Org")


def test_db_level_duplicate_is_translated_and_chained(
    in_memory_db, sample_project, monkeypatch
):
    """The race path (pre-check misses) must chain the original IntegrityError."""
    from sqlalchemy.orm import Session

    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    real_flush = Session.flush

    def dup_flush(self, *args, **kwargs):
        if any(isinstance(obj, Project) for obj in self.new):
            raise IntegrityError(
                "UNIQUE constraint failed: projects.name, projects.organization_name",
                None,
                Exception("unique"),
            )
        return real_flush(self, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", dup_flush)
    with pytest.raises(DomainValidationError, match="already exists") as exc_info:
        ProjectService.create_project(
            db, admin, name="Race", organization_name="Org"
        )
    assert isinstance(exc_info.value.__cause__, IntegrityError)


def test_create_project_rejects_when_duplicates_already_exist(in_memory_db, sample_project):
    """Database-level uniqueness rejects duplicate (name, organization) rows."""
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    db.add(Project(name="Dup", organization_name="Org"))
    db.commit()
    db.add(Project(name="Dup", organization_name="Org"))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
    with pytest.raises(DomainValidationError):
        ProjectService.create_project(db, admin, name="Dup", organization_name="Org")


def test_create_project_does_not_commit(in_memory_db, sample_project, monkeypatch):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)

    def _boom(*_a, **_k):
        raise AssertionError("ProjectService must not commit")

    monkeypatch.setattr(db, "commit", _boom)
    view = ProjectService.create_project(db, admin, name="NoCommit", organization_name="Org")
    assert db.query(Project).filter(Project.id == view.id).one().id == view.id


def test_create_project_rolls_back_on_audit_failure(
    in_memory_db, sample_project, monkeypatch
):
    """If the audit write fails, the caller rollback leaves no partial project."""
    from iso_assistant.security.audit_logger import AuditLogger

    db = in_memory_db
    admin = _ctx(db, sample_project.id)

    def _boom(*_a, **_k):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(AuditLogger, "log_action", staticmethod(_boom))
    with pytest.raises(RuntimeError):
        ProjectService.create_project(
            db, admin, name="Rollback", organization_name="Org"
        )
    db.rollback()
    assert db.query(Project).filter(Project.name == "Rollback").count() == 0


def test_membership_fk_violation_is_not_reported_as_duplicate(
    in_memory_db, sample_project, monkeypatch
):
    """A membership foreign-key failure must not be misclassified."""
    from sqlalchemy.orm import Session

    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    real_flush = Session.flush

    def fk_flush(self, *args, **kwargs):
        if any(isinstance(obj, ProjectMembership) for obj in self.new):
            raise IntegrityError(
                "FOREIGN KEY constraint failed", None, Exception("fk")
            )
        return real_flush(self, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", fk_flush)
    with pytest.raises(IntegrityError) as exc_info:
        ProjectService.create_project(
            db, admin, name="FKProject", organization_name="Org"
        )
    assert not isinstance(exc_info.value, DomainValidationError)
    db.rollback()
    assert db.query(Project).filter(Project.name == "FKProject").count() == 0


def test_audit_integrity_failure_is_not_reported_as_duplicate(
    in_memory_db, sample_project, monkeypatch
):
    """An audit-table integrity failure must propagate unchanged."""
    from iso_assistant.security.audit_logger import AuditLogger

    db = in_memory_db
    admin = _ctx(db, sample_project.id)

    def audit_integrity(*_a, **_k):
        raise IntegrityError(
            "CHECK constraint failed: audit_logs", None, Exception("check")
        )

    monkeypatch.setattr(AuditLogger, "log_action", staticmethod(audit_integrity))
    with pytest.raises(IntegrityError) as exc_info:
        ProjectService.create_project(
            db, admin, name="AuditFail", organization_name="Org"
        )
    assert not isinstance(exc_info.value, DomainValidationError)
    db.rollback()
    assert db.query(Project).filter(Project.name == "AuditFail").count() == 0


def test_create_project_does_not_own_transaction(in_memory_db, sample_project, monkeypatch):
    """The service must not commit or roll back; the caller owns the transaction."""
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    calls: list[str] = []
    monkeypatch.setattr(db, "commit", lambda *a, **k: calls.append("commit"))
    monkeypatch.setattr(db, "rollback", lambda *a, **k: calls.append("rollback"))

    ProjectService.create_project(
        db, admin, name="Lifecycle", organization_name="Org"
    )
    assert calls == []


def test_failed_transaction_recovers_after_caller_rollback(
    in_memory_db, sample_project, monkeypatch
):
    """After a failed create and caller rollback, later operations succeed."""
    from iso_assistant.security.audit_logger import AuditLogger

    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    db.commit()

    def audit_integrity(*_a, **_k):
        raise IntegrityError("CHECK constraint failed", None, Exception("check"))

    monkeypatch.setattr(AuditLogger, "log_action", staticmethod(audit_integrity))
    with pytest.raises(IntegrityError):
        ProjectService.create_project(
            db, admin, name="Recover", organization_name="Org"
        )
    db.rollback()
    monkeypatch.undo()

    view = ProjectService.create_project(
        db, admin, name="Recovered", organization_name="Org"
    )
    assert db.query(Project).filter(Project.id == view.id).one().name == "Recovered"