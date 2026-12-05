"""Shared authorization, membership, evidence and audit helpers for Milestone 7.9."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.constants import Permission
from iso_assistant.db.models import (
    AssessmentSnapshot, ControlEvidenceLink, Document, LocalUser, PassageEvidence,
    ProjectMembership,
)
from iso_assistant.domain_config import DomainValidationError, UserContext, require_trusted_context
from iso_assistant.security.audit_logger import AuditLogger


def now_utc() -> datetime:
    return datetime.now(UTC)


def authorize(db: Session, context: UserContext, project_id: str, permission: Permission) -> UserContext:
    trusted = require_trusted_context(context, db=db)
    trusted.require_permission(permission)
    trusted.require_project_access(project_id)
    return trusted


def require_member(db: Session, project_id: str, user_id: str | None, label: str = "User") -> None:
    if not user_id:
        raise DomainValidationError(f"{label} is required.")
    member = (
        db.query(ProjectMembership.id)
        .join(LocalUser, LocalUser.id == ProjectMembership.user_id)
        .filter(ProjectMembership.project_id == project_id,
                ProjectMembership.user_id == user_id,
                ProjectMembership.status == "ACTIVE",
                LocalUser.is_active.is_(True))
        .first()
    )
    if member is None:
        raise DomainValidationError(f"{label} must be an active member of this project.")


def audit(db: Session, project_id: str, action: Any, entity_type: str, entity_id: str,
          actor: str, *, comment: str = "", previous: dict | None = None,
          current: dict | None = None) -> None:
    AuditLogger.log_action(db, project_id, action, entity_type, entity_id, actor,
                           previous_state=previous, new_state=current, comment=comment)


def validate_evidence_ref(db: Session, project_id: str, source_type: str, source_id: str) -> None:
    models = {
        "DOCUMENT": (Document, Document.id),
        "PASSAGE_EVIDENCE": (PassageEvidence, PassageEvidence.id),
        "ASSESSMENT_SNAPSHOT": (AssessmentSnapshot, AssessmentSnapshot.id),
        "CONTROL_EVIDENCE": (ControlEvidenceLink, ControlEvidenceLink.id),
    }
    if source_type not in models:
        raise DomainValidationError("Unsupported evidence source type.")
    model, id_column = models[source_type]
    row = db.query(model).filter(id_column == source_id, model.project_id == project_id).first()
    if row is None:
        raise DomainValidationError("Evidence source was not found in this project.")


def add_evidence(db: Session, project_id: str, entity_type: str, entity_id: str,
                 evidence_refs: list[dict[str, str]] | tuple[dict[str, str], ...], actor: str,
                 link_model: type) -> None:
    seen: set[tuple[str, str]] = set()
    for ref in evidence_refs:
        if not isinstance(ref, dict):
            raise DomainValidationError("Evidence references must be objects with type and id.")
        source_type = str(ref.get("type", "")).upper()
        source_id = str(ref.get("id", "")).strip()
        if not source_id:
            raise DomainValidationError("Evidence source ID is required.")
        key = (source_type, source_id)
        if key in seen:
            continue
        seen.add(key)
        validate_evidence_ref(db, project_id, source_type, source_id)
        db.add(link_model(project_id=project_id, entity_type=entity_type, entity_id=entity_id,
                          source_type=source_type, source_id=source_id,
                          purpose=str(ref.get("purpose", "")).strip(), created_by=actor))


def evidence_for(db: Session, project_id: str, entity_type: str, entity_id: str) -> list[dict[str, str]]:
    from iso_assistant.db.models import ISMSGovernanceEvidenceLink
    rows = db.query(ISMSGovernanceEvidenceLink).filter_by(
        project_id=project_id, entity_type=entity_type, entity_id=entity_id
    ).order_by(ISMSGovernanceEvidenceLink.created_at.asc()).all()
    return [{"type": row.source_type, "id": row.source_id, "purpose": row.purpose} for row in rows]
