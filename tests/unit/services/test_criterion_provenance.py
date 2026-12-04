"""Unit tests for criterion provenance, completeness and conflicts (7.3.3)."""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest

from iso_assistant.constants import ComplianceStatus, UserRole
from iso_assistant.db.models import (
    AssessmentCriterionEvidenceLink,
    AuditLog,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
)
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.compliance_assessment_service import (
    COMPLETENESS_INCOMPLETE,
    COMPLETENESS_VERIFIED_COMPLETE,
    LINK_ACCEPTED,
    LINK_REJECTED,
    SOURCE_NON_NORMATIVE,
    SOURCE_VERIFIED,
    ComplianceAssessmentService,
    CriterionInput,
)
from iso_assistant.services.passage_evidence_service import (
    STATUS_ACCEPTED,
    PassageEvidenceService,
)
from tests.conftest import make_user_context

TEXT = "Authentication is required for all remote access."


def _project(db, name: str = "Criterion Project") -> Project:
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


def _accepted_evidence(db, project, passage, control, analyst, auditor):
    evidence = PassageEvidenceService.create_from_passage(
        db,
        project.id,
        passage.id,
        analyst,
        control_ids=[control.id],
    )
    PassageEvidenceService.review_evidence(
        db, evidence.evidence_id, STATUS_ACCEPTED, auditor
    )
    PassageEvidenceService.review_link(
        db, evidence.control_links[0].link_id, STATUS_ACCEPTED, auditor
    )
    return evidence


def _create_set(
    db,
    project,
    control,
    admin,
    criteria,
    *,
    source_title="Reviewed criteria",
    source_type="INTERNAL_REVIEW",
    set_version="1",
):
    return ComplianceAssessmentService.create_criterion_set(
        db,
        project.id,
        control.id,
        "CONTROL",
        set_version,
        source_type,
        source_title,
        None,
        "1",
        "section 1",
        criteria,
        admin,
    )


def _accept_links(db, set_id, admin):
    links = (
        db.query(AssessmentCriterionEvidenceLink)
        .filter(AssessmentCriterionEvidenceLink.criterion_set_id == set_id)
        .all()
    )
    for link in links:
        ComplianceAssessmentService.review_criterion_evidence_link(
            db, link.id, LINK_ACCEPTED, "Accepted by reviewer.", admin
        )
    return links


def _verify(
    db,
    set_id,
    admin,
    completeness=COMPLETENESS_VERIFIED_COMPLETE,
    source=SOURCE_VERIFIED,
    basis="Verified source clause.",
):
    return ComplianceAssessmentService.verify_criterion_set(
        db,
        set_id,
        completeness,
        source,
        basis,
        admin,
    )


def _criterion(**overrides):
    data = {
        "criterion_id": "C1",
        "description": "Access rule is documented.",
        "source": "INTERNAL_REVIEW",
        "version": "1",
        "normative": False,
        "supporting_evidence_ids": [],
        "contradicting_evidence_ids": [],
    }
    data.update(overrides)
    return CriterionInput(**data)


def test_unverified_normative_claim_cannot_produce_compliant(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-u", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-u", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-u", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            _criterion(
                normative=True,
                normative_basis="Claimed only.",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)

    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.INSUFFICIENT_EVIDENCE.value
    assert view.source_verification_status == "UNVERIFIED"


def test_incomplete_set_cannot_produce_compliant(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-i", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-i", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-i", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            _criterion(
                normative=True,
                normative_basis="Verified clause.",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    _verify(
        in_memory_db,
        criterion_set.criterion_set_id,
        admin,
        completeness=COMPLETENESS_INCOMPLETE,
    )

    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.INSUFFICIENT_EVIDENCE.value
    assert view.completeness_status == COMPLETENESS_INCOMPLETE


def test_complete_verified_normative_set_can_produce_compliant_draft(
    in_memory_db,
) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-c", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-c", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-c", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            _criterion(
                normative=True,
                normative_basis="Verified clause.",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    _verify(in_memory_db, criterion_set.criterion_set_id, admin)

    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.COMPLIANT.value
    assert view.criteria[0]["normative_verified"] is True
    approved = ComplianceAssessmentService.approve_snapshot(
        in_memory_db,
        view.snapshot_id,
        ComplianceStatus.COMPLIANT,
        "Approved after criterion review.",
        admin,
    )
    assert approved.approval_status == "APPROVED_HUMAN"


def test_partial_support_of_complete_set_is_partial(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-p", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-p", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-p", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            _criterion(
                criterion_id="C1",
                normative=True,
                normative_basis="Verified clause.",
                supporting_evidence_ids=[evidence.evidence_id],
            ),
            _criterion(criterion_id="C2", description="Quarterly review exists."),
        ],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    _verify(in_memory_db, criterion_set.criterion_set_id, admin)

    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.PARTIALLY_COMPLIANT.value


