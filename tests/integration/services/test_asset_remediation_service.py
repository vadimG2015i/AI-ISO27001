"""Asset Inventory remediation tests (TASK 7.6.1.1).

Covers criticality validation, owner/custodian clearing, control read-model
semantics, risk-link integrity, linkable-risk service read, and transaction
safety (unlink does not damage ControlImplementation / other links).
"""

from __future__ import annotations

import pytest

from iso_assistant.asset.contracts import AssetIntegrityError, AssetNotFoundError
from iso_assistant.constants import AssetCriticality, UserRole
from iso_assistant.db.models import (
    AssetRiskLink,
    ControlImplementation,
    ISOControl,
    Project,
    Risk,
)
from iso_assistant.services.asset_inventory_service import AssetInventoryService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from tests.conftest import make_user_context


def _ctx(db, project_id, user_id="u-admin", role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def _asset(db, ctx, project_id, *, code="ASSET-1", name="A", **kw):
    return AssetInventoryService.create_asset(
        db, ctx, project_id, asset_code=code, name=name, **kw
    )


def _risk(db, ctx, project_id, *, title="R"):
    return RiskAssessmentService.create_risk(
        db, ctx, project_id, title=title, risk_category="Op"
    )


# ---------------------------------------------------------------------------
# Section 4 — business criticality validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", [c.value for c in AssetCriticality])
def test_create_accepts_every_supported_criticality(in_memory_db, sample_project, value):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id, business_criticality=value)
    in_memory_db.commit()
    assert asset.business_criticality == value


def test_create_rejects_invalid_criticality(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    with pytest.raises(AssetIntegrityError):
        _asset(in_memory_db, ctx, sample_project.id, business_criticality="Extreme")


def test_create_allows_empty_criticality_for_legacy(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id, business_criticality="")
    in_memory_db.commit()
    assert asset.business_criticality == ""


def test_update_rejects_invalid_criticality(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.update_asset(
            in_memory_db, ctx, sample_project.id, asset.asset_id,
            business_criticality="Nope",
        )


def test_update_accepts_valid_criticality(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    updated = AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id,
        business_criticality=AssetCriticality.CRITICAL.value,
    )
    in_memory_db.commit()
    assert updated.business_criticality == AssetCriticality.CRITICAL.value


# ---------------------------------------------------------------------------
# Section 5 — owner / custodian clearing
# ---------------------------------------------------------------------------


def test_assign_and_replace_owner(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    owner1 = _ctx(in_memory_db, sample_project.id, user_id="u-o1", role=UserRole.RISK_OWNER)
    owner2 = _ctx(in_memory_db, sample_project.id, user_id="u-o2", role=UserRole.RISK_OWNER)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    a1 = AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id, owner_user_id=owner1.user_id
    )
    in_memory_db.commit()
    assert a1.owner_user_id == "u-o1"
    a2 = AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id, owner_user_id=owner2.user_id
    )
    in_memory_db.commit()
    assert a2.owner_user_id == "u-o2"


def test_clear_owner(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    owner = _ctx(in_memory_db, sample_project.id, user_id="u-o1", role=UserRole.RISK_OWNER)
    asset = _asset(in_memory_db, ctx, sample_project.id, owner_user_id=owner.user_id)
    in_memory_db.commit()
    cleared = AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id, clear_owner=True
    )
    in_memory_db.commit()
    assert cleared.owner_user_id is None


def test_clear_custodian(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    cust = _ctx(in_memory_db, sample_project.id, user_id="u-c1", role=UserRole.RISK_OWNER)
    asset = _asset(in_memory_db, ctx, sample_project.id, custodian_user_id=cust.user_id)
    in_memory_db.commit()
    cleared = AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id, clear_custodian=True
    )
    in_memory_db.commit()
    assert cleared.custodian_user_id is None


def test_clear_both(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    owner = _ctx(in_memory_db, sample_project.id, user_id="u-o1", role=UserRole.RISK_OWNER)
    cust = _ctx(in_memory_db, sample_project.id, user_id="u-c1", role=UserRole.RISK_OWNER)
    asset = _asset(
        in_memory_db, ctx, sample_project.id,
        owner_user_id=owner.user_id, custodian_user_id=cust.user_id,
    )
    in_memory_db.commit()
    cleared = AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id,
        clear_owner=True, clear_custodian=True,
    )
    in_memory_db.commit()
    assert cleared.owner_user_id is None
    assert cleared.custodian_user_id is None


def test_omitted_owner_unchanged(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    owner = _ctx(in_memory_db, sample_project.id, user_id="u-o1", role=UserRole.RISK_OWNER)
    asset = _asset(in_memory_db, ctx, sample_project.id, owner_user_id=owner.user_id)
    in_memory_db.commit()
    updated = AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id, name="Renamed"
    )
    in_memory_db.commit()
    assert updated.owner_user_id == "u-o1"
    assert updated.name == "Renamed"


def test_clear_and_assign_conflict_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    owner = _ctx(in_memory_db, sample_project.id, user_id="u-o1", role=UserRole.RISK_OWNER)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.update_asset(
            in_memory_db, ctx, sample_project.id, asset.asset_id,
            clear_owner=True, owner_user_id=owner.user_id,
        )


def test_assign_inactive_user_rejected(in_memory_db, sample_project):
    from iso_assistant.db.models import LocalUser, ProjectMembership

    ctx = _ctx(in_memory_db, sample_project.id)
    inactive = _ctx(in_memory_db, sample_project.id, user_id="u-inact")
    user = in_memory_db.query(LocalUser).filter(LocalUser.id == "u-inact").one()
    user.is_active = False
    m = in_memory_db.query(ProjectMembership).filter(
        ProjectMembership.user_id == "u-inact"
    ).one()
    m.status = "SUSPENDED"
    in_memory_db.flush()
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.update_asset(
            in_memory_db, ctx, sample_project.id, asset.asset_id,
            owner_user_id=inactive.user_id,
        )


def test_owner_change_triggers_reassessment(in_memory_db, sample_project):
    from iso_assistant.db.models import RiskReassessmentTrigger

    ctx = _ctx(in_memory_db, sample_project.id)
    owner = _ctx(in_memory_db, sample_project.id, user_id="u-o1", role=UserRole.RISK_OWNER)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    before = in_memory_db.query(RiskReassessmentTrigger).filter(
        RiskReassessmentTrigger.risk_id == risk.risk_id
    ).count()
    AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id, owner_user_id=owner.user_id
    )
    in_memory_db.commit()
    after = in_memory_db.query(RiskReassessmentTrigger).filter(
        RiskReassessmentTrigger.risk_id == risk.risk_id
    ).count()
    assert after > before


