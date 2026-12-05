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