def test_verified_contradiction_is_non_compliant_draft(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-n", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-n", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-n", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            _criterion(
                normative=True,
                normative_basis="Verified clause.",
                contradicting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    _verify(in_memory_db, criterion_set.criterion_set_id, admin)

    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.NON_COMPLIANT.value


def test_unresolved_conflict_is_insufficient(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-x", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-x", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-x", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            _criterion(
                normative=True,
                normative_basis="Verified clause.",
                supporting_evidence_ids=[evidence.evidence_id],
                contradicting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    _verify(in_memory_db, criterion_set.criterion_set_id, admin)

    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.INSUFFICIENT_EVIDENCE.value
    assert view.conflicts


def test_criteria_without_evidence_are_insufficient(in_memory_db) -> None:
    project, _document, _passage, control = _seed(in_memory_db)
    admin = make_user_context(
        in_memory_db, "admin-noev", UserRole.ADMINISTRATOR, project.id
    )
    criterion_set = _create_set(
        in_memory_db, project, control, admin, [_criterion()]
    )
    _verify(in_memory_db, criterion_set.criterion_set_id, admin)

    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.INSUFFICIENT_EVIDENCE.value


def test_other_project_evidence_cannot_be_accepted(in_memory_db) -> None:
    project, _doc, passage, control = _seed(in_memory_db)
    other = _project(in_memory_db, "Other Project")
    other_document = _document(in_memory_db, other.id)
    other_passage = _passage(in_memory_db, other.id, other_document.id)
    analyst = make_user_context(
        in_memory_db, "analyst-op", UserRole.ANALYST, project.id
    )
    other_analyst = make_user_context(
        in_memory_db, "analyst-other", UserRole.ANALYST, other.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-op", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-op", UserRole.ADMINISTRATOR, project.id
    )
    _accepted_evidence(in_memory_db, project, passage, control, analyst, auditor)
    other_evidence = PassageEvidenceService.create_from_passage(
        in_memory_db,
        other.id,
        other_passage.id,
        other_analyst,
        control_ids=[control.id],
    )
    with pytest.raises(DomainValidationError):
        _create_set(
            in_memory_db,
            project,
            control,
            admin,
            [_criterion(supporting_evidence_ids=[other_evidence.evidence_id])],
        )


def test_stale_evidence_blocks_approval(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-st", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-st", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-st", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [_criterion(supporting_evidence_ids=[evidence.evidence_id])],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    _verify(in_memory_db, criterion_set.criterion_set_id, admin)
    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    passage.text = "Changed after assessment."
    passage.content_hash = hashlib.sha256(passage.text.encode("utf-8")).hexdigest()
    in_memory_db.flush()

    with pytest.raises(DomainValidationError):
        ComplianceAssessmentService.approve_snapshot(
            in_memory_db,
            view.snapshot_id,
            ComplianceStatus.PARTIALLY_COMPLIANT,
            "Stale approval attempt.",
            admin,
        )


def test_source_and_completeness_changes_change_fingerprint(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-fp", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-fp", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-fp", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    first_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [_criterion(supporting_evidence_ids=[evidence.evidence_id])],
        source_title="Source A",
    )
    _accept_links(in_memory_db, first_set.criterion_set_id, admin)
    first = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=first_set.criterion_set_id,
    )
    second_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [_criterion(supporting_evidence_ids=[evidence.evidence_id])],
        source_title="Source B",
    )
    _accept_links(in_memory_db, second_set.criterion_set_id, admin)
    second = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=second_set.criterion_set_id,
    )
    assert first.evidence_fingerprint != second.evidence_fingerprint

    _verify(in_memory_db, second_set.criterion_set_id, admin)
    third = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=second_set.criterion_set_id,
    )
    assert third.evidence_fingerprint != second.evidence_fingerprint
    assert third.completeness_status == COMPLETENESS_VERIFIED_COMPLETE


def test_evidence_association_change_changes_fingerprint(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-l", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-l", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-l", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [_criterion(supporting_evidence_ids=[evidence.evidence_id])],
    )
    links = _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    first = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    ComplianceAssessmentService.review_criterion_evidence_link(
        in_memory_db, links[0].id, LINK_REJECTED, "Rejected.", admin
    )
    second = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert first.evidence_fingerprint != second.evidence_fingerprint


def test_reviewer_permissions_and_audit(in_memory_db) -> None:
    project, _document, _passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-perm", UserRole.ANALYST, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-perm", UserRole.ADMINISTRATOR, project.id
    )
    criterion_set = _create_set(
        in_memory_db, project, control, admin, [_criterion()]
    )
    with pytest.raises(UnauthorizedActionError):
        ComplianceAssessmentService.verify_criterion_set(
            in_memory_db,
            criterion_set.criterion_set_id,
            COMPLETENESS_VERIFIED_COMPLETE,
            SOURCE_VERIFIED,
            "Basis.",
            analyst,
        )
    _verify(in_memory_db, criterion_set.criterion_set_id, admin)
    log = (
        in_memory_db.query(AuditLog)
        .filter(
            AuditLog.entity_type == "AssessmentCriterionSet",
            AuditLog.entity_id == criterion_set.criterion_set_id,
        )
        .order_by(AuditLog.timestamp.desc())
        .first()
    )
    assert log is not None
    assert log.performed_by == admin.user_id
    assert log.timestamp is not None
    assert json.loads(log.new_state or "{}")["completeness_status"] == (
        COMPLETENESS_VERIFIED_COMPLETE
    )


def test_non_normative_source_cannot_be_compliant(in_memory_db) -> None:
    project, _document, passage, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-nn", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-nn", UserRole.AUDITOR, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-nn", UserRole.ADMINISTRATOR, project.id
    )
    evidence = _accepted_evidence(
        in_memory_db, project, passage, control, analyst, auditor
    )
    criterion_set = _create_set(
        in_memory_db,
        project,
        control,
        admin,
        [
            _criterion(
                normative=True,
                normative_basis="Internal interpretation.",
                supporting_evidence_ids=[evidence.evidence_id],
            )
        ],
    )
    _accept_links(in_memory_db, criterion_set.criterion_set_id, admin)
    _verify(
        in_memory_db,
        criterion_set.criterion_set_id,
        admin,
        source=SOURCE_NON_NORMATIVE,
        basis="",
    )
    view = ComplianceAssessmentService.assess_control(
        in_memory_db,
        project.id,
        control.id,
        admin,
        criterion_set_id=criterion_set.criterion_set_id,
    )
    assert view.status == ComplianceStatus.INSUFFICIENT_EVIDENCE.value