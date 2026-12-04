"""Unit tests for the assessment report snapshot builder (TASK 6.2.5)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace

from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisResult,
)
from iso_assistant.analysis.findings import (
    EvidenceSourceLocationView,
    EvidenceView,
    FindingStatus,
    ReviewHistoryEntry,
)
from iso_assistant.reports.contracts import ReportSnapshotError
from iso_assistant.services.assessment_report_service import (
    SNAPSHOT_VERSION,
    ReportSnapshotBuilder,
)

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
PROFILE_ID = "iso27001.semantic_analysis"
PROFILE_VERSION = "1.0.0"
EDITION = "ISO/IEC 27001:2022"


def _project():
    return SimpleNamespace(name="Acme", scope_description="All assets")


def _analysis(analysis_id="a1", document_id="d1", status=AnalysisStatus.COMPLETED):
    return SimpleNamespace(
        id="run-" + analysis_id,
        analysis_id=analysis_id,
        document_id=document_id,
        provider="ollama",
        model="m",
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        status=status.value,
    )


def _result(analysis_id="a1", warnings=None, limitations=None, status=AnalysisStatus.COMPLETED):
    return SemanticAnalysisResult(
        analysis_id=analysis_id,
        document_id="d1",
        filename="p.pdf",
        provider="ollama",
        model="m",
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        standard_edition=EDITION,
        status=status,
        summary="s",
        findings=[],
        warnings=warnings or [],
        limitations=limitations or [],
        analyzed_chunk_count=1,
    )


def _finding(
    finding_id="f1",
    category=FindingCategory.POTENTIAL_GAP,
    status=FindingStatus.NEW,
    document_id="d1",
    requirement_refs=None,
):
    return SimpleNamespace(
        finding_id=finding_id,
        analysis_id="a1",
        document_id=document_id,
        category=category.value,
        title="Title " + finding_id,
        description="Description " + finding_id,
        justification="Justification " + finding_id,
        confidence=0.5,
        status=status.value,
        requirement_refs=json.dumps(requirement_refs or ["A.5.15"]),
        standard_edition=EDITION,
    )


def _evidence(evidence_id="e1", finding_id="f1", document_id="d1"):
    return EvidenceView(
        evidence_id=evidence_id,
        finding_id=finding_id,
        document_id=document_id,
        chunk_index=0,
        chunk_id="chunk-0",
        source_quote="Access",
        start_offset=0,
        end_offset=6,
        page_number=None,
        section=None,
    )


def _location(evidence_id="e1", document_id="d1", page=1):
    return EvidenceSourceLocationView(
        evidence_id=evidence_id,
        document_id=document_id,
        element_type="PAGE",
        page_number=page,
        paragraph_index=None,
        sheet_name=None,
        cell_address=None,
        table_index=None,
        row_index=None,
        column_index=None,
        prepared_start=0,
        prepared_end=6,
    )


def _history(finding_id="f1", new_status="ACCEPTED"):
    return ReviewHistoryEntry(
        action="ASSESSMENT_HUMAN_APPROVED",
        actor_user_id="u1",
        previous_status="NEW",
        new_status=new_status,
        comment="ok",
        timestamp=NOW,
    )


def _build(
    *,
    findings=None,
    evidence_by_finding=None,
    locations_by_evidence=None,
    history_by_finding=None,
    analyses=None,
    results=None,
    document_names=None,
    document_status=None,
    document_types=None,
    document_ids=None,
):
    findings = findings or [_finding()]
    analyses = analyses or [_analysis()]
    return ReportSnapshotBuilder.build(
        project=_project(),
        report_title="Report",
        report_type="ISO27001_ASSESSMENT",
        standard_edition=EDITION,
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        generated_at=NOW,
        report_version=1,
        initiator_user_id="u1",
        analysis_ids=[a.analysis_id for a in analyses],
        document_ids=document_ids or ["d1"],
        analyses=analyses,
        results=results or {"a1": _result()},
        findings=findings,
        evidence_by_finding=evidence_by_finding or {"f1": [_evidence()]},
        locations_by_evidence=locations_by_evidence or {"e1": [_location()]},
        history_by_finding=history_by_finding or {},
        document_names={"d1": "p.pdf"} if document_names is None else document_names,
        document_status={"d1": "SUCCESS"} if document_status is None else document_status,
        document_types={"d1": "PDF"} if document_types is None else document_types,
    )


def test_executive_summary_counts_and_no_percentage():
    snapshot = _build()
    es = snapshot.executive_summary
    assert es.project_name == "Acme"
    assert es.analyzed_document_count == 1
    assert es.finding_count == 1
    assert es.category_counts["POTENTIAL_GAP"] == 1
    assert es.status_counts["NEW"] == 1
    assert not hasattr(es, "compliance_percentage")


def test_category_and_status_are_separate():
    snapshot = _build(
        findings=[
            _finding("f1", FindingCategory.POTENTIAL_GAP, FindingStatus.ACCEPTED),
            _finding("f2", FindingCategory.CONFIRMED_INFORMATION, FindingStatus.REJECTED),
        ],
        evidence_by_finding={"f1": [_evidence("e1", "f1")], "f2": []},
        locations_by_evidence={"e1": [_location("e1")]},
    )
    ov = snapshot.findings_overview
    assert ov.category_counts["POTENTIAL_GAP"] == 1
    assert ov.category_counts["CONFIRMED_INFORMATION"] == 1
    assert ov.status_counts["ACCEPTED"] == 1
    assert ov.status_counts["REJECTED"] == 1
    # A potential gap accepted by a human is still categorised as a potential gap.
    f1 = next(f for f in snapshot.detailed_findings if f.finding_id == "f1")
    assert f1.category == "POTENTIAL_GAP"
    assert f1.status == "ACCEPTED"
    assert f1.human_reviewed is True


def test_human_review_note_does_not_assert_conformity():
    snapshot = _build()
    note = snapshot.limitations.items[0]
    assert "ACCEPTED" in note and "does not assert ISO conformity" in note
    assert snapshot.executive_summary.limitations == snapshot.limitations.items


def test_missing_evidence_is_explicit():
    snapshot = _build(evidence_by_finding={"f1": []}, locations_by_evidence={})
    finding = snapshot.detailed_findings[0]
    assert finding.has_evidence is False
    assert any("has no evidence" in item for item in snapshot.limitations.items)


def test_unknown_requirement_is_a_limitation():
    snapshot = _build(findings=[_finding(requirement_refs=["A.99.99"])])
    assert any("unknown ISO requirement" in item for item in snapshot.limitations.items)


def test_missing_document_is_a_limitation():
    snapshot = _build(document_names={}, document_status={})
    assert any("is unavailable" in item for item in snapshot.limitations.items)


def test_analysis_warning_and_insufficient_context_are_limitations():
    snapshot = _build(
        analyses=[_analysis(status=AnalysisStatus.INSUFFICIENT_CONTEXT)],
        results={
            "a1": _result(
                warnings=["w1"],
                limitations=["l1"],
                status=AnalysisStatus.INSUFFICIENT_CONTEXT,
            )
        },
    )
    joined = " ".join(snapshot.limitations.items)
    assert "insufficient context" in joined
    assert "w1" in joined and "l1" in joined


def test_fingerprint_is_reproducible_and_status_sensitive():
    first = _build()
    second = _build()
    assert first.content_fingerprint == second.content_fingerprint
    assert first.snapshot_version == SNAPSHOT_VERSION

    changed = _build(
        findings=[_finding(status=FindingStatus.ACCEPTED)],
        history_by_finding={"f1": [_history()]},
    )
    assert changed.content_fingerprint != first.content_fingerprint


def test_evidence_register_and_source_coordinates():
    snapshot = _build()
    assert len(snapshot.evidence_register) == 1
    evidence = snapshot.evidence_register[0]
    assert evidence.source_locations[0].page_number == 1
    assert evidence.source_available is True


def test_snapshot_rejects_unknown_fields():
    from pydantic import ValidationError

    from iso_assistant.reports.contracts import AssessmentReportSnapshot

    data = _build().model_dump()
    data["unexpected"] = 1
    try:
        AssessmentReportSnapshot.model_validate(data)
    except ValidationError:
        return
    raise AssertionError("snapshot accepted an unknown field")


def test_report_snapshot_error_is_importable():
    assert issubclass(ReportSnapshotError, ValueError)