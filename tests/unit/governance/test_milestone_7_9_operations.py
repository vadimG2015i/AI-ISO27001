from datetime import date, datetime, timedelta
import json

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AuditLog, Document, InformationAsset, InternalAuditAssignment, InternalAuditEngagement, ISMSCorrectiveAction,
    ISMSNonconformity, ManagementReviewSnapshot, ISMSGovernanceEvidenceLink,
    InternalAuditProgramCoverageLink, InternalAuditEngagementScopeLink, ManagementReviewDecisionLink,
)
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.corrective_action_service import CorrectiveActionService
from iso_assistant.services.governance_dashboard_service import GovernanceDashboardService
from iso_assistant.services.internal_audit_service import InternalAuditService
from iso_assistant.services.management_review_service import ManagementReviewService


def _program(db, analyst, auditor, project, coverage=None):
    p = InternalAuditService.create_program(
        db, analyst, project.id, program_code="AUD-2026", title="Annual risk-based audit",
        period_start=date.today() - timedelta(days=30), period_end=date.today() + timedelta(days=120),
        risk_based_rationale="Prioritize high-impact assets and recent risk changes.",
        owner_user_id=analyst.user_id, frequency="ANNUAL", coverage=coverage,
    )
    InternalAuditService.approve_program(db, auditor, project.id, p.id)
    return p


def _engagement(db, analyst, auditor, reviewer, project, program, scope_refs=None):
    e = InternalAuditService.create_engagement(
        db, analyst, project.id, program.id, engagement_code="AUD-E-01", title="Access control audit",
        audit_objective="Evaluate access governance.", scope="Identity lifecycle and privileged access.",
        criteria="ISO controls and approved access policy.", method="Interview, inspect and sample.",
        planned_start=date.today(), planned_end=date.today() + timedelta(days=7),
        lead_auditor_user_id=auditor.user_id, scope_refs=scope_refs,
    )
    InternalAuditService.approve_engagement(db, reviewer, project.id, e.id)
    InternalAuditService.start_engagement(db, auditor, project.id, e.id)
    return e


