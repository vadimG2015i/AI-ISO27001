"""Unit tests for the evidence-based compliance assessment engine (7.3.1)."""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from iso_assistant.constants import ComplianceStatus, UserRole
from iso_assistant.db.models import (
    AssessmentCriterionEvidenceLink,
    AssessmentSnapshot,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
)
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.compliance_assessment_service import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    COMPLETENESS_VERIFIED_COMPLETE,
    LINK_ACCEPTED,
    SOURCE_VERIFIED,
    ComplianceAssessmentService,
    CriterionInput,
)
from iso_assistant.services.passage_evidence_service import (
    STATUS_ACCEPTED,
    STATUS_PROPOSED,
    PassageEvidenceService,
    PassageEvidenceValidationError,
)
from tests.conftest import make_user_context

TEXT = "Authentication is required for all remote access."


def _project(db, name: str = "Assessment Project") -> Project:
    project = Project(
        name=name,
        organization_name="Test Org",
        scope_description="Test scope",
    )
    db.add(project)
    db.flush()
    return project


def _document(db, project_id: str, text: str = TEXT) -> Document:
    document = Document(
        project_id=project_id,
        filename="access.txt",
        file_type="TXT",
        file_extension=".txt",
        file_hash=uuid.uuid4().hex,
        file_size_bytes=len(text.encode("utf-8")),
        extraction_status="SUCCESS",
        raw_text=text,
    )
    db.add(document)
    db.flush()
    return document


def _passage(db, project_id: str, document_id: str, text: str = TEXT) -> DocumentPassage:
    passage = DocumentPassage(
        project_id=project_id,
        document_id=document_id,
        passage_key="pass-1",
        section_key="sec-1",
        text=text,
        order_index=0,
        start_offset=0,
        end_offset=len(text),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
    db.add(passage)
    db.flush()
    return passage


def _control(db, control_id: str = "A.5.15") -> ISOControl:
    control = ISOControl(
        id=control_id,
        category="Annex A",
        theme="Organizational",
        title="Access control",
        summary="Access control rules.",
        guidance="Review access.",
    )
    db.add(control)
    db.flush()
    return control


def _seed(db):
    project = _project(db)
    document = _document(db, project.id)
    passage = _passage(db, project.id, document.id)
    control = _control(db)
    return project, document, passage, control


def _verified_criterion_set(
    db, project, control, admin, criteria, normative_basis="Verified review basis"
):
    set_view = ComplianceAssessmentService.create_criterion_set(
        db,
        project.id,
        control.id,
        "CONTROL",
        "1",
        "INTERNAL_REVIEW",
        "Reviewed criteria",
        None,
        "1",
        "section 1",
        criteria,
        admin,
    )
    links = (
        db.query(AssessmentCriterionEvidenceLink)
        .filter(AssessmentCriterionEvidenceLink.criterion_set_id == set_view.criterion_set_id)
        .all()
    )
    for link in links:
        ComplianceAssessmentService.review_criterion_evidence_link(
            db, link.id, LINK_ACCEPTED, "Accepted by reviewer.", admin
        )
    ComplianceAssessmentService.verify_criterion_set(
        db,
        set_view.criterion_set_id,
        COMPLETENESS_VERIFIED_COMPLETE,
        SOURCE_VERIFIED,
        normative_basis,
        admin,
    )
    return set_view


def test_no_evidence_is_information_absent_not_non_compliant(in_memory_db) -> None:
    project, _document, _passage, control = _seed(in_memory_db)
    admin = make_user_context(
        in_memory_db, "admin-1", UserRole.ADMINISTRATOR, project.id
    )

    view = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )

    assert view.status == ComplianceStatus.INFORMATION_ABSENT.value
    assert view.approval_status == APPROVAL_PENDING
    assert view.accepted_evidence_count == 0


def test_proposed_link_is_not_accepted_evidence(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-1", UserRole.ANALYST, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-2", UserRole.ADMINISTRATOR, project.id
    )

    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
        passage.id,
        analyst,
        control_ids=[control.id],
    )
    assert evidence.control_links[0].review_status == STATUS_PROPOSED
    assert evidence.control_links[0].reviewed_by is None

    view = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )
    assert view.status == ComplianceStatus.INSUFFICIENT_EVIDENCE.value
    assert view.proposed_link_count == 1
    assert view.accepted_evidence_count == 0


