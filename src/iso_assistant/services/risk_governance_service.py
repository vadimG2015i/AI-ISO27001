"""Governed risk appetite, acceptance criteria and methodology versions (7.5.3)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    Risk,
    RiskAcceptanceCriterion,
    RiskAcceptanceDecision,
    RiskAppetiteProfile,
    RiskReassessmentTrigger,
    RiskScoringMethodologyVersion,
)
from iso_assistant.domain_config import (
    DomainValidationError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.risk.contracts import (
    AcceptanceCriterionView,
    CriterionResult,
    CriterionRuleType,
    GovernanceStatus,
    RiskAppetiteProfileView,
    RiskLevel,
    ScoringMethodologyVersionView,
)
from iso_assistant.risk.profiles import RiskAssessmentProfile
from iso_assistant.security.audit_logger import AuditLogger


def _now() -> datetime:
    return datetime.now(UTC)


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


class RiskGovernanceService:
    """Service layer for risk appetite and scoring methodology governance."""

    @staticmethod
    def _trusted(db: Session, user_context: UserContext, permission: Permission, project_id: str):
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(permission)
        trusted.require_project_access(project_id)
        return trusted

    @staticmethod
    def _audit(
        db: Session,
        project_id: str,
        action: AuditAction,
        entity: str,
        entity_id: str,
        actor_id: str,
        *,
        new_state: dict,
        comment: str,
    ) -> None:
        AuditLogger.log_action(
            db,
            project_id,
            action,
            entity,
            entity_id,
            actor_id,
            new_state=new_state,
            comment=comment,
        )

    @staticmethod
    def _profile_view(row: RiskAppetiteProfile) -> RiskAppetiteProfileView:
        return RiskAppetiteProfileView(
            profile_id=row.id,
            project_id=row.project_id,
            profile_key=row.profile_key,
            version=row.version,
            name=row.name,
            scope=row.scope,
            description=row.description,
            status=row.status,
            author_id=row.author_id,
            approver_id=row.approver_id,
            approved_at=row.approved_at,
            effective_from=row.effective_from,
            supersedes_id=row.supersedes_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _criterion_view(row: RiskAcceptanceCriterion) -> AcceptanceCriterionView:
        return AcceptanceCriterionView(
            criterion_id=row.id,
            project_id=row.project_id,
            appetite_profile_id=row.appetite_profile_id,
            criterion_key=row.criterion_key,
            version=row.version,
            meaning=row.meaning,
            applicability=row.applicability,
            rule_type=row.rule_type,
            rule_value=row.rule_value,
            basis=row.basis,
            source=row.source,
            status=row.status,
            author_id=row.author_id,
            approver_id=row.approver_id,
            approved_at=row.approved_at,
            effective_from=row.effective_from,
            supersedes_id=row.supersedes_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _methodology_view(row: RiskScoringMethodologyVersion) -> ScoringMethodologyVersionView:
        return ScoringMethodologyVersionView(
            methodology_version_id=row.id,
            project_id=row.project_id,
            methodology_id=row.methodology_id,
            version=row.version,
            title=row.title,
            description=row.description,
            calculation_rule=row.calculation_rule,
            algorithm_version=row.algorithm_version,
            scope=row.scope,
            status=row.status,
            is_active=row.is_active,
            author_id=row.author_id,
            approver_id=row.approver_id,
            approved_at=row.approved_at,
            effective_from=row.effective_from,
            supersedes_id=row.supersedes_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def create_profile(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        profile_key: str,
        version: str,
        name: str,
        scope: str = "",
        description: str = "",
        effective_from: datetime | None = None,
    ) -> RiskAppetiteProfileView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        if not profile_key.strip() or not version.strip() or not name.strip():
            raise DomainValidationError("Profile key, version and name are required.")
        row = RiskAppetiteProfile(
            project_id=project_id,
            profile_key=profile_key.strip(),
            version=version.strip(),
            name=name.strip(),
            scope=scope,
            description=description,
            status=GovernanceStatus.DRAFT.value,
            author_id=trusted.user_id,
            effective_from=effective_from,
        )
        db.add(row)
        db.flush()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAppetiteProfile",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment="Risk appetite profile draft created.",
        )
        return RiskGovernanceService._profile_view(row)

    @staticmethod
    def update_profile(
        db: Session,
        user_context: UserContext,
        project_id: str,
        profile_id: str,
        *,
        name: str | None = None,
        scope: str | None = None,
        description: str | None = None,
        effective_from: datetime | None = None,
    ) -> RiskAppetiteProfileView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        row = RiskGovernanceService.get_profile(db, project_id, profile_id)
        if row.status != GovernanceStatus.DRAFT.value:
            raise DomainValidationError("Only draft profiles can be edited.")
        if name is not None:
            row.name = name.strip()
        if scope is not None:
            row.scope = scope
        if description is not None:
            row.description = description
        if effective_from is not None:
            row.effective_from = effective_from
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAppetiteProfile",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment="Risk appetite profile draft updated.",
        )
        return RiskGovernanceService._profile_view(row)

    @staticmethod
    def submit_profile(
        db: Session, user_context: UserContext, project_id: str, profile_id: str
    ) -> RiskAppetiteProfileView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        row = RiskGovernanceService.get_profile(db, project_id, profile_id)
        if row.status != GovernanceStatus.DRAFT.value:
            raise DomainValidationError("Only draft profiles can be submitted.")
        row.status = GovernanceStatus.SUBMITTED.value
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAppetiteProfile",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment="Risk appetite profile submitted for approval.",
        )
        return RiskGovernanceService._profile_view(row)

    @staticmethod
    def approve_profile(
        db: Session,
        user_context: UserContext,
        project_id: str,
        profile_id: str,
        *,
        comment: str = "",
    ) -> RiskAppetiteProfileView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.ACCEPT_RISK, project_id
        )
        row = RiskGovernanceService.get_profile(db, project_id, profile_id)
        if row.status != GovernanceStatus.SUBMITTED.value:
            raise DomainValidationError("Only submitted profiles can be approved.")
        if row.author_id == trusted.user_id:
            raise DomainValidationError("The author cannot approve their own profile.")
        old = (
            db.query(RiskAppetiteProfile)
            .filter(
                RiskAppetiteProfile.project_id == project_id,
                RiskAppetiteProfile.profile_key == row.profile_key,
                RiskAppetiteProfile.status == GovernanceStatus.APPROVED.value,
                RiskAppetiteProfile.id != row.id,
            )
            .all()
        )
        row.status = GovernanceStatus.APPROVED.value
        row.approver_id = trusted.user_id
        row.approved_at = _now()
        row.updated_at = _now()
        for previous in old:
            previous.status = GovernanceStatus.SUPERSEDED.value
            previous.updated_at = _now()
            RiskGovernanceService._trigger_for_profile(
                db, project_id, previous, row, trusted.user_id
            )
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAppetiteProfile",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment=comment or "Risk appetite profile approved.",
        )
        return RiskGovernanceService._profile_view(row)

    @staticmethod
    def reject_profile(
        db: Session,
        user_context: UserContext,
        project_id: str,
        profile_id: str,
        *,
        reason: str,
    ) -> RiskAppetiteProfileView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.ACCEPT_RISK, project_id
        )
        row = RiskGovernanceService.get_profile(db, project_id, profile_id)
        if row.status != GovernanceStatus.SUBMITTED.value:
            raise DomainValidationError("Only submitted profiles can be rejected.")
        if not reason.strip():
            raise DomainValidationError("Rejection requires a reason.")
        if row.author_id == trusted.user_id:
            raise DomainValidationError("The author cannot reject their own profile.")
        row.status = GovernanceStatus.REJECTED.value
        row.approver_id = trusted.user_id
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAppetiteProfile",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment=reason,
        )
        return RiskGovernanceService._profile_view(row)

    @staticmethod
    def retire_profile(
        db: Session,
        user_context: UserContext,
        project_id: str,
        profile_id: str,
        *,
        reason: str,
    ) -> RiskAppetiteProfileView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.ACCEPT_RISK, project_id
        )
        row = RiskGovernanceService.get_profile(db, project_id, profile_id)
        if row.status not in {
            GovernanceStatus.APPROVED.value,
            GovernanceStatus.SUPERSEDED.value,
        }:
            raise DomainValidationError("Only approved profiles can be retired.")
        row.status = GovernanceStatus.RETIRED.value
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAppetiteProfile",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment=reason,
        )
        return RiskGovernanceService._profile_view(row)

    @staticmethod
    def list_profiles(
        db: Session, user_context: UserContext, project_id: str
    ) -> list[RiskAppetiteProfileView]:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        rows = (
            db.query(RiskAppetiteProfile)
            .filter(RiskAppetiteProfile.project_id == project_id)
            .order_by(RiskAppetiteProfile.created_at.asc())
            .all()
        )
        return [RiskGovernanceService._profile_view(row) for row in rows]

    @staticmethod
    def get_profile(
        db: Session, project_id: str, profile_id: str
    ) -> RiskAppetiteProfile:
        row = (
            db.query(RiskAppetiteProfile)
            .filter(
                RiskAppetiteProfile.id == profile_id,
                RiskAppetiteProfile.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None:
            raise DomainValidationError("Risk appetite profile not found.")
        return row

    @staticmethod
    def create_criterion(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        appetite_profile_id: str,
        criterion_key: str,
        version: str,
        meaning: str,
        applicability: str = "",
        rule_type: str = CriterionRuleType.QUALITATIVE.value,
        rule_value: str = "",
        basis: str = "",
        source: str = "",
        effective_from: datetime | None = None,
    ) -> AcceptanceCriterionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        profile = RiskGovernanceService.get_profile(db, project_id, appetite_profile_id)
        if rule_type not in {item.value for item in CriterionRuleType}:
            raise DomainValidationError("Unknown criterion rule type.")
        if not criterion_key.strip() or not version.strip() or not meaning.strip():
            raise DomainValidationError("Criterion key, version and meaning are required.")
        row = RiskAcceptanceCriterion(
            project_id=project_id,
            appetite_profile_id=profile.id,
            criterion_key=criterion_key.strip(),
            version=version.strip(),
            meaning=meaning.strip(),
            applicability=applicability,
            rule_type=rule_type,
            rule_value=rule_value,
            basis=basis,
            source=source,
            status=GovernanceStatus.DRAFT.value,
            author_id=trusted.user_id,
            effective_from=effective_from,
        )
        db.add(row)
        db.flush()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAcceptanceCriterion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment="Acceptance criterion draft created.",
        )
        return RiskGovernanceService._criterion_view(row)

    @staticmethod
    def update_criterion(
        db: Session,
        user_context: UserContext,
        project_id: str,
        criterion_id: str,
        *,
        meaning: str | None = None,
        applicability: str | None = None,
        rule_type: str | None = None,
        rule_value: str | None = None,
        basis: str | None = None,
        source: str | None = None,
        effective_from: datetime | None = None,
    ) -> AcceptanceCriterionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        row = RiskGovernanceService.get_criterion(db, project_id, criterion_id)
        if row.status != GovernanceStatus.DRAFT.value:
            raise DomainValidationError("Only draft criteria can be edited.")
        if rule_type is not None and rule_type not in {
            item.value for item in CriterionRuleType
        }:
            raise DomainValidationError("Unknown criterion rule type.")
        if meaning is not None:
            row.meaning = meaning.strip()
        if applicability is not None:
            row.applicability = applicability
        if rule_type is not None:
            row.rule_type = rule_type
        if rule_value is not None:
            row.rule_value = rule_value
        if basis is not None:
            row.basis = basis
        if source is not None:
            row.source = source
        if effective_from is not None:
            row.effective_from = effective_from
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAcceptanceCriterion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment="Acceptance criterion draft updated.",
        )
        return RiskGovernanceService._criterion_view(row)

    @staticmethod
    def submit_criterion(
        db: Session, user_context: UserContext, project_id: str, criterion_id: str
    ) -> AcceptanceCriterionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        row = RiskGovernanceService.get_criterion(db, project_id, criterion_id)
        profile = RiskGovernanceService.get_profile(db, project_id, row.appetite_profile_id)
        if profile.status != GovernanceStatus.APPROVED.value:
            raise DomainValidationError("The parent appetite profile must be approved.")
        if row.status != GovernanceStatus.DRAFT.value:
            raise DomainValidationError("Only draft criteria can be submitted.")
        row.status = GovernanceStatus.SUBMITTED.value
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAcceptanceCriterion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment="Acceptance criterion submitted for approval.",
        )
        return RiskGovernanceService._criterion_view(row)

    @staticmethod
    def approve_criterion(
        db: Session,
        user_context: UserContext,
        project_id: str,
        criterion_id: str,
        *,
        comment: str = "",
    ) -> AcceptanceCriterionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.ACCEPT_RISK, project_id
        )
        row = RiskGovernanceService.get_criterion(db, project_id, criterion_id)
        if row.status != GovernanceStatus.SUBMITTED.value:
            raise DomainValidationError("Only submitted criteria can be approved.")
        if row.author_id == trusted.user_id:
            raise DomainValidationError("The author cannot approve their own criterion.")
        old = (
            db.query(RiskAcceptanceCriterion)
            .filter(
                RiskAcceptanceCriterion.project_id == project_id,
                RiskAcceptanceCriterion.criterion_key == row.criterion_key,
                RiskAcceptanceCriterion.status == GovernanceStatus.APPROVED.value,
                RiskAcceptanceCriterion.id != row.id,
            )
            .all()
        )
        row.status = GovernanceStatus.APPROVED.value
        row.approver_id = trusted.user_id
        row.approved_at = _now()
        row.updated_at = _now()
        for previous in old:
            previous.status = GovernanceStatus.SUPERSEDED.value
            previous.updated_at = _now()
            RiskGovernanceService._trigger_for_criterion(
                db, project_id, previous, row, trusted.user_id
            )
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAcceptanceCriterion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment=comment or "Acceptance criterion approved.",
        )
        return RiskGovernanceService._criterion_view(row)

    @staticmethod
    def reject_criterion(
        db: Session,
        user_context: UserContext,
        project_id: str,
        criterion_id: str,
        *,
        reason: str,
    ) -> AcceptanceCriterionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.ACCEPT_RISK, project_id
        )
        row = RiskGovernanceService.get_criterion(db, project_id, criterion_id)
        if row.status != GovernanceStatus.SUBMITTED.value:
            raise DomainValidationError("Only submitted criteria can be rejected.")
        if not reason.strip():
            raise DomainValidationError("Rejection requires a reason.")
        row.status = GovernanceStatus.REJECTED.value
        row.approver_id = trusted.user_id
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskAcceptanceCriterion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment=reason,
        )
        return RiskGovernanceService._criterion_view(row)

    @staticmethod
    def list_criteria(
        db: Session,
        user_context: UserContext,
        project_id: str,
        appetite_profile_id: str | None = None,
    ) -> list[AcceptanceCriterionView]:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        query = db.query(RiskAcceptanceCriterion).filter(
            RiskAcceptanceCriterion.project_id == project_id
        )
        if appetite_profile_id:
            query = query.filter(
                RiskAcceptanceCriterion.appetite_profile_id == appetite_profile_id
            )
        rows = query.order_by(RiskAcceptanceCriterion.created_at.asc()).all()
        return [RiskGovernanceService._criterion_view(row) for row in rows]

    @staticmethod
    def get_criterion(
        db: Session, project_id: str, criterion_id: str
    ) -> RiskAcceptanceCriterion:
        row = (
            db.query(RiskAcceptanceCriterion)
            .filter(
                RiskAcceptanceCriterion.id == criterion_id,
                RiskAcceptanceCriterion.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None:
            raise DomainValidationError("Acceptance criterion not found.")
        return row

    @staticmethod
    def create_methodology(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        methodology_id: str,
        version: str,
        title: str,
        likelihood_scale: dict[int, str],
        impact_scale: dict[int, str],
        thresholds: list[tuple[int, str]],
        calculation_rule: str = "likelihood * impact",
        algorithm_version: str = "1.0",
        scope: str = "",
        description: str = "",
        effective_from: datetime | None = None,
    ) -> ScoringMethodologyVersionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        if not methodology_id.strip() or not version.strip() or not title.strip():
            raise DomainValidationError("Methodology id, version and title are required.")
        if not likelihood_scale or not impact_scale or not thresholds:
            raise DomainValidationError("Methodology scales and thresholds are required.")
        row = RiskScoringMethodologyVersion(
            project_id=project_id,
            methodology_id=methodology_id.strip(),
            version=version.strip(),
            title=title.strip(),
            description=description,
            likelihood_scale_json=_dumps(likelihood_scale),
            impact_scale_json=_dumps(impact_scale),
            thresholds_json=_dumps(thresholds),
            calculation_rule=calculation_rule,
            algorithm_version=algorithm_version,
            scope=scope,
            status=GovernanceStatus.DRAFT.value,
            author_id=trusted.user_id,
            effective_from=effective_from,
        )
        db.add(row)
        db.flush()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskScoringMethodologyVersion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment="Scoring methodology draft created.",
        )
        return RiskGovernanceService._methodology_view(row)

    @staticmethod
    def submit_methodology(
        db: Session, user_context: UserContext, project_id: str, methodology_version_id: str
    ) -> ScoringMethodologyVersionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.UPDATE_RISK, project_id
        )
        row = RiskGovernanceService.get_methodology(db, project_id, methodology_version_id)
        if row.status != GovernanceStatus.DRAFT.value:
            raise DomainValidationError("Only draft methodologies can be submitted.")
        row.status = GovernanceStatus.SUBMITTED.value
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskScoringMethodologyVersion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment="Scoring methodology submitted for approval.",
        )
        return RiskGovernanceService._methodology_view(row)

    @staticmethod
    def approve_methodology(
        db: Session,
        user_context: UserContext,
        project_id: str,
        methodology_version_id: str,
        *,
        comment: str = "",
    ) -> ScoringMethodologyVersionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.ACCEPT_RISK, project_id
        )
        row = RiskGovernanceService.get_methodology(db, project_id, methodology_version_id)
        if row.status != GovernanceStatus.SUBMITTED.value:
            raise DomainValidationError("Only submitted methodologies can be approved.")
        if row.author_id == trusted.user_id:
            raise DomainValidationError("The author cannot approve their own methodology.")
        old = (
            db.query(RiskScoringMethodologyVersion)
            .filter(
                RiskScoringMethodologyVersion.project_id == project_id,
                RiskScoringMethodologyVersion.methodology_id == row.methodology_id,
                RiskScoringMethodologyVersion.status == GovernanceStatus.APPROVED.value,
                RiskScoringMethodologyVersion.id != row.id,
            )
            .all()
        )
        row.status = GovernanceStatus.APPROVED.value
        row.is_active = True
        row.approver_id = trusted.user_id
        row.approved_at = _now()
        row.updated_at = _now()
        for previous in old:
            previous.status = GovernanceStatus.SUPERSEDED.value
            previous.is_active = False
            previous.updated_at = _now()
            RiskGovernanceService._trigger_for_methodology(
                db, project_id, previous, row, trusted.user_id
            )
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskScoringMethodologyVersion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "version": row.version},
            comment=comment or "Scoring methodology approved.",
        )
        return RiskGovernanceService._methodology_view(row)

    @staticmethod
    def reject_methodology(
        db: Session,
        user_context: UserContext,
        project_id: str,
        methodology_version_id: str,
        *,
        reason: str,
    ) -> ScoringMethodologyVersionView:
        trusted = RiskGovernanceService._trusted(
            db, user_context, Permission.ACCEPT_RISK, project_id
        )
        row = RiskGovernanceService.get_methodology(db, project_id, methodology_version_id)
        if row.status != GovernanceStatus.SUBMITTED.value:
            raise DomainValidationError("Only submitted methodologies can be rejected.")
        if not reason.strip():
            raise DomainValidationError("Rejection requires a reason.")
        row.status = GovernanceStatus.REJECTED.value
        row.approver_id = trusted.user_id
        row.updated_at = _now()
        RiskGovernanceService._audit(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskScoringMethodologyVersion",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment=reason,
        )
        return RiskGovernanceService._methodology_view(row)

    @staticmethod
    def list_methodologies(
        db: Session, user_context: UserContext, project_id: str
    ) -> list[ScoringMethodologyVersionView]:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        rows = (
            db.query(RiskScoringMethodologyVersion)
            .filter(RiskScoringMethodologyVersion.project_id == project_id)
            .order_by(RiskScoringMethodologyVersion.created_at.asc())
            .all()
        )
        return [RiskGovernanceService._methodology_view(row) for row in rows]

    @staticmethod
    def get_methodology(
        db: Session, project_id: str, methodology_version_id: str
    ) -> RiskScoringMethodologyVersion:
        row = (
            db.query(RiskScoringMethodologyVersion)
            .filter(
                RiskScoringMethodologyVersion.id == methodology_version_id,
                RiskScoringMethodologyVersion.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None:
            raise DomainValidationError("Scoring methodology version not found.")
        return row

    @staticmethod
    def methodology_profile(
        db: Session, project_id: str, methodology_id: str, version: str
    ) -> RiskAssessmentProfile | None:
        row = (
            db.query(RiskScoringMethodologyVersion)
            .filter(
                RiskScoringMethodologyVersion.project_id == project_id,
                RiskScoringMethodologyVersion.methodology_id == methodology_id,
                RiskScoringMethodologyVersion.version == version,
            )
            .one_or_none()
        )
        if row is None:
            return None
        likelihood = {
            int(key): str(value)
            for key, value in _loads(row.likelihood_scale_json, {}).items()
        }
        impact = {
            int(key): str(value)
            for key, value in _loads(row.impact_scale_json, {}).items()
        }
        thresholds = tuple(
            (int(item[0]), RiskLevel(str(item[1])))
            for item in _loads(row.thresholds_json, [])
        )
        return RiskAssessmentProfile(
            profile_id=row.methodology_id,
            version=row.version,
            title=row.title,
            description=row.description,
            likelihood_scale=likelihood,
            impact_scale=impact,
            thresholds=thresholds,
            is_example=False,
        )

    @staticmethod
    def evaluate_criterion(
        criterion: RiskAcceptanceCriterion,
        *,
        residual_risk_level: str,
        residual_confidence: str,
        residual_acceptable: bool,
    ) -> tuple[str, str]:
        rule_type = criterion.rule_type
        rule_value = criterion.rule_value.strip()
        if rule_type == CriterionRuleType.MAX_RESIDUAL_LEVEL.value:
            order = [level.value for level in RiskLevel]
            try:
                actual = order.index(residual_risk_level)
                maximum = order.index(rule_value)
            except ValueError:
                return CriterionResult.NOT_APPLICABLE.value, "Rule value is not a risk level."
            result = (
                CriterionResult.PASS.value
                if actual <= maximum
                else CriterionResult.FAIL.value
            )
            return result, f"Residual {residual_risk_level} vs maximum {rule_value}."
        if rule_type == CriterionRuleType.MIN_RESIDUAL_CONFIDENCE.value:
            order = ["INSUFFICIENT_EVIDENCE", "PARTIALLY_SUPPORTED", "SUPPORTED"]
            try:
                actual = order.index(residual_confidence)
                minimum = order.index(rule_value)
            except ValueError:
                return CriterionResult.NOT_APPLICABLE.value, "Rule value is not a confidence."
            result = (
                CriterionResult.PASS.value
                if actual >= minimum
                else CriterionResult.FAIL.value
            )
            return result, f"Confidence {residual_confidence} vs minimum {rule_value}."
        if not rule_value:
            return CriterionResult.NOT_EVALUATED.value, "Qualitative criterion has no rule."
        result = (
            CriterionResult.PASS.value
            if residual_acceptable
            else CriterionResult.FAIL.value
        )
        return result, "Qualitative acceptance decision."

    @staticmethod
    def _trigger_for_profile(
        db: Session,
        project_id: str,
        old: RiskAppetiteProfile,
        new: RiskAppetiteProfile,
        actor_id: str,
    ) -> None:
        decisions = (
            db.query(RiskAcceptanceDecision)
            .filter(
                RiskAcceptanceDecision.project_id == project_id,
                RiskAcceptanceDecision.appetite_profile_id == old.id,
                RiskAcceptanceDecision.appetite_profile_version == old.version,
            )
            .all()
        )
        seen: set[str] = set()
        for decision in decisions:
            if decision.risk_id in seen:
                continue
            seen.add(decision.risk_id)
            RiskGovernanceService._trigger(
                db,
                project_id,
                decision.risk_id,
                event_type="RISK_APPETITE_CHANGED",
                reason="Approved risk appetite profile version changed.",
                source_type="RiskAppetiteProfile",
                source_id=new.id,
                old_version=old.version,
                new_version=new.version,
                actor_id=actor_id,
            )

    @staticmethod
    def _trigger_for_criterion(
        db: Session,
        project_id: str,
        old: RiskAcceptanceCriterion,
        new: RiskAcceptanceCriterion,
        actor_id: str,
    ) -> None:
        decisions = (
            db.query(RiskAcceptanceDecision)
            .filter(
                RiskAcceptanceDecision.project_id == project_id,
                RiskAcceptanceDecision.acceptance_criterion_id == old.id,
                RiskAcceptanceDecision.acceptance_criterion_version == old.version,
            )
            .all()
        )
        seen: set[str] = set()
        for decision in decisions:
            if decision.risk_id in seen:
                continue
            seen.add(decision.risk_id)
            RiskGovernanceService._trigger(
                db,
                project_id,
                decision.risk_id,
                event_type="ACCEPTANCE_CRITERION_CHANGED",
                reason="Approved acceptance criterion version changed.",
                source_type="RiskAcceptanceCriterion",
                source_id=new.id,
                old_version=old.version,
                new_version=new.version,
                actor_id=actor_id,
            )

    @staticmethod
    def _trigger_for_methodology(
        db: Session,
        project_id: str,
        old: RiskScoringMethodologyVersion,
        new: RiskScoringMethodologyVersion,
        actor_id: str,
    ) -> None:
        risks = (
            db.query(Risk)
            .filter(
                Risk.project_id == project_id,
                Risk.assessment_methodology_id == old.methodology_id,
                Risk.assessment_methodology_version == old.version,
            )
            .all()
        )
        for risk in risks:
            RiskGovernanceService._trigger(
                db,
                project_id,
                risk.id,
                event_type="SCORING_METHODOLOGY_CHANGED",
                reason="Approved scoring methodology version changed.",
                source_type="RiskScoringMethodologyVersion",
                source_id=new.id,
                old_version=old.version,
                new_version=new.version,
                actor_id=actor_id,
            )

    @staticmethod
    def _trigger(
        db: Session,
        project_id: str,
        risk_id: str,
        *,
        event_type: str,
        reason: str,
        source_type: str,
        source_id: str,
        old_version: str,
        new_version: str,
        actor_id: str,
    ) -> None:
        dedupe_key = f"{event_type}:{source_id}:{risk_id}"
        exists = (
            db.query(RiskReassessmentTrigger)
            .filter(
                RiskReassessmentTrigger.project_id == project_id,
                RiskReassessmentTrigger.dedupe_key == dedupe_key,
            )
            .one_or_none()
        )
        if exists is not None:
            return
        db.add(
            RiskReassessmentTrigger(
                project_id=project_id,
                risk_id=risk_id,
                event_type=event_type,
                source_type=source_type,
                source_id=source_id,
                reason=reason,
                required_action="REASSESS",
                old_version=old_version,
                new_version=new_version,
                dedupe_key=dedupe_key,
                created_by=actor_id,
                created_at=_now(),
            )
        )
        risk = db.query(Risk).filter(Risk.id == risk_id).one_or_none()
        if risk is not None:
            risk.review_required = True
            risk.review_reason = reason
            risk.updated_at = _now()
        db.flush()


    @staticmethod
    def profile_history(
        db: Session, user_context: UserContext, project_id: str, profile_key: str
    ) -> list[RiskAppetiteProfileView]:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        rows = (
            db.query(RiskAppetiteProfile)
            .filter(
                RiskAppetiteProfile.project_id == project_id,
                RiskAppetiteProfile.profile_key == profile_key,
            )
            .order_by(RiskAppetiteProfile.created_at.asc())
            .all()
        )
        return [RiskGovernanceService._profile_view(row) for row in rows]

    @staticmethod
    def criterion_history(
        db: Session, user_context: UserContext, project_id: str, criterion_key: str
    ) -> list[AcceptanceCriterionView]:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        rows = (
            db.query(RiskAcceptanceCriterion)
            .filter(
                RiskAcceptanceCriterion.project_id == project_id,
                RiskAcceptanceCriterion.criterion_key == criterion_key,
            )
            .order_by(RiskAcceptanceCriterion.created_at.asc())
            .all()
        )
        return [RiskGovernanceService._criterion_view(row) for row in rows]

    @staticmethod
    def methodology_history(
        db: Session, user_context: UserContext, project_id: str, methodology_id: str
    ) -> list[ScoringMethodologyVersionView]:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        rows = (
            db.query(RiskScoringMethodologyVersion)
            .filter(
                RiskScoringMethodologyVersion.project_id == project_id,
                RiskScoringMethodologyVersion.methodology_id == methodology_id,
            )
            .order_by(RiskScoringMethodologyVersion.created_at.asc())
            .all()
        )
        return [RiskGovernanceService._methodology_view(row) for row in rows]

    @staticmethod
    def _linked_risk_summary(
        db: Session, project_id: str, *, risk_ids: set[str], decision_ids: set[str]
    ) -> dict:
        awaiting = {
            row.risk_id
            for row in db.query(RiskReassessmentTrigger)
            .filter(
                RiskReassessmentTrigger.project_id == project_id,
                RiskReassessmentTrigger.risk_id.in_(risk_ids),
                RiskReassessmentTrigger.status == "OPEN",
            )
            .all()
        } if risk_ids else set()
        return {
            "linked_risk_count": len(risk_ids),
            "risk_ids": sorted(risk_ids),
            "previous_decision_count": len(decision_ids),
            "previous_decision_ids": sorted(decision_ids),
            "awaiting_reassessment": sorted(awaiting),
        }

    @staticmethod
    def profile_linked_risks(
        db: Session, user_context: UserContext, project_id: str, profile_id: str
    ) -> dict:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        decisions = (
            db.query(RiskAcceptanceDecision)
            .filter(
                RiskAcceptanceDecision.project_id == project_id,
                RiskAcceptanceDecision.appetite_profile_id == profile_id,
            )
            .all()
        )
        return RiskGovernanceService._linked_risk_summary(
            db,
            project_id,
            risk_ids={row.risk_id for row in decisions},
            decision_ids={row.id for row in decisions},
        )

    @staticmethod
    def criterion_linked_risks(
        db: Session, user_context: UserContext, project_id: str, criterion_id: str
    ) -> dict:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        decisions = (
            db.query(RiskAcceptanceDecision)
            .filter(
                RiskAcceptanceDecision.project_id == project_id,
                RiskAcceptanceDecision.acceptance_criterion_id == criterion_id,
            )
            .all()
        )
        return RiskGovernanceService._linked_risk_summary(
            db,
            project_id,
            risk_ids={row.risk_id for row in decisions},
            decision_ids={row.id for row in decisions},
        )

    @staticmethod
    def methodology_linked_risks(
        db: Session, user_context: UserContext, project_id: str, methodology_id: str
    ) -> dict:
        RiskGovernanceService._trusted(db, user_context, Permission.VIEW_PROJECT, project_id)
        risks = (
            db.query(Risk)
            .filter(
                Risk.project_id == project_id,
                Risk.assessment_methodology_id == methodology_id,
            )
            .all()
        )
        risk_ids = {row.id for row in risks}
        decisions = (
            db.query(RiskAcceptanceDecision)
            .filter(
                RiskAcceptanceDecision.project_id == project_id,
                RiskAcceptanceDecision.risk_id.in_(risk_ids),
            )
            .all()
        ) if risk_ids else []
        return RiskGovernanceService._linked_risk_summary(
            db,
            project_id,
            risk_ids=risk_ids,
            decision_ids={row.id for row in decisions},
        )


__all__ = ["RiskGovernanceService"]