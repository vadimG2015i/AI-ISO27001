"""Report snapshot governance fields and legacy 8 compatibility (TASK 7.5.3)."""

from __future__ import annotations

from datetime import UTC, datetime

from iso_assistant.reports.contracts import ReportRisk, RiskOverview
from iso_assistant.reports.export_renderers import render_pdf, render_xlsx
from iso_assistant.services.assessment_report_service import (
    LEGACY_GOVERNANCE_SNAPSHOT_VERSION,
    SNAPSHOT_VERSION,
    AssessmentReportSnapshot,
    ReportSnapshotBuilder,
)
from tests.unit.reports.test_export_renderers import _snapshot

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _risk() -> ReportRisk:
    return ReportRisk(
        risk_id="r1",
        title="Access risk",
        risk_category="Access",
        risk_owner_id="owner",
        inherent_risk_level="HIGH",
        residual_risk_level="LOW",
        treatment_status="ACCEPTED",
        source_finding_count=0,
        methodology_id="CUSTOM_5X5",
        methodology_version="2.0",
        appetite_profile_id="profile-1",
        appetite_profile_version="2.0",
        acceptance_criterion_id="criterion-1",
        acceptance_criterion_version="2.0",
        criterion_status="APPROVED",
        criterion_result="PASS",
    )


def _snapshot_with_risk():
    return _snapshot().model_copy(
        update={
            "snapshot_version": SNAPSHOT_VERSION,
            "risk_overview": RiskOverview(total=1, risks=[_risk()]),
        }
    )


def test_governance_fields_are_fingerprinted():
    snapshot = _snapshot_with_risk()
    changed = snapshot.model_copy(
        update={
            "risk_overview": RiskOverview(
                total=1,
                risks=[_risk().model_copy(update={"criterion_result": "FAIL"})],
            )
        }
    )
    assert ReportSnapshotBuilder.fingerprint(snapshot) != (
        ReportSnapshotBuilder.fingerprint(changed)
    )


def test_legacy_8_snapshot_without_governance_fields_is_readable():
    data = _snapshot_with_risk().model_dump(mode="json")
    data["snapshot_version"] = LEGACY_GOVERNANCE_SNAPSHOT_VERSION
    for risk in data["risk_overview"]["risks"]:
        for field in (
            "methodology_id",
            "methodology_version",
            "appetite_profile_id",
            "appetite_profile_version",
            "acceptance_criterion_id",
            "acceptance_criterion_version",
            "criterion_status",
            "criterion_result",
        ):
            risk.pop(field, None)
    legacy = AssessmentReportSnapshot.model_validate(data)
    assert legacy.snapshot_version == LEGACY_GOVERNANCE_SNAPSHOT_VERSION
    assert legacy.risk_overview.risks[0].methodology_id is None
    assert len(ReportSnapshotBuilder.fingerprint(legacy)) == 64


def test_governance_fields_are_rendered_in_pdf_and_xlsx():
    import io

    from openpyxl import load_workbook
    from pypdf import PdfReader

    snapshot = _snapshot_with_risk()
    text = "\n".join(
        page.extract_text() or ""
        for page in PdfReader(io.BytesIO(render_pdf(snapshot, report_id="r1"))).pages
    )
    assert "Risk overview" in text

    workbook = load_workbook(io.BytesIO(render_xlsx(snapshot, report_id="r1")))
    headers = [cell.value for cell in workbook["Risk Overview"][1]]
    assert "Methodology" in headers
    assert "Appetite" in headers
    assert "Criterion Result" in headers