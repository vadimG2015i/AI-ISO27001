"""End-to-end SoA -> implementation -> assessment -> report test (7.4.2)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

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
from iso_assistant.services.document_workspace_service import DocumentWorkspaceService
from iso_assistant.services.passage_evidence_service import (
    STATUS_ACCEPTED,
    PassageEvidenceService,
)
from iso_assistant.soa.implementation_service import ControlImplementationService
from iso_assistant.soa.models import EffectivenessResult, ImplementationStatus
from iso_assistant.soa.service import StatementOfApplicabilityService
from tests.conftest import make_user_context

PROJECT_ID = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
TEXT = "Remote access is authenticated and reviewed quarterly."


def _seed(db):
    db.add(
        Project(
            id=PROJECT_ID,
            name="Implementation Report Project",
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
        passage_key="pass-impl-report",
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


def _approve_soa(db, analyst, admin):
    draft = StatementOfApplicabilityService.create_draft(
        db, PROJECT_ID, None, analyst
    )
    for item in draft.items:
        StatementOfApplicabilityService.update_item(
            db,
            draft.soa_version_id,
            item.control_id,
            is_applicable=item.is_applicable,
            justification="Reviewed and retained within the assessment scope.",
            implementation_status=item.implementation_status,
            responsible_role=item.responsible_role,
            target_date=item.target_date,
            risk_ids=item.risk_ids,
            treatment_ids=item.treatment_ids,
            evidence_ids=item.evidence_ids,
            assessment_snapshot_id=item.assessment_snapshot_id,
            user_context=analyst,
        )
    StatementOfApplicabilityService.submit_for_review(
        db, draft.soa_version_id, analyst
    )
    return StatementOfApplicabilityService.approve(
        db, draft.soa_version_id, "Approved for the implementation chain.", admin
    )


def test_soa_implementation_assessment_report_chain(
    in_memory_db, monkeypatch, tmp_path
):
    from iso_assistant.services import assessment_report_export_service as export_module

    monkeypatch.setattr(export_module.settings, "export_dir", tmp_path / "exports")
    document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-chain", UserRole.ANALYST, PROJECT_ID
    )
    auditor = make_user_context(
        in_memory_db, "auditor-chain", UserRole.AUDITOR, PROJECT_ID
    )
    admin = make_user_context(
        in_memory_db, "admin-chain", UserRole.ADMINISTRATOR, PROJECT_ID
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
        None,
        "1",
        "section 1",
        [
            CriterionInput(
                criterion_id="C1",
                description="Remote access is authenticated.",
                source="Reviewed policy",
                version="1",
                normative=True,
                normative_basis="Reviewed clause.",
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
        "Reviewed clause.",
        admin,
    )

    approved = _approve_soa(in_memory_db, analyst, admin)
    soa_view = StatementOfApplicabilityService.get_version(
        in_memory_db, approved.soa_version_id, admin
    )
    soa_item = next(item for item in soa_view.items if item.control_id == control.id)
    assert soa_item.operational_implementation_id is not None
    assert soa_item.operational_status == ImplementationStatus.NOT_STARTED.value

    ControlImplementationService.assign_owner(
        in_memory_db,
        PROJECT_ID,
        control.id,
        analyst.user_id,
        "Analyst owns access-control evidence and operation.",
        analyst,
    )
    ControlImplementationService.update_plan(
        in_memory_db,
        PROJECT_ID,
        control.id,
        start_date=datetime.now(UTC) - timedelta(days=5),
        target_date=datetime.now(UTC) + timedelta(days=5),
        next_review_at=datetime.now(UTC) + timedelta(days=30),
        user_context=analyst,
    )
    ControlImplementationService.link_evidence(
        in_memory_db,
        PROJECT_ID,
        control.id,
        [evidence.evidence_id],
        analyst,
    )
    for status in (
        ImplementationStatus.PLANNED.value,
        ImplementationStatus.IN_PROGRESS.value,
        ImplementationStatus.IMPLEMENTED.value,
    ):
        ControlImplementationService.transition_status(
            in_memory_db,
            PROJECT_ID,
            control.id,
            status,
            "Implementation evidence is available and reviewed.",
            None,
            analyst,
        )
    ControlImplementationService.record_effectiveness_review(
        in_memory_db,
        PROJECT_ID,
        control.id,
        review_period_start=datetime.now(UTC) - timedelta(days=30),
        review_period_end=datetime.now(UTC),
        evidence_ids=[evidence.evidence_id],
        result=EffectivenessResult.EFFECTIVE.value,
        rationale="Sampled evidence shows the control is effective.",
        deficiencies="",
        follow_up_required=False,
        next_review_at=datetime.now(UTC) + timedelta(days=90),
        user_context=admin,
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, admin, PROJECT_ID, document.id
    )
    assert workspace.control_implementation_count == 1
    assert workspace.control_implementations[0].control_id == control.id
    assert workspace.control_implementations[0].effectiveness_result == (
        EffectivenessResult.EFFECTIVE.value
    )

    assessment = ComplianceAssessmentService.assess_control(
        in_memory_db,
        PROJECT_ID,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert assessment.implementation_status == ImplementationStatus.IMPLEMENTED.value
    assert assessment.control_owner_id == analyst.user_id
    assert assessment.effectiveness_result == EffectivenessResult.EFFECTIVE.value
    assert assessment.implementation_fingerprint == (
        ControlImplementationService.implementation_fingerprint(
            in_memory_db, PROJECT_ID, control.id
        )
    )

    ControlImplementationService.update_plan(
        in_memory_db,
        PROJECT_ID,
        control.id,
        start_date=datetime.now(UTC) - timedelta(days=5),
        target_date=datetime.now(UTC) + timedelta(days=2),
        next_review_at=datetime.now(UTC) + timedelta(days=30),
        user_context=analyst,
    )
    assert ComplianceAssessmentService.is_stale(in_memory_db, assessment) is True

    report = AssessmentReportService.generate_report(
        in_memory_db, admin, PROJECT_ID, document_ids=[document.id]
    )
    in_memory_db.commit()
    assert report.snapshot.snapshot_version == SNAPSHOT_VERSION
    embedded = report.snapshot.assessment_snapshots[0]
    assert embedded.implementation_status == ImplementationStatus.IMPLEMENTED.value
    assert embedded.control_owner_id == analyst.user_id
    assert embedded.effectiveness_result == EffectivenessResult.EFFECTIVE.value
    assert embedded.implementation_fingerprint
    assert embedded.is_stale is True

    ControlImplementationService.update_plan(
        in_memory_db,
        PROJECT_ID,
        control.id,
        start_date=datetime.now(UTC) - timedelta(days=5),
        target_date=datetime.now(UTC) + timedelta(days=1),
        next_review_at=datetime.now(UTC) + timedelta(days=30),
        user_context=analyst,
    )
    in_memory_db.query(AssessmentReport).update({"title": "changed"})
    in_memory_db.flush()
    reread = AssessmentReportService.get_report(
        in_memory_db, admin, PROJECT_ID, report.report_id
    )
    stored = reread.snapshot.assessment_snapshots[0]
    assert stored.snapshot_id == embedded.snapshot_id
    assert stored.implementation_fingerprint == embedded.implementation_fingerprint
    assert stored.is_stale is True

    artifact = AssessmentReportExportService.export_report(
        in_memory_db, admin, PROJECT_ID, report.report_id, ExportFormat.XLSX
    )
    download = AssessmentReportExportService.get_export_download(
        in_memory_db, admin, PROJECT_ID, artifact.export_id
    )
    from io import BytesIO

    from openpyxl import load_workbook

    workbook = load_workbook(BytesIO(download.data))
    headers = [
        cell.value
        for cell in workbook["Control Assessments"][1]
    ]
    assert "Implementation" in headers
    assert "Owner" in headers
    assert "Effectiveness" in headers
    assert "Implementation Fingerprint" in headers