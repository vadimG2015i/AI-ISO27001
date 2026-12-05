"""Asset Inventory service tests (TASK 7.6.1).

Covers lifecycle, ownership, relationships, risk/control/evidence integration,
material-change reassessment triggers, tenant isolation, RBAC and audit.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssetControlLink,
    AssetEvidenceLink,
    AssetRelationship,
    AssetRiskLink,
    AuditLog,
    InformationAsset,
    ISOControl,
    PassageEvidence,
    Project,
    Risk,
    RiskReassessmentTrigger,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.asset.contracts import (
    AssetIntegrityError,
    AssetNotFoundError,
    AssetTransitionError,
)
from iso_assistant.services.asset_inventory_service import AssetInventoryService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from tests.conftest import make_user_context


def _ctx(db, project_id, user_id="u-admin", role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def _asset(db, ctx, project_id, *, code="ASSET-1", name="Payroll DB", **kw):
    return AssetInventoryService.create_asset(
        db, ctx, project_id, asset_code=code, name=name, **kw
    )


def _risk(db, ctx, project_id, *, title="Risk 1"):
    return RiskAssessmentService.create_risk(
        db, ctx, project_id, title=title, risk_category="Operational"
    )


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


def test_create_and_get_asset(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    fetched = AssetInventoryService.get_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id
    )
    assert fetched.asset_code == "ASSET-1"
    assert fetched.status == "DRAFT"


def test_update_asset(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    updated = AssetInventoryService.update_asset(
        in_memory_db,
        ctx,
        sample_project.id,
        asset.asset_id,
        name="Payroll DB (updated)",
        business_criticality="High",
    )
    in_memory_db.commit()
    assert updated.name == "Payroll DB (updated)"
    assert updated.business_criticality == "High"


def test_status_transition_valid(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    active = AssetInventoryService.change_status(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "ACTIVE"
    )
    in_memory_db.commit()
    assert active.status == "ACTIVE"


def test_status_transition_invalid_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    # DRAFT -> UNDER_REVIEW is not allowed.
    with pytest.raises(AssetTransitionError):
        AssetInventoryService.change_status(
            in_memory_db, ctx, sample_project.id, asset.asset_id, "UNDER_REVIEW"
        )


def test_archive_asset(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    archived = AssetInventoryService.archive_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id
    )
    in_memory_db.commit()
    assert archived.status == "INACTIVE"
    assert archived.archived_at is not None


def test_disposed_asset_editable_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.change_status(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "ACTIVE"
    )
    AssetInventoryService.change_status(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "DISPOSED"
    )
    in_memory_db.commit()
    with pytest.raises(AssetTransitionError):
        AssetInventoryService.update_asset(
            in_memory_db, ctx, sample_project.id, asset.asset_id, name="X"
        )


# ---------------------------------------------------------------------------
# Ownership
# ---------------------------------------------------------------------------


def test_owner_must_be_active_member(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    # owner is an active member created via make_user_context
    owner_ctx = _ctx(in_memory_db, sample_project.id, user_id="u-owner", role=UserRole.RISK_OWNER)
    asset = AssetInventoryService.create_asset(
        in_memory_db,
        ctx,
        sample_project.id,
        asset_code="ASSET-OWN",
        name="Owned",
        owner_user_id=owner_ctx.user_id,
    )
    in_memory_db.commit()
    assert asset.owner_user_id == "u-owner"


def test_owner_from_other_org_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    other_project = Project(name="Other", organization_name="Other Org")
    in_memory_db.add(other_project)
    in_memory_db.flush()
    foreign = _ctx(in_memory_db, other_project.id, user_id="u-foreign")
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.create_asset(
            in_memory_db,
            ctx,
            sample_project.id,
            asset_code="ASSET-X",
            name="X",
            owner_user_id=foreign.user_id,
        )


def test_inactive_user_owner_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    inactive = _ctx(in_memory_db, sample_project.id, user_id="u-inactive")
    # Deactivate the user and drop membership active status.
    from iso_assistant.db.models import LocalUser, ProjectMembership

    user = in_memory_db.query(LocalUser).filter(LocalUser.id == "u-inactive").one()
    user.is_active = False
    membership = (
        in_memory_db.query(ProjectMembership)
        .filter(ProjectMembership.user_id == "u-inactive")
        .one()
    )
    membership.status = "SUSPENDED"
    in_memory_db.flush()
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.create_asset(
            in_memory_db,
            ctx,
            sample_project.id,
            asset_code="ASSET-Y",
            name="Y",
            owner_user_id=inactive.user_id,
        )


# ---------------------------------------------------------------------------
# Relationships
# ---------------------------------------------------------------------------


def test_add_and_remove_relationship(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    a = _asset(in_memory_db, ctx, sample_project.id, code="A", name="A")
    b = _asset(in_memory_db, ctx, sample_project.id, code="B", name="B")
    in_memory_db.commit()
    rel = AssetInventoryService.add_relationship(
        in_memory_db, ctx, sample_project.id, a.asset_id, b.asset_id, "DEPENDS_ON"
    )
    in_memory_db.commit()
    assert rel.relationship_type == "DEPENDS_ON"
    AssetInventoryService.remove_relationship(
        in_memory_db, ctx, sample_project.id, a.asset_id, rel.relationship_id
    )
    in_memory_db.commit()
    remaining = (
        in_memory_db.query(AssetRelationship)
        .filter(AssetRelationship.project_id == sample_project.id)
        .count()
    )
    assert remaining == 0


def test_relationship_cross_tenant_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    a = _asset(in_memory_db, ctx, sample_project.id, code="A", name="A")
    other_project = Project(name="Other", organization_name="Other Org")
    in_memory_db.add(other_project)
    in_memory_db.flush()
    other_ctx = _ctx(in_memory_db, other_project.id, user_id="u-other")
    b = _asset(in_memory_db, other_ctx, other_project.id, code="B", name="B")
    in_memory_db.commit()
    with pytest.raises(AssetNotFoundError):
        AssetInventoryService.add_relationship(
            in_memory_db, ctx, sample_project.id, a.asset_id, b.asset_id, "DEPENDS_ON"
        )


def test_parent_child_cycle_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    a = _asset(in_memory_db, ctx, sample_project.id, code="A", name="A")
    b = _asset(in_memory_db, ctx, sample_project.id, code="B", name="B")
    c = _asset(in_memory_db, ctx, sample_project.id, code="C", name="C")
    in_memory_db.commit()
    # A parent B, B parent C
    AssetInventoryService.add_relationship(
        in_memory_db, ctx, sample_project.id, a.asset_id, b.asset_id, "PARENT_CHILD"
    )
    AssetInventoryService.add_relationship(
        in_memory_db, ctx, sample_project.id, b.asset_id, c.asset_id, "PARENT_CHILD"
    )
    in_memory_db.commit()
    # C parent A would create a cycle (A -> B -> C -> A).
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.add_relationship(
            in_memory_db, ctx, sample_project.id, c.asset_id, a.asset_id, "PARENT_CHILD"
        )


def test_relationship_unknown_type_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    a = _asset(in_memory_db, ctx, sample_project.id, code="A", name="A")
    b = _asset(in_memory_db, ctx, sample_project.id, code="B", name="B")
    in_memory_db.commit()
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.add_relationship(
            in_memory_db, ctx, sample_project.id, a.asset_id, b.asset_id, "NOPE"
        )


# ---------------------------------------------------------------------------
# Risk integration
# ---------------------------------------------------------------------------


def test_one_asset_many_risks(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    r1 = _risk(in_memory_db, ctx, sample_project.id, title="R1")
    r2 = _risk(in_memory_db, ctx, sample_project.id, title="R2")
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, r1.risk_id
    )
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, r2.risk_id
    )
    in_memory_db.commit()
    context = AssetInventoryService.get_asset_risk_context(
        in_memory_db, ctx, sample_project.id, asset.asset_id
    )
    assert len(context.risks) == 2


def test_one_risk_many_assets(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    a = _asset(in_memory_db, ctx, sample_project.id, code="A", name="A")
    b = _asset(in_memory_db, ctx, sample_project.id, code="B", name="B")
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, a.asset_id, risk.risk_id
    )
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, b.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    ctx_view = AssetInventoryService.assets_for_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    assert len(ctx_view.assets) == 2


def test_link_risk_creates_reassessment_trigger(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    triggers = (
        in_memory_db.query(RiskReassessmentTrigger)
        .filter(RiskReassessmentTrigger.risk_id == risk.risk_id)
        .count()
    )
    assert triggers >= 1


def test_material_change_triggers_reassessment(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    before = (
        in_memory_db.query(RiskReassessmentTrigger)
        .filter(RiskReassessmentTrigger.risk_id == risk.risk_id)
        .count()
    )
    AssetInventoryService.update_asset(
        in_memory_db,
        ctx,
        sample_project.id,
        asset.asset_id,
        business_criticality="Critical",
    )
    in_memory_db.commit()
    after = (
        in_memory_db.query(RiskReassessmentTrigger)
        .filter(RiskReassessmentTrigger.risk_id == risk.risk_id)
        .count()
    )
    assert after > before


def test_nonmaterial_change_no_trigger(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    before = (
        in_memory_db.query(RiskReassessmentTrigger)
        .filter(RiskReassessmentTrigger.risk_id == risk.risk_id)
        .count()
    )
    # Description is not a material field.
    AssetInventoryService.update_asset(
        in_memory_db,
        ctx,
        sample_project.id,
        asset.asset_id,
        description="non material change",
    )
    in_memory_db.commit()
    after = (
        in_memory_db.query(RiskReassessmentTrigger)
        .filter(RiskReassessmentTrigger.risk_id == risk.risk_id)
        .count()
    )
    assert after == before


def test_unlink_risk(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    AssetInventoryService.unlink_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    remaining = (
        in_memory_db.query(AssetRiskLink)
        .filter(AssetRiskLink.asset_id == asset.asset_id)
        .count()
    )
    assert remaining == 0


# ---------------------------------------------------------------------------
# Control / Evidence
# ---------------------------------------------------------------------------


def _control(db, control_id="A.5.1"):
    control = ISOControl(
        id=control_id,
        category="Annex A",
        theme="Organizational",
        title="Policies for information security",
        standard_version="ISO/IEC 27001:2022",
    )
    db.add(control)
    db.flush()
    return control


def _evidence(db, project_id, key="passage-1"):
    ev = PassageEvidence(
        project_id=project_id,
        passage_key=key,
        source_quote="quote",
        start_offset=0,
        end_offset=5,
        content_hash="hash",
        origin="MANUAL",
        status="ACCEPTED",
        created_by="u-admin",
    )
    db.add(ev)
    db.flush()
    return ev


def test_link_and_unlink_control(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _control(in_memory_db)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    link = AssetInventoryService.link_control(
        in_memory_db,
        ctx,
        sample_project.id,
        asset.asset_id,
        "A.5.1",
        purpose="Protects payroll data",
    )
    in_memory_db.commit()
    assert link.control_id == "A.5.1"
    AssetInventoryService.unlink_control(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "A.5.1"
    )
    in_memory_db.commit()
    remaining = (
        in_memory_db.query(AssetControlLink)
        .filter(AssetControlLink.asset_id == asset.asset_id)
        .count()
    )
    assert remaining == 0


def test_link_and_unlink_evidence(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    ev = _evidence(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    link = AssetInventoryService.link_evidence(
        in_memory_db,
        ctx,
        sample_project.id,
        asset.asset_id,
        ev.id,
        purpose="Supports control",
    )
    in_memory_db.commit()
    assert link.passage_evidence_id == ev.id
    AssetInventoryService.unlink_evidence(
        in_memory_db, ctx, sample_project.id, asset.asset_id, ev.id
    )
    in_memory_db.commit()
    remaining = (
        in_memory_db.query(AssetEvidenceLink)
        .filter(AssetEvidenceLink.asset_id == asset.asset_id)
        .count()
    )
    assert remaining == 0


def test_link_control_orphan_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    with pytest.raises(AssetNotFoundError):
        AssetInventoryService.link_control(
            in_memory_db, ctx, sample_project.id, asset.asset_id, "N.9.9"
        )


# ---------------------------------------------------------------------------
# Security / RBAC / tenant isolation
# ---------------------------------------------------------------------------


def test_readonly_role_cannot_create(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id, user_id="u-auditor", role=UserRole.AUDITOR)
    with pytest.raises(UnauthorizedActionError):
        AssetInventoryService.create_asset(
            in_memory_db, ctx, sample_project.id, asset_code="A", name="A"
        )


def test_cross_tenant_asset_access_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    other_project = Project(name="Other", organization_name="Other Org")
    in_memory_db.add(other_project)
    in_memory_db.flush()
    other_ctx = _ctx(in_memory_db, other_project.id, user_id="u-other")
    with pytest.raises(AssetNotFoundError):
        AssetInventoryService.get_asset(
            in_memory_db, other_ctx, other_project.id, asset.asset_id
        )


def test_audit_written_on_create(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    logs = (
        in_memory_db.query(AuditLog)
        .filter(
            AuditLog.project_id == sample_project.id,
            AuditLog.entity_type == "InformationAsset",
            AuditLog.entity_id == asset.asset_id,
        )
        .all()
    )
    assert any(log.action == "ASSET_CREATED" for log in logs)


def test_duplicate_code_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _asset(in_memory_db, ctx, sample_project.id, code="DUP", name="A")
    in_memory_db.commit()
    with pytest.raises(AssetIntegrityError):
        _asset(in_memory_db, ctx, sample_project.id, code="DUP", name="B")


def test_history(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    history = AssetInventoryService.get_history(
        in_memory_db, ctx, sample_project.id, asset.asset_id
    )
    assert any(h.action == "ASSET_CREATED" for h in history)