def test_end_to_end_governance_cycle(in_memory_db, sample_project, _make_user_context):
    project = sample_project
    analyst = _make_user_context("cycle-analyst", UserRole.ANALYST, project.id)
    lead = _make_user_context("cycle-lead", UserRole.AUDITOR, project.id)
    reviewer = _make_user_context("cycle-reviewer", UserRole.AUDITOR, project.id)
    chair = _make_user_context("cycle-chair", UserRole.ADMINISTRATOR, project.id)

    from iso_assistant.services.isms_governance_service import ISMSGovernanceService
    objective = ISMSGovernanceService.create_objective(in_memory_db, analyst, project.id,
        objective_code="CYCLE-OBJ", title="Maintain privileged access assurance",
        owner_user_id=analyst.user_id, start_date=date.today(), due_date=date.today()+timedelta(days=60))
    program = _program(in_memory_db, analyst, lead, project, coverage=[{"type": "OBJECTIVE", "id": objective.id, "rationale": "High-priority objective."}])
    engagement = _engagement(in_memory_db, analyst, lead, reviewer, project, program,
                             scope_refs=[{"type": "OBJECTIVE", "id": objective.id, "rationale": "Audit scope objective."}])
    assert in_memory_db.query(InternalAuditProgramCoverageLink).filter_by(program_id=program.id).count() == 1
    assert in_memory_db.query(InternalAuditEngagementScopeLink).filter_by(engagement_id=engagement.id).count() == 1
    criterion = InternalAuditService.record_criterion(
        in_memory_db, lead, project.id, engagement.id, criterion_code="A.5.15",
        criterion_title="Access control", result="FAIL", rationale="Sampled access approvals were incomplete.",
    )
    finding = InternalAuditService.create_finding(
        in_memory_db, lead, project.id, engagement.id, finding_code="F-01",
        finding_type="NONCONFORMITY", severity="HIGH", description="Access approvals not retained.",
        objective_evidence="Two sampled accounts lacked retained approval evidence.",
        requirement_reference="Access control policy and A.5.15",
    )
    opportunity = InternalAuditService.create_finding(
        in_memory_db, lead, project.id, engagement.id, finding_code="F-02",
        finding_type="IMPROVEMENT_OPPORTUNITY", severity="LOW", description="Improve periodic access review sampling.",
        objective_evidence="Sampling scope is not consistently documented.",
    )
    report = InternalAuditService.complete_report(in_memory_db, reviewer, project.id, engagement.id)
    assert report.status == "COMPLETED"
    assert report.report_version == 1
    frozen_report = report.report_snapshot_json
    assert json.loads(report.report_snapshot_json)["results"][0]["result"] == "FAIL"
    InternalAuditService.disposition_finding(in_memory_db, reviewer, project.id, opportunity.id,
        disposition="Retain as a continual-improvement opportunity for the next review cycle.", close=True)
    assert opportunity.status == "CLOSED"
    assert json.loads(report.report_snapshot_json)["findings"][1]["status"] == "OPEN"

    nc = CorrectiveActionService.create_nonconformity(
        in_memory_db, analyst, project.id, nonconformity_code="NC-01",
        requirement_reference="A.5.15", description=finding.description,
        objective_evidence=finding.objective_evidence, owner_user_id=analyst.user_id,
        source_type="INTERNAL_AUDIT_FINDING", source_id=finding.id, severity="HIGH",
    )
    assert finding.nonconformity_id == nc.id
    assert report.report_snapshot_json == frozen_report
    CorrectiveActionService.record_correction_and_containment(
        in_memory_db, analyst, project.id, nc.id,
        correction="Restore approval records for affected accounts.",
        containment="Require manager approval before new privileged access is granted.",
    )
    CorrectiveActionService.record_cause_analysis(
        in_memory_db, analyst, project.id, nc.id,
        cause_analysis="The access workflow did not enforce retention of approval evidence.",
    )
    action = CorrectiveActionService.create_action(
        in_memory_db, analyst, project.id, nc.id, action_code="CA-01",
        description="Implement approval evidence retention control.", owner_user_id=analyst.user_id,
        due_date=date.today() + timedelta(days=30),
    )
    CorrectiveActionService.start_action(in_memory_db, analyst, project.id, action.id)
    CorrectiveActionService.mark_implemented(
        in_memory_db, analyst, project.id, action.id,
        implementation_notes="Workflow updated and sample evidence retained.",
    )
    verified = CorrectiveActionService.verify_effectiveness(
        in_memory_db, reviewer, project.id, action.id, effective=True,
        verification_notes="Independent sample confirms approvals are retained.",
    )
    assert verified.status == "EFFECTIVE"
    assert in_memory_db.query(ISMSNonconformity).filter_by(id=nc.id).one().status == "CLOSED"
    assert finding.status == "CLOSED"

    review = ManagementReviewService.create_review(
        in_memory_db, analyst, project.id, review_code="MR-2026-Q4",
        period_start=date.today() - timedelta(days=60), period_end=date.today() + timedelta(days=1),
        scope="ISMS performance, internal audit and corrective action effectiveness.",
        chair_user_id=chair.user_id,
    )
    snapshot = ManagementReviewService.prepare_snapshot(in_memory_db, analyst, project.id, review.id)
    payload = json.loads(snapshot.payload_json)
    assert any(x["id"] == nc.id for x in payload["nonconformities"])
    assert ManagementReviewService.snapshot_is_current(in_memory_db, review)
    ManagementReviewService.hold_review(
        in_memory_db, analyst, project.id, review.id, meeting_date=datetime.now(),
        attendees=["ISMS Manager", "Operations Director"], minutes="Quarterly management review minutes retained.",
    )
    decision = ManagementReviewService.add_decision(
        in_memory_db, analyst, project.id, review.id, category="RESOURCE",
        description="Allocate time for quarterly privileged-access sampling.",
        rationale="Maintain ongoing assurance over privileged access.",
        owner_user_id=analyst.user_id, due_date=date.today() + timedelta(days=45),
    )
    decision_link = ManagementReviewService.link_decision(in_memory_db, analyst, project.id, decision.id,
        entity_type="NONCONFORMITY", entity_id=nc.id, relationship="ADDRESSES",
        rationale="Decision tracks the corrective action outcome.")
    assert decision_link.entity_id == nc.id
    assert in_memory_db.query(ManagementReviewDecisionLink).filter_by(decision_id=decision.id).count() == 1
    with pytest.raises(DomainValidationError, match="acknowledge the limitations"):
        ManagementReviewService.approve_review(in_memory_db, reviewer, project.id, review.id)
    approved = ManagementReviewService.approve_review(in_memory_db, reviewer, project.id, review.id, acknowledge_partial=True)
    assert approved.status == "APPROVED"
    assert decision.status == "OPEN"

    dashboard = GovernanceDashboardService.build(in_memory_db, analyst, project.id)
    assert dashboard["internal_audit"]["completed_engagement_count"] == 1
    assert dashboard["corrective_action"]["closed_nonconformities"] == 1
    assert dashboard["management_review"]["approved_reviews"] == 1
    assert dashboard["management_review"]["open_decisions"] == 1
    assert dashboard["data_quality"]["missing_values_are_null_not_zero"] is True


