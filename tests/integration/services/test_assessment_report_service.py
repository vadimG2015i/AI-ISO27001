"""Integration tests for the Assessment Report Service (TASK 6.2.5).

Uses real in-memory DB rows (documents, analyses, findings, evidence, source
locations and audit history) rather than mocks.
"""

from __future__ import annotations

import pytest

from iso_assistant.analysis.collector import AnalysisRecord
from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisResult,
    SemanticFinding,
    SourceChunkReference,
)
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    TextSegmentModel,
)
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    AuditLog,
    Document,
    Evidence,
    EvidenceSourceLocation,
    Finding,
    Project,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.reports.contracts import (
    ReportIntegrityError,
    ReportNotFoundError,
    ReportSnapshotError,
)
from iso_assistant.services.assessment_report_service import AssessmentReportService
from iso_assistant.services.findings_service import FindingsService

PROJECT_ID = "11111111-1111-1111-1111-111111111111"
OTHER_PROJECT_ID = "22222222-2222-2222-2222-222222222222"


def _record(analysis_id: str, document_id: str, quote: str = "Access") -> AnalysisRecord:
    text = "Access Control"
    chunk = DocumentChunk(
        chunk_index=0, text=text, start_offset=0, end_offset=len(text)
    )
    finding = SemanticFinding(
        finding_id="f0",
        category=FindingCategory.POTENTIAL_GAP,
        statement="Access control statement.",
        source_refs=[
            SourceChunkReference(
                chunk_index=0,
                chunk_id="chunk-0",
                start_offset=0,
                end_offset=len(quote),
                quote=quote,
            )
        ],
        justification="j",
        requirement_refs=["A.5.15"],
    )
    result = SemanticAnalysisResult(
        analysis_id=analysis_id,
        document_id=document_id,
        filename=document_id + ".pdf",
        provider="ollama",
        model="m",
        profile_id=DEFAULT_ISO27001_PROFILE.profile_id,
        profile_version=DEFAULT_ISO27001_PROFILE.version,
        standard_edition=DEFAULT_ISO27001_PROFILE.standard_edition,
        status=AnalysisStatus.COMPLETED,
        summary="s",
        findings=[finding],
        analyzed_chunk_count=1,
    )
    segment = TextSegmentModel(
        segment_index=0,
        element_type="PAGE",
        raw_start=0,
        raw_end=len(text),
        prepared_start=0,
        prepared_end=len(text),
        text=text,
        page_number=1,
    )
    return AnalysisRecord(result=result, chunks=[chunk], segments=[segment])


def _add_document(db, project_id: str, document_id: str) -> None:
    db.add(
        Document(
            id=document_id,
            project_id=project_id,
            filename=document_id + ".pdf",
            file_type="PDF",
            file_extension=".pdf",
            file_hash=document_id,
            file_size_bytes=10,
            extraction_status="SUCCESS",
            raw_text="Access Control",
        )
    )
    db.flush()


def _seed(db, ctx, project_id: str, specs: list[tuple[str, str]]) -> None:
    for document_id, analysis_id in specs:
        _add_document(db, project_id, document_id)
        FindingsService.persist_from_analysis(
            db, ctx, project_id, _record(analysis_id, document_id)
        )
    db.commit()


@pytest.fixture()
def context(in_memory_db, _make_user_context):
    in_memory_db.add(
        Project(id=PROJECT_ID, name="Acme", organization_name="Org", scope_description="s")
    )
    in_memory_db.flush()
    ctx = _make_user_context("u-1", UserRole.ADMINISTRATOR, PROJECT_ID)
    in_memory_db.commit()
    return ctx


def _generate(db, ctx, **kwargs):
    report = AssessmentReportService.generate_report(db, ctx, PROJECT_ID, **kwargs)
    db.commit()
    return report