# ---------------------------------------------------------------------------
# Section 6 — linkable risks via service (no UI ORM)
# ---------------------------------------------------------------------------


def test_list_linkable_risks(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _risk(in_memory_db, ctx, sample_project.id, title="R1")
    _risk(in_memory_db, ctx, sample_project.id, title="R2")
    in_memory_db.commit()
    risks = AssetInventoryService.list_linkable_risks(db=in_memory_db, user_context=ctx, project_id=sample_project.id)
    assert {r.title for r in risks} == {"R1", "R2"}


def test_list_linkable_risks_isolated(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _risk(in_memory_db, ctx, sample_project.id, title="Mine")
    other = Project(name="Other", organization_name="Other")
    in_memory_db.add(other)
    in_memory_db.flush()
    other_ctx = _ctx(in_memory_db, other.id, user_id="u-other")
    _risk(in_memory_db, other_ctx, other.id, title="Theirs")
    in_memory_db.commit()
    risks = AssetInventoryService.list_linkable_risks(in_memory_db, ctx, sample_project.id)
    assert all(r.title == "Mine" for r in risks)


# ---------------------------------------------------------------------------
# Section 3 — control association semantics
# ---------------------------------------------------------------------------


def _control(db, cid="A.5.1"):
    db.add(ISOControl(id=cid, category="Annex A", theme="Organizational",
                      title="Policies", standard_version="ISO/IEC 27001:2022"))
    db.flush()


def test_control_link_valid(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _control(in_memory_db)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    link = AssetInventoryService.link_control(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "A.5.1"
    )
    in_memory_db.commit()
    assert link.control_id == "A.5.1"
    assert link.implementation_status is None


def test_control_link_nonexistent(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    with pytest.raises(AssetNotFoundError):
        AssetInventoryService.link_control(
            in_memory_db, ctx, sample_project.id, asset.asset_id, "Z.9.9"
        )


def test_control_implementation_status_projected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _control(in_memory_db)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    in_memory_db.add(ControlImplementation(
        project_id=sample_project.id, control_id="A.5.1",
        implementation_status="Implemented", updated_by="u-admin",
    ))
    in_memory_db.commit()
    AssetInventoryService.link_control(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "A.5.1"
    )
    in_memory_db.commit()
    context = AssetInventoryService.get_asset_risk_context(
        in_memory_db, ctx, sample_project.id, asset.asset_id
    )
    assert context.controls[0].implementation_status == "Implemented"


def test_unlink_control_does_not_damage_implementation(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _control(in_memory_db)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    impl = ControlImplementation(
        project_id=sample_project.id, control_id="A.5.1",
        implementation_status="Implemented", updated_by="u-admin",
    )
    in_memory_db.add(impl)
    in_memory_db.commit()
    AssetInventoryService.link_control(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "A.5.1"
    )
    in_memory_db.commit()
    AssetInventoryService.unlink_control(
        in_memory_db, ctx, sample_project.id, asset.asset_id, "A.5.1"
    )
    in_memory_db.commit()
    still = in_memory_db.query(ControlImplementation).filter(
        ControlImplementation.control_id == "A.5.1"
    ).one_or_none()
    assert still is not None
    assert still.implementation_status == "Implemented"


# ---------------------------------------------------------------------------
# Section 7 — risk link integrity
# ---------------------------------------------------------------------------


def test_double_link_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    with pytest.raises(AssetIntegrityError):
        AssetInventoryService.link_risk(
            in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
        )


def test_unlink_one_asset_keeps_others(in_memory_db, sample_project):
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
    AssetInventoryService.unlink_risk(
        in_memory_db, ctx, sample_project.id, a.asset_id, risk.risk_id
    )
    in_memory_db.commit()
    r = in_memory_db.query(Risk).filter(Risk.id == risk.risk_id).one()
    import json
    assert json.loads(r.affected_assets_json) == [b.asset_id]
    remaining = in_memory_db.query(AssetRiskLink).filter(
        AssetRiskLink.risk_id == risk.risk_id
    ).count()
    assert remaining == 1


def test_affected_assets_json_in_sync(in_memory_db, sample_project):
    import json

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
    r = in_memory_db.query(Risk).filter(Risk.id == risk.risk_id).one()
    assert set(json.loads(r.affected_assets_json)) == {a.asset_id, b.asset_id}