def test_accepted_evidence_without_criteria_is_insufficient_not_partial(
    in_memory_db,
) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-2", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-1", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-3", UserRole.ADMINISTRATOR, project.id
    )

    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
        passage.id,
        analyst,
        control_ids=[control.id],
    )
    PassageEvidenceService.review_evidence(
        in_memory_db, evidence.evidence_id, STATUS_ACCEPTED, auditor
    )
    link_id = evidence.control_links[0].link_id
    PassageEvidenceService.review_link(
        in_memory_db, link_id, STATUS_ACCEPTED, auditor
    )

    first = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )
    second = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )
    assert first.status == ComplianceStatus.INSUFFICIENT_EVIDENCE.value
    assert first.preliminary_status == first.status
    assert first.accepted_evidence_count == 1
    assert first.evidence_fingerprint == second.evidence_fingerprint
    assert second.snapshot_version == first.snapshot_version + 1
    assert second.supersedes_snapshot_id == first.snapshot_id

    passage.text = "Changed text."
    passage.content_hash = hashlib.sha256(passage.text.encode("utf-8")).hexdigest()
    in_memory_db.flush()
    assert ComplianceAssessmentService.is_stale(in_memory_db, second)


def test_snapshot_is_immutable_and_version_is_unique(in_memory_db) -> None:
    project, _document, _passage, control = _seed(in_memory_db)
    admin = make_user_context(
        in_memory_db, "admin-4", UserRole.ADMINISTRATOR, project.id
    )
    view = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )
    row = in_memory_db.query(AssessmentSnapshot).filter(
        AssessmentSnapshot.id == view.snapshot_id
    ).one()
    row.status = ComplianceStatus.COMPLIANT.value
    with pytest.raises(RuntimeError):
        in_memory_db.flush()
    in_memory_db.rollback()

    duplicate = AssessmentSnapshot(
        project_id=project.id,
        control_id=control.id,
        snapshot_version=view.snapshot_version,
        schema_version=view.schema_version,
        algorithm_version=view.algorithm_version,
        status=view.status,
        rationale="duplicate",
        evidence_fingerprint=view.evidence_fingerprint,
        evidence_provenance_json="[]",
        finding_ids_json="[]",
        criteria_json="[]",
        created_by=admin.user_id,
    )
    in_memory_db.add(duplicate)
    with pytest.raises(IntegrityError):
        in_memory_db.flush()
    in_memory_db.rollback()


def test_not_applicable_requires_verified_soa(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-3", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-2", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-5", UserRole.ADMINISTRATOR, project.id
    )
    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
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
    view = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )

    with pytest.raises(DomainValidationError):
        ComplianceAssessmentService.approve_snapshot(
            in_memory_db,
            view.snapshot_id,
            ComplianceStatus.NOT_APPLICABLE,
            "No SoA.",
            admin,
        )

    from iso_assistant.soa.service import StatementOfApplicabilityService

    soa = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, admin
    )

    StatementOfApplicabilityService.update_item(
        in_memory_db,
        soa.soa_version_id,
        control.id,
        is_applicable=False,
        justification="No remote access in scope.",
        implementation_status="Not Implemented",
        responsible_role=None,
        target_date=None,
        risk_ids=[],
        treatment_ids=[],
        evidence_ids=[],
        assessment_snapshot_id=None,
        user_context=admin,
    )
    StatementOfApplicabilityService.submit_for_review(
        in_memory_db, soa.soa_version_id, admin
    )
    StatementOfApplicabilityService.approve(
        in_memory_db,
        soa.soa_version_id,
        "Approved exclusion.",
        admin,
    )
    view = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )
    approved = ComplianceAssessmentService.approve_snapshot(
        in_memory_db,
        view.snapshot_id,
        ComplianceStatus.NOT_APPLICABLE,
        "Verified SoA exclusion.",
        admin,
    )
    assert approved.approval_status == APPROVAL_APPROVED
    assert approved.snapshot_version == view.snapshot_version + 1


def test_cross_project_access_is_denied(in_memory_db) -> None:
    project_a, _doc_a, _pass_a, control_a = _seed(in_memory_db)
    project_b = _project(in_memory_db, "Other Project")
    admin_a = make_user_context(
        in_memory_db, "admin-a", UserRole.ADMINISTRATOR, project_a.id
    )
    admin_b = make_user_context(
        in_memory_db, "admin-b", UserRole.ADMINISTRATOR, project_b.id
    )
    view = ComplianceAssessmentService.assess_control(
        in_memory_db, project_a.id, control_a.id, admin_a
    )

    with pytest.raises(UnauthorizedActionError):
        ComplianceAssessmentService.get_snapshot(
            in_memory_db, view.snapshot_id, admin_b
        )
    with pytest.raises(UnauthorizedActionError):
        ComplianceAssessmentService.assess_control(
            in_memory_db, project_a.id, control_a.id, admin_b
        )

