"""Asset Inventory Service Layer (TASK 7.6.1).

A managed information-asset registry integrated with the existing Risk,
Control Implementation, SoA and Evidence subsystems. The service follows the
same conventions as :class:`RiskAssessmentService`: every method is a
``@staticmethod``, authorization is ``require_trusted_context`` ->
``require_permission`` -> ``require_project_access``, queries are project-scoped,
and every mutation writes an ``AuditLog`` row in the caller's transaction
(``AuditLogger.log_action`` never commits).

The service does NOT implement a second risk engine: material asset changes
reuse :meth:`RiskAssessmentService._record_trigger` to flag linked risks for
review/reassessment.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from iso_assistant.asset.contracts import (
    AssetControlLinkView,
    AssetError,
    AssetEvidenceLinkView,
    AssetHistoryEntry,
    AssetIntegrityError,
    AssetNotFoundError,
    AssetRelationshipView,
    AssetRiskContext,
    AssetRiskLinkView,
    AssetSummary,
    AssetTransitionError,
    AssetView,
    LinkableRisk,
    RiskAssetContext,
)
from iso_assistant.constants import (
    ASSET_STATUS_TRANSITIONS,
    AssetCategory,
    AssetCriticality,
    AssetLifecycleStatus,
    AssetRelationshipType,
    AssetRiskRelationType,
    AuditAction,
    InformationClassification,
    Permission,
)
from iso_assistant.db.models import (
    AssetControlLink,
    AssetEvidenceLink,
    AssetRelationship,
    AssetRiskLink,
    ControlImplementation,
    InformationAsset,
    ISOControl,
    LocalUser,
    PassageEvidence,
    ProjectMembership,
    Risk,
)
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.security.audit_logger import AuditLogger

_ASSET_CATEGORIES = {c.value for c in AssetCategory}
_ASSET_STATUSES = {s.value for s in AssetLifecycleStatus}
_RELATIONSHIP_TYPES = {r.value for r in AssetRelationshipType}
_RISK_RELATION_TYPES = {r.value for r in AssetRiskRelationType}
_CLASSIFICATIONS = {c.value for c in InformationClassification}
_CRITICALITIES = {c.value for c in AssetCriticality}

# Fields whose change is material to risk context and therefore triggers review
# of linked risks (TASK 7.6.1 section 7).
_MATERIAL_FIELDS = (
    "business_criticality",
    "confidentiality",
    "integrity",
    "availability",
    "owner_user_id",
    "custodian_user_id",
    "status",
)


def _now() -> datetime:
    return datetime.now(UTC)


def _loads(value: str | None) -> list:
    if not value:
        return []
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return []
    return data if isinstance(data, list) else []


def _dumps(value: list) -> str:
    return json.dumps(value)


def _sync_affected_assets(risk: Risk, asset_ids: list[str]) -> None:
    """Keep ``Risk.affected_assets_json`` consistent with asset_risk_links.

    ``asset_ids`` is the authoritative set of linked asset ids for the risk; the
    legacy free-text column is rewritten to exactly that set (order-preserving,
    de-duplicated) so the two representations never diverge.
    """
    deduped = list(dict.fromkeys(asset_ids))
    risk.affected_assets_json = _dumps(deduped)


class AssetInventoryService:
    """Managed asset inventory with risk/control/evidence integration."""

    # ------------------------------------------------------------------
    # Authorization / scoping helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _trusted(db: Session, user_context: UserContext, permission: Permission) -> UserContext:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(permission)
        return trusted

    @staticmethod
    def _get_scoped(db: Session, project_id: str, asset_id: str) -> InformationAsset:
        asset = (
            db.query(InformationAsset)
            .filter(
                InformationAsset.id == asset_id,
                InformationAsset.project_id == project_id,
            )
            .one_or_none()
        )
        if asset is None:
            raise AssetNotFoundError(
                f"Asset '{asset_id}' was not found in project '{project_id}'."
            )
        return asset

    @staticmethod
    def _validate_project_user(db: Session, project_id: str, user_id: str) -> None:
        user = (
            db.query(LocalUser)
            .filter(LocalUser.id == user_id, LocalUser.is_active.is_(True))
            .one_or_none()
        )
        membership = (
            db.query(ProjectMembership)
            .filter(
                ProjectMembership.project_id == project_id,
                ProjectMembership.user_id == user_id,
                ProjectMembership.status == "ACTIVE",
            )
            .one_or_none()
        )
        if user is None or membership is None:
            raise AssetIntegrityError(
                "Responsible user is not an active member of this organization."
            )

    @staticmethod
    def _validate_code(db: Session, project_id: str, asset_code: str, *, exclude_id: str | None = None) -> None:
        code = asset_code.strip()
        if not code:
            raise AssetIntegrityError("Asset code must not be empty.")
        query = db.query(InformationAsset).filter(
            InformationAsset.project_id == project_id,
            InformationAsset.asset_code == code,
        )
        if exclude_id is not None:
            query = query.filter(InformationAsset.id != exclude_id)
        if query.first() is not None:
            raise AssetIntegrityError(
                f"Asset code '{code}' already exists in this organization."
            )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @staticmethod
    def create_asset(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        asset_code: str,
        name: str,
        description: str = "",
        category: str = AssetCategory.OTHER.value,
        asset_type: str = "",
        owner_user_id: str | None = None,
        custodian_user_id: str | None = None,
        organizational_area: str = "",
        registration_source: str = "MANUAL",
        confidentiality: str = "",
        integrity: str = "",
        availability: str = "",
        business_criticality: str = "",
        information_classification: str = "",
        regulatory_relevance: str = "",
    ) -> AssetView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        if not name.strip():
            raise AssetIntegrityError("Asset name must not be empty.")
        if category not in _ASSET_CATEGORIES:
            raise AssetIntegrityError(f"Unknown asset category '{category}'.")
        if information_classification and information_classification not in _CLASSIFICATIONS:
            raise AssetIntegrityError(
                f"Unknown information classification '{information_classification}'."
            )
        if business_criticality and business_criticality not in _CRITICALITIES:
            raise AssetIntegrityError(
                f"Unknown business criticality '{business_criticality}'."
            )
        AssetInventoryService._validate_code(db, project_id, asset_code)
        if owner_user_id:
            AssetInventoryService._validate_project_user(db, project_id, owner_user_id)
        if custodian_user_id:
            AssetInventoryService._validate_project_user(db, project_id, custodian_user_id)

        asset = InformationAsset(
            project_id=project_id,
            asset_code=asset_code.strip(),
            name=name.strip(),
            description=description,
            category=category,
            asset_type=asset_type,
            owner_user_id=owner_user_id,
            custodian_user_id=custodian_user_id,
            organizational_area=organizational_area,
            registration_source=registration_source,
            confidentiality=confidentiality,
            integrity=integrity,
            availability=availability,
            business_criticality=business_criticality,
            information_classification=information_classification,
            regulatory_relevance=regulatory_relevance,
            status=AssetLifecycleStatus.DRAFT.value,
            created_by=trusted.user_id,
        )
        db.add(asset)
        db.flush()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_CREATED,
            "InformationAsset",
            asset.id,
            trusted.user_id,
            new_state={"asset_code": asset.asset_code, "name": asset.name, "category": category},
        )
        db.flush()
        return AssetInventoryService._to_view(asset)

    @staticmethod
    def update_asset(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        category: str | None = None,
        asset_type: str | None = None,
        owner_user_id: str | None = None,
        custodian_user_id: str | None = None,
        clear_owner: bool = False,
        clear_custodian: bool = False,
        organizational_area: str | None = None,
        confidentiality: str | None = None,
        integrity: str | None = None,
        availability: str | None = None,
        business_criticality: str | None = None,
        information_classification: str | None = None,
        regulatory_relevance: str | None = None,
    ) -> AssetView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        asset = AssetInventoryService._get_scoped(db, project_id, asset_id)
        if asset.status == AssetLifecycleStatus.DISPOSED.value:
            raise AssetTransitionError("A disposed asset cannot be edited.")

        previous = AssetInventoryService._material_state(asset)
        if category is not None and category not in _ASSET_CATEGORIES:
            raise AssetIntegrityError(f"Unknown asset category '{category}'.")
        if (
            information_classification is not None
            and information_classification
            and information_classification not in _CLASSIFICATIONS
        ):
            raise AssetIntegrityError(
                f"Unknown information classification '{information_classification}'."
            )
        if business_criticality is not None and business_criticality not in _CRITICALITIES:
            raise AssetIntegrityError(
                f"Unknown business criticality '{business_criticality}'."
            )
        if clear_owner and owner_user_id is not None:
            raise AssetIntegrityError(
                "clear_owner cannot be combined with owner_user_id."
            )
        if clear_custodian and custodian_user_id is not None:
            raise AssetIntegrityError(
                "clear_custodian cannot be combined with custodian_user_id."
            )
        if owner_user_id:
            AssetInventoryService._validate_project_user(db, project_id, owner_user_id)
        if custodian_user_id:
            AssetInventoryService._validate_project_user(db, project_id, custodian_user_id)

        if name is not None:
            if not name.strip():
                raise AssetIntegrityError("Asset name must not be empty.")
            asset.name = name.strip()
        if description is not None:
            asset.description = description
        if category is not None:
            asset.category = category
        if asset_type is not None:
            asset.asset_type = asset_type
        if clear_owner:
            asset.owner_user_id = None
        elif owner_user_id is not None:
            asset.owner_user_id = owner_user_id
        if clear_custodian:
            asset.custodian_user_id = None
        elif custodian_user_id is not None:
            asset.custodian_user_id = custodian_user_id
        if organizational_area is not None:
            asset.organizational_area = organizational_area
        if confidentiality is not None:
            asset.confidentiality = confidentiality
        if integrity is not None:
            asset.integrity = integrity
        if availability is not None:
            asset.availability = availability
        if business_criticality is not None:
            asset.business_criticality = business_criticality
        if information_classification is not None:
            asset.information_classification = information_classification
        if regulatory_relevance is not None:
            asset.regulatory_relevance = regulatory_relevance

        asset.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_UPDATED,
            "InformationAsset",
            asset.id,
            trusted.user_id,
            previous_state={
                "owner_user_id": previous.get("owner_user_id"),
                "custodian_user_id": previous.get("custodian_user_id"),
                "business_criticality": previous.get("business_criticality"),
            },
            new_state={
                "asset_code": asset.asset_code,
                "name": asset.name,
                "owner_user_id": asset.owner_user_id,
                "custodian_user_id": asset.custodian_user_id,
                "business_criticality": asset.business_criticality,
            },
        )
        AssetInventoryService._trigger_material_change(
            db, project_id, asset, previous, trusted.user_id
        )
        db.flush()
        return AssetInventoryService._to_view(asset)

    @staticmethod
    def change_status(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        new_status: str,
        *,
        reason: str = "",
    ) -> AssetView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        asset = AssetInventoryService._get_scoped(db, project_id, asset_id)
        if new_status not in _ASSET_STATUSES:
            raise AssetTransitionError(f"Unknown asset status '{new_status}'.")
        allowed = ASSET_STATUS_TRANSITIONS.get(asset.status, set())
        if new_status not in allowed:
            raise AssetTransitionError(
                f"Transition from '{asset.status}' to '{new_status}' is not allowed."
            )
        previous = AssetInventoryService._material_state(asset)
        old_status = asset.status
        asset.status = new_status
        if new_status == AssetLifecycleStatus.DISPOSED.value:
            asset.archived_at = _now()
        asset.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_STATUS_CHANGED,
            "InformationAsset",
            asset.id,
            trusted.user_id,
            previous_state={"status": old_status},
            new_state={"status": new_status, "reason": reason},
        )
        AssetInventoryService._trigger_material_change(
            db, project_id, asset, previous, trusted.user_id, extra_reason=reason
        )
        db.flush()
        return AssetInventoryService._to_view(asset)

    @staticmethod
    def archive_asset(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        *,
        reason: str = "",
    ) -> AssetView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        asset = AssetInventoryService._get_scoped(db, project_id, asset_id)
        if asset.status in (
            AssetLifecycleStatus.DISPOSED.value,
            AssetLifecycleStatus.INACTIVE.value,
        ):
            raise AssetTransitionError(
                f"Asset in status '{asset.status}' cannot be archived again."
            )
        previous = AssetInventoryService._material_state(asset)
        old_status = asset.status
        asset.status = AssetLifecycleStatus.INACTIVE.value
        asset.archived_at = _now()
        asset.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_ARCHIVED,
            "InformationAsset",
            asset.id,
            trusted.user_id,
            previous_state={"status": old_status},
            new_state={"status": asset.status, "reason": reason},
        )
        AssetInventoryService._trigger_material_change(
            db, project_id, asset, previous, trusted.user_id, extra_reason=reason
        )
        db.flush()
        return AssetInventoryService._to_view(asset)

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    @staticmethod
    def list_assets(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        category: str | None = None,
        status: str | None = None,
        owner_user_id: str | None = None,
        business_criticality: str | None = None,
    ) -> list[AssetSummary]:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        query = db.query(InformationAsset).filter(
            InformationAsset.project_id == project_id
        )
        if category:
            query = query.filter(InformationAsset.category == category)
        if status:
            query = query.filter(InformationAsset.status == status)
        if owner_user_id:
            query = query.filter(InformationAsset.owner_user_id == owner_user_id)
        if business_criticality:
            query = query.filter(
                InformationAsset.business_criticality == business_criticality
            )
        rows = query.order_by(InformationAsset.asset_code.asc()).all()
        return [AssetInventoryService._to_summary(row) for row in rows]

    @staticmethod
    def get_asset(
        db: Session, user_context: UserContext, project_id: str, asset_id: str
    ) -> AssetView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        asset = AssetInventoryService._get_scoped(db, project_id, asset_id)
        return AssetInventoryService._to_view(asset)

    @staticmethod
    def get_asset_risk_context(
        db: Session, user_context: UserContext, project_id: str, asset_id: str
    ) -> AssetRiskContext:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        asset = AssetInventoryService._get_scoped(db, project_id, asset_id)
        relationships = (
            db.query(AssetRelationship)
            .filter(
                AssetRelationship.project_id == project_id,
                AssetRelationship.asset_id == asset_id,
            )
            .order_by(AssetRelationship.created_at.asc())
            .all()
        )
        rel_views: list[AssetRelationshipView] = []
        for rel in relationships:
            related = AssetInventoryService._get_scoped(db, project_id, rel.related_asset_id)
            rel_views.append(
                AssetRelationshipView(
                    relationship_id=rel.id,
                    asset_id=rel.asset_id,
                    related_asset_id=rel.related_asset_id,
                    related_asset_code=related.asset_code,
                    related_asset_name=related.name,
                    relationship_type=rel.relationship_type,
                    rationale=rel.rationale,
                    created_by=rel.created_by,
                    created_at=rel.created_at,
                )
            )
        risk_links = (
            db.query(AssetRiskLink)
            .filter(
                AssetRiskLink.project_id == project_id,
                AssetRiskLink.asset_id == asset_id,
            )
            .order_by(AssetRiskLink.created_at.asc())
            .all()
        )
        risk_views: list[AssetRiskLinkView] = []
        for link in risk_links:
            risk = (
                db.query(Risk)
                .filter(Risk.id == link.risk_id, Risk.project_id == project_id)
                .one_or_none()
            )
            if risk is None:
                continue
            risk_views.append(
                AssetRiskLinkView(
                    link_id=link.id,
                    risk_id=risk.id,
                    risk_title=risk.title,
                    risk_status=risk.treatment_status,
                    inherent_risk_level=risk.inherent_risk_level,
                    residual_risk_level=risk.residual_risk_level,
                    treatment_status=risk.treatment_status,
                    relation_type=link.relation_type,
                    rationale=link.rationale,
                    created_by=link.created_by,
                    created_at=link.created_at,
                )
            )
        control_links = (
            db.query(AssetControlLink)
            .filter(
                AssetControlLink.project_id == project_id,
                AssetControlLink.asset_id == asset_id,
            )
            .order_by(AssetControlLink.created_at.asc())
            .all()
        )
        control_views: list[AssetControlLinkView] = []
        for link in control_links:
            control = (
                db.query(ISOControl)
                .filter(ISOControl.id == link.control_id)
                .one_or_none()
            )
            implementation = (
                db.query(ControlImplementation)
                .filter(
                    ControlImplementation.project_id == project_id,
                    ControlImplementation.control_id == link.control_id,
                )
                .one_or_none()
            )
            control_views.append(
                AssetControlLinkView(
                    link_id=link.id,
                    control_id=link.control_id,
                    control_title=control.title if control else None,
                    purpose=link.purpose,
                    provenance=link.provenance,
                    implementation_status=(
                        implementation.implementation_status
                        if implementation is not None
                        else None
                    ),
                    created_by=link.created_by,
                    created_at=link.created_at,
                )
            )
        evidence_links = (
            db.query(AssetEvidenceLink)
            .filter(
                AssetEvidenceLink.project_id == project_id,
                AssetEvidenceLink.asset_id == asset_id,
            )
            .order_by(AssetEvidenceLink.created_at.asc())
            .all()
        )
        evidence_views = [
            AssetEvidenceLinkView(
                link_id=link.id,
                passage_evidence_id=link.passage_evidence_id,
                purpose=link.purpose,
                provenance=link.provenance,
                created_by=link.created_by,
                created_at=link.created_at,
            )
            for link in evidence_links
        ]
        return AssetRiskContext(
            asset=AssetInventoryService._to_view(asset),
            relationships=rel_views,
            risks=risk_views,
            controls=control_views,
            evidence=evidence_views,
        )

    @staticmethod
    def assets_for_risk(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> RiskAssetContext:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        risk = (
            db.query(Risk)
            .filter(Risk.id == risk_id, Risk.project_id == project_id)
            .one_or_none()
        )
        if risk is None:
            raise AssetNotFoundError(
                f"Risk '{risk_id}' was not found in project '{project_id}'."
            )
        links = (
            db.query(AssetRiskLink)
            .filter(
                AssetRiskLink.project_id == project_id,
                AssetRiskLink.risk_id == risk_id,
            )
            .order_by(AssetRiskLink.created_at.asc())
            .all()
        )
        summaries: list[AssetSummary] = []
        for link in links:
            asset = AssetInventoryService._get_scoped(db, project_id, link.asset_id)
            summaries.append(AssetInventoryService._to_summary(asset))
        return RiskAssetContext(risk_id=risk_id, assets=summaries)

    @staticmethod
    def list_linkable_risks(
        db: Session, user_context: UserContext, project_id: str
    ) -> list[LinkableRisk]:
        """Return project risks selectable for linking (UI read model).

        Enforces RBAC and project isolation in the service so the UI never
        queries the ``Risk`` ORM directly.
        """
        trusted = AssetInventoryService._trusted(db, user_context, Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        rows = (
            db.query(Risk)
            .filter(Risk.project_id == project_id)
            .order_by(Risk.created_at.desc())
            .all()
        )
        return [
            LinkableRisk(
                risk_id=r.id, title=r.title, treatment_status=r.treatment_status
            )
            for r in rows
        ]

    @staticmethod
    def get_history(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
    ) -> list[AssetHistoryEntry]:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        rows = AuditLogger.get_entity_history(
            db, "InformationAsset", asset_id, project_id, user_context=trusted
        )
        entries: list[AssetHistoryEntry] = []
        for row in rows:
            new_state = json.loads(row.new_state) if row.new_state else None
            entries.append(
                AssetHistoryEntry(
                    action=row.action,
                    performed_by=row.performed_by,
                    timestamp=row.timestamp,
                    comment=row.comment,
                    new_state=new_state,
                )
            )
        return entries

    # ------------------------------------------------------------------
    # Relationships (asset <-> asset)
    # ------------------------------------------------------------------

    @staticmethod
    def add_relationship(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        related_asset_id: str,
        relationship_type: str,
        *,
        rationale: str = "",
    ) -> AssetRelationshipView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        if relationship_type not in _RELATIONSHIP_TYPES:
            raise AssetIntegrityError(
                f"Unknown relationship type '{relationship_type}'."
            )
        if asset_id == related_asset_id:
            raise AssetIntegrityError("An asset cannot be related to itself.")
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        related = AssetInventoryService._get_scoped(db, project_id, related_asset_id)
        existing = (
            db.query(AssetRelationship)
            .filter(
                AssetRelationship.project_id == project_id,
                AssetRelationship.asset_id == asset_id,
                AssetRelationship.related_asset_id == related_asset_id,
                AssetRelationship.relationship_type == relationship_type,
            )
            .one_or_none()
        )
        if existing is not None:
            raise AssetIntegrityError("This relationship already exists.")
        if relationship_type == AssetRelationshipType.PARENT_CHILD.value:
            # asset_id is the parent; related_asset_id is the child.
            AssetInventoryService._assert_no_cycle(
                db, project_id, asset_id, related_asset_id
            )
        rel = AssetRelationship(
            project_id=project_id,
            asset_id=asset_id,
            related_asset_id=related_asset_id,
            relationship_type=relationship_type,
            rationale=rationale,
            created_by=trusted.user_id,
        )
        db.add(rel)
        db.flush()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_RELATIONSHIP_ADDED,
            "AssetRelationship",
            rel.id,
            trusted.user_id,
            new_state={
                "asset_id": asset_id,
                "related_asset_id": related_asset_id,
                "relationship_type": relationship_type,
            },
        )
        db.flush()
        return AssetRelationshipView(
            relationship_id=rel.id,
            asset_id=rel.asset_id,
            related_asset_id=rel.related_asset_id,
            related_asset_code=related.asset_code,
            related_asset_name=related.name,
            relationship_type=rel.relationship_type,
            rationale=rel.rationale,
            created_by=rel.created_by,
            created_at=rel.created_at,
        )

    @staticmethod
    def remove_relationship(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        relationship_id: str,
    ) -> None:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        rel = (
            db.query(AssetRelationship)
            .filter(
                AssetRelationship.id == relationship_id,
                AssetRelationship.project_id == project_id,
                AssetRelationship.asset_id == asset_id,
            )
            .one_or_none()
        )
        if rel is None:
            raise AssetNotFoundError("Relationship not found for this asset.")
        state = {
            "asset_id": rel.asset_id,
            "related_asset_id": rel.related_asset_id,
            "relationship_type": rel.relationship_type,
        }
        db.delete(rel)
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_RELATIONSHIP_REMOVED,
            "AssetRelationship",
            relationship_id,
            trusted.user_id,
            previous_state=state,
        )
        db.flush()

    @staticmethod
    def _assert_no_cycle(
        db: Session, project_id: str, parent_id: str, child_id: str
    ) -> None:
        """Reject a PARENT_CHILD link that would create a cycle.

        The new edge ``parent_id -> child_id`` (``child_id`` is the parent of
        ``parent_id``) is a cycle if ``child_id`` can already reach
        ``parent_id`` by following existing PARENT_CHILD edges downward
        (``relationship.asset_id`` is the parent, ``related_asset_id`` the child).
        """
        seen: set[str] = set()
        stack = [child_id]
        while stack:
            current = stack.pop()
            if current == parent_id:
                raise AssetIntegrityError(
                    "The requested parent/child link would create a cycle."
                )
            if current in seen:
                continue
            seen.add(current)
            children = (
                db.query(AssetRelationship)
                .filter(
                    AssetRelationship.project_id == project_id,
                    AssetRelationship.relationship_type
                    == AssetRelationshipType.PARENT_CHILD.value,
                    AssetRelationship.asset_id == current,
                )
                .all()
            )
            for child in children:
                stack.append(child.related_asset_id)

    # ------------------------------------------------------------------
    # Risk integration
    # ------------------------------------------------------------------

    @staticmethod
    def link_risk(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        risk_id: str,
        *,
        relation_type: str = AssetRiskRelationType.AFFECTS.value,
        rationale: str = "",
    ) -> AssetRiskLinkView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        if relation_type not in _RISK_RELATION_TYPES:
            raise AssetIntegrityError(f"Unknown risk relation type '{relation_type}'.")
        asset = AssetInventoryService._get_scoped(db, project_id, asset_id)
        risk = (
            db.query(Risk)
            .filter(Risk.id == risk_id, Risk.project_id == project_id)
            .one_or_none()
        )
        if risk is None:
            raise AssetNotFoundError(
                f"Risk '{risk_id}' was not found in project '{project_id}'."
            )
        existing = (
            db.query(AssetRiskLink)
            .filter(
                AssetRiskLink.project_id == project_id,
                AssetRiskLink.asset_id == asset_id,
                AssetRiskLink.risk_id == risk_id,
            )
            .one_or_none()
        )
        if existing is not None:
            raise AssetIntegrityError("This asset is already linked to the risk.")
        link = AssetRiskLink(
            project_id=project_id,
            asset_id=asset_id,
            risk_id=risk_id,
            relation_type=relation_type,
            rationale=rationale,
            created_by=trusted.user_id,
        )
        db.add(link)
        db.flush()
        # Keep the legacy free-text affected_assets_json in sync with the
        # authoritative asset_risk_links set for this risk.
        linked_ids = [
            row.asset_id
            for row in db.query(AssetRiskLink)
            .filter(
                AssetRiskLink.project_id == project_id,
                AssetRiskLink.risk_id == risk_id,
            )
            .all()
        ]
        _sync_affected_assets(risk, linked_ids)
        db.flush()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_RISK_LINKED,
            "AssetRiskLink",
            link.id,
            trusted.user_id,
            new_state={
                "asset_id": asset_id,
                "risk_id": risk_id,
                "relation_type": relation_type,
            },
        )
        from iso_assistant.services.risk_assessment_service import RiskAssessmentService

        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="ASSET_RISK_LINKED",
            reason=f"Asset '{asset.asset_code}' linked to this risk.",
            source_type="InformationAsset",
            source_id=asset.id,
            created_by=trusted.user_id,
        )
        db.flush()
        return AssetRiskLinkView(
            link_id=link.id,
            risk_id=risk.id,
            risk_title=risk.title,
            risk_status=risk.treatment_status,
            inherent_risk_level=risk.inherent_risk_level,
            residual_risk_level=risk.residual_risk_level,
            treatment_status=risk.treatment_status,
            relation_type=link.relation_type,
            rationale=link.rationale,
            created_by=link.created_by,
            created_at=link.created_at,
        )

    @staticmethod
    def unlink_risk(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        risk_id: str,
    ) -> None:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        risk = (
            db.query(Risk)
            .filter(Risk.id == risk_id, Risk.project_id == project_id)
            .one_or_none()
        )
        if risk is None:
            raise AssetNotFoundError(
                f"Risk '{risk_id}' was not found in project '{project_id}'."
            )
        link = (
            db.query(AssetRiskLink)
            .filter(
                AssetRiskLink.project_id == project_id,
                AssetRiskLink.asset_id == asset_id,
                AssetRiskLink.risk_id == risk_id,
            )
            .one_or_none()
        )
        if link is None:
            raise AssetNotFoundError("This asset is not linked to the risk.")
        db.delete(link)
        db.flush()
        remaining_ids = [
            row.asset_id
            for row in db.query(AssetRiskLink)
            .filter(
                AssetRiskLink.project_id == project_id,
                AssetRiskLink.risk_id == risk_id,
            )
            .all()
        ]
        _sync_affected_assets(risk, remaining_ids)
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_RISK_UNLINKED,
            "AssetRiskLink",
            link.id,
            trusted.user_id,
            previous_state={"asset_id": asset_id, "risk_id": risk_id},
        )
        from iso_assistant.services.risk_assessment_service import RiskAssessmentService

        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="ASSET_RISK_UNLINKED",
            reason=f"Asset '{asset_id}' unlinked from this risk.",
            source_type="InformationAsset",
            source_id=asset_id,
            created_by=trusted.user_id,
        )
        db.flush()

    # ------------------------------------------------------------------
    # Control / Evidence integration
    # ------------------------------------------------------------------

    @staticmethod
    def link_control(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        control_id: str,
        *,
        purpose: str = "",
        provenance: str = "MANUAL",
    ) -> AssetControlLinkView:
        """Associate an asset with an ISO control (catalog entry).

        This creates a *catalog association* only. It does not require, create,
        mutate or delete a :class:`ControlImplementation`, and it does not change
        SoA applicability. Implementation status is surfaced separately (read-only)
        in :meth:`get_asset_risk_context`.
        """
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        control = (
            db.query(ISOControl)
            .filter(ISOControl.id == control_id)
            .one_or_none()
        )
        if control is None:
            raise AssetNotFoundError(
                f"Control '{control_id}' was not found in project '{project_id}'."
            )
        existing = (
            db.query(AssetControlLink)
            .filter(
                AssetControlLink.project_id == project_id,
                AssetControlLink.asset_id == asset_id,
                AssetControlLink.control_id == control_id,
            )
            .one_or_none()
        )
        if existing is not None:
            raise AssetIntegrityError("This asset is already linked to the control.")
        link = AssetControlLink(
            project_id=project_id,
            asset_id=asset_id,
            control_id=control_id,
            purpose=purpose,
            provenance=provenance,
            created_by=trusted.user_id,
        )
        db.add(link)
        db.flush()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_CONTROL_LINKED,
            "AssetControlLink",
            link.id,
            trusted.user_id,
            new_state={"asset_id": asset_id, "control_id": control_id},
        )
        db.flush()
        return AssetControlLinkView(
            link_id=link.id,
            control_id=link.control_id,
            control_title=control.title,
            purpose=link.purpose,
            provenance=link.provenance,
            created_by=link.created_by,
            created_at=link.created_at,
        )

    @staticmethod
    def unlink_control(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        control_id: str,
    ) -> None:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        link = (
            db.query(AssetControlLink)
            .filter(
                AssetControlLink.project_id == project_id,
                AssetControlLink.asset_id == asset_id,
                AssetControlLink.control_id == control_id,
            )
            .one_or_none()
        )
        if link is None:
            raise AssetNotFoundError("This asset is not linked to the control.")
        db.delete(link)
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_CONTROL_UNLINKED,
            "AssetControlLink",
            link.id,
            trusted.user_id,
            previous_state={"asset_id": asset_id, "control_id": control_id},
        )
        db.flush()

    @staticmethod
    def link_evidence(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        passage_evidence_id: str,
        *,
        purpose: str = "",
        provenance: str = "MANUAL",
    ) -> AssetEvidenceLinkView:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        evidence = (
            db.query(PassageEvidence)
            .filter(
                PassageEvidence.id == passage_evidence_id,
                PassageEvidence.project_id == project_id,
            )
            .one_or_none()
        )
        if evidence is None:
            raise AssetNotFoundError(
                f"Passage evidence '{passage_evidence_id}' was not found in project "
                f"'{project_id}'."
            )
        existing = (
            db.query(AssetEvidenceLink)
            .filter(
                AssetEvidenceLink.project_id == project_id,
                AssetEvidenceLink.asset_id == asset_id,
                AssetEvidenceLink.passage_evidence_id == passage_evidence_id,
            )
            .one_or_none()
        )
        if existing is not None:
            raise AssetIntegrityError(
                "This asset is already linked to the evidence."
            )
        link = AssetEvidenceLink(
            project_id=project_id,
            asset_id=asset_id,
            passage_evidence_id=passage_evidence_id,
            purpose=purpose,
            provenance=provenance,
            created_by=trusted.user_id,
        )
        db.add(link)
        db.flush()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_EVIDENCE_LINKED,
            "AssetEvidenceLink",
            link.id,
            trusted.user_id,
            new_state={
                "asset_id": asset_id,
                "passage_evidence_id": passage_evidence_id,
            },
        )
        db.flush()
        return AssetEvidenceLinkView(
            link_id=link.id,
            passage_evidence_id=link.passage_evidence_id,
            purpose=link.purpose,
            provenance=link.provenance,
            created_by=link.created_by,
            created_at=link.created_at,
        )

    @staticmethod
    def unlink_evidence(
        db: Session,
        user_context: UserContext,
        project_id: str,
        asset_id: str,
        passage_evidence_id: str,
    ) -> None:
        trusted = AssetInventoryService._trusted(db, user_context, Permission.MANAGE_ASSETS)
        trusted.require_project_access(project_id)
        AssetInventoryService._get_scoped(db, project_id, asset_id)
        link = (
            db.query(AssetEvidenceLink)
            .filter(
                AssetEvidenceLink.project_id == project_id,
                AssetEvidenceLink.asset_id == asset_id,
                AssetEvidenceLink.passage_evidence_id == passage_evidence_id,
            )
            .one_or_none()
        )
        if link is None:
            raise AssetNotFoundError("This asset is not linked to the evidence.")
        db.delete(link)
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSET_EVIDENCE_UNLINKED,
            "AssetEvidenceLink",
            link.id,
            trusted.user_id,
            previous_state={
                "asset_id": asset_id,
                "passage_evidence_id": passage_evidence_id,
            },
        )
        db.flush()

    # ------------------------------------------------------------------
    # Material-change / reassessment
    # ------------------------------------------------------------------

    @staticmethod
    def _material_state(asset: InformationAsset) -> dict:
        return {field: getattr(asset, field) for field in _MATERIAL_FIELDS}

    @staticmethod
    def _trigger_material_change(
        db: Session,
        project_id: str,
        asset: InformationAsset,
        previous: dict,
        user_id: str,
        *,
        extra_reason: str = "",
    ) -> None:
        """Flag linked risks for review when a material field changed.

        Reuses the existing reassessment-trigger mechanism; it never re-scores
        risks and never mutates historical snapshots or acceptance decisions.
        """
        changed = [
            field
            for field in _MATERIAL_FIELDS
            if previous.get(field) != getattr(asset, field)
        ]
        if not changed:
            return
        links = (
            db.query(AssetRiskLink)
            .filter(
                AssetRiskLink.project_id == project_id,
                AssetRiskLink.asset_id == asset.id,
            )
            .all()
        )
        if not links:
            return
        from iso_assistant.services.risk_assessment_service import RiskAssessmentService

        reason = (
            f"Asset '{asset.asset_code}' changed: {', '.join(changed)}."
            + (f" {extra_reason}" if extra_reason else "")
        )
        for link in links:
            risk = (
                db.query(Risk)
                .filter(Risk.id == link.risk_id, Risk.project_id == project_id)
                .one_or_none()
            )
            if risk is None:
                continue
            RiskAssessmentService._record_trigger(
                db,
                risk,
                event_type="ASSET_CONTEXT_CHANGED",
                reason=reason,
                source_type="InformationAsset",
                source_id=asset.id,
                created_by=user_id,
                old_version=json.dumps(previous, sort_keys=True, default=str),
                new_version=json.dumps(
                    AssetInventoryService._material_state(asset),
                    sort_keys=True,
                    default=str,
                ),
            )

    # ------------------------------------------------------------------
    # View builders
    # ------------------------------------------------------------------

    @staticmethod
    def _to_summary(asset: InformationAsset) -> AssetSummary:
        return AssetSummary(
            asset_id=asset.id,
            asset_code=asset.asset_code,
            name=asset.name,
            category=asset.category,
            asset_type=asset.asset_type,
            status=asset.status,
            owner_user_id=asset.owner_user_id,
            custodian_user_id=asset.custodian_user_id,
            business_criticality=asset.business_criticality,
            information_classification=asset.information_classification,
            confidentiality=asset.confidentiality,
            integrity=asset.integrity,
            availability=asset.availability,
            created_at=asset.created_at,
            updated_at=asset.updated_at,
        )

    @staticmethod
    def _to_view(asset: InformationAsset) -> AssetView:
        return AssetView(
            asset_id=asset.id,
            project_id=asset.project_id,
            asset_code=asset.asset_code,
            name=asset.name,
            description=asset.description,
            category=asset.category,
            asset_type=asset.asset_type,
            owner_user_id=asset.owner_user_id,
            custodian_user_id=asset.custodian_user_id,
            organizational_area=asset.organizational_area,
            registration_source=asset.registration_source,
            confidentiality=asset.confidentiality,
            integrity=asset.integrity,
            availability=asset.availability,
            business_criticality=asset.business_criticality,
            information_classification=asset.information_classification,
            regulatory_relevance=asset.regulatory_relevance,
            status=asset.status,
            archived_at=asset.archived_at,
            created_by=asset.created_by,
            created_at=asset.created_at,
            updated_at=asset.updated_at,
        )


__all__ = ["AssetInventoryService"]