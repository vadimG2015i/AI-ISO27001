# TASK 7.10.V — Appendix A

Full text of `tests/unit/governance/test_isms_governance_service.py` (334 lines) as of TASK 7.10.V-F.

```python
from datetime import UTC, date, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import AuditLog, ISMSObjective
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.governance.errors import ISMSObjectiveNotFoundError
from iso_assistant.services.isms_governance_service import ISMSGovernanceService

# Fixed, timezone-independent measurement window. The service validates
# ``measured_at`` against ``_now()`` (UTC), so tests must not rely on the local
# ``date.today()`` (which diverges from UTC around local midnight).
_PERIOD_START = date(2026, 1, 1)
_PERIOD_END = date(2026, 12, 31)
_MEASURED_AT = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _create_objective(db, context, project, *, code="SEC-OBJ-01", title="Improve security awareness"):
    return ISMSGovernanceService.create_objective(
        db, context, project.id,
        objective_code=code,
        title=title,
        description="Improve staff security awareness through measurable activity.",
        intended_outcome="A measurable reduction in avoidable security events.",
        owner_user_id=context.user_id,
        start_date=date.today(),
        due_date=date.today() + timedelta(days=60),
    )


def _create_metric(db, context, project, objective):
    return ISMSGovernanceService.create_metric(
        db, context, project.id, objective.id,
        metric_code="TRAINING-COVERAGE",
        name="Security training completion",
        description="Share of in-scope staff who completed the required training.",
        unit="percent",
        baseline_value=70,
        target_value=95,
        target_operator="AT_LEAST",
        frequency="MONTHLY",
        aggregation="LATEST",
    )


def _activate(db, context, project, objective):
    return ISMSGovernanceService.approve_objective(db, context, project.id, objective.id)


def test_create_objective_is_project_scoped_and_audited(in_memory_db, sample_project, _make_user_context):
    context = _make_user_context("objective-owner", UserRole.ANALYST, sample_project.id)
    objective = _create_objective(in_memory_db, context, sample_project)

    assert objective.objective_code == "SEC-OBJ-01"
    assert objective.status == "DRAFT"
    assert objective.created_by == context.user_id
    assert in_memory_db.query(ISMSObjective).filter_by(id=objective.id).one().project_id == sample_project.id
    audit = in_memory_db.query(AuditLog).filter_by(entity_type="ISMSObjective", entity_id=objective.id).one()
    assert audit.action == "ISMS_OBJECTIVE_CREATED"


def test_objective_rejects_invalid_dates_and_duplicate_codes(in_memory_db, sample_project, _make_user_context):
    context = _make_user_context("objective-owner-2", UserRole.ANALYST, sample_project.id)
    with pytest.raises(DomainValidationError, match="cannot precede"):
        ISMSGovernanceService.create_objective(
            in_memory_db, context, sample_project.id,
            objective_code="BAD-DATE", title="Bad date",
            start_date=date.today(), due_date=date.today() - timedelta(days=1),
        )
    _create_objective(in_memory_db, context, sample_project)
    with pytest.raises(DomainValidationError, match="already exists"):
        _create_objective(in_memory_db, context, sample_project)


def test_objective_approval_requires_owner_due_date_and_metric(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("objective-analyst", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("objective-auditor", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)

    with pytest.raises(DomainValidationError, match="metric"):
        ISMSGovernanceService.approve_objective(in_memory_db, auditor, sample_project.id, objective.id)
    _create_metric(in_memory_db, analyst, sample_project, objective)
    approved = _activate(in_memory_db, auditor, sample_project, objective)
    assert approved.status == "ACTIVE"
    assert approved.approved_by == auditor.user_id


def test_objective_creator_cannot_approve_own_objective(in_memory_db, sample_project, _make_user_context):
    admin = _make_user_context("objective-self-approver", UserRole.ADMINISTRATOR, sample_project.id)
    objective = _create_objective(in_memory_db, admin, sample_project)
    _create_metric(in_memory_db, admin, sample_project, objective)
    with pytest.raises(DomainValidationError, match="other than its creator and owner"):
        ISMSGovernanceService.approve_objective(in_memory_db, admin, sample_project.id, objective.id)


def test_measurement_is_not_counted_until_independently_verified(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("measurement-recorder", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("measurement-verifier", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    metric = _create_metric(in_memory_db, analyst, sample_project, objective)
    _activate(in_memory_db, auditor, sample_project, objective)

    measurement = ISMSGovernanceService.record_measurement(
        in_memory_db, analyst, sample_project.id, objective.id, metric.id,
        measured_value=97.5, period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
        evidence_document_ids=(), notes="Monthly training report reviewed by owner.",
    )
    performance = ISMSGovernanceService.performance_for_metric(
        in_memory_db, analyst, sample_project.id, objective.id, metric.id
    )
    assert measurement.verified_at is None
    assert performance.performance_status == "NO_VERIFIED_DATA"

    verified = ISMSGovernanceService.verify_measurement(
        in_memory_db, auditor, sample_project.id, measurement.id,
        comment="Source record checked.",
    )
    performance = ISMSGovernanceService.performance_for_metric(
        in_memory_db, analyst, sample_project.id, objective.id, metric.id
    )
    assert verified.verified_by == auditor.user_id
    assert performance.performance_status == "ON_TARGET"
    assert performance.variance == pytest.approx(2.5)


def test_measurement_cannot_be_self_verified_even_by_administrator(in_memory_db, sample_project, _make_user_context):
    admin = _make_user_context("measurement-admin", UserRole.ADMINISTRATOR, sample_project.id)
    reviewer = _make_user_context("measurement-admin-reviewer", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, admin, sample_project)
    metric = _create_metric(in_memory_db, admin, sample_project, objective)
    _activate(in_memory_db, reviewer, sample_project, objective)
    measurement = ISMSGovernanceService.record_measurement(
        in_memory_db, admin, sample_project.id, objective.id, metric.id,
        measured_value=96, period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
    )
    with pytest.raises(DomainValidationError, match="different user"):
        ISMSGovernanceService.verify_measurement(
            in_memory_db, admin, sample_project.id, measurement.id
        )


def test_objective_cannot_be_achieved_without_verified_on_target_measurements(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("objective-achieve-owner", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("objective-achieve-auditor", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    metric = _create_metric(in_memory_db, analyst, sample_project, objective)
    _activate(in_memory_db, auditor, sample_project, objective)
    ISMSGovernanceService.record_measurement(
        in_memory_db, analyst, sample_project.id, objective.id, metric.id,
        measured_value=90, period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
    )
    with pytest.raises(DomainValidationError, match="verified on-target"):
        ISMSGovernanceService.change_objective_status(
            in_memory_db, analyst, sample_project.id, objective.id, "ACHIEVED"
        )


def test_project_isolation_prevents_cross_project_objective_lookup(in_memory_db, sample_project, _make_user_context):
    first = _make_user_context("project-one-user", UserRole.ANALYST, sample_project.id)
    objective = _create_objective(in_memory_db, first, sample_project)
    from iso_assistant.db.models import Project
    other_project = Project(name="Other project", organization_name="Other org")
    in_memory_db.add(other_project)
    in_memory_db.flush()
    second = _make_user_context("project-two-user", UserRole.ANALYST, other_project.id)

    with pytest.raises(ISMSObjectiveNotFoundError):
        ISMSGovernanceService.list_metrics(in_memory_db, second, other_project.id, objective.id)


def test_read_and_write_permissions_are_separated(in_memory_db, sample_project, _make_user_context):
    auditor = _make_user_context("readonly-auditor", UserRole.AUDITOR, sample_project.id)
    with pytest.raises(UnauthorizedActionError):
        ISMSGovernanceService.create_objective(
            in_memory_db, auditor, sample_project.id,
            objective_code="NO-WRITE", title="Must be rejected",
        )


def test_achieved_objective_can_only_be_reopened_by_explicit_transition(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("reopen-owner", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("reopen-reviewer", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    metric = _create_metric(in_memory_db, analyst, sample_project, objective)
    _activate(in_memory_db, auditor, sample_project, objective)
    measurement = ISMSGovernanceService.record_measurement(
        in_memory_db, analyst, sample_project.id, objective.id, metric.id,
        measured_value=98, period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
    )
    ISMSGovernanceService.verify_measurement(in_memory_db, auditor, sample_project.id, measurement.id)
    achieved = ISMSGovernanceService.change_objective_status(
        in_memory_db, analyst, sample_project.id, objective.id, "ACHIEVED"
    )
    assert achieved.status == "ACHIEVED"
    reopened = ISMSGovernanceService.change_objective_status(
        in_memory_db, analyst, sample_project.id, objective.id, "ACTIVE",
        comment="Objective reopened after scope change.",
    )
    assert reopened.status == "ACTIVE"


def test_dashboard_counts_only_verified_measurements(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("dashboard-owner", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("dashboard-auditor", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    metric = _create_metric(in_memory_db, analyst, sample_project, objective)
    _activate(in_memory_db, auditor, sample_project, objective)
    ISMSGovernanceService.record_measurement(
        in_memory_db, analyst, sample_project.id, objective.id, metric.id,
        measured_value=80, period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
    )
    dashboard = ISMSGovernanceService.dashboard(in_memory_db, analyst, sample_project.id)
    assert dashboard.active_objectives == 1
    assert dashboard.metrics_without_verified_data == 1
    assert dashboard.metrics_off_target == 0


def test_metric_aggregation_uses_all_verified_measurements(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("aggregate-owner", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("aggregate-reviewer", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    metric = ISMSGovernanceService.create_metric(
        in_memory_db, analyst, sample_project.id, objective.id,
        metric_code="MONTHLY-AVERAGE", name="Monthly average", unit="percent",
        target_value=95, target_operator="AT_LEAST", aggregation="AVERAGE",
    )
    _activate(in_memory_db, auditor, sample_project, objective)
    measurements = []
    for value in (98, 90):
        measurements.append(ISMSGovernanceService.record_measurement(
            in_memory_db, analyst, sample_project.id, objective.id, metric.id,
            measured_value=value, period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
        ))
    for item in measurements:
        ISMSGovernanceService.verify_measurement(in_memory_db, auditor, sample_project.id, item.id)
    result = ISMSGovernanceService.performance_for_metric(
        in_memory_db, analyst, sample_project.id, objective.id, metric.id
    )
    assert result.performance_status == "OFF_TARGET"
    assert result.variance == pytest.approx(-1.0)


def test_objective_links_validate_entity_and_record_provenance(in_memory_db, sample_project, _make_user_context):
    from iso_assistant.db.models import ISOControl, ISMSObjectiveLink

    analyst = _make_user_context("objective-linker", UserRole.ANALYST, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    control = ISOControl(
        id="A.5.1", category="Annex A", theme="Organizational",
        title="Policies for information security", standard_version="ISO/IEC 27001:2022",
    )
    in_memory_db.add(control)
    in_memory_db.flush()
    link_id = ISMSGovernanceService.link_entity(
        in_memory_db, analyst, sample_project.id, objective.id,
        entity_type="CONTROL", entity_id=control.id,
        relationship="SUPPORTS", rationale="The control contributes to the objective.",
    )
    link = in_memory_db.query(ISMSObjectiveLink).filter_by(id=link_id).one()
    assert link.entity_type == "CONTROL"
    assert link.created_by == analyst.user_id
    with pytest.raises(DomainValidationError, match="not found"):
        ISMSGovernanceService.link_entity(
            in_memory_db, analyst, sample_project.id, objective.id,
            entity_type="DOCUMENT", entity_id="not-in-this-project",
        )


def test_measurement_rejects_evidence_from_another_project(in_memory_db, sample_project, _make_user_context):
    from iso_assistant.db.models import Document, Project

    analyst = _make_user_context("evidence-owner", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("evidence-reviewer", UserRole.AUDITOR, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    metric = _create_metric(in_memory_db, analyst, sample_project, objective)
    other_project = Project(name="Evidence project", organization_name="Evidence org")
    in_memory_db.add(other_project)
    in_memory_db.flush()
    other_document = Document(
        project_id=other_project.id, filename="evidence.pdf", file_type="PDF",
        file_hash="a" * 64, file_size_bytes=10,
    )
    in_memory_db.add(other_document)
    in_memory_db.flush()
    _activate(in_memory_db, auditor, sample_project, objective)

    with pytest.raises(DomainValidationError, match="not available in this project"):
        ISMSGovernanceService.record_measurement(
            in_memory_db, analyst, sample_project.id, objective.id, metric.id,
            measured_value=80, period_start=_PERIOD_START, period_end=_PERIOD_END, measured_at=_MEASURED_AT,
            evidence_document_ids=[other_document.id],
        )


def test_objective_content_updates_create_immutable_revisions(in_memory_db, sample_project, _make_user_context):
    from iso_assistant.db.models import ISMSObjectiveRevision

    analyst = _make_user_context("revision-owner", UserRole.ANALYST, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    updated = ISMSGovernanceService.update_objective(
        in_memory_db, analyst, sample_project.id, objective.id,
        title="Improve security awareness and reporting",
        change_reason="Annual ISMS objective review.",
    )
    revisions = ISMSGovernanceService.list_revisions(
        in_memory_db, analyst, sample_project.id, objective.id
    )
    assert updated.revision_number == 2
    assert [r.revision_number for r in revisions] == [2, 1]
    assert revisions[0].snapshot["title"] == "Improve security awareness and reporting"
    assert revisions[0].change_reason == "Annual ISMS objective review."
    assert in_memory_db.query(ISMSObjectiveRevision).filter_by(objective_id=objective.id).count() == 2


def test_noop_objective_update_does_not_create_a_revision(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("no-op-owner", UserRole.ANALYST, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    with pytest.raises(DomainValidationError, match="No objective changes"):
        ISMSGovernanceService.update_objective(
            in_memory_db, analyst, sample_project.id, objective.id
        )
    assert ISMSGovernanceService.list_revisions(
        in_memory_db, analyst, sample_project.id, objective.id
    )[0].revision_number == 1


def test_objective_and_audit_are_caller_transaction_owned(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("rollback-owner", UserRole.ANALYST, sample_project.id)
    objective = _create_objective(in_memory_db, analyst, sample_project)
    objective_id = objective.id
    in_memory_db.rollback()
    assert in_memory_db.query(ISMSObjective).filter_by(id=objective_id).one_or_none() is None
    assert in_memory_db.query(AuditLog).filter_by(entity_type="ISMSObjective", entity_id=objective_id).count() == 0
```