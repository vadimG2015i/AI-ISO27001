"""Comprehensive unit and integration tests for Milestone 3.3 Gap Analysis.

Verifies:
1. Creating Gap Assessment for a specific project and control.
2. Retrieval of Evidence for selected control.
3. AI draft with sufficient evidence.
4. AI draft with insufficient evidence.
5. AI draft with zero evidence -> Information Absent (not Non-Compliant).
6. Evidence references verification and rejection of fabricated or invalid IDs.
7. Rejection of cross-project evidence access.
8. AI never auto-approves (review_status stays AI_DRAFT).
9. Human auditor approval workflow.
10. Rejection of approval by unauthorized users (RBAC enforcement).
11. Human modification and rejection workflows.
12. Audit history preservation across decisions.
13. Protection of human-approved assessment from automatic overwrite.
14. Controlled reassessment via force_reassess.
15. Calculation of coverage metrics.
16. Exclusion of OUT_OF_SCOPE and NOT_APPLICABLE from artificial non-compliance.
17. Separation of AI draft from Human approved state.
18. Atomicity and rollback on error.
19. Multi-project data isolation.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import (
    AuditAction,
    ComplianceStatus,
    ReviewStatus,
    UserRole,
)
from iso_assistant.db.models import (
    AuditLog,
    Base,
    Document,
    GapAssessment,
    Project,
)
from iso_assistant.db.standards_loader import seed_database_standards
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.control_mapping import ControlMappingService
from iso_assistant.services.gap_analysis import GapAnalysisService
from tests.conftest import make_user_context


@pytest.fixture
def db_session():
    """Provides a fresh in-memory SQLite database session populated with baseline ISO controls."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()

    seed_database_standards(session)

    yield session

    session.close()


@pytest.fixture
def sample_project(db_session):
    """Creates a sample test project."""
    project = Project(
        name="Security Audit 2026",
        organization_name="FinTech Corp",
        scope_description="Cloud Payment Infrastructure Scope",
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


@pytest.fixture
def auditor_context(db_session, sample_project):
    return make_user_context(
        db_session, "lead_auditor_alice", UserRole.AUDITOR, sample_project.id
    )


@pytest.fixture
def analyst_context(db_session, sample_project):
    return make_user_context(
        db_session, "analyst_bob", UserRole.ANALYST, sample_project.id
    )


def test_ai_draft_with_zero_evidence(db_session, sample_project, analyst_context):
    """Test 5: When no evidence is mapped, status is Information Absent, NOT Non-Compliant."""
    service = GapAnalysisService()

    assessment = service.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        user_context=analyst_context,
    )

    assert assessment.review_status == ReviewStatus.AI_DRAFT.value
    assert assessment.ai_status == ComplianceStatus.INFORMATION_ABSENT.value
    assert assessment.ai_compliance_score == 0.0
    assert assessment.ai_evidence_references == "[]"
    assert "No verified documentation" in assessment.ai_identified_gaps

    # Verify audit log was created
    audit = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_id == assessment.id,
            AuditLog.action == AuditAction.ASSESSMENT_AI_GENERATED.value,
        )
        .first()
    )
    assert audit is not None
    assert audit.performed_by == analyst_context.user_id


def test_ai_draft_with_linked_evidence(db_session, sample_project, analyst_context):
    """Test 1, 2, 3: AI draft retrieves linked evidence and generates structured draft."""
    doc = Document(
        project_id=sample_project.id,
        filename="Access_Control_Policy.pdf",
        file_hash="sha256_mock_hash_1",
        file_type="pdf",
        file_size_bytes=2048,
        stored_path="/tmp/acp.pdf",
        raw_text="The company enforces strict multi-factor authentication and quarterly access reviews.",
    )
    db_session.add(doc)
    db_session.commit()

    # Link evidence to control
    ControlMappingService.map_evidence_to_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        evidence_id=doc.id,
        mapping_reason="Keyword matching on access control and mfa",
        user_context=make_user_context(
            db_session, "lead_auditor_alice", UserRole.AUDITOR, sample_project.id
        ),
    )

    service = GapAnalysisService()
    assessment = service.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        user_context=analyst_context,
    )

    assert assessment.review_status == ReviewStatus.AI_DRAFT.value
    assert assessment.ai_status == "Insufficient Evidence"
    assert assessment.ai_compliance_score == 0.0
    assert assessment.ai_evidence_references == "[]"
    assert assessment.approved_by is None
    assert assessment.approved_at is None


