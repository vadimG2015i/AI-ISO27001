"""Integration tests for assessment snapshots in reports and exports (7.3.1)."""

from __future__ import annotations

import hashlib
import uuid

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentCriterionEvidenceLink,
    AssessmentReport,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
)
from iso_assistant.reports.export_contracts import ExportFormat
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import (
    SNAPSHOT_VERSION,
    AssessmentReportService,
)
from iso_assistant.services.compliance_assessment_service import (
    COMPLETENESS_VERIFIED_COMPLETE,
    LINK_ACCEPTED,
    SOURCE_VERIFIED,
    ComplianceAssessmentService,
    CriterionInput,
)
from iso_assistant.services.passage_evidence_service import (
    STATUS_ACCEPTED,
    PassageEvidenceService,
)
from tests.conftest import make_user_context

PROJECT_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
TEXT = "Authentication is required for all remote access."


def _seed(db):
    db.add(
        Project(
            id=PROJECT_ID,
            name="Assessment Report Project",
            organization_name="Org",
            scope_description="scope",
        )
    )
    db.flush()
    document = Document(
        project_id=PROJECT_ID,
        filename="access.txt",
        file_type="TXT",
        file_extension=".txt",
        file_hash=uuid.uuid4().hex,
        file_size_bytes=len(TEXT.encode("utf-8")),
        extraction_status="SUCCESS",
        raw_text=TEXT,
    )
    db.add(document)
    db.flush()
    passage = DocumentPassage(
        project_id=PROJECT_ID,
        document_id=document.id,
        passage_key="pass-report",
        text=TEXT,
        order_index=0,
        start_offset=0,
        end_offset=len(TEXT),
        content_hash=hashlib.sha256(TEXT.encode("utf-8")).hexdigest(),
    )
    db.add(passage)
    control = ISOControl(
        id="A.5.15",
        category="Annex A",
        theme="Organizational",
        title="Access control",
        summary="Access rules.",
        guidance="Review access.",
    )
    db.add(control)
    db.flush()
    return document, passage, control


def test_report_snapshot_embeds_latest_assessment_and_exports_use_it(
    in_memory_db, _make_user_context, monkeypatch, tmp_path
):
    from iso_assistant.services import assessment_report_export_service as module

    monkeypatch.setattr(module.settings, "export_dir", tmp_path / "exports")
    document, passage, control = _seed(in_memory_db)
    analyst = _make_user_context("analyst-r", UserRole.ANALYST, PROJECT_ID)
    auditor = _make_user_context("auditor-r", UserRole.AUDITOR, PROJECT_ID)
    admin = _make_user_context("admin-r", UserRole.ADMINISTRATOR, PROJECT_ID)

    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        PROJECT_ID,
        passage.id,
        analyst,
        control_ids=[control.id],
    )
    PassageEvidenceService.review_evidence(
        in_memory_db, evidence.evidence_id, STATUS_ACCEPTED, auditor
    )
    PassageEvidenceService.review_link(
        in_memory_db, evidence.control_links[0].link_id, STATUS_ACCEPTED, auditor
    )
    criterion_set = ComplianceAssessmentService.create_criterion_set(
        in_memory_db,
        PROJECT_ID,
        control.id,
        "CONTROL",
        "1",
        "INTERNAL_REVIEW",
        "Reviewed criteria",
        None,
        "1",
        "section 1",
        [
            CriterionInput(
                criterion_id="R1",
                description="Access rule is documented.",
                source="INTERNAL_REVIEW",
                version="1",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
        admin,
    )
    for link in (
        in_memory_db.query(AssessmentCriterionEvidenceLink)
        .filter(
            AssessmentCriterionEvidenceLink.criterion_set_id
            == criterion_set.criterion_set_id
        )
        .all()
    ):
        ComplianceAssessmentService.review_criterion_evidence_link(
            in_memory_db, link.id, LINK_ACCEPTED, "Accepted.", admin
        )
    ComplianceAssessmentService.verify_criterion_set(
        in_memory_db,
        criterion_set.criterion_set_id,
        COMPLETENESS_VERIFIED_COMPLETE,
        SOURCE_VERIFIED,
        "Verified basis.",
        admin,
    )
    assessment = ComplianceAssessmentService.assess_control(
        in_memory_db,
        PROJECT_ID,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )

    report = AssessmentReportService.generate_report(
        in_memory_db, admin, PROJECT_ID, document_ids=[document.id]
    )
    in_memory_db.commit()
    assert report.snapshot.snapshot_version == SNAPSHOT_VERSION
    assert len(report.snapshot.assessment_snapshots) == 1
    embedded = report.snapshot.assessment_snapshots[0]
    assert embedded.snapshot_id == assessment.snapshot_id
    assert embedded.accepted_evidence_count == 1
    assert embedded.preliminary_status == assessment.preliminary_status
    assert embedded.criteria[0]["criterion_id"] == "R1"

    artifacts = [
        AssessmentReportExportService.export_report(
            in_memory_db, admin, PROJECT_ID, report.report_id, fmt
        )
        for fmt in (ExportFormat.PDF, ExportFormat.DOCX, ExportFormat.XLSX)
    ]
    assert len({a.snapshot_fingerprint for a in artifacts}) == 1

    in_memory_db.query(AssessmentReport).update({"title": "changed"})
    in_memory_db.flush()
    current = AssessmentReportService.get_report(
        in_memory_db, admin, PROJECT_ID, report.report_id
    )
    assert current.snapshot.assessment_snapshots[0].snapshot_id == assessment.snapshot_id