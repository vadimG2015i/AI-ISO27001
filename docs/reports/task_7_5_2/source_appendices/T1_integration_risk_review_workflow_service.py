"""Risk review lifecycle and reassessment trigger tests (TASK 7.5.2)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AuditLog,
    Risk,
    RiskReassessmentTrigger,
    RiskReview,
    RiskReviewRecord,
    SoAVersionItem,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.risk.contracts import (
    ReassessmentTriggerStatus,
    ReviewTaskStatus,
    ReviewType,
    RiskTransitionError,
)
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.soa.implementation_service import ControlImplementationService
from tests.conftest import make_user_context
from tests.unit.test_control_implementation_service import _evidence, _seed


def _context(db, project_id, user_id, role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def _risk(db, ctx, project_id):
    return RiskAssessmentService.create_risk(
        db, ctx, project_id, title="Access risk", risk_category="Access"
    )


def test_review_lifecycle_schedule_start_complete_and_queue(in_memory_db, sample_project):
    admin = _context(in_memory_db, sample_project.id, "admin-review")
    risk = _risk(in_memory_db, admin, sample_project.id)
    due = datetime.now(UTC) + timedelta(days=7)
    audit_before = in_memory_db.query(AuditLog).count()

    scheduled = RiskAssessmentService.schedule_review(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        review_type=ReviewType.SCHEDULED,
        owner_id=admin.user_id,
        due_at=due,
        reason="Periodic review.",
    )
    assert scheduled.review_required is True
    assert scheduled.next_review_at == due
    tasks = RiskAssessmentService.list_review_tasks(
        in_memory_db, admin, sample_project.id, risk.risk_id
    )
    assert len(tasks) == 1
    task_id = tasks[0].review_id
    assert tasks[0].status == ReviewTaskStatus.PLANNED.value
    assert in_memory_db.query(AuditLog).count() == audit_before + 1

    started = RiskAssessmentService.start_review(
        in_memory_db, admin, sample_project.id, risk.risk_id, task_id
    )
    assert started.review_required is True
    tasks = RiskAssessmentService.list_review_tasks(
        in_memory_db, admin, sample_project.id, risk.risk_id
    )
    assert tasks[0].status == ReviewTaskStatus.IN_PROGRESS.value

    completed = RiskAssessmentService.complete_review(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        task_id,
        decision="ACCEPT",
        comment="Reviewed and accepted.",
        next_review_at=due + timedelta(days=90),
    )
    assert completed.review_required is False
    assert completed.last_review_at is not None
    tasks = RiskAssessmentService.list_review_tasks(
        in_memory_db, admin, sample_project.id, risk.risk_id
    )
    assert tasks[0].status == ReviewTaskStatus.COMPLETED.value
    assert in_memory_db.query(RiskReviewRecord).count() == 1
    queue = RiskAssessmentService.review_queue(
        in_memory_db, admin, sample_project.id
    )
    assert queue["open_reviews"] == []

    with pytest.raises(RiskTransitionError):
        RiskAssessmentService.reschedule_review(
            in_memory_db,
            admin,
            sample_project.id,
            risk.risk_id,
            task_id,
            due_at=due + timedelta(days=1),
            reason="Too late.",
        )


def test_review_scheduling_requires_update_permission(in_memory_db, sample_project):
    admin = _context(in_memory_db, sample_project.id, "admin-rbac")
    viewer = _context(
        in_memory_db, sample_project.id, "viewer-rbac", UserRole.AUDITOR
    )
    risk = _risk(in_memory_db, admin, sample_project.id)

    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.schedule_review(
            in_memory_db,
            viewer,
            sample_project.id,
            risk.risk_id,
            review_type=ReviewType.MANUAL,
            owner_id=admin.user_id,
            due_at=datetime.now(UTC) + timedelta(days=1),
            reason="Not allowed.",
        )


def test_trigger_acknowledge_and_resolve(in_memory_db, sample_project):
    admin = _context(in_memory_db, sample_project.id, "admin-trigger")
    risk = _risk(in_memory_db, admin, sample_project.id)
    trigger = RiskReassessmentTrigger(
        project_id=sample_project.id,
        risk_id=risk.risk_id,
        event_type="MANUAL",
        source_type="TEST",
        source_id="source-1",
        reason="Control changed.",
        dedupe_key="manual:source-1",
        created_by=admin.user_id,
    )
    in_memory_db.add(trigger)
    in_memory_db.flush()

    acknowledged = RiskAssessmentService.acknowledge_trigger(
        in_memory_db,
        admin,
        sample_project.id,
        trigger.id,
        comment="Looking into it.",
    )
    assert acknowledged.status == ReassessmentTriggerStatus.ACKNOWLEDGED.value

    resolved = RiskAssessmentService.resolve_trigger(
        in_memory_db,
        admin,
        sample_project.id,
        trigger.id,
        resolution="Reassessed and accepted.",
    )
    assert resolved.status == ReassessmentTriggerStatus.RESOLVED.value
    assert resolved.resolution == "Reassessed and accepted."


def test_control_effectiveness_change_creates_reassessment_trigger(
    in_memory_db,
):
    project, control, analyst, admin = _seed(in_memory_db)
    risk = _risk(in_memory_db, admin, project.id)
    item = (
        in_memory_db.query(SoAVersionItem)
        .filter(
            SoAVersionItem.project_id == project.id,
            SoAVersionItem.control_id == control.id,
        )
        .one()
    )
    item.risk_ids_json = json.dumps([risk.risk_id])
    in_memory_db.flush()
    _passage, evidence, _link = _evidence(
        in_memory_db, project.id, control.id, admin.user_id
    )
    ControlImplementationService.link_evidence(
        in_memory_db, project.id, control.id, [evidence.id], admin
    )
    for status in ("Planned", "In Progress", "Implemented"):
        ControlImplementationService.transition_status(
            in_memory_db,
            project.id,
            control.id,
            status,
            "Evidence is available.",
            None,
            admin,
        )

    ControlImplementationService.record_effectiveness_review(
        in_memory_db,
        project.id,
        control.id,
        review_period_start=datetime.now(UTC) - timedelta(days=30),
        review_period_end=datetime.now(UTC),
        evidence_ids=[evidence.id],
        result="Effective",
        rationale="Independent test passed.",
        deficiencies="",
        follow_up_required=False,
        next_review_at=datetime.now(UTC) + timedelta(days=90),
        user_context=admin,
    )

    triggers = [
        item
        for item in RiskAssessmentService.list_reassessment_triggers(
            in_memory_db, admin, project.id, risk.risk_id
        )
        if item.event_type == "CONTROL_EFFECTIVENESS_CHANGED"
    ]
    assert len(triggers) == 1
    assert triggers[0].status == ReassessmentTriggerStatus.OPEN.value
    assert in_memory_db.query(Risk).filter(Risk.id == risk.risk_id).one()