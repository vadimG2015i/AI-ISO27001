"""Integration test: SoA approval changes assessment fingerprint (7.4.1)."""

from __future__ import annotations

import hashlib
import uuid

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentCriterionEvidenceLink,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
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
from iso_assistant.soa.service import StatementOfApplicabilityService
from tests.conftest import make_user_context

PROJECT_ID = "dddddddd-dddd-dddd-dddd-dddddddddddd"
TEXT = "Remote access is authenticated."


def _seed(db):
    db.add(
        Project(
            id=PROJECT_ID,
            name="SoA Assessment",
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
        passage_key="pass-soa",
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


def test_soa_approval_changes_assessment_fingerprint(in_memory_db):
    _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-soa-int", UserRole.ANALYST, PROJECT_ID
    )
    auditor = make_user_context(
        in_memory_db, "auditor-soa-int", UserRole.AUDITOR, PROJECT_ID
    )
    admin = make_user_context(
        in_memory_db, "admin-soa-int", UserRole.ADMINISTRATOR, PROJECT_ID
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

    before = ComplianceAssessmentService.assess_control(
        in_memory_db,
        PROJECT_ID,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert before.soa_version_id is None

    draft = StatementOfApplicabilityService.create_draft(
        in_memory_db, PROJECT_ID, None, analyst
    )
    for item in draft.items:
        StatementOfApplicabilityService.update_item(
            in_memory_db,
            draft.soa_version_id,
            item.control_id,
            is_applicable=item.is_applicable,
            justification="Reviewed and retained within scope.",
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
        in_memory_db, draft.soa_version_id, analyst
    )
    approved = StatementOfApplicabilityService.approve(
        in_memory_db, draft.soa_version_id, "Approved SoA.", admin
    )

    after = ComplianceAssessmentService.assess_control(
        in_memory_db,
        PROJECT_ID,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert after.soa_version_id == approved.soa_version_id
    assert after.soa_workflow_status == "Approved"
    assert after.evidence_fingerprint != before.evidence_fingerprint
    assert ComplianceAssessmentService.is_stale(in_memory_db, before) is True