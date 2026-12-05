"""Traceability contract tests for the append-only audit logger.

TASK 7.8.5: an explicit empty state snapshot must remain distinguishable from
an omitted snapshot, and audit rows must participate in the caller's transaction.
"""

import json
import uuid

from iso_assistant.constants import AuditAction
from iso_assistant.db.models import AuditLog, Project
from iso_assistant.security.audit_logger import AuditLogger


def _project(db) -> Project:
    project = Project(
        id=str(uuid.uuid4()),
        name="Audit traceability test",
        organization_name="Test organization",
        scope_description="Audit logger transaction contract",
    )
    db.add(project)
    db.flush()
    return project


def _log_project_created(db, project: Project, *, previous_state=None, new_state=None):
    AuditLogger.log_action(
        db=db,
        project_id=project.id,
        action=AuditAction.PROJECT_CREATED,
        entity_type="Project",
        entity_id=project.id,
        performed_by="test-actor",
        previous_state=previous_state,
        new_state=new_state,
    )


def test_explicit_empty_state_snapshots_are_preserved(in_memory_db):
    project = _project(in_memory_db)

    _log_project_created(
        in_memory_db,
        project,
        previous_state={},
        new_state={},
    )
    in_memory_db.flush()

    record = (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.entity_type == "Project", AuditLog.entity_id == project.id)
        .one()
    )

    assert record.previous_state == "{}"
    assert record.new_state == "{}"
    assert json.loads(record.previous_state) == {}
    assert json.loads(record.new_state) == {}


def test_omitted_state_snapshots_remain_null(in_memory_db):
    project = _project(in_memory_db)

    _log_project_created(in_memory_db, project)
    in_memory_db.flush()

    record = (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.entity_type == "Project", AuditLog.entity_id == project.id)
        .one()
    )

    assert record.previous_state is None
    assert record.new_state is None


def test_audit_record_shares_callers_commit_and_rollback(in_memory_db):
    project = _project(in_memory_db)
    _log_project_created(
        in_memory_db,
        project,
        new_state={"name": project.name},
    )
    in_memory_db.flush()

    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.entity_id == project.id)
        .count()
        == 1
    )

    # AuditLogger must not commit. Rolling back the caller's unit of work
    # removes both the business row and its audit evidence.
    in_memory_db.rollback()

    assert (
        in_memory_db.query(Project).filter(Project.id == project.id).count() == 0
    )
    assert (
        in_memory_db.query(AuditLog).filter(AuditLog.entity_id == project.id).count()
        == 0
    )


def test_audit_record_persists_with_callers_business_commit(in_memory_db):
    project = _project(in_memory_db)
    _log_project_created(
        in_memory_db,
        project,
        new_state={"name": project.name},
    )
    in_memory_db.commit()
    in_memory_db.expire_all()

    persisted_project = (
        in_memory_db.query(Project).filter(Project.id == project.id).one()
    )
    persisted_audit = (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.entity_id == project.id)
        .one()
    )

    assert persisted_project.name == "Audit traceability test"
    assert persisted_audit.action == AuditAction.PROJECT_CREATED.value
    assert json.loads(persisted_audit.new_state) == {
        "name": "Audit traceability test"
    }
