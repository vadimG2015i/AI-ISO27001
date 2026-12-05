"""Unit tests for the SoA lifecycle service (7.4.1)."""

from __future__ import annotations

import uuid

import pytest

from iso_assistant.constants import SoAWorkflowStatus, UserRole
from iso_assistant.db.models import (
    ISOControl,
    Project,
    Risk,
    SoAVersion,
    StatementOfApplicabilityItem,
)
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.soa.service import StatementOfApplicabilityService
from tests.conftest import make_user_context


def _seed(db):
    project = Project(
        name="SoA Project",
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
    return project, control


def _fill_all(db, version, admin):
    for item in version.items:
        StatementOfApplicabilityService.update_item(
            db,
            version.soa_version_id,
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
            user_context=admin,
        )


def test_draft_creation_and_approval_are_versioned(in_memory_db) -> None:
    project, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-soa", UserRole.ANALYST, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-soa", UserRole.ADMINISTRATOR, project.id
    )

    draft = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, analyst
    )
    assert draft.workflow_status == SoAWorkflowStatus.DRAFT.value
    assert any(item.control_id == control.id for item in draft.items)

    _fill_all(in_memory_db, draft, analyst)
    submitted = StatementOfApplicabilityService.submit_for_review(
        in_memory_db, draft.soa_version_id, analyst
    )
    assert submitted.workflow_status == SoAWorkflowStatus.UNDER_REVIEW.value

    approved = StatementOfApplicabilityService.approve(
        in_memory_db,
        draft.soa_version_id,
        "Complete and consistent.",
        admin,
    )
    assert approved.workflow_status == SoAWorkflowStatus.APPROVED.value
    assert approved.approved_by == admin.user_id
    current = (
        in_memory_db.query(StatementOfApplicabilityItem)
        .filter(
            StatementOfApplicabilityItem.project_id == project.id,
            StatementOfApplicabilityItem.control_id == control.id,
        )
        .one()
    )
    assert current.auditor_verified is True

    with pytest.raises(DomainValidationError):
        StatementOfApplicabilityService.update_item(
            in_memory_db,
            draft.soa_version_id,
            control.id,
            is_applicable=False,
            justification="Cannot edit approved version.",
            implementation_status="Planned",
            responsible_role=None,
            target_date=None,
            risk_ids=[],
            treatment_ids=[],
            evidence_ids=[],
            assessment_snapshot_id=None,
            user_context=admin,
        )


def test_exclusion_requires_substantive_justification(in_memory_db) -> None:
    project, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-excl", UserRole.ANALYST, project.id
    )
    draft = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, analyst
    )
    with pytest.raises(DomainValidationError):
        StatementOfApplicabilityService.update_item(
            in_memory_db,
            draft.soa_version_id,
            control.id,
            is_applicable=False,
            justification="No",
            implementation_status="Planned",
            responsible_role=None,
            target_date=None,
            risk_ids=[],
            treatment_ids=[],
            evidence_ids=[],
            assessment_snapshot_id=None,
            user_context=analyst,
        )


def test_exclusion_conflict_with_risk_blocks_approval(in_memory_db) -> None:
    project, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-conf", UserRole.ANALYST, project.id
    )

    risk = Risk(
        project_id=project.id,
        title="Remote access risk",
        assessment_methodology_id="m",
        assessment_methodology_version="1",
        created_by=analyst.user_id,
    )
    in_memory_db.add(risk)
    in_memory_db.flush()
    draft = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, analyst
    )
    _fill_all(in_memory_db, draft, analyst)
    StatementOfApplicabilityService.update_item(
        in_memory_db,
        draft.soa_version_id,
        control.id,
        is_applicable=False,
        justification="Excluded but risk linkage remains under review.",
        implementation_status="Planned",
        responsible_role=None,
        target_date=None,
        risk_ids=[risk.id],
        treatment_ids=[],
        evidence_ids=[],
        assessment_snapshot_id=None,
        user_context=analyst,
    )
    with pytest.raises(DomainValidationError):
        StatementOfApplicabilityService.submit_for_review(
            in_memory_db, draft.soa_version_id, analyst
        )


def test_revision_and_diff(in_memory_db) -> None:
    project, control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-rev", UserRole.ANALYST, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-rev", UserRole.ADMINISTRATOR, project.id
    )
    first = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, analyst
    )
    _fill_all(in_memory_db, first, analyst)
    StatementOfApplicabilityService.submit_for_review(
        in_memory_db, first.soa_version_id, analyst
    )
    StatementOfApplicabilityService.approve(
        in_memory_db, first.soa_version_id, "Approved.", admin
    )
    second = StatementOfApplicabilityService.create_revision(
        in_memory_db, project.id, analyst
    )
    assert second.version_number == first.version_number + 1
    StatementOfApplicabilityService.update_item(
        in_memory_db,
        second.soa_version_id,
        control.id,
        is_applicable=False,
        justification="Excluded in the revised scope with rationale.",
        implementation_status="Planned",
        responsible_role=None,
        target_date=None,
        risk_ids=[],
        treatment_ids=[],
        evidence_ids=[],
        assessment_snapshot_id=None,
        user_context=analyst,
    )
    changes = StatementOfApplicabilityService.diff_versions(
        in_memory_db, first.soa_version_id, second.soa_version_id, admin
    )
    assert any(
        change["control_id"] == control.id and "is_applicable" in change.get("fields", [])
        for change in changes
    )


def test_soa_permissions(in_memory_db) -> None:
    project, _control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-perm", UserRole.ANALYST, project.id
    )

    draft = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, analyst
    )
    with pytest.raises(UnauthorizedActionError):
        StatementOfApplicabilityService.approve(
            in_memory_db,
            draft.soa_version_id,
            "Analyst cannot approve.",
            analyst,
        )


def test_approved_version_is_readable_history(in_memory_db) -> None:
    project, _control = _seed(in_memory_db)
    analyst = make_user_context(
        in_memory_db, "analyst-hist", UserRole.ANALYST, project.id
    )
    admin = make_user_context(
        in_memory_db, "admin-hist", UserRole.ADMINISTRATOR, project.id
    )
    draft = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, analyst
    )
    _fill_all(in_memory_db, draft, analyst)
    StatementOfApplicabilityService.submit_for_review(
        in_memory_db, draft.soa_version_id, analyst
    )
    StatementOfApplicabilityService.approve(
        in_memory_db, draft.soa_version_id, "Approved.", admin
    )
    versions = StatementOfApplicabilityService.list_versions(
        in_memory_db, project.id, admin
    )
    assert len(versions) == 1
    assert versions[0].workflow_status == SoAWorkflowStatus.APPROVED.value
    assert versions[0].fingerprint