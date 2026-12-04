"""Unit tests for control implementation, ownership and effectiveness (7.4.2)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AuditLog,
    ControlEffectivenessReview,
    Document,
    DocumentPassage,
    ISOControl,
    LocalUser,
    PassageEvidence,
    PassageEvidenceControlLink,
    Project,
)
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.soa.implementation_service import ControlImplementationService
from iso_assistant.soa.models import EffectivenessResult, ImplementationStatus
from iso_assistant.soa.service import StatementOfApplicabilityService
from tests.conftest import make_user_context

TEXT = "Remote access is authenticated and logged."


def _seed(db):
    project = Project(
        name="Implementation Project",
        organization_name="Org",
        scope_description="scope",
    )
    db.add(project)
    db.flush()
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
    analyst = make_user_context(
        db, "analyst-impl", UserRole.ANALYST, project.id
    )
    admin = make_user_context(
        db, "admin-impl", UserRole.ADMINISTRATOR, project.id
    )
    draft = StatementOfApplicabilityService.create_draft(
        db, project.id, None, analyst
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
    StatementOfApplicabilityService.approve(
        db, draft.soa_version_id, "Approved for implementation tracking.", admin
    )
    return project, control, analyst, admin


def _evidence(db, project_id, control_id, created_by, *, accepted=True):
    document = Document(
        project_id=project_id,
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
        project_id=project_id,
        document_id=document.id,
        passage_key="pass-impl",
        text=TEXT,
        order_index=0,
        start_offset=0,
        end_offset=len(TEXT),
        content_hash=hashlib.sha256(TEXT.encode("utf-8")).hexdigest(),
    )
    db.add(passage)
    db.flush()
    evidence = PassageEvidence(
        project_id=project_id,
        document_id=document.id,
        passage_id=passage.id,
        passage_key="pass-impl",
        source_quote=TEXT,
        start_offset=0,
        end_offset=len(TEXT),
        content_hash=passage.content_hash,
        status="ACCEPTED" if accepted else "PROPOSED",
        created_by=created_by,
    )
    db.add(evidence)
    db.flush()
    link = PassageEvidenceControlLink(
        project_id=project_id,
        passage_evidence_id=evidence.id,
        control_id=control_id,
        mapping_reason="Reviewed control mapping.",
        review_status="ACCEPTED" if accepted else "PROPOSED",
        created_by=created_by,
    )
    db.add(link)
    db.flush()
    return passage, evidence, link


def test_ownership_plan_block_and_monitor(in_memory_db) -> None:
    project, control, analyst, _admin = _seed(in_memory_db)
    now = datetime.now(UTC)

    planned = ControlImplementationService.update_plan(
        in_memory_db,
        project.id,
        control.id,
        start_date=now - timedelta(days=2),
        target_date=now - timedelta(days=1),
        next_review_at=now + timedelta(days=10),
        user_context=analyst,
    )
    assert planned.owner_user_id is None
    assert planned.overdue is True

    monitor = ControlImplementationService.monitor(
        in_memory_db, project.id, analyst
    )
    assert any(item["control_id"] == control.id for item in monitor["ownerless"])
    assert any(item["control_id"] == control.id for item in monitor["overdue"])

    with pytest.raises(DomainValidationError):
        ControlImplementationService.transition_status(
            in_memory_db,
            project.id,
            control.id,
            ImplementationStatus.BLOCKED.value,
            "Blocked without a documented reason.",
            None,
            analyst,
        )

    blocked = ControlImplementationService.transition_status(
        in_memory_db,
        project.id,
        control.id,
        ImplementationStatus.BLOCKED.value,
        "Waiting for vendor evidence.",
        "Vendor response overdue.",
        analyst,
    )
    assert blocked.implementation_status == ImplementationStatus.BLOCKED.value
    assert blocked.blocked_reason == "Vendor response overdue."

    assigned = ControlImplementationService.assign_owner(
        in_memory_db,
        project.id,
        control.id,
        analyst.user_id,
        "Control owner is accountable for evidence collection.",
        analyst,
    )
    assert assigned.owner_user_id == analyst.user_id
    assert assigned.assignment_rationale.startswith("Control owner")


def test_owner_must_be_active_project_member(in_memory_db) -> None:
    project, control, analyst, _admin = _seed(in_memory_db)
    outsider = LocalUser(
        id="outsider-impl",
        username="outsider-impl",
        display_name="Outsider",
        global_role=UserRole.ANALYST.value,
        auth_method="LOCAL_PASSWORD",
        is_active=True,
        password_hash="x",
    )
    in_memory_db.add(outsider)
    in_memory_db.flush()

    with pytest.raises(DomainValidationError):
        ControlImplementationService.assign_owner(
            in_memory_db,
            project.id,
            control.id,
            outsider.id,
            "Outsider is not a project member.",
            analyst,
        )


def test_evidence_link_effectiveness_and_stale_detection(in_memory_db) -> None:
    project, control, analyst, admin = _seed(in_memory_db)
    passage, evidence, _link = _evidence(
        in_memory_db, project.id, control.id, analyst.user_id
    )

    linked = ControlImplementationService.link_evidence(
        in_memory_db,
        project.id,
        control.id,
        [evidence.id],
        analyst,
    )
    assert linked.evidence_ids == [evidence.id]
    assert linked.stale_evidence_ids == []

    ControlImplementationService.transition_status(
        in_memory_db,
        project.id,
        control.id,
        ImplementationStatus.PLANNED.value,
        "Implementation is planned.",
        None,
        analyst,
    )
    ControlImplementationService.transition_status(
        in_memory_db,
        project.id,
        control.id,
        ImplementationStatus.IN_PROGRESS.value,
        "Implementation started.",
        None,
        analyst,
    )
    implemented = ControlImplementationService.transition_status(
        in_memory_db,
        project.id,
        control.id,
        ImplementationStatus.IMPLEMENTED.value,
        "Control is implemented and evidence is accepted.",
        None,
        analyst,
    )
    assert implemented.implementation_status == ImplementationStatus.IMPLEMENTED.value

    review = ControlImplementationService.record_effectiveness_review(
        in_memory_db,
        project.id,
        control.id,
        review_period_start=datetime.now(UTC) - timedelta(days=30),
        review_period_end=datetime.now(UTC),
        evidence_ids=[evidence.id],
        result=EffectivenessResult.EFFECTIVE.value,
        rationale="Sampled evidence demonstrates the control operates effectively.",
        deficiencies="",
        follow_up_required=False,
        next_review_at=datetime.now(UTC) + timedelta(days=90),
        user_context=admin,
    )
    assert review.result == EffectivenessResult.EFFECTIVE.value
    assert (
        in_memory_db.query(ControlEffectivenessReview)
        .filter(ControlEffectivenessReview.implementation_id == review.implementation_id)
        .count()
        == 1
    )
    audit_actions = {
        row.action
        for row in in_memory_db.query(AuditLog)
        .filter(AuditLog.entity_id == review.implementation_id)
        .all()
    }
    assert "SOA_DECISION_UPDATED" in audit_actions
    assert "SOA_VERIFIED" in audit_actions

    passage.text = "The remote access policy was changed after acceptance."
    passage.content_hash = hashlib.sha256(passage.text.encode("utf-8")).hexdigest()
    in_memory_db.flush()

    stale = ControlImplementationService.get_implementation(
        in_memory_db, project.id, control.id, analyst
    )
    assert stale.stale_evidence_ids == [evidence.id]
    monitor = ControlImplementationService.monitor(
        in_memory_db, project.id, analyst
    )
    assert any(item["control_id"] == control.id for item in monitor["stale_evidence"])


def test_effectiveness_requires_implemented_control(in_memory_db) -> None:
    project, control, _analyst, admin = _seed(in_memory_db)

    with pytest.raises(DomainValidationError):
        ControlImplementationService.record_effectiveness_review(
            in_memory_db,
            project.id,
            control.id,
            review_period_start=datetime.now(UTC) - timedelta(days=1),
            review_period_end=datetime.now(UTC),
            evidence_ids=[],
            result=EffectivenessResult.INSUFFICIENT_EVIDENCE.value,
            rationale="Not enough evidence to assess operation.",
            deficiencies="No operating evidence yet.",
            follow_up_required=True,
            next_review_at=datetime.now(UTC) + timedelta(days=30),
            user_context=admin,
        )


def test_implementation_permissions_and_project_isolation(in_memory_db) -> None:
    project, control, analyst, _admin = _seed(in_memory_db)
    auditor = make_user_context(
        in_memory_db, "auditor-impl", UserRole.AUDITOR, project.id
    )
    other_project = Project(
        name="Other Project",
        organization_name="Other Org",
        scope_description="other scope",
    )
    in_memory_db.add(other_project)
    in_memory_db.flush()
    other_admin = make_user_context(
        in_memory_db, "other-admin-impl", UserRole.ADMINISTRATOR, other_project.id
    )

    with pytest.raises(UnauthorizedActionError):
        ControlImplementationService.assign_owner(
            in_memory_db,
            project.id,
            control.id,
            analyst.user_id,
            "Auditor cannot assign owners.",
            auditor,
        )

    with pytest.raises(UnauthorizedActionError):
        ControlImplementationService.get_implementation(
            in_memory_db, project.id, control.id, other_admin
        )