def test_generate_single_document_report(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    report = _generate(in_memory_db, context)

    assert report.version == 1
    assert report.snapshot.analysis_ids == ["a1"]
    assert report.snapshot.document_ids == ["d1"]
    assert report.snapshot.executive_summary.finding_count == 1
    assert report.snapshot.findings_overview.category_counts["POTENTIAL_GAP"] == 1
    assert report.snapshot.findings_overview.status_counts["NEW"] == 1
    assert len(report.snapshot.evidence_register) == 1
    assert report.snapshot.evidence_register[0].source_locations[0].page_number == 1


def test_generate_multi_document_report(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1"), ("d2", "a2")])
    report = _generate(in_memory_db, context)

    assert report.snapshot.analysis_ids == ["a1", "a2"]
    assert report.snapshot.document_ids == ["d1", "d2"]
    assert report.snapshot.executive_summary.analyzed_document_count == 2
    assert report.snapshot.executive_summary.finding_count == 2


def test_scope_by_document(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1"), ("d2", "a2")])
    report = _generate(in_memory_db, context, document_ids=["d2"])
    assert report.snapshot.analysis_ids == ["a2"]
    assert report.snapshot.document_ids == ["d2"]


def test_get_list_and_sources(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    report = _generate(in_memory_db, context)

    fetched = AssessmentReportService.get_report(
        in_memory_db, context, PROJECT_ID, report.report_id
    )
    assert fetched.report_id == report.report_id

    listed = AssessmentReportService.list_reports(in_memory_db, context, PROJECT_ID)
    assert [s.report_id for s in listed] == [report.report_id]
    assert listed[0].is_latest is True

    sources = AssessmentReportService.get_report_sources(
        in_memory_db, context, PROJECT_ID, report.report_id
    )
    assert sources.analysis_ids == ["a1"]
    assert sources.document_ids == ["d1"]
    assert len(sources.finding_ids) == 1
    assert sources.source_location_count == 1


def test_new_version_is_immutable_and_reflects_changes(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    v1 = _generate(in_memory_db, context)
    old_snapshot_json = in_memory_db.query(AssessmentReport).one().snapshot_json
    old_status = v1.snapshot.findings_overview.status_counts["NEW"]

    finding = in_memory_db.query(Finding).one()
    FindingsService.transition_status(
        in_memory_db,
        context,
        PROJECT_ID,
        finding.id,
        FindingStatus.ACCEPTED,
        comment="accepted",
    )
    in_memory_db.commit()

    v2 = AssessmentReportService.generate_new_version(
        in_memory_db, context, PROJECT_ID, v1.report_id
    )
    in_memory_db.commit()

    assert v2.version == 2
    assert v2.supersedes_report_id == v1.report_id
    assert v2.snapshot.findings_overview.status_counts["ACCEPTED"] == 1

    rows = in_memory_db.query(AssessmentReport).order_by(AssessmentReport.version).all()
    assert rows[0].snapshot_json == old_snapshot_json
    assert rows[0].version == 1
    assert old_status == 1

    listed = AssessmentReportService.list_reports(in_memory_db, context, PROJECT_ID)
    latest = [s for s in listed if s.is_latest]
    assert len(latest) == 1 and latest[0].version == 2


def test_reproducible_content_for_unchanged_data(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    v1 = _generate(in_memory_db, context)
    v2 = AssessmentReportService.generate_new_version(
        in_memory_db, context, PROJECT_ID, v1.report_id
    )
    in_memory_db.commit()

    assert v1.snapshot.detailed_findings == v2.snapshot.detailed_findings
    assert v1.snapshot.evidence_register == v2.snapshot.evidence_register
    assert (
        v1.snapshot.executive_summary.category_counts
        == v2.snapshot.executive_summary.category_counts
    )


def test_audit_records_generation(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    report = _generate(in_memory_db, context)
    row = (
        in_memory_db.query(AuditLog)
        .filter(
            AuditLog.action == AuditAction.ASSESSMENT_REPORT_GENERATED.value,
            AuditLog.entity_id == report.report_id,
        )
        .one()
    )
    assert row.project_id == PROJECT_ID
    assert row.performed_by == "u-1"


def test_unknown_requirement_is_limitation_not_error(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    finding = in_memory_db.query(Finding).one()
    finding.requirement_refs = '["A.99.99"]'
    in_memory_db.commit()

    report = _generate(in_memory_db, context)
    assert any(
        "unknown ISO requirement" in item
        for item in report.snapshot.limitations.items
    )


def test_missing_evidence_is_limitation(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    in_memory_db.query(EvidenceSourceLocation).delete()
    in_memory_db.query(Evidence).delete()
    in_memory_db.commit()

    report = _generate(in_memory_db, context)
    assert report.snapshot.detailed_findings[0].has_evidence is False
    assert any("has no evidence" in item for item in report.snapshot.limitations.items)


def test_foreign_analysis_is_rejected(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    with pytest.raises(ReportIntegrityError):
        _generate(in_memory_db, context, analysis_ids=["does-not-exist"])


def test_foreign_document_is_rejected(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    with pytest.raises(ReportIntegrityError):
        _generate(in_memory_db, context, document_ids=["does-not-exist"])


def test_corrupt_evidence_project_is_rejected(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    in_memory_db.add(
        Project(id=OTHER_PROJECT_ID, name="Other", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    evidence = in_memory_db.query(Evidence).one()
    evidence.project_id = OTHER_PROJECT_ID
    in_memory_db.commit()
    with pytest.raises(ReportIntegrityError):
        _generate(in_memory_db, context)


def test_corrupt_source_location_document_is_rejected(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    in_memory_db.add(
        Project(id=OTHER_PROJECT_ID, name="Other", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    _add_document(in_memory_db, OTHER_PROJECT_ID, "other-doc")
    in_memory_db.commit()

    location = in_memory_db.query(EvidenceSourceLocation).one()
    location.document_id = "other-doc"
    in_memory_db.commit()
    with pytest.raises(ReportIntegrityError):
        _generate(in_memory_db, context)


def test_project_isolation_and_report_id_substitution(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    report = _generate(in_memory_db, context)

    in_memory_db.add(
        Project(id=OTHER_PROJECT_ID, name="Other", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    from tests.conftest import make_user_context

    other_ctx = make_user_context(
        in_memory_db, "u-2", UserRole.ADMINISTRATOR, OTHER_PROJECT_ID
    )
    in_memory_db.commit()

    with pytest.raises(UnauthorizedActionError):
        AssessmentReportService.get_report(
            in_memory_db, other_ctx, PROJECT_ID, report.report_id
        )
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportService.get_report(
            in_memory_db, context, OTHER_PROJECT_ID, report.report_id
        )

    other_report = AssessmentReportService.generate_report(
        in_memory_db, other_ctx, OTHER_PROJECT_ID
    )
    in_memory_db.commit()
    with pytest.raises(ReportNotFoundError):
        AssessmentReportService.get_report(
            in_memory_db, context, PROJECT_ID, other_report.report_id
        )


def test_rbac_auditor_cannot_generate(in_memory_db, context):
    from tests.conftest import make_user_context

    auditor = make_user_context(in_memory_db, "u-aud", UserRole.AUDITOR, PROJECT_ID)
    in_memory_db.commit()
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportService.generate_report(in_memory_db, auditor, PROJECT_ID)
    # An auditor may still read.
    assert AssessmentReportService.list_reports(in_memory_db, auditor, PROJECT_ID) == []


def test_snapshot_version_is_validated(in_memory_db, context):
    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    report = _generate(in_memory_db, context)
    row = in_memory_db.query(AssessmentReport).one()
    row.snapshot_version = "9.9.9"
    in_memory_db.commit()
    with pytest.raises(ReportSnapshotError):
        AssessmentReportService.get_report(
            in_memory_db, context, PROJECT_ID, report.report_id
        )

def test_risk_overview_is_included_and_old_snapshots_remain_valid(in_memory_db, context):
    import json

    from iso_assistant.reports.contracts import AssessmentReportSnapshot
    from iso_assistant.risk.contracts import RiskLevel
    from iso_assistant.services.risk_assessment_service import RiskAssessmentService

    _seed(in_memory_db, context, PROJECT_ID, [("d1", "a1")])
    risk = RiskAssessmentService.create_risk(
        in_memory_db, context, PROJECT_ID, title="Critical risk"
    )
    RiskAssessmentService.assess_risk(
        in_memory_db,
        context,
        PROJECT_ID,
        risk.risk_id,
        likelihood=5,
        impact=5,
    )
    in_memory_db.commit()

    report = _generate(in_memory_db, context)
    overview = report.snapshot.risk_overview
    assert overview is not None
    assert overview.total == 1
    assert overview.level_counts[RiskLevel.CRITICAL.value] == 1
    assert overview.risks[0].risk_id == risk.risk_id

    row = in_memory_db.query(AssessmentReport).one()
    legacy = json.loads(row.snapshot_json)
    legacy.pop("risk_overview", None)
    parsed = AssessmentReportSnapshot.model_validate(legacy)
    assert parsed.risk_overview is None
