# TASK 7.8.5 — Source Appendix

Complete contents of all source and test files created or modified by this patch.

## 1. `src/iso_assistant/security/audit_logger.py` (modified)

```python
"""Audit logging and change history module.

Provides non-repudiation and traceability for all ISO 27001 compliance activities:
- Document uploads and removals
- AI draft assessments and model metadata
- Human auditor reviews, overrides, approvals, and rejections
- Risk rating modifications and treatment changes
- Statement of Applicability inclusion/exclusion adjustments

Transaction ownership: ``log_action`` only adds the ``AuditLog`` row to the
caller's current transaction. It never commits. The service layer owns the
transaction boundary and must commit the business change and its audit record
atomically. This guarantees that an audit failure rolls back the business change
and that no audit row is committed independently of the change it describes.
"""

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.domain_config import UserContext, require_trusted_context


class AuditLogger:
    """Manages creation and retrieval of compliance change history records."""

    @staticmethod
    def log_action(
        db: Session,
        project_id: str,
        action: AuditAction,
        entity_type: str,
        entity_id: str,
        performed_by: str,
        previous_state: dict[str, Any] | None = None,
        new_state: dict[str, Any] | None = None,
        comment: str | None = None,
    ) -> None:
        """Adds a verifiable event to the current transaction.

        The caller is responsible for committing. This method deliberately does
        NOT call ``db.commit()`` so that the audit row shares the fate of the
        business change.
        """
        from iso_assistant.db.models import AuditLog

        if not isinstance(action, AuditAction):
            raise TypeError(f"Invalid audit action: {action!r}")
        if not isinstance(project_id, str) or not project_id:
            raise ValueError("project_id must be a non-empty string.")
        if not isinstance(performed_by, str) or not performed_by.strip():
            raise ValueError("performed_by must be a non-empty string.")

        record = AuditLog(
            project_id=project_id,
            action=action.value,
            entity_type=entity_type,
            entity_id=entity_id,
            performed_by=performed_by,
            # Preserve an explicitly supplied empty snapshot: ``{}`` means
            # the entity state was observed and contained no fields, whereas
            # ``None`` means that no snapshot was supplied.
            previous_state=(
                json.dumps(previous_state) if previous_state is not None else None
            ),
            new_state=json.dumps(new_state) if new_state is not None else None,
            comment=comment,
            timestamp=datetime.now(UTC),
        )
        db.add(record)

    @staticmethod
    def get_entity_history(
        db: Session,
        entity_type: str,
        entity_id: str,
        project_id: str,
        user_context: UserContext | None = None,
    ) -> list[Any]:
        """Retrieves chronological history of changes for a specific entity.

        Access is authorized against ``project_id`` and the query is scoped to
        that project so that entity IDs from another project cannot be read.
        """
        from iso_assistant.db.models import AuditLog

        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.VIEW_PROJECT)
        user_context.require_project_access(project_id)

        # Make rows added in the current transaction visible to this read.
        db.flush()

        return (
            db.query(AuditLog)
            .filter(
                AuditLog.project_id == project_id,
                AuditLog.entity_type == entity_type,
                AuditLog.entity_id == entity_id,
            )
            .order_by(AuditLog.timestamp.desc())
            .all()
        )
```

## 2. `tests/unit/test_audit_logger_traceability.py` (created)

```python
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
```