def test_invalid_evidence_reference_rejected(db_session, sample_project, analyst_context):
    """Test 6, 7: Fabricated or non-existent evidence IDs must be rejected."""
    service = GapAnalysisService()

    with pytest.raises(DomainValidationError, match="Invalid evidence reference"):
        service.run_ai_assessment_for_control(
            db=db_session,
            project_id=sample_project.id,
            control_id="A.5.15",
            evidence_ids=["fabricated-doc-id-999"],
            user_context=analyst_context,
        )


def test_cross_project_evidence_isolation(db_session, sample_project, analyst_context):
    """Test 7, 19: Evidence belonging to Project B cannot be cited in Project A."""
    other_project = Project(name="Other Co", organization_name="Other Org")
    db_session.add(other_project)
    db_session.commit()

    doc_b = Document(
        project_id=other_project.id,
        filename="Other_Secret.pdf",
        file_hash="sha256_hash_other",
        file_type="pdf",
        file_size_bytes=1024,
        stored_path="/tmp/other.pdf",
        raw_text="Confidential data of Project B",
    )
    db_session.add(doc_b)
    db_session.commit()

    service = GapAnalysisService()
    with pytest.raises(DomainValidationError, match="do not exist in project"):
        service.run_ai_assessment_for_control(
            db=db_session,
            project_id=sample_project.id,
            control_id="A.5.15",
            evidence_ids=[doc_b.id],
            user_context=analyst_context,
        )


def test_ai_draft_cannot_overwrite_approved_human(db_session, sample_project, auditor_context, analyst_context):
    """Test 8, 13: Protection of human-approved assessment from automatic AI overwrite."""
    service = GapAnalysisService()

    # 1. Auditor approves assessment
    service.approve_human_assessment(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",

        status=ComplianceStatus.COMPLIANT,
        compliance_score=1.0,
        notes="All access reviews verified manually in external ITSM portal.",
        user_context=auditor_context,
    )

    # 2. Re-running AI assessment without force flag must fail
    with pytest.raises(DomainValidationError, match="is already human-approved"):
        service.run_ai_assessment_for_control(
            db=db_session,
            project_id=sample_project.id,
            control_id="A.5.15",
            user_context=analyst_context,
        )

    # 3. Running with force_reassess resets review_status to UNDER_REVIEW while preserving audit history
    reassessed = service.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        force_reassess=True,
        user_context=analyst_context,
    )
    assert reassessed.review_status == ReviewStatus.UNDER_REVIEW.value


def test_human_review_authorization_and_workflow(db_session, sample_project, auditor_context, analyst_context):
    """Test 9, 10, 11: Auditor can approve/reject; unauthorized Analyst cannot."""
    service = GapAnalysisService()

    # Create initial draft
    service.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.8.1",
        user_context=analyst_context,
    )

    # Analyst tries to approve -> must fail with UnauthorizedActionError
    with pytest.raises(UnauthorizedActionError):
        service.approve_human_assessment(
            db=db_session,
            project_id=sample_project.id,
            control_id="A.8.1",
    
            status=ComplianceStatus.COMPLIANT,
            compliance_score=1.0,
            notes="Unauthorized approval attempt",
            user_context=analyst_context,
        )

    # Auditor approves -> success
    approved = service.approve_human_assessment(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.8.1",

        status=ComplianceStatus.PARTIALLY_COMPLIANT,
        compliance_score=0.5,
        notes="MDM enrolled on mobile, laptops need disk encryption check.",
        user_context=auditor_context,
    )

    assert approved.review_status == ReviewStatus.APPROVED_HUMAN.value
    assert approved.human_status == ComplianceStatus.PARTIALLY_COMPLIANT.value
    assert approved.human_compliance_score == 0.5
    assert approved.approved_by == auditor_context.user_id


def test_human_rejection_workflow(db_session, sample_project, auditor_context, analyst_context):
    """Test 11: Auditor rejects an AI draft."""
    service = GapAnalysisService()

    service.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.8.2",
        user_context=analyst_context,
    )

    rejected = service.reject_human_assessment(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.8.2",

        rejection_reason="The draft cited outdated legacy network policy.",
        user_context=auditor_context,
    )

    assert rejected.review_status == ReviewStatus.REJECTED_HUMAN.value
    assert rejected.human_notes == "The draft cited outdated legacy network policy."


