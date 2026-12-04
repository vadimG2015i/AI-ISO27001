"""Unit tests for versioned snapshot provenance (Task 7.2.2)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace

from iso_assistant.analysis.contracts import AnalysisStatus, FindingCategory
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.reports.contracts import (
    AssessmentReportSnapshot,
    ReportControlProvenance,
    ReportEvidenceReviewStatus,
    ReportEvidenceType,
    ReportPassageEvidenceProvenance,
    ReportSourceIntegrity,
)
from iso_assistant.services.assessment_report_service import (
    LEGACY_SNAPSHOT_VERSION,
    SNAPSHOT_VERSION,
    ReportSnapshotBuilder,
)

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
PROFILE_ID = "iso27001.semantic_analysis"
PROFILE_VERSION = "1.0.0"
EDITION = "ISO/IEC 27001:2022"


def _project():
    return SimpleNamespace(name="Acme", scope_description="All assets")


def _analysis():
    return SimpleNamespace(
        id="run-a1",
        analysis_id="a1",
        document_id="d1",
        provider="ollama",
        model="m",
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        status=AnalysisStatus.COMPLETED.value,
    )


def _result():
    from iso_assistant.analysis.contracts import SemanticAnalysisResult

    return SemanticAnalysisResult(
        analysis_id="a1",
        document_id="d1",
        filename="p.pdf",
        provider="ollama",
        model="m",
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        standard_edition=EDITION,
        status=AnalysisStatus.COMPLETED,
        summary="s",
        findings=[],
        analyzed_chunk_count=1,
    )


def _finding():
    return SimpleNamespace(
        finding_id="f1",
        analysis_id="a1",
        document_id="d1",
        category=FindingCategory.POTENTIAL_GAP.value,
        title="Title",
        description="Description",
        justification="Justification",
        confidence=0.5,
        status=FindingStatus.NEW.value,
        requirement_refs=json.dumps(["A.5.15"]),
        standard_edition=EDITION,
    )


def _provenance(record_id: str = "p1") -> ReportPassageEvidenceProvenance:
    return ReportPassageEvidenceProvenance(
        provenance_id=record_id,
        evidence_id="pe1",
        evidence_type=ReportEvidenceType.PASSAGE,
        control_id="A.5.15",
        control_title="Access control",
        document_id="d1",
        document_filename="p.pdf",
        section_id="s1",
        section_key="sec-1",
        passage_id="pass-1",
        passage_key="pass-key",
        start_offset=0,
        end_offset=10,
        content_hash="a" * 64,
        excerpt="Access",
        source_quote="Access control",
        evidence_status=ReportEvidenceReviewStatus.ACCEPTED,
        source_integrity=ReportSourceIntegrity.CURRENT,
        origin="MANUAL",
        created_by="u1",
        created_at=NOW,
        reviewed_by="u2",
        reviewed_at=NOW,
        review_notes="ok",
        link_id="l1",
        mapping_source="MANUAL_AUDITOR",
        mapping_reason="reason",
        confidence_score=1.0,
        link_review_status=ReportEvidenceReviewStatus.ACCEPTED,
        link_reviewed_by="u2",
        link_reviewed_at=NOW,
        link_created_by="u1",
        link_created_at=NOW,
    )


def _build(**overrides):
    values = {
        "project": _project(),
        "report_id": "report-1",
        "report_title": "Report",
        "report_type": "ISO27001_ASSESSMENT",
        "standard_edition": EDITION,
        "profile_id": PROFILE_ID,
        "profile_version": PROFILE_VERSION,
        "generated_at": NOW,
        "report_version": 1,
        "initiator_user_id": "u1",
        "analysis_ids": ["a1"],
        "document_ids": ["d1"],
        "analyses": [_analysis()],
        "results": {"a1": _result()},
        "findings": [_finding()],
        "evidence_by_finding": {},
        "locations_by_evidence": {},
        "history_by_finding": {},
        "document_names": {"d1": "p.pdf"},
        "document_status": {"d1": "SUCCESS"},
        "document_types": {"d1": "PDF"},
        "evidence_provenance": [
            ReportControlProvenance(
                control_id="A.5.15",
                control_title="Access control",
                evidence=[_provenance()],
            )
        ],
        "excluded_provenance": [
            _provenance("excluded").model_copy(
                update={
                    "evidence_status": ReportEvidenceReviewStatus.REJECTED,
                    "source_integrity": ReportSourceIntegrity.STALE,
                }
            )
        ],
    }
    values.update(overrides)
    return ReportSnapshotBuilder.build(**values)


def test_snapshot_embeds_report_id_and_provenance():
    snapshot = _build()

    assert snapshot.snapshot_version == SNAPSHOT_VERSION
    assert snapshot.report_id == "report-1"
    assert len(snapshot.evidence_provenance) == 1
    record = snapshot.evidence_provenance[0].evidence[0]
    assert record.evidence_type == ReportEvidenceType.PASSAGE
    assert record.control_id == "A.5.15"
    assert record.passage_key == "pass-key"
    assert record.source_integrity == ReportSourceIntegrity.CURRENT
    assert len(snapshot.excluded_provenance) == 1
    assert (
        snapshot.excluded_provenance[0].evidence_status
        == ReportEvidenceReviewStatus.REJECTED
    )


def test_legacy_fingerprint_ignores_new_snapshot_fields():
    snapshot = _build()
    legacy_data = snapshot.model_dump(mode="json")
    for field in ("report_id", "evidence_provenance", "excluded_provenance"):
        legacy_data.pop(field, None)
    legacy_data["snapshot_version"] = LEGACY_SNAPSHOT_VERSION
    legacy = AssessmentReportSnapshot.model_validate(legacy_data)

    changed = legacy.model_copy(
        update={
            "report_id": "different-report",
            "evidence_provenance": [
                ReportControlProvenance(
                    control_id="A.5.15",
                    control_title="Access control",
                    evidence=[_provenance("other")],
                )
            ],
        }
    )

    assert ReportSnapshotBuilder.fingerprint(legacy) == (
        ReportSnapshotBuilder.fingerprint(changed)
    )
    assert ReportSnapshotBuilder.fingerprint(legacy) != (
        ReportSnapshotBuilder.fingerprint(snapshot)
    )