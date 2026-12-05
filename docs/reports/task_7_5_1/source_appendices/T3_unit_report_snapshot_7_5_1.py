"""Report snapshot risk fields and legacy 7 compatibility (TASK 7.5.1)."""

from __future__ import annotations

import io
from datetime import UTC, datetime

from iso_assistant.reports.contracts import ReportRisk, RiskOverview
from iso_assistant.reports.export_renderers import render_pdf, render_xlsx
from iso_assistant.services.assessment_report_service import (
    LEGACY_RISK_SNAPSHOT_VERSION,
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
        current_risk_level="MEDIUM",
        residual_risk_level="LOW",
        residual_likelihood=2,
        residual_impact=2,
        residual_confidence="SUPPORTED",
        treatment_effectiveness_result="EFFECTIVE",
        acceptance_status="APPROVED",
        residual_assessed_at=NOW,
        evidence_ids=["e1"],
        treatment_status="ACCEPTED",
        treatment_progress=100,
        overdue_actions=0,
        source_finding_count=0,
    )


def _snapshot_with_risk():
    return _snapshot().model_copy(
        update={
            "snapshot_version": SNAPSHOT_VERSION,
            "risk_overview": RiskOverview(total=1, risks=[_risk()]),
        }
    )


def test_risk_snapshot_fields_and_fingerprint():
    snapshot = _snapshot_with_risk()
    changed = snapshot.model_copy(
        update={
            "risk_overview": RiskOverview(
                total=1,
                risks=[_risk().model_copy(update={"acceptance_status": "PENDING"})],
            )
        }
    )
    assert ReportSnapshotBuilder.fingerprint(snapshot) != (
        ReportSnapshotBuilder.fingerprint(changed)
    )


def test_legacy_7_snapshot_without_risk_fields_is_readable():
    current = _snapshot_with_risk()
    data = current.model_dump(mode="json")
    data["snapshot_version"] = LEGACY_RISK_SNAPSHOT_VERSION
    for risk in data["risk_overview"]["risks"]:
        for field in (
            "residual_likelihood",
            "residual_impact",
            "residual_confidence",
            "treatment_effectiveness_result",
            "acceptance_status",
            "residual_assessed_at",
            "evidence_ids",
        ):
            risk.pop(field, None)
    legacy = AssessmentReportSnapshot.model_validate(data)
    assert legacy.snapshot_version == LEGACY_RISK_SNAPSHOT_VERSION
    assert legacy.risk_overview.risks[0].acceptance_status is None
    assert len(ReportSnapshotBuilder.fingerprint(legacy)) == 64


def test_risk_fields_are_rendered_in_pdf_and_xlsx():
    snapshot = _snapshot_with_risk()
    from pypdf import PdfReader

    text = "\n".join(
        page.extract_text() or ""
        for page in PdfReader(io.BytesIO(render_pdf(snapshot, report_id="r1"))).pages
    )
    assert "Risk overview" in text
    assert "r1" in text

    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(render_xlsx(snapshot, report_id="r1")))
    sheet = workbook["Risk Overview"]
    headers = [cell.value for cell in sheet[1]]
    assert "Confidence" in headers
    assert "Effectiveness" in headers
    assert "Acceptance" in headers
    assert sheet.cell(row=2, column=1).value == "r1"