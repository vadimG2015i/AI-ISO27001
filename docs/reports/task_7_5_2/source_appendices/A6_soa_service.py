"""Statement of Applicability lifecycle service.

The service owns the versioned SoA workflow while reusing the existing
``StatementOfApplicabilityItem`` table as the current projected state. Approved
versions are immutable history; drafts are the only mutable versions.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    AuditAction,
    Permission,
    SoAWorkflowStatus,
)
from iso_assistant.db.models import (
    AssessmentSnapshot,
    ISOControl,
    PassageEvidence,
    Project,
    Risk,
    RiskTreatment,
    SoAVersion,
    SoAVersionItem,
    StatementOfApplicabilityItem,
)
from iso_assistant.domain_config import (
    DomainValidationError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.security.audit_logger import AuditLogger

MIN_JUSTIFICATION_LENGTH = 10
DEFAULT_CATALOG_VERSION = "ISO/IEC 27001:2022"


class SoAItemView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    control_id: str
    control_title: str | None
    control_description: str | None
    is_applicable: bool
    justification: str
    implementation_status: str
    responsible_role: str | None
    target_date: str | None
    risk_ids: list[str]
    treatment_ids: list[str]
    evidence_ids: list[str]
    assessment_snapshot_id: str | None
    review_status: str
    updated_by: str
    updated_at: datetime
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    operational_implementation_id: str | None = None
    control_owner_id: str | None = None
    operational_status: str | None = None
    effectiveness_result: str | None = None
    implementation_overdue: bool = False
    implementation_next_review_at: datetime | None = None
    implementation_fingerprint: str | None = None


class SoAVersionView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    soa_version_id: str
    project_id: str
    version_number: int
    catalog_version: str
    workflow_status: str
    fingerprint: str
    created_by: str
    created_at: datetime
    submitted_by: str | None
    submitted_at: datetime | None
    approved_by: str | None
    approved_at: datetime | None
    approval_rationale: str | None
    supersedes_version_id: str | None
    items: list[SoAItemView]


class StatementOfApplicabilityService:
    """Manage SoA drafts, review, approval, history and control decisions."""

    @staticmethod
    def _trusted(
        db: Session,
        user_context: UserContext | None,
        permission: Permission,
        project_id: str | None = None,
    ) -> UserContext:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(permission)
        if project_id is not None:
            trusted.require_project_access(project_id)
        return trusted

    @staticmethod
    def _project(db: Session, project_id: str) -> Project:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project is None:
            raise DomainValidationError(f"Project '{project_id}' does not exist.")
        return project

    @staticmethod
    def _controls(db: Session) -> list[ISOControl]:
        return (
            db.query(ISOControl)
            .filter(ISOControl.is_active.is_(True))
            .order_by(ISOControl.id.asc())
            .all()
        )

    @staticmethod
    def _refs(value: str | None) -> list[str]:
        if not value:
            return []
        try:
            data = json.loads(value)
        except (TypeError, ValueError):
            return []
        return [str(item) for item in data] if isinstance(data, list) else []

    @staticmethod
    def _next_version(db: Session, project_id: str) -> int:
        rows = (
            db.query(SoAVersion.version_number)
            .filter(SoAVersion.project_id == project_id)
            .all()
        )
        return max((int(row[0]) for row in rows), default=0) + 1

    @staticmethod
    def _fingerprint(
        project_id: str,
        catalog_version: str,
        items: list[SoAVersionItem],
    ) -> str:
        payload = {
            "project_id": project_id,
            "catalog_version": catalog_version,
            "items": sorted(
                [
                    {
                        "control_id": item.control_id,
                        "is_applicable": item.is_applicable,
                        "justification": item.justification,
                        "implementation_status": item.implementation_status,
                        "responsible_role": item.responsible_role,
                        "target_date": item.target_date,
                        "risk_ids": sorted(StatementOfApplicabilityService._refs(item.risk_ids_json)),
                        "treatment_ids": sorted(
                            StatementOfApplicabilityService._refs(
                                item.treatment_ids_json
                            )
                        ),
                        "evidence_ids": sorted(
                            StatementOfApplicabilityService._refs(
                                item.evidence_ids_json
                            )
                        ),
                        "assessment_snapshot_id": item.assessment_snapshot_id,
                    }
                    for item in items
                ],
                key=lambda item: item["control_id"],
            ),
        }
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _control(db: Session, control_id: str) -> ISOControl:
        control = db.query(ISOControl).filter(ISOControl.id == control_id).first()
        if control is None:
            raise DomainValidationError(f"Control '{control_id}' does not exist.")
        return control

    @staticmethod
    def _validate_links(
        db: Session,
        project_id: str,
        control_id: str,
        risk_ids: list[str],
        treatment_ids: list[str],
        evidence_ids: list[str],
        assessment_snapshot_id: str | None,
    ) -> None:
        if risk_ids:
            found = {
                str(row[0])
                for row in db.query(Risk.id)
                .filter(Risk.project_id == project_id, Risk.id.in_(risk_ids))
                .all()
            }
            missing = sorted(set(risk_ids) - found)
            if missing:
                raise DomainValidationError(
                    "Unknown project risk ids: " + ", ".join(missing)
                )
        if treatment_ids:
            found = {
                str(row[0])
                for row in db.query(RiskTreatment.id)
                .join(Risk, Risk.id == RiskTreatment.risk_id)
                .filter(Risk.project_id == project_id)
                .filter(RiskTreatment.id.in_(treatment_ids))
                .all()
            }
            missing = sorted(set(treatment_ids) - found)
            if missing:
                raise DomainValidationError(
                    "Unknown project treatment ids: " + ", ".join(missing)
                )
        if evidence_ids:
            found = {
                str(row[0])
                for row in db.query(PassageEvidence.id)
                .filter(
                    PassageEvidence.project_id == project_id,
                    PassageEvidence.id.in_(evidence_ids),
                )
                .all()
            }
            missing = sorted(set(evidence_ids) - found)
            if missing:
                raise DomainValidationError(
                    "Unknown project evidence ids: " + ", ".join(missing)
                )
        if assessment_snapshot_id:
            snapshot = (
                db.query(AssessmentSnapshot)
                .filter(
                    AssessmentSnapshot.id == assessment_snapshot_id,
                    AssessmentSnapshot.project_id == project_id,
                    AssessmentSnapshot.control_id == control_id,
                )
                .first()
            )
            if snapshot is None:
                raise DomainValidationError(
                    "Assessment snapshot does not belong to this project/control."
                )

    @staticmethod
    def _conflicts(
        db: Session, project_id: str, item: SoAVersionItem
    ) -> list[dict[str, Any]]:
        if item.is_applicable:
            return []
        conflicts: list[dict[str, Any]] = []
        risk_ids = StatementOfApplicabilityService._refs(item.risk_ids_json)
        treatment_ids = StatementOfApplicabilityService._refs(
            item.treatment_ids_json
        )
        if risk_ids:
            conflicts.append(
                {
                    "type": "EXCLUDED_WITH_LINKED_RISK",
                    "risk_ids": risk_ids,
                    "message": "Excluded control still references project risks.",
                }
            )
        if treatment_ids:
            conflicts.append(
                {
                    "type": "EXCLUDED_WITH_LINKED_TREATMENT",
                    "treatment_ids": treatment_ids,
                    "message": "Excluded control still references treatments.",
                }
            )
        return conflicts

    @staticmethod
    def _item_view(
        db: Session, item: SoAVersionItem
    ) -> SoAItemView:
        from iso_assistant.db.models import ControlImplementation
        from iso_assistant.soa.implementation_service import (
            ControlImplementationService,
        )

        control = StatementOfApplicabilityService._control(db, item.control_id)
        implementation = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == item.project_id,
                ControlImplementation.control_id == item.control_id,
            )
            .first()
        )
        review = (
            ControlImplementationService._latest_effectiveness(
                db, implementation.id
            )
            if implementation
            else None
        )
        now = datetime.now(UTC)
        target_date = (
            ControlImplementationService._aware(implementation.target_date)
            if implementation
            else None
        )
        next_review_at = (
            ControlImplementationService._aware(implementation.next_review_at)
            if implementation
            else None
        )
        overdue = bool(
            target_date and target_date < now
            or next_review_at and next_review_at < now
        )
        return SoAItemView(
            control_id=item.control_id,
            control_title=control.title,
            control_description=control.summary,
            is_applicable=item.is_applicable,
            justification=item.justification,
            implementation_status=item.implementation_status,
            responsible_role=item.responsible_role,
            target_date=item.target_date,
            risk_ids=StatementOfApplicabilityService._refs(item.risk_ids_json),
            treatment_ids=StatementOfApplicabilityService._refs(
                item.treatment_ids_json
            ),
            evidence_ids=StatementOfApplicabilityService._refs(
                item.evidence_ids_json
            ),
            assessment_snapshot_id=item.assessment_snapshot_id,
            review_status=item.review_status,
            updated_by=item.updated_by,
            updated_at=item.updated_at,
            conflicts=StatementOfApplicabilityService._conflicts(
                db, item.project_id, item
            ),
            operational_implementation_id=(
                implementation.id if implementation else None
            ),
            control_owner_id=(
                implementation.owner_user_id if implementation else None
            ),
            operational_status=(
                implementation.implementation_status if implementation else None
            ),
            effectiveness_result=review.result if review else None,
            implementation_overdue=overdue,
            implementation_next_review_at=(
                implementation.next_review_at if implementation else None
            ),
            implementation_fingerprint=(
                ControlImplementationService.implementation_fingerprint(
                    db, item.project_id, item.control_id
                )
            ),
        )

    @staticmethod
    def _version_view(db: Session, row: SoAVersion) -> SoAVersionView:
        items = sorted(row.items, key=lambda item: item.control_id)
        return SoAVersionView(
            soa_version_id=row.id,
            project_id=row.project_id,
            version_number=row.version_number,
            catalog_version=row.catalog_version,
            workflow_status=row.workflow_status,
            fingerprint=row.fingerprint,
            created_by=row.created_by,
            created_at=row.created_at,
            submitted_by=row.submitted_by,
            submitted_at=row.submitted_at,
            approved_by=row.approved_by,
            approved_at=row.approved_at,
            approval_rationale=row.approval_rationale,
            supersedes_version_id=row.supersedes_version_id,
            items=[StatementOfApplicabilityService._item_view(db, item) for item in items],
        )

    @staticmethod
    def _audit(
        db: Session,
        project_id: str,
        action: AuditAction,
        entity_id: str,
        performed_by: str,
        *,
        previous_state: dict[str, Any] | None = None,
        new_state: dict[str, Any] | None = None,
        comment: str,
    ) -> None:
        AuditLogger.log_action(
            db=db,
            project_id=project_id,
            action=action,
            entity_type="SoAVersion",
            entity_id=entity_id,
            performed_by=performed_by,
            previous_state=previous_state,
            new_state=new_state,
            comment=comment,
        )

    @staticmethod
    def _insert_draft(
        db: Session,
        *,
        project_id: str,
        catalog_version: str,
        created_by: str,
        supersedes_version_id: str | None = None,
    ) -> SoAVersion:
        controls = StatementOfApplicabilityService._controls(db)
        if not controls:
            raise DomainValidationError("The ISO control catalog is empty.")
        version = SoAVersion(
            id=str(uuid.uuid4()),
            project_id=project_id,
            supersedes_version_id=supersedes_version_id,
            version_number=StatementOfApplicabilityService._next_version(
                db, project_id
            ),
            catalog_version=catalog_version,
            workflow_status=SoAWorkflowStatus.DRAFT.value,
            fingerprint="",
            created_by=created_by,
        )
        db.add(version)
        db.flush()
        for control in controls:
            db.add(
                SoAVersionItem(
                    id=str(uuid.uuid4()),
                    soa_version_id=version.id,
                    project_id=project_id,
                    control_id=control.id,
                    is_applicable=True,
                    justification="",
                    implementation_status="Planned",
                    review_status=SoAWorkflowStatus.DRAFT.value,
                    updated_by=created_by,
                )
            )
        db.flush()
        version.fingerprint = StatementOfApplicabilityService._fingerprint(
            project_id, catalog_version, list(version.items)
        )
        db.flush()
        return version

    @staticmethod
    def create_draft(
        db: Session,
        project_id: str,
        catalog_version: str | None,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> SoAVersionView:
        trusted = StatementOfApplicabilityService._trusted(
            db, user_context, Permission.UPDATE_SOA, project_id
        )
        StatementOfApplicabilityService._project(db, project_id)
        existing = (
            db.query(SoAVersion)
            .filter(
                SoAVersion.project_id == project_id,
                SoAVersion.workflow_status == SoAWorkflowStatus.DRAFT.value,
            )
            .first()
        )
        if existing is not None:
            raise DomainValidationError(
                "A draft SoA already exists; update it or create a revision after approval."
            )
        controls = StatementOfApplicabilityService._controls(db)
        resolved_catalog = catalog_version or (
            controls[0].standard_version if controls else DEFAULT_CATALOG_VERSION
        )
        version = StatementOfApplicabilityService._insert_draft(
            db,
            project_id=project_id,
            catalog_version=resolved_catalog,
            created_by=trusted.user_id,
        )
        try:
            StatementOfApplicabilityService._audit(
                db,
                project_id,
                AuditAction.SOA_INITIALIZED,
                version.id,
                trusted.user_id,
                new_state={
                    "version_number": version.version_number,
                    "catalog_version": version.catalog_version,
                    "workflow_status": version.workflow_status,
                    "fingerprint": version.fingerprint,
                },
                comment="SoA draft created from the control catalog.",
            )
            if commit:
                db.commit()
                db.refresh(version)
        except Exception:
            db.rollback()
            raise
        return StatementOfApplicabilityService._version_view(db, version)

    @staticmethod
    def _get_draft(db: Session, soa_version_id: str) -> SoAVersion:
        row = db.query(SoAVersion).filter(SoAVersion.id == soa_version_id).first()
        if row is None:
            raise DomainValidationError("SoA version not found.")
        if row.workflow_status != SoAWorkflowStatus.DRAFT.value:
            raise DomainValidationError(
                "Only a draft SoA version can be edited; create a revision."
            )
        return row

    @staticmethod
    def update_item(
        db: Session,
        soa_version_id: str,
        control_id: str,
        *,
        is_applicable: bool,
        justification: str,
        implementation_status: str,
        responsible_role: str | None,
        target_date: str | None,
        risk_ids: list[str],
        treatment_ids: list[str],
        evidence_ids: list[str],
        assessment_snapshot_id: str | None,
        user_context: UserContext | None,
        commit: bool = True,
    ) -> SoAItemView:
        version = StatementOfApplicabilityService._get_draft(db, soa_version_id)
        trusted = StatementOfApplicabilityService._trusted(
            db, user_context, Permission.UPDATE_SOA, version.project_id
        )
        item = (
            db.query(SoAVersionItem)
            .filter(
                SoAVersionItem.soa_version_id == version.id,
                SoAVersionItem.control_id == control_id,
            )
            .first()
        )
        if item is None:
            raise DomainValidationError(
                f"Control '{control_id}' is not part of this SoA version."
            )
        StatementOfApplicabilityService._control(db, control_id)
        if not is_applicable and len(justification.strip()) < MIN_JUSTIFICATION_LENGTH:
            raise DomainValidationError(
                "An exclusion requires a substantive justification of at least "
                f"{MIN_JUSTIFICATION_LENGTH} characters."
            )
        StatementOfApplicabilityService._validate_links(
            db,
            version.project_id,
            control_id,
            risk_ids,
            treatment_ids,
            evidence_ids,
            assessment_snapshot_id,
        )
        previous = {
            "control_id": control_id,
            "is_applicable": item.is_applicable,
            "justification": item.justification,
            "fingerprint": version.fingerprint,
        }
        previous_risk_ids = set(
            StatementOfApplicabilityService._refs(item.risk_ids_json)
        )
        item.is_applicable = is_applicable
        item.justification = justification
        item.implementation_status = implementation_status
        item.responsible_role = responsible_role
        item.target_date = target_date
        item.risk_ids_json = json.dumps(sorted(set(risk_ids)))
        item.treatment_ids_json = json.dumps(sorted(set(treatment_ids)))
        item.evidence_ids_json = json.dumps(sorted(set(evidence_ids)))
        item.assessment_snapshot_id = assessment_snapshot_id
        item.review_status = SoAWorkflowStatus.DRAFT.value
        item.updated_by = trusted.user_id
        item.updated_at = datetime.now(UTC)
        from iso_assistant.services.risk_assessment_service import (
            RiskAssessmentService,
        )

        for risk_id in sorted(set(risk_ids) - previous_risk_ids):
            risk = (
                db.query(Risk)
                .filter(
                    Risk.project_id == version.project_id,
                    Risk.id == risk_id,
                )
                .one_or_none()
            )
            if risk is not None:
                RiskAssessmentService._record_trigger(
                    db,
                    risk,
                    event_type="SOA_CONTROL_CHANGED",
                    reason=f"SoA control {control_id} linkage changed.",
                    source_type="SoAVersionItem",
                    source_id=item.id,
                    created_by=trusted.user_id,
                )
        version.fingerprint = StatementOfApplicabilityService._fingerprint(
            version.project_id, version.catalog_version, list(version.items)
        )
        try:
            db.flush()
            StatementOfApplicabilityService._audit(
                db,
                version.project_id,
                AuditAction.SOA_DECISION_UPDATED,
                version.id,
                trusted.user_id,
                previous_state=previous,
                new_state={
                    "control_id": control_id,
                    "is_applicable": is_applicable,
                    "justification": justification,
                    "fingerprint": version.fingerprint,
                },
                comment="SoA control decision updated in draft.",
            )
            if commit:
                db.commit()
                db.refresh(item)
        except Exception:
            db.rollback()
            raise
        return StatementOfApplicabilityService._item_view(db, item)

    @staticmethod
    def _validate_complete(db: Session, version: SoAVersion) -> None:
        items = list(version.items)
        if not items:
            raise DomainValidationError("SoA has no control decisions.")
        missing = [
            item.control_id
            for item in items
            if not item.justification.strip()
        ]
        if missing:
            raise DomainValidationError(
                "Every control requires a justification before approval: "
                + ", ".join(sorted(missing))
            )
        conflicts = [
            conflict
            for item in items
            for conflict in StatementOfApplicabilityService._conflicts(
                db, version.project_id, item
            )
        ]
        if conflicts:
            raise DomainValidationError(
                "Excluded controls still reference risks or treatments; resolve the "
                "conflicts before approval."
            )

    @staticmethod
    def submit_for_review(
        db: Session,
        soa_version_id: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> SoAVersionView:
        version = StatementOfApplicabilityService._get_draft(db, soa_version_id)
        trusted = StatementOfApplicabilityService._trusted(
            db, user_context, Permission.UPDATE_SOA, version.project_id
        )
        StatementOfApplicabilityService._validate_complete(db, version)
        version.workflow_status = SoAWorkflowStatus.UNDER_REVIEW.value
        version.submitted_by = trusted.user_id
        version.submitted_at = datetime.now(UTC)
        try:
            db.flush()
            StatementOfApplicabilityService._audit(
                db,
                version.project_id,
                AuditAction.SOA_DECISION_UPDATED,
                version.id,
                trusted.user_id,
                new_state={
                    "workflow_status": version.workflow_status,
                    "fingerprint": version.fingerprint,
                },
                comment="SoA submitted for review.",
            )
            if commit:
                db.commit()
                db.refresh(version)
        except Exception:
            db.rollback()
            raise
        return StatementOfApplicabilityService._version_view(db, version)

    @staticmethod
    def _sync_current(db: Session, version: SoAVersion) -> None:
        for item in version.items:
            current = (
                db.query(StatementOfApplicabilityItem)
                .filter(
                    StatementOfApplicabilityItem.project_id == version.project_id,
                    StatementOfApplicabilityItem.control_id == item.control_id,
                )
                .first()
            )
            if current is None:
                current = StatementOfApplicabilityItem(
                    project_id=version.project_id,
                    control_id=item.control_id,
                )
                db.add(current)
            current.is_applicable = item.is_applicable
            current.justification = item.justification
            current.implementation_status = item.implementation_status
            current.responsible_role = item.responsible_role
            current.target_date = item.target_date
            current.auditor_verified = True
            current.verified_by = version.approved_by
            current.verified_at = version.approved_at
            if item.is_applicable:
                from iso_assistant.soa.implementation_service import (
                    ControlImplementationService,
                )

                ControlImplementationService._get_or_create(
                    db,
                    version.project_id,
                    item.control_id,
                    version.approved_by or "system",
                )

    @staticmethod
    def approve(
        db: Session,
        soa_version_id: str,
        rationale: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> SoAVersionView:
        version = db.query(SoAVersion).filter(SoAVersion.id == soa_version_id).first()
        if version is None:
            raise DomainValidationError("SoA version not found.")
        trusted = StatementOfApplicabilityService._trusted(
            db, user_context, Permission.VERIFY_SOA, version.project_id
        )
        if version.workflow_status != SoAWorkflowStatus.UNDER_REVIEW.value:
            raise DomainValidationError(
                "Only an SoA version under review can be approved."
            )
        StatementOfApplicabilityService._validate_complete(db, version)
        version.workflow_status = SoAWorkflowStatus.APPROVED.value
        version.approved_by = trusted.user_id
        version.approved_at = datetime.now(UTC)
        version.approval_rationale = rationale
        db.flush()
        StatementOfApplicabilityService._sync_current(db, version)
        try:
            db.flush()
            StatementOfApplicabilityService._audit(
                db,
                version.project_id,
                AuditAction.SOA_VERIFIED,
                version.id,
                trusted.user_id,
                new_state={
                    "workflow_status": version.workflow_status,
                    "approved_by": version.approved_by,
                    "approved_at": version.approved_at.isoformat(),
                    "rationale": rationale,
                    "fingerprint": version.fingerprint,
                },
                comment="SoA version approved; current SoA projection synchronized.",
            )
            if commit:
                db.commit()
                db.refresh(version)
        except Exception:
            db.rollback()
            raise
        return StatementOfApplicabilityService._version_view(db, version)

    @staticmethod
    def create_revision(
        db: Session,
        project_id: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> SoAVersionView:
        trusted = StatementOfApplicabilityService._trusted(
            db, user_context, Permission.UPDATE_SOA, project_id
        )
        latest = (
            db.query(SoAVersion)
            .filter(
                SoAVersion.project_id == project_id,
                SoAVersion.workflow_status == SoAWorkflowStatus.APPROVED.value,
            )
            .order_by(SoAVersion.version_number.desc())
            .first()
        )
        if latest is None:
            raise DomainValidationError("No approved SoA version exists to revise.")
        draft = (
            db.query(SoAVersion)
            .filter(
                SoAVersion.project_id == project_id,
                SoAVersion.workflow_status == SoAWorkflowStatus.DRAFT.value,
            )
            .first()
        )
        if draft is not None:
            raise DomainValidationError("A draft SoA already exists.")
        version = StatementOfApplicabilityService._insert_draft(
            db,
            project_id=project_id,
            catalog_version=latest.catalog_version,
            created_by=trusted.user_id,
            supersedes_version_id=latest.id,
        )
        for old in latest.items:
            new = (
                db.query(SoAVersionItem)
                .filter(
                    SoAVersionItem.soa_version_id == version.id,
                    SoAVersionItem.control_id == old.control_id,
                )
                .first()
            )
            if new is None:
                continue
            new.is_applicable = old.is_applicable
            new.justification = old.justification
            new.implementation_status = old.implementation_status
            new.responsible_role = old.responsible_role
            new.target_date = old.target_date
            new.risk_ids_json = old.risk_ids_json
            new.treatment_ids_json = old.treatment_ids_json
            new.evidence_ids_json = old.evidence_ids_json
            new.assessment_snapshot_id = old.assessment_snapshot_id
        db.flush()
        version.fingerprint = StatementOfApplicabilityService._fingerprint(
            project_id, version.catalog_version, list(version.items)
        )
        try:
            db.flush()
            StatementOfApplicabilityService._audit(
                db,
                project_id,
                AuditAction.SOA_INITIALIZED,
                version.id,
                trusted.user_id,
                previous_state={"supersedes_version_id": latest.id},
                new_state={
                    "version_number": version.version_number,
                    "workflow_status": version.workflow_status,
                    "fingerprint": version.fingerprint,
                },
                comment="New SoA draft revision created from approved version.",
            )
            if commit:
                db.commit()
                db.refresh(version)
        except Exception:
            db.rollback()
            raise
        return StatementOfApplicabilityService._version_view(db, version)

    @staticmethod
    def get_version(
        db: Session, soa_version_id: str, user_context: UserContext | None
    ) -> SoAVersionView:
        row = db.query(SoAVersion).filter(SoAVersion.id == soa_version_id).first()
        if row is None:
            raise DomainValidationError("SoA version not found.")
        StatementOfApplicabilityService._trusted(
            db, user_context, Permission.VIEW_PROJECT, row.project_id
        )
        return StatementOfApplicabilityService._version_view(db, row)

    @staticmethod
    def list_versions(
        db: Session, project_id: str, user_context: UserContext | None
    ) -> list[SoAVersionView]:
        StatementOfApplicabilityService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        rows = (
            db.query(SoAVersion)
            .filter(SoAVersion.project_id == project_id)
            .order_by(SoAVersion.version_number.asc())
            .all()
        )
        return [StatementOfApplicabilityService._version_view(db, row) for row in rows]

    @staticmethod
    def get_latest_approved(
        db: Session, project_id: str
    ) -> SoAVersion | None:
        return (
            db.query(SoAVersion)
            .filter(
                SoAVersion.project_id == project_id,
                SoAVersion.workflow_status == SoAWorkflowStatus.APPROVED.value,
            )
            .order_by(SoAVersion.version_number.desc())
            .first()
        )

    @staticmethod
    def get_effective_item(
        db: Session, project_id: str, control_id: str
    ) -> SoAVersionItem | None:
        version = StatementOfApplicabilityService.get_latest_approved(db, project_id)
        if version is None:
            return None
        return (
            db.query(SoAVersionItem)
            .filter(
                SoAVersionItem.soa_version_id == version.id,
                SoAVersionItem.control_id == control_id,
            )
            .first()
        )

    @staticmethod
    def diff_versions(
        db: Session,
        from_version_id: str,
        to_version_id: str,
        user_context: UserContext | None,
    ) -> list[dict[str, Any]]:
        from_version = StatementOfApplicabilityService.get_version(
            db, from_version_id, user_context
        )
        to_version = StatementOfApplicabilityService.get_version(
            db, to_version_id, user_context
        )
        if from_version.project_id != to_version.project_id:
            raise DomainValidationError("Cannot diff SoA versions across projects.")
        from_items = {item.control_id: item for item in from_version.items}
        to_items = {item.control_id: item for item in to_version.items}
        changes: list[dict[str, Any]] = []
        for control_id in sorted(set(from_items) | set(to_items)):
            before = from_items.get(control_id)
            after = to_items.get(control_id)
            if before is None:
                changes.append({"control_id": control_id, "change": "ADDED"})
                continue
            if after is None:
                changes.append({"control_id": control_id, "change": "REMOVED"})
                continue
            fields = []
            for field in (
                "is_applicable",
                "justification",
                "implementation_status",
                "responsible_role",
                "target_date",
                "risk_ids",
                "treatment_ids",
                "evidence_ids",
                "assessment_snapshot_id",
            ):
                if getattr(before, field) != getattr(after, field):
                    fields.append(field)
            if fields:
                changes.append(
                    {
                        "control_id": control_id,
                        "change": "UPDATED",
                        "fields": fields,
                    }
                )
        return changes