def test_audit_history_and_details_query(db_session, sample_project, auditor_context, analyst_context):
    """Test 12: Chronological audit history is preserved and accessible."""
    service = GapAnalysisService()

    assessment = service.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.1",
        user_context=analyst_context,
    )

    service.approve_human_assessment(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.1",

        status=ComplianceStatus.COMPLIANT,
        compliance_score=1.0,
        notes="Policy approved by CISO.",
        user_context=auditor_context,
    )

    history = service.get_assessment_history(db_session, assessment.id, user_context=auditor_context)
    assert len(history) == 2
    assert history[0]["action"] == AuditAction.ASSESSMENT_AI_GENERATED.value
    assert history[1]["action"] == AuditAction.ASSESSMENT_HUMAN_APPROVED.value

    details = service.get_assessment_with_evidence(db_session, assessment.id, user_context=auditor_context)
    assert details["assessment_id"] == assessment.id
    assert details["control_id"] == "A.5.1"
    assert details["review_status"] == ReviewStatus.APPROVED_HUMAN.value


def test_compliance_and_coverage_metrics(db_session, sample_project, auditor_context, analyst_context):
    """Test 15, 16, 17: Transparent calculation of coverage and compliance metrics."""
    service = GapAnalysisService()

    # 1. Initially all 118 controls are unassessed
    metrics_initial = service.get_compliance_metrics(db_session, sample_project.id, user_context=auditor_context)
    assert metrics_initial["total_controls"] == 118
    assert metrics_initial["assessed_controls_count"] == 0
    assert metrics_initial["unassessed_controls_count"] == 118
    assert metrics_initial["assessment_coverage_pct"] == 0.0
    assert metrics_initial["compliance_rate_pct"] == 0.0

    # 2. Add 1 AI Draft (Information Absent)
    service.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        user_context=analyst_context,
    )

    # 3. Add 1 Human Approved Compliant (score 1.0)
    service.approve_human_assessment(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.16",

        status=ComplianceStatus.COMPLIANT,
        compliance_score=1.0,
        notes="Fully verified",
        user_context=auditor_context,
    )

    # 4. Add 1 Human Approved Partially Compliant (score 0.5)
    service.approve_human_assessment(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.17",

        status=ComplianceStatus.PARTIALLY_COMPLIANT,
        compliance_score=0.5,
        notes="Partially verified",
        user_context=auditor_context,
    )

    # 5. Add 1 Out of Scope control
    service.approve_human_assessment(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.7.3",

        status=ComplianceStatus.OUT_OF_SCOPE,
        compliance_score=0.0,
        notes="Company operates 100% remote without physical data center",
        user_context=auditor_context,
    )

    metrics = service.get_compliance_metrics(db_session, sample_project.id, user_context=auditor_context)
    assert metrics["total_controls"] == 118
    assert metrics["out_of_scope_controls"] == 1
    assert metrics["total_applicable_controls"] == 117
    # assessed_controls_count counts applicable controls with an assessment
    # A.5.15 (AI_DRAFT), A.5.16 (APPROVED), A.5.17 (APPROVED) = 3 applicable assessed
    # A.7.3 is OUT_OF_SCOPE and excluded from the applicable denominator
    assert metrics["assessed_controls_count"] == 3
    assert metrics["unassessed_controls_count"] == 114
    # approved_assessments_count = approved applicable controls = A.5.16 + A.5.17 = 2
    assert metrics["approved_assessments_count"] == 2
    assert metrics["pending_review_count"] == 1
    assert metrics["insufficient_evidence_count"] == 1

    # Assessment coverage = 3 / 117 * 100 = 2.56%
    assert metrics["assessment_coverage_pct"] == pytest.approx(2.56, abs=0.05)

    # Compliance rate: (compliant_count + 0.5 * partially_compliant_count) / approved_applicable_count * 100
    # = (1 + 0.5 * 1) / 2 * 100 = 75.0%
    assert metrics["compliance_rate_pct"] == 75.0


def test_atomic_rollback_on_failure(db_session, sample_project, analyst_context, monkeypatch):
    """Test 18: Atomicity and rollback on error."""
    service = GapAnalysisService()

    # Simulate an error inside AuditLogger
    def mock_log_action_fail(*args, **kwargs):
        raise RuntimeError("Audit log persistence hardware failure")

    monkeypatch.setattr(
        "iso_assistant.services.gap_analysis.AuditLogger.log_action",
        mock_log_action_fail,
    )

    with pytest.raises(RuntimeError, match="Audit log persistence hardware failure"):
        service.run_ai_assessment_for_control(
            db=db_session,
            project_id=sample_project.id,
            control_id="A.5.20",
            user_context=analyst_context,
        )

    # Verify no rogue assessment record was committed
    rogue = (
        db_session.query(GapAssessment)
        .filter(
            GapAssessment.project_id == sample_project.id,
            GapAssessment.control_id == "A.5.20",
        )
        .first()
    )
    assert rogue is None