def test_stale_evidence_cannot_be_accepted(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-stale", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-stale", UserRole.AUDITOR, project.id
    )
    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
        passage.id,
        analyst,
        control_ids=[control.id],
    )
    passage.text = "Changed."
    passage.content_hash = hashlib.sha256(passage.text.encode("utf-8")).hexdigest()
    in_memory_db.flush()

    with pytest.raises(PassageEvidenceValidationError):
        PassageEvidenceService.review_evidence(
            in_memory_db, evidence.evidence_id, STATUS_ACCEPTED, auditor
        )


def test_criterion_decisions_drive_partial_and_compliant_status(
    in_memory_db,
) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-criteria", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-criteria", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-criteria", UserRole.ADMINISTRATOR, project.id
    )
    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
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

    partial_set = _verified_criterion_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            CriterionInput(
                criterion_id="C1",
                description="Access rule is documented.",
                source="INTERNAL_REVIEW",
                version="1",
                supporting_evidence_ids=[evidence.evidence_id],
            ),
            CriterionInput(
                criterion_id="C2",
                description="Access review is performed quarterly.",
                source="INTERNAL_REVIEW",
                version="1",
            ),
        ],
    )
    partial = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=partial_set.criterion_set_id,
    )
    assert partial.status == ComplianceStatus.PARTIALLY_COMPLIANT.value
    assert [c["status"] for c in partial.criteria] == ["SUPPORTED", "NOT_SUPPORTED"]
    approved = ComplianceAssessmentService.approve_snapshot(
        in_memory_db,
        partial.snapshot_id,
        ComplianceStatus.PARTIALLY_COMPLIANT,
        "Criterion-level review supports partial conformity.",
        admin,
    )
    assert approved.approval_status == APPROVAL_APPROVED
    assert approved.preliminary_status == ComplianceStatus.PARTIALLY_COMPLIANT.value

    compliant_set = _verified_criterion_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            CriterionInput(
                criterion_id="N1",
                description="Verified normative criterion.",
                source="VERIFIED_SOURCE",
                version="1",
                normative=True,
                normative_basis="Verified source clause.",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    compliant = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=compliant_set.criterion_set_id,
    )
    assert compliant.status == ComplianceStatus.COMPLIANT.value
    assert compliant.criteria[0]["normative"] is True


def test_non_compliant_requires_contradicted_criterion_not_a_finding(
    in_memory_db,
) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-contradict", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-contradict", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-contradict", UserRole.ADMINISTRATOR, project.id
    )
    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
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

    noncompliant_set = _verified_criterion_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            CriterionInput(
                criterion_id="X1",
                description="Remote access must be prohibited.",
                source="VERIFIED_SOURCE",
                version="1",
                normative=True,
                normative_basis="Verified source clause.",
                contradicting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=noncompliant_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.NON_COMPLIANT.value
    assert view.criteria[0]["status"] == "CONTRADICTED"


def test_stale_evidence_blocks_human_approval(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-stale-approve", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-stale-approve", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-stale-approve", UserRole.ADMINISTRATOR, project.id
    )
    evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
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
    stale_set = _verified_criterion_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            CriterionInput(
                criterion_id="C1",
                description="Access rule is documented.",
                source="INTERNAL_REVIEW",
                version="1",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=stale_set.criterion_set_id,
    )
    passage.text = "Changed after assessment."
    passage.content_hash = hashlib.sha256(passage.text.encode("utf-8")).hexdigest()
    in_memory_db.flush()

    with pytest.raises(DomainValidationError):
        ComplianceAssessmentService.approve_snapshot(
            in_memory_db,
            view.snapshot_id,
            ComplianceStatus.PARTIALLY_COMPLIANT,
            "Attempt to approve stale evidence.",
            admin,
        )


def test_analyst_cannot_approve_and_auditor_cannot_run(in_memory_db) -> None:
    project, _document, _passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-approve", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-run", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-approve", UserRole.ADMINISTRATOR, project.id
    )
    view = ComplianceAssessmentService.assess_control(
        in_memory_db, project.id, control.id, admin
    )

    with pytest.raises(UnauthorizedActionError):
        ComplianceAssessmentService.approve_snapshot(
            in_memory_db,
            view.snapshot_id,
            ComplianceStatus.COMPLIANT,
            "not allowed",
            analyst,
        )
    with pytest.raises(UnauthorizedActionError):
        ComplianceAssessmentService.assess_control(
            in_memory_db, project.id, control.id, auditor
        )
