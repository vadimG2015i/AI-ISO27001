"""Asset Inventory transactional integrity & snapshot immutability (TASK 7.6.1.2).

Verifies that Asset Inventory operations leave no partially-committed state when a
related component fails (Risk engine trigger, Audit logger, affected-assets sync),
and that a persisted Assessment Report Snapshot is immutable after asset changes.

The service never commits; the caller owns the transaction. These tests assert the
DB state *after rollback*, not merely that an exception was raised.
"""

from __future__ import annotations

import json

import pytest

import iso_assistant.services.asset_inventory_service as svc
from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    AssetRiskLink,
    InformationAsset,
    Project,
    Risk,
)
from iso_assistant.asset.contracts import AssetIntegrityError
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.services.asset_inventory_service import AssetInventoryService
from iso_assistant.services.assessment_report_service import AssessmentReportService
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
# Scenario A — Risk engine (_record_trigger) failure
# ---------------------------------------------------------------------------


def test_risk_engine_failure_rolls_back_material_change(in_memory_db, sample_project, monkeypatch):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()

    def _boom(*a, **k):
        raise RuntimeError("risk engine failure")

    monkeypatch.setattr(RiskAssessmentService, "_record_trigger", staticmethod(_boom))

    with pytest.raises(RuntimeError):
        AssetInventoryService.update_asset(
            in_memory_db, ctx, sample_project.id, asset.asset_id,
            business_criticality="Critical",
        )
    in_memory_db.rollback()

    # Re-read from DB: the material change must not be persisted.
    row = in_memory_db.query(InformationAsset).filter(
        InformationAsset.id == asset.asset_id
    ).one()
    assert row.business_criticality != "Critical"
    assert row.business_criticality == ""


# ---------------------------------------------------------------------------
# Scenario B — Audit logger failure
# ---------------------------------------------------------------------------


def test_audit_logger_failure_rolls_back_create(in_memory_db, sample_project, monkeypatch):
    ctx = _ctx(in_memory_db, sample_project.id)

    def _boom(*a, **k):
        raise RuntimeError("audit failure")

    monkeypatch.setattr(AuditLogger, "log_action", staticmethod(_boom))

    with pytest.raises(RuntimeError):
        _asset(in_memory_db, ctx, sample_project.id, code="AUD", name="Aud")
    in_memory_db.rollback()

    # No asset row and no audit row must survive the rollback.
    assert in_memory_db.query(InformationAsset).filter(
        InformationAsset.asset_code == "AUD"
    ).count() == 0


# ---------------------------------------------------------------------------
# Scenario C — affected-assets sync failure
# ---------------------------------------------------------------------------


def test_link_sync_failure_rolls_back_link(in_memory_db, sample_project, monkeypatch):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()

    def _boom(*a, **k):
        raise RuntimeError("sync failure")

    monkeypatch.setattr(svc, "_sync_affected_assets", _boom)

    with pytest.raises(RuntimeError):
        AssetInventoryService.link_risk(
            in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
        )
    in_memory_db.rollback()

    # Neither the link nor the affected_assets_json change may persist.
    assert in_memory_db.query(AssetRiskLink).filter(
        AssetRiskLink.risk_id == risk.risk_id
    ).count() == 0
    row = in_memory_db.query(Risk).filter(Risk.id == risk.risk_id).one()
    assert json.loads(row.affected_assets_json) == []


def test_unlink_sync_failure_keeps_link_consistent(in_memory_db, sample_project, monkeypatch):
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

    def _boom(*a_, **k_):
        raise RuntimeError("sync failure")

    monkeypatch.setattr(svc, "_sync_affected_assets", _boom)
    with pytest.raises(RuntimeError):
        AssetInventoryService.unlink_risk(
            in_memory_db, ctx, sample_project.id, a.asset_id, risk.risk_id
        )
    in_memory_db.rollback()

    # Both links and affected_assets_json remain consistent (both assets present).
    links = in_memory_db.query(AssetRiskLink).filter(
        AssetRiskLink.risk_id == risk.risk_id
    ).count()
    row = in_memory_db.query(Risk).filter(Risk.id == risk.risk_id).one()
    affected = json.loads(row.affected_assets_json)
    assert links == 2
    assert set(affected) == {a.asset_id, b.asset_id}


# ---------------------------------------------------------------------------
# F3 — persisted snapshot immutability after asset change
# ---------------------------------------------------------------------------


def test_persisted_snapshot_immutable_after_asset_change(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    asset = _asset(in_memory_db, ctx, sample_project.id, business_criticality="Low")
    risk = _risk(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()
    AssetInventoryService.link_risk(
        in_memory_db, ctx, sample_project.id, asset.asset_id, risk.risk_id
    )
    in_memory_db.commit()

    view = AssessmentReportService.generate_report(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()

    row = in_memory_db.query(AssessmentReport).filter(
        AssessmentReport.id == view.report_id
    ).one()
    snapshot_json_before = row.snapshot_json
    fingerprint_before = row.content_fingerprint
    version_before = row.snapshot_version
    parsed_before = json.loads(snapshot_json_before)
    asset_ctx_before = parsed_before["risk_overview"]["risks"][0]["assets"][0]
    assert asset_ctx_before["business_criticality"] == "Low"

    # Materially change the asset after the snapshot was persisted.
    AssetInventoryService.update_asset(
        in_memory_db, ctx, sample_project.id, asset.asset_id,
        business_criticality="Critical",
    )
    in_memory_db.commit()

    # Re-read the SAME persisted report row.
    in_memory_db.expire(row)
    row_after = in_memory_db.query(AssessmentReport).filter(
        AssessmentReport.id == view.report_id
    ).one()
    assert row_after.snapshot_json == snapshot_json_before
    assert row_after.content_fingerprint == fingerprint_before
    assert row_after.snapshot_version == version_before
    parsed_after = json.loads(row_after.snapshot_json)
    asset_ctx_after = parsed_after["risk_overview"]["risks"][0]["assets"][0]
    # Snapshot keeps the historical value, not the current asset state.
    assert asset_ctx_after["business_criticality"] == "Low"
    assert asset_ctx_after["asset_fingerprint"] == asset_ctx_before["asset_fingerprint"]