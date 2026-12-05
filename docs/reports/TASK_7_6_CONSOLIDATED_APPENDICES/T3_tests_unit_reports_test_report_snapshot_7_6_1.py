"""Report snapshot asset-context fields and legacy 9 compatibility (TASK 7.6.1)."""

from __future__ import annotations

from datetime import UTC, datetime

from iso_assistant.reports.contracts import (
    ReportAssetContext,
    ReportRisk,
    RiskOverview,
)
from iso_assistant.reports.export_renderers import render_docx, render_pdf, render_xlsx
from iso_assistant.services.assessment_report_service import (
    LEGACY_ASSET_SNAPSHOT_VERSION,
    SNAPSHOT_VERSION,
    AssessmentReportSnapshot,
    ReportSnapshotBuilder,
)
from tests.unit.reports.test_export_renderers import _snapshot

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _asset() -> ReportAssetContext:
    return ReportAssetContext(
        asset_id="a1",
        asset_code="ASSET-1",
        name="Payroll DB",
        category="Information / Data",
        business_criticality="High",
        information_classification="Confidential",
        confidentiality="High",
        integrity="High",
        availability="Medium",
        relation_type="AFFECTS",
        asset_fingerprint="abc123def456",
    )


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
        assets=[_asset()],
    )


def _snapshot_with_risk():
    return _snapshot().model_copy(
        update={
            "snapshot_version": SNAPSHOT_VERSION,
            "risk_overview": RiskOverview(total=1, risks=[_risk()]),
        }
    )


def test_asset_context_is_fingerprinted():
    snapshot = _snapshot_with_risk()
    changed = snapshot.model_copy(
        update={
            "risk_overview": RiskOverview(
                total=1,
                risks=[
                    _risk().model_copy(
                        update={
                            "assets": [
                                _asset().model_copy(
                                    update={"business_criticality": "Critical"}
                                )
                            ]
                        }
                    )
                ],
            )
        }
    )
    assert ReportSnapshotBuilder.fingerprint(snapshot) != (
        ReportSnapshotBuilder.fingerprint(changed)
    )


def test_legacy_9_snapshot_without_assets_is_readable():
    data = _snapshot_with_risk().model_dump(mode="json")
    data["snapshot_version"] = LEGACY_ASSET_SNAPSHOT_VERSION
    for risk in data["risk_overview"]["risks"]:
        risk.pop("assets", None)
    legacy = AssessmentReportSnapshot.model_validate(data)
    assert legacy.snapshot_version == LEGACY_ASSET_SNAPSHOT_VERSION
    assert legacy.risk_overview.risks[0].assets == []
    assert len(ReportSnapshotBuilder.fingerprint(legacy)) == 64


def test_asset_context_rendered_in_pdf_and_xlsx():
    import io

    from openpyxl import load_workbook
    from pypdf import PdfReader

    snapshot = _snapshot_with_risk()
    text = "\n".join(
        page.extract_text() or ""
        for page in PdfReader(io.BytesIO(render_pdf(snapshot, report_id="r1"))).pages
    )
    assert "Asset context" in text
    assert "ASSET-1" in text

    workbook = load_workbook(io.BytesIO(render_xlsx(snapshot, report_id="r1")))
    assert "Asset Context" in workbook.sheetnames
    headers = [cell.value for cell in workbook["Asset Context"][1]]
    assert "Asset Code" in headers
    assert "Fingerprint" in headers


def test_asset_context_rendered_in_docx():
    import io

    from docx import Document

    data = render_docx(_snapshot_with_risk(), report_id="r1")
    document = Document(io.BytesIO(data))

    # A heading/paragraph "Asset context" section must exist.
    headings = [p.text for p in document.paragraphs]
    assert "Asset context" in headings

    # The asset values from the snapshot must appear in the document body
    # (tables included), not values re-fetched from a database.
    body_text = "\n".join(p.text for p in document.paragraphs)
    for table in document.tables:
        for row in table.rows:
            body_text += "\n" + "\t".join(cell.text for cell in row.cells)
    assert "ASSET-1" in body_text
    assert "Payroll DB" in body_text
    assert "High" in body_text  # business criticality
    assert "Confidential" in body_text  # classification


def test_docx_without_asset_context_still_exports():
    import io

    from docx import Document

    base = _snapshot().model_copy(
        update={
            "snapshot_version": SNAPSHOT_VERSION,
            "risk_overview": RiskOverview(
                total=1,
                risks=[
                    ReportRisk(
                        risk_id="r1",
                        title="No assets",
                        risk_category="Access",
                        risk_owner_id="owner",
                        inherent_risk_level="HIGH",
                        residual_risk_level=None,
                        treatment_status="DRAFT",
                        source_finding_count=0,
                    )
                ],
            ),
        }
    )
    data = render_docx(base, report_id="r1")
    document = Document(io.BytesIO(data))
    headings = [p.text for p in document.paragraphs]
    # No asset section when there are no assets, but export still succeeds.
    assert "Asset context" not in headings