def test_auditor_independence_conflict_is_blocked(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("independence-analyst", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("independence-auditor", UserRole.AUDITOR, sample_project.id)
    program = _program(in_memory_db, analyst, auditor, sample_project)
    # A programme owner cannot be the lead auditor for an engagement under that programme.
    with pytest.raises(DomainValidationError, match="ownership conflict"):
        InternalAuditService.create_engagement(
            in_memory_db, analyst, sample_project.id, program.id, engagement_code="AUD-E-X",
            title="Conflict", audit_objective="Test", scope="Scope", criteria="Criteria", method="Method",
            planned_start=date.today(), planned_end=date.today() + timedelta(days=1),
            lead_auditor_user_id=analyst.user_id,
        )


def test_report_reviewer_must_not_be_engagement_creator_or_lead(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("report-analyst", UserRole.ANALYST, sample_project.id)
    lead = _make_user_context("report-lead", UserRole.AUDITOR, sample_project.id)
    reviewer = _make_user_context("report-reviewer", UserRole.AUDITOR, sample_project.id)
    program = _program(in_memory_db, analyst, lead, sample_project)
    engagement = _engagement(in_memory_db, analyst, lead, reviewer, sample_project, program)
    InternalAuditService.record_criterion(in_memory_db, lead, sample_project.id, engagement.id,
        criterion_code="C1", criterion_title="Criterion 1", result="PASS", rationale="Evidence sampled.")
    with pytest.raises(DomainValidationError, match="audit team"):
        InternalAuditService.complete_report(in_memory_db, lead, sample_project.id, engagement.id)


def test_corrective_action_effectiveness_requires_independent_reviewer(in_memory_db, sample_project, _make_user_context):
    owner = _make_user_context("capa-owner", UserRole.ADMINISTRATOR, sample_project.id)
    auditor = _make_user_context("capa-auditor", UserRole.AUDITOR, sample_project.id)
    nc = CorrectiveActionService.create_nonconformity(in_memory_db, owner, sample_project.id,
        nonconformity_code="NC-X", requirement_reference="R1", description="Failure", objective_evidence="Evidence",
        owner_user_id=owner.user_id)
    CorrectiveActionService.record_correction_and_containment(in_memory_db, owner, sample_project.id, nc.id,
        correction="Corrected", containment="Contained")
    CorrectiveActionService.record_cause_analysis(in_memory_db, owner, sample_project.id, nc.id,
        cause_analysis="Root cause identified")
    action = CorrectiveActionService.create_action(in_memory_db, owner, sample_project.id, nc.id,
        action_code="CA-X", description="Prevent recurrence", owner_user_id=owner.user_id,
        due_date=date.today() + timedelta(days=10))
    CorrectiveActionService.mark_implemented(in_memory_db, owner, sample_project.id, action.id,
        implementation_notes="Implemented")
    with pytest.raises(DomainValidationError, match="independent"):
        CorrectiveActionService.verify_effectiveness(in_memory_db, owner, sample_project.id, action.id,
            effective=True, verification_notes="Self-check")
    assert CorrectiveActionService.verify_effectiveness(in_memory_db, auditor, sample_project.id, action.id,
        effective=False, verification_notes="Effectiveness not demonstrated.").status == "INEFFECTIVE"
    assert in_memory_db.query(ISMSNonconformity).filter_by(id=nc.id).one().status == "ACTION_PLANNED"


def test_management_review_snapshot_detects_source_changes(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("snapshot-analyst", UserRole.ANALYST, sample_project.id)
    chair = _make_user_context("snapshot-chair", UserRole.ADMINISTRATOR, sample_project.id)
    reviewer = _make_user_context("snapshot-reviewer", UserRole.AUDITOR, sample_project.id)
    review = ManagementReviewService.create_review(in_memory_db, analyst, sample_project.id,
        review_code="MR-STALE", period_start=date.today() - timedelta(days=10), period_end=date.today(),
        scope="ISMS review", chair_user_id=chair.user_id)
    snap = ManagementReviewService.prepare_snapshot(in_memory_db, analyst, sample_project.id, review.id)
    # Adding a source-domain record changes the input fingerprint.
    CorrectiveActionService.create_nonconformity(in_memory_db, analyst, sample_project.id,
        nonconformity_code="NC-STALE", requirement_reference="R1", description="New issue",
        objective_evidence="Evidence", owner_user_id=analyst.user_id)
    assert not ManagementReviewService.snapshot_is_current(in_memory_db, review)
    with pytest.raises(DomainValidationError, match="refresh the snapshot"):
        ManagementReviewService.hold_review(in_memory_db, analyst, sample_project.id, review.id,
            meeting_date=datetime.now(), attendees=["Chair"], minutes="Minutes")
    refreshed = ManagementReviewService.prepare_snapshot(in_memory_db, analyst, sample_project.id, review.id)
    assert refreshed.snapshot_version == snap.snapshot_version + 1


def test_cross_project_audit_program_and_nonconformity_access_is_rejected(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("scope-analyst", UserRole.ANALYST, sample_project.id)
    other = type(sample_project)(name="Other Project", organization_name="Other Org")
    in_memory_db.add(other); in_memory_db.flush()
    other_user = _make_user_context("scope-other", UserRole.AUDITOR, other.id)
    program = InternalAuditService.create_program(in_memory_db, analyst, sample_project.id,
        program_code="AUD-SCOPE", title="Scoped", period_start=date.today(), period_end=date.today()+timedelta(days=10),
        risk_based_rationale="Risk-based", owner_user_id=analyst.user_id)
    with pytest.raises(DomainValidationError, match="not found in this project"):
        InternalAuditService.approve_program(in_memory_db, other_user, other.id, program.id)
    with pytest.raises(UnauthorizedActionError):
        GovernanceDashboardService.build(in_memory_db, other_user, sample_project.id)


def test_audit_evidence_reference_is_project_validated_and_normalized(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("evidence-analyst", UserRole.ANALYST, sample_project.id)
    lead = _make_user_context("evidence-lead", UserRole.AUDITOR, sample_project.id)
    reviewer = _make_user_context("evidence-reviewer", UserRole.AUDITOR, sample_project.id)
    document = Document(project_id=sample_project.id, filename="audit.pdf", stored_path="audit.pdf",
        file_type="PDF", file_extension=".pdf", file_hash="a" * 64, file_size_bytes=10)
    in_memory_db.add(document); in_memory_db.flush()
    program = _program(in_memory_db, analyst, lead, sample_project)
    engagement = _engagement(in_memory_db, analyst, lead, reviewer, sample_project, program)
    InternalAuditService.record_criterion(in_memory_db, lead, sample_project.id, engagement.id,
        criterion_code="C-EVID", criterion_title="Evidence criterion", result="PASS",
        rationale="Document reviewed.", evidence_refs=[{"type": "DOCUMENT", "id": document.id, "purpose": "sample"}])
    links = in_memory_db.query(ISMSGovernanceEvidenceLink).filter_by(project_id=sample_project.id,
        entity_type="AUDIT_CRITERION").all()
    assert len(links) == 1
    assert links[0].source_id == document.id
    other = type(sample_project)(name="Evidence Other", organization_name="Evidence Other Org")
    in_memory_db.add(other); in_memory_db.flush()
    other_doc = Document(project_id=other.id, filename="other.pdf", stored_path="other.pdf",
        file_type="PDF", file_extension=".pdf", file_hash="b" * 64, file_size_bytes=10)
    in_memory_db.add(other_doc); in_memory_db.flush()
    # A fresh engagement is needed because criterion records are append-only.
    with pytest.raises(DomainValidationError, match="not found in this project"):
        InternalAuditService.record_criterion(in_memory_db, lead, sample_project.id, engagement.id,
            criterion_code="C-OTHER", criterion_title="Cross-project evidence", result="PASS",
            rationale="Invalid evidence.", evidence_refs=[{"type": "DOCUMENT", "id": other_doc.id}])


def test_governance_permission_matrix_is_least_privilege(in_memory_db, sample_project, _make_user_context):
    from iso_assistant.constants import Permission
    analyst = _make_user_context("perm-analyst", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("perm-auditor", UserRole.AUDITOR, sample_project.id)
    risk_owner = _make_user_context("perm-risk-owner", UserRole.RISK_OWNER, sample_project.id)
    admin = _make_user_context("perm-admin", UserRole.ADMINISTRATOR, sample_project.id)
    assert analyst.has_permission(Permission.MANAGE_INTERNAL_AUDITS)
    assert analyst.has_permission(Permission.MANAGE_CORRECTIVE_ACTIONS)
    assert not analyst.has_permission(Permission.APPROVE_INTERNAL_AUDIT)
    assert auditor.has_permission(Permission.APPROVE_INTERNAL_AUDIT)
    assert auditor.has_permission(Permission.VERIFY_CORRECTIVE_ACTION)
    assert not auditor.has_permission(Permission.MANAGE_INTERNAL_AUDITS)
    assert not auditor.has_permission(Permission.MANAGE_NONCONFORMITIES)
    assert not risk_owner.has_permission(Permission.PREPARE_MANAGEMENT_REVIEW)
    assert admin.has_permission(Permission.APPROVE_MANAGEMENT_REVIEW)


def test_audit_assignment_rejects_known_owner_of_scoped_objective(in_memory_db, sample_project, _make_user_context):
    from iso_assistant.services.isms_governance_service import ISMSGovernanceService
    analyst = _make_user_context("scope-owner-analyst", UserRole.ANALYST, sample_project.id)
    lead = _make_user_context("scope-owner-lead", UserRole.AUDITOR, sample_project.id)
    objective_owner = _make_user_context("scope-owner-auditor", UserRole.AUDITOR, sample_project.id)
    reviewer = _make_user_context("scope-owner-reviewer", UserRole.AUDITOR, sample_project.id)
    objective = ISMSGovernanceService.create_objective(in_memory_db, analyst, sample_project.id,
        objective_code="SCOPE-OWNER", title="Objective with owner", owner_user_id=objective_owner.user_id,
        start_date=date.today(), due_date=date.today()+timedelta(days=30))
    program = _program(in_memory_db, analyst, lead, sample_project,
        coverage=[{"type": "OBJECTIVE", "id": objective.id}])
    engagement = InternalAuditService.create_engagement(in_memory_db, analyst, sample_project.id, program.id,
        engagement_code="AUD-OWNER", title="Owner conflict audit", audit_objective="Test independence",
        scope="Objective scope", criteria="Approved objective", method="Inspection",
        planned_start=date.today(), planned_end=date.today()+timedelta(days=3),
        lead_auditor_user_id=lead.user_id, scope_refs=[{"type": "OBJECTIVE", "id": objective.id}])
    with pytest.raises(DomainValidationError, match="independence conflict"):
        InternalAuditService.assign_auditor(in_memory_db, analyst, sample_project.id, engagement.id,
            auditor_user_id=objective_owner.user_id, role="AUDITOR")
    # A reviewer outside the audit team can approve the engagement.
    approved = InternalAuditService.approve_engagement(in_memory_db, reviewer, sample_project.id, engagement.id)
    assert approved.status == "APPROVED"


def test_governance_domain_and_audit_events_share_caller_transaction(in_memory_db, sample_project, _make_user_context):
    from iso_assistant.db.models import ISMSNonconformity
    analyst = _make_user_context("rollback-analyst", UserRole.ANALYST, sample_project.id)
    nc = CorrectiveActionService.create_nonconformity(in_memory_db, analyst, sample_project.id,
        nonconformity_code="NC-ROLLBACK", requirement_reference="R-1", description="Rollback test",
        objective_evidence="Observed evidence", owner_user_id=analyst.user_id)
    assert in_memory_db.query(ISMSNonconformity).filter_by(id=nc.id).count() == 1
    assert in_memory_db.query(AuditLog).filter_by(entity_type="ISMSNonconformity", entity_id=nc.id).count() == 1
    in_memory_db.rollback()
    assert in_memory_db.query(ISMSNonconformity).filter_by(id=nc.id).count() == 0
    assert in_memory_db.query(AuditLog).filter_by(entity_type="ISMSNonconformity", entity_id=nc.id).count() == 0


def test_management_review_snapshot_is_immutable(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("immutable-review-analyst", UserRole.ANALYST, sample_project.id)
    review = ManagementReviewService.create_review(in_memory_db, analyst, sample_project.id,
        review_code="MR-IMMUTABLE", period_start=date.today()-timedelta(days=5), period_end=date.today(),
        scope="Snapshot immutability", chair_user_id=analyst.user_id)
    snapshot = ManagementReviewService.prepare_snapshot(in_memory_db, analyst, sample_project.id, review.id)
    snapshot.payload_json = "{}"
    with pytest.raises(RuntimeError, match="snapshots are immutable"):
        in_memory_db.flush()
    in_memory_db.rollback()


def test_completed_audit_report_snapshot_is_immutable(in_memory_db, sample_project, _make_user_context):
    analyst = _make_user_context("immutable-audit-analyst", UserRole.ANALYST, sample_project.id)
    lead = _make_user_context("immutable-audit-lead", UserRole.AUDITOR, sample_project.id)
    reviewer = _make_user_context("immutable-audit-reviewer", UserRole.AUDITOR, sample_project.id)
    program = _program(in_memory_db, analyst, lead, sample_project)
    engagement = _engagement(in_memory_db, analyst, lead, reviewer, sample_project, program)
    InternalAuditService.record_criterion(in_memory_db, lead, sample_project.id, engagement.id,
        criterion_code="IMM-1", criterion_title="Immutability", result="PASS", rationale="Evidence checked.")
    InternalAuditService.complete_report(in_memory_db, reviewer, sample_project.id, engagement.id)
    engagement.report_snapshot_json = "{}"
    with pytest.raises(RuntimeError, match="report snapshots are immutable"):
        in_memory_db.flush()
    in_memory_db.rollback()
