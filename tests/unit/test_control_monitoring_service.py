"""Tests for control monitoring service behavior (TASK 7.4.3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import AuditLog, ControlImplementation
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.soa.implementation_service import ControlImplementationService
from iso_assistant.soa.models import ImplementationStatus
from tests.conftest import make_user_context
from tests.unit.test_control_implementation_service import _evidence, _seed
from ui.control_monitoring_contracts import implementation_rows


def test_read_methods_do_not_create_or_audit(in_memory_db) -> None:
    project, control, analyst, _admin = _seed(in_memory_db)
    row = (
        in_memory_db.query(ControlImplementation)
        .filter(
            ControlImplementation.project_id == project.id,
            ControlImplementation.control_id == control.id,
        )
        .one()
    )
    in_memory_db.delete(row)
    in_memory_db.flush()
    audit_before = in_memory_db.query(AuditLog).count()

    assert (
        ControlImplementationService.get_implementation(
            in_memory_db, project.id, control.id, analyst
        )
        is None
    )
    assert (
        ControlImplementationService.list_implementations(
            in_memory_db, project.id, analyst
        )
        == []
    )
    monitor = ControlImplementationService.monitor(
        in_memory_db, project.id, analyst
    )
    assert monitor["ownerless"] == []
    assert (
        ControlImplementationService.implementation_fingerprint(
            in_memory_db, project.id, control.id
        )
        is None
    )
    assert in_memory_db.query(ControlImplementation).count() == 0
    assert in_memory_db.query(AuditLog).count() == audit_before


def test_explicit_create_is_controlled_and_audited(in_memory_db) -> None:
    project, control, analyst, _admin = _seed(in_memory_db)
    row = (
        in_memory_db.query(ControlImplementation)
        .filter(
            ControlImplementation.project_id == project.id,
            ControlImplementation.control_id == control.id,
        )
        .one()
    )
    in_memory_db.delete(row)
    in_memory_db.flush()
    audit_before = in_memory_db.query(AuditLog).count()

    created = ControlImplementationService.create_implementation(
        in_memory_db, project.id, control.id, analyst
    )
    assert created.control_id == control.id
    assert created.implementation_status == ImplementationStatus.NOT_STARTED.value
    assert in_memory_db.query(ControlImplementation).count() == 1
    assert in_memory_db.query(AuditLog).count() == audit_before + 1

    again = ControlImplementationService.create_implementation(
        in_memory_db, project.id, control.id, analyst
    )
    assert again.implementation_id == created.implementation_id
    assert in_memory_db.query(ControlImplementation).count() == 1


def test_monitor_filtering_and_grouping(in_memory_db) -> None:
    project, control, analyst, _admin = _seed(in_memory_db)
    now = datetime.now(UTC)

    rows = ControlImplementationService.list_implementations(
        in_memory_db, project.id, analyst
    )
    assert len(rows) == 1
    ui_row = implementation_rows(rows)[0]
    assert ui_row["Control"] == control.id
    assert ui_row["Problems"] == "yes"
    assert ControlImplementationService.filter_implementations(
        rows, problems_only=True
    ) == rows
    assert (
        ControlImplementationService.filter_implementations(
            rows, owner_user_id="unassigned"
        )
        == rows
    )
    assert (
        ControlImplementationService.filter_implementations(
            rows, effectiveness="Not Reviewed"
        )
        == rows
    )
    assert (
        ControlImplementationService.filter_implementations(
            rows, soa_theme=control.theme
        )
        == rows
    )

    ControlImplementationService.assign_owner(
        in_memory_db,
        project.id,
        control.id,
        analyst.user_id,
        "Accountable owner.",
        analyst,
    )
    ControlImplementationService.update_plan(
        in_memory_db,
        project.id,
        control.id,
        start_date=now,
        target_date=now + timedelta(days=10),
        next_review_at=now + timedelta(days=20),
        user_context=analyst,
    )
    rows = ControlImplementationService.list_implementations(
        in_memory_db, project.id, analyst
    )
    assert (
        ControlImplementationService.filter_implementations(
            rows, owner_user_id=analyst.user_id
        )
        == rows
    )
    assert (
        ControlImplementationService.filter_implementations(
            rows, due_before=now + timedelta(days=15)
        )
        == rows
    )
    assert (
        ControlImplementationService.filter_implementations(
            rows, due_before=now - timedelta(days=1)
        )
        == []
    )
    assert (
        ControlImplementationService.filter_implementations(
            rows, status=ImplementationStatus.NOT_STARTED.value
        )
        == rows
    )


def test_effectiveness_history_is_read_only(in_memory_db) -> None:
    project, control, analyst, admin = _seed(in_memory_db)
    _passage, evidence, _link = _evidence(
        in_memory_db, project.id, control.id, analyst.user_id
    )
    ControlImplementationService.link_evidence(
        in_memory_db, project.id, control.id, [evidence.id], analyst
    )
    for status in (
        ImplementationStatus.PLANNED.value,
        ImplementationStatus.IN_PROGRESS.value,
        ImplementationStatus.IMPLEMENTED.value,
    ):
        ControlImplementationService.transition_status(
            in_memory_db,
            project.id,
            control.id,
            status,
            "Evidence is available.",
            None,
            analyst,
        )
    first = ControlImplementationService.record_effectiveness_review(
        in_memory_db,
        project.id,
        control.id,
        review_period_start=datetime.now(UTC) - timedelta(days=30),
        review_period_end=datetime.now(UTC),
        evidence_ids=[evidence.id],
        result="Effective",
        rationale="First review.",
        deficiencies="",
        follow_up_required=False,
        next_review_at=datetime.now(UTC) + timedelta(days=90),
        user_context=admin,
    )
    second = ControlImplementationService.record_effectiveness_review(
        in_memory_db,
        project.id,
        control.id,
        review_period_start=datetime.now(UTC) - timedelta(days=10),
        review_period_end=datetime.now(UTC),
        evidence_ids=[evidence.id],
        result="Partially Effective",
        rationale="Second review.",
        deficiencies="Sampling gap.",
        follow_up_required=True,
        next_review_at=datetime.now(UTC) + timedelta(days=30),
        user_context=admin,
    )
    reviews = ControlImplementationService.list_effectiveness_reviews(
        in_memory_db, project.id, control.id, analyst
    )
    assert [review.review_id for review in reviews] == [
        second.review_id,
        first.review_id,
    ]
    assert reviews[0].follow_up_required is True


def test_mutations_require_update_soa_permission(in_memory_db) -> None:
    project, control, _analyst, _admin = _seed(in_memory_db)
    auditor = make_user_context(
        in_memory_db, "auditor-monitor", UserRole.AUDITOR, project.id
    )

    with pytest.raises(UnauthorizedActionError):
        ControlImplementationService.assign_owner(
            in_memory_db,
            project.id,
            control.id,
            auditor.user_id,
            "Not permitted.",
            auditor,
        )


def test_effectiveness_change_invalidates_fingerprint(in_memory_db) -> None:
    project, control, _analyst, admin = _seed(in_memory_db)
    _passage, evidence, _link = _evidence(
        in_memory_db, project.id, control.id, admin.user_id
    )
    ControlImplementationService.link_evidence(
        in_memory_db, project.id, control.id, [evidence.id], admin
    )
    for status in (
        ImplementationStatus.PLANNED.value,
        ImplementationStatus.IN_PROGRESS.value,
        ImplementationStatus.IMPLEMENTED.value,
    ):
        ControlImplementationService.transition_status(
            in_memory_db,
            project.id,
            control.id,
            status,
            "Evidence is available and accepted.",
            None,
            admin,
        )
    before = ControlImplementationService.implementation_fingerprint(
        in_memory_db, project.id, control.id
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

    after = ControlImplementationService.implementation_fingerprint(
        in_memory_db, project.id, control.id
    )
    assert before is not None
    assert after is not None
    assert before != after