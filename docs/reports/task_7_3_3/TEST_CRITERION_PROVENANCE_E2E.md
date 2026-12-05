"""E2E criterion provenance, approval and report compatibility (7.3.3)."""

from __future__ import annotations

import hashlib
import uuid

from iso_assistant.constants import ComplianceStatus, UserRole
from iso_assistant.db.models import (
    AssessmentCriterionEvidenceLink,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
)
from iso_assistant.reports.contracts import AssessmentReportSnapshot
from iso_assistant.reports.export_contracts import ExportFormat
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import (
    LEGACY_CRITERION_SNAPSHOT_VERSION,
    AssessmentReportService,
    ReportSnapshotBuilder,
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

PROJECT_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc"
TEXT = "Remote access requires authentication and approval."


def _seed(db):
    db.add(
        Project(
            id=PROJECT_ID,
            name="Criterion E2E",
            organization_name="Org",
            scope_description="scope",
        )
    )
    db.flush()
    document = Document(
        project_id=PROJECT_ID,
        filename="policy.txt",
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
        passage_key="pass-criterion-e2e",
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


def test_criterion_provenance_e2e_and_legacy_report_read(
    in_memory_db, _make_user_context, monkeypatch, tmp_path
):
    from iso_assistant.services import assessment_report_export_service as module

    monkeypatch.setattr(module.settings, "export_dir", tmp_path / "exports")
    document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-ce", UserRole.ANALYST, PROJECT_ID
    )
    auditor = make_user_context(
        in_memory_db, "auditor-ce", UserRole.AUDITOR, PROJECT_ID
    )
    admin = make_user_context(
        in_memory_db, "admin-ce", UserRole.ADMINISTRATOR, PROJECT_ID
    )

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
        document.id,
        "1",
        "section 1",
        [
            CriterionInput(
                criterion_id="C1",
                description="Remote access is authenticated.",
                source="Reviewed policy",
                source_type="INTERNAL_REVIEW",
                source_document_id=document.id,
                source_document_version="1",
                source_location="section 1",
                version="1",
                normative=True,
                normative_basis="Reviewed internal policy clause.",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
        admin,
    )
    links = (
        in_memory_db.query(AssessmentCriterionEvidenceLink)
        .filter(
            AssessmentCriterionEvidenceLink.criterion_set_id
            == criterion_set.criterion_set_id
        )
        .all()
    )
    for link in links:
        ComplianceAssessmentService.review_criterion_evidence_link(
            in_memory_db, link.id, LINK_ACCEPTED, "Accepted.", admin
        )
    ComplianceAssessmentService.verify_criterion_set(
        in_memory_db,
        criterion_set.criterion_set_id,
        COMPLETENESS_VERIFIED_COMPLETE,
        SOURCE_VERIFIED,
        "Reviewed internal policy clause.",
        admin,
    )

    assessment = ComplianceAssessmentService.assess_control(
        in_memory_db,
        PROJECT_ID,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert assessment.status == ComplianceStatus.COMPLIANT.value
    approved = ComplianceAssessmentService.approve_snapshot(
        in_memory_db,
        assessment.snapshot_id,
        ComplianceStatus.COMPLIANT,
        "Approved after provenance review.",
        admin,
    )
    assert approved.approval_status == "APPROVED_HUMAN"
    assert approved.preliminary_status == ComplianceStatus.COMPLIANT.value

    report = AssessmentReportService.generate_report(
        in_memory_db, admin, PROJECT_ID, document_ids=[document.id]
    )
    in_memory_db.commit()
    embedded = report.snapshot.assessment_snapshots[0]
    assert embedded.criterion_set_id == criterion_set.criterion_set_id
    assert embedded.completeness_status == COMPLETENESS_VERIFIED_COMPLETE
    assert embedded.source_verification_status == SOURCE_VERIFIED
    artifacts = [
        AssessmentReportExportService.export_report(
            in_memory_db, admin, PROJECT_ID, report.report_id, fmt
        )
        for fmt in (ExportFormat.PDF, ExportFormat.DOCX, ExportFormat.XLSX)
    ]
    assert len({a.snapshot_fingerprint for a in artifacts}) == 1

    legacy_data = report.snapshot.model_dump(mode="json")
    legacy_data["snapshot_version"] = LEGACY_CRITERION_SNAPSHOT_VERSION
    for assessment_data in legacy_data["assessment_snapshots"]:
        for field in (
            "criterion_set_id",
            "criterion_set_version",
            "criterion_set_fingerprint",
            "completeness_status",
            "source_verification_status",
            "conflicts",
        ):
            assessment_data.pop(field, None)
    legacy = AssessmentReportSnapshot.model_validate(legacy_data)
    assert ReportSnapshotBuilder.fingerprint(legacy)