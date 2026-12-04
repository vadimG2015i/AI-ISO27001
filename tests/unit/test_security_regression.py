"""Security regression tests for TASK 05.0.

Covers:
- Mandatory authorization (missing UserContext, invalid role/permission, missing permission).
- Reviewer identity derived from the authenticated context.
- Mandatory project isolation (cross-project read/update/delete/approve/review).
- Atomic audit transactions (no implicit commit, rollback on audit failure).
- Project deletion and audit-history retention.

These tests intentionally use only synthetic in-memory data.
"""

import io

import pytest
from reportlab.pdfgen import canvas
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    AuditAction,
    ComplianceStatus,
    RiskStatus,
    UserRole,
)
from iso_assistant.db.models import (
    AuditLog,
    ControlEvidenceLink,
    Document,
    GapAssessment,
    ISOControl,
    Project,
    RiskItem,
)
from iso_assistant.db.repository import ProjectRepository
from iso_assistant.domain_config import (
    DomainValidationError,
    UnauthorizedActionError,
    UserContext,
)
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.security.file_validator import DocumentValidationError
from iso_assistant.services.control_mapping import ControlMappingService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.gap_analysis import GapAnalysisService
from iso_assistant.services.risk_service import RiskService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def db_session(in_memory_db: Session) -> Session:
    """Alias for the shared in-memory session fixture."""
    return in_memory_db


def make_ctx(db: Session | None, user_id: str, role: UserRole, project_ids: set[str]) -> UserContext:
    """Builds a UserContext, optionally backed by a real AuthSession in ``db``.

    Aligns with the production authentication contract: stores a SHA-256 hash of the
    raw token in ``AuthSession.token_hash`` and returns the raw token as ``session_id``.
    """
    if db is None:
        return UserContext(user_id=user_id, role=role, project_ids=frozenset(project_ids))

    import uuid
    from datetime import UTC, datetime, timedelta

    from iso_assistant.constants import MembershipStatus
    from iso_assistant.db.models import AuthSession, LocalUser, ProjectMembership
    from iso_assistant.security.authentication import AuthenticationService

    # Ensure user exists
    user = db.query(LocalUser).filter(LocalUser.id == user_id).first()
    if user is None:
        user = LocalUser(
            id=user_id,
            username=user_id,
            display_name=user_id,
            global_role=role.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            password_hash="x",
        )
        db.add(user)
        db.flush()
    # Ensure memberships for each project
    for pid in project_ids:
        membership = (
            db.query(ProjectMembership)
            .filter(ProjectMembership.user_id == user_id, ProjectMembership.project_id == pid)
            .first()
        )
        if membership is None:
            db.add(ProjectMembership(user_id=user_id, project_id=pid, status=MembershipStatus.ACTIVE.value))
    db.flush()
    # Create a proper auth session
    raw_token = AuthenticationService._new_session_token()
    token_hash = AuthenticationService._hash_token(raw_token)
    session_id = str(uuid.uuid4())
    db.add(AuthSession(id=session_id, user_id=user_id, token_hash=token_hash, expires_at=datetime.now(UTC) + timedelta(hours=1)))
    db.flush()
    return UserContext(user_id=user_id, role=role, project_ids=frozenset(project_ids), session_id=session_id)
    """Builds a UserContext, optionally backed by a real AuthSession in ``db``."""
    if db is None:
        return UserContext(user_id=user_id, role=role, project_ids=frozenset(project_ids))

    import uuid
    from datetime import UTC, datetime, timedelta

    from iso_assistant.constants import MembershipStatus
    from iso_assistant.db.models import AuthSession, LocalUser, ProjectMembership

    user = db.query(LocalUser).filter(LocalUser.id == user_id).first()
    if user is None:
        user = LocalUser(
            id=user_id,
            username=user_id,
            display_name=user_id,
            global_role=role.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            password_hash="x",
        )
        db.add(user)
        db.flush()

    for pid in project_ids:
        membership = (
            db.query(ProjectMembership)
            .filter(
                ProjectMembership.user_id == user_id,
                ProjectMembership.project_id == pid,
            )
            .first()
        )
        if membership is None:
            db.add(
                ProjectMembership(
                    user_id=user_id,
                    project_id=pid,
                    status=MembershipStatus.ACTIVE.value,
                )
            )
    db.commit()

    session_id = str(uuid.uuid4())
    db.add(
        AuthSession(
            id=session_id,
            user_id=user_id,
            token_hash=session_id,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    db.commit()

    return UserContext(
        user_id=user_id,
        role=role,
        project_ids=frozenset(project_ids),
        session_id=session_id,
    )


def make_project(db: Session, name: str) -> Project:
    project = Project(name=name, organization_name=f"{name} Org")
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def make_risk(db: Session, project_id: str, title: str = "Risk") -> RiskItem:
    risk = RiskItem(
        project_id=project_id,
        risk_title=title,
        asset_or_process="Asset",
        threat="Threat",
        vulnerability="Vulnerability",
        impacted_cia="Confidentiality",
        inherent_likelihood=3,
        inherent_impact=3,
        inherent_risk_score=9,
        inherent_risk_level="Medium",
        treatment_strategy="Mitigate",
        status=RiskStatus.OPEN.value,
    )
    db.add(risk)
    db.commit()
    db.refresh(risk)
    return risk


def make_document(db: Session, project_id: str, name: str = "policy.pdf") -> Document:
    doc = Document(
        project_id=project_id,
        filename=name,
        file_type="PDF",
        file_extension=".pdf",
        file_hash=f"hash-{project_id}-{name}",
        file_size_bytes=10,
        raw_text="Synthetic policy text about access control and MFA.",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def synthetic_pdf_bytes() -> bytes:
    """Builds a valid synthetic PDF for service-level ingestion tests."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 750, "Synthetic policy evidence.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def ensure_control(db: Session, control_id: str) -> None:
    if not db.query(ISOControl).filter(ISOControl.id == control_id).first():
        db.add(
            ISOControl(
                id=control_id,
                category="Annex A",
                theme="Synthetic Theme",
                title="Synthetic Control",
                summary="Synthetic control used by security regression tests.",
            )
        )
        db.commit()


def make_assessment(db: Session, project_id: str, control_id: str = "A.5.15") -> GapAssessment:
    ensure_control(db, control_id)
    assessment = GapAssessment(
        project_id=project_id,
        control_id=control_id,
        review_status="AI Draft",
        ai_status=ComplianceStatus.PARTIALLY_COMPLIANT.value,
        ai_compliance_score=0.5,
    )
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return assessment


def make_mapping(db: Session, project_id: str, evidence_id: str, control_id: str = "A.5.15"):
    ensure_control(db, control_id)
    link = ControlEvidenceLink(
        project_id=project_id,
        control_id=control_id,
        evidence_id=evidence_id,
        mapping_source="AUTOMATED_RULE",
        mapping_reason="Synthetic mapping",
        review_status="PROPOSED",
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


# ---------------------------------------------------------------------------
# PART 1 — Mandatory authorization
# ---------------------------------------------------------------------------


class TestMandatoryAuthorization:
    def test_create_risk_requires_user_context(self, db_session, sample_project):
        with pytest.raises(UnauthorizedActionError, match="Authentication required"):
            RiskService.create_risk(
                db=db_session,
                project_id=sample_project.id,
                risk_title="No auth",
                asset_or_process="X",
                threat="T",
                vulnerability="V",
                impacted_cia="C",
                inherent_likelihood=1,
                inherent_impact=1,
                treatment_strategy="Accept",
                user_context=None,
            )

    def test_transition_status_requires_user_context(self, db_session, sample_project):
        risk = make_risk(db_session, sample_project.id)
        with pytest.raises(UnauthorizedActionError, match="Authentication required"):
            RiskService.transition_status(
                db=db_session,
                risk_id=risk.id,
                new_status=RiskStatus.IN_PROGRESS.value,
                user_context=None,
            )

    def test_run_ai_assessment_requires_user_context(self, db_session, sample_project):
        with pytest.raises(UnauthorizedActionError, match="Authentication required"):
            GapAnalysisService().run_ai_assessment_for_control(
                db=db_session,
                project_id=sample_project.id,
                control_id="A.5.15",
                user_context=None,
            )

    def test_approve_assessment_requires_user_context(self, db_session, sample_project):
        with pytest.raises(UnauthorizedActionError, match="Authentication required"):
            GapAnalysisService().approve_human_assessment(
                db=db_session,
                project_id=sample_project.id,
                control_id="A.5.15",
                status=ComplianceStatus.COMPLIANT,
                compliance_score=1.0,
                notes="No auth",
                user_context=None,
            )

    def test_map_evidence_requires_user_context(self, db_session, sample_project):
        doc = make_document(db_session, sample_project.id)
        with pytest.raises(UnauthorizedActionError, match="Authentication required"):
            ControlMappingService.map_evidence_to_control(
                db=db_session,
                project_id=sample_project.id,
                control_id="A.5.15",
                evidence_id=doc.id,
                mapping_reason="No auth",
                user_context=None,
            )

    def test_ingest_document_requires_user_context(self, db_session, sample_project):
        with pytest.raises(UnauthorizedActionError, match="Authentication required"):
            DocumentService.ingest_document(
                db=db_session,
                project_id=sample_project.id,
                filename="policy.pdf",
                content=b"%PDF-1.4\nx\n%%EOF",
                user_context=None,
            )

    def test_delete_document_requires_user_context(self, db_session, sample_project):
        doc = make_document(db_session, sample_project.id)
        with pytest.raises(UnauthorizedActionError, match="Authentication required"):
            DocumentService.delete_document(
                db=db_session,
                document_id=doc.id,
                user_context=None,
            )

    def test_invalid_role_is_rejected(self):
        with pytest.raises(DomainValidationError, match="Unknown user role"):
            UserContext(user_id="u1", role="Wizard")

    def test_empty_user_id_is_rejected(self):
        with pytest.raises(DomainValidationError, match="user_id"):
            UserContext(user_id="", role=UserRole.ANALYST)

    def test_string_project_scopes_are_rejected(self):
        with pytest.raises(DomainValidationError, match="project_ids"):
            UserContext(user_id="u1", role=UserRole.ANALYST, project_ids="project-1")

    def test_invalid_permission_type_is_rejected(self, sample_project):
        ctx = make_ctx(None, "u1", UserRole.ANALYST, {sample_project.id})
        with pytest.raises(DomainValidationError, match="Invalid permission"):
            ctx.require_permission("VIEW_PROJECT")

    def test_missing_permission_is_rejected(self, db_session, sample_project):
        ctx = make_ctx(db_session, "analyst", UserRole.ANALYST, {sample_project.id})
        with pytest.raises(UnauthorizedActionError, match="lacks required permission"):
            GapAnalysisService().approve_human_assessment(
                db=db_session,
                project_id=sample_project.id,
                control_id="A.5.15",
                status=ComplianceStatus.COMPLIANT,
                compliance_score=1.0,
                notes="Analyst cannot approve",
                user_context=ctx,
            )

    def test_approver_identity_comes_from_context(self, db_session, sample_project):
        ensure_control(db_session, "A.5.15")
        ctx = make_ctx(db_session, "auditor_alice", UserRole.AUDITOR, {sample_project.id})
        assessment = GapAnalysisService().approve_human_assessment(
            db=db_session,
            project_id=sample_project.id,
            control_id="A.5.15",
            status=ComplianceStatus.COMPLIANT,
            compliance_score=1.0,
            notes="Approved",
            user_context=ctx,
        )
        assert assessment.approved_by == "auditor_alice"
        assert assessment.approved_by != "Lead Auditor"

    def test_uploader_identity_comes_from_context(self, db_session, sample_project, tmp_path):
        ctx = make_ctx(db_session, "analyst_bob", UserRole.ANALYST, {sample_project.id})
        doc = DocumentService.ingest_document(
            db=db_session,
            project_id=sample_project.id,
            filename="policy.pdf",
            content=synthetic_pdf_bytes(),
            upload_dir=tmp_path,
            user_context=ctx,
        )
        log = (
            db_session.query(AuditLog)
            .filter(AuditLog.entity_id == doc.id, AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
            .first()
        )
        assert log is not None
        assert log.performed_by == "analyst_bob"

    def test_invalid_compliance_status_is_rejected(self, db_session, sample_project):
        ctx = make_ctx(db_session, "auditor", UserRole.AUDITOR, {sample_project.id})
        with pytest.raises(DomainValidationError, match="Invalid compliance status"):
            GapAnalysisService().approve_human_assessment(
                db=db_session,
                project_id=sample_project.id,
                control_id="A.5.15",
                status="Totally Fine",
                compliance_score=1.0,
                notes="Invalid",
                user_context=ctx,
            )


# ---------------------------------------------------------------------------
# PART 2 — Project isolation
# ---------------------------------------------------------------------------


class TestProjectIsolation:
    def test_cannot_read_project_b_risk(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        risk_b = make_risk(db_session, proj_b.id, "B risk")
        ctx_a = make_ctx(db_session, "analyst_a", UserRole.ANALYST, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            RiskService.get_risk_history(db_session, risk_b.id, user_context=ctx_a)

    def test_cannot_update_project_b_risk(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        risk_b = make_risk(db_session, proj_b.id, "B risk")
        ctx_a = make_ctx(db_session, "analyst_a", UserRole.ANALYST, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            RiskService.transition_status(
                db=db_session,
                risk_id=risk_b.id,
                new_status=RiskStatus.IN_PROGRESS.value,
                user_context=ctx_a,
            )

    def test_cannot_accept_project_b_risk(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        risk_b = make_risk(db_session, proj_b.id, "B risk")
        ctx_a = make_ctx(db_session, "owner_a", UserRole.RISK_OWNER, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            RiskService.accept_risk(
                db=db_session,
                risk_id=risk_b.id,
                user_context=ctx_a,
                justification="Trying to accept another project's risk",
            )

    def test_cannot_verify_effectiveness_of_project_b_risk(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        risk_b = make_risk(db_session, proj_b.id, "B risk")
        risk_b.status = RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value
        risk_b.treatment_status = "COMPLETED"
        db_session.commit()
        ctx_a = make_ctx(db_session, "owner_a", UserRole.RISK_OWNER, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            RiskService.verify_effectiveness_and_set_residual(
                db=db_session,
                risk_id=risk_b.id,
                user_context=ctx_a,
                residual_likelihood=1,
                residual_impact=1,
                effectiveness_notes="Cross-project attempt",
            )

    def test_cannot_read_project_b_document(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        doc_b = make_document(db_session, proj_b.id, "b.pdf")
        ctx_a = make_ctx(db_session, "analyst_a", UserRole.ANALYST, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            DocumentService.get_document(db_session, doc_b.id, user_context=ctx_a)

    def test_cannot_list_project_b_documents(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        make_document(db_session, proj_b.id, "b.pdf")
        ctx_a = make_ctx(db_session, "analyst_a", UserRole.ANALYST, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            DocumentService.list_documents(db_session, proj_b.id, user_context=ctx_a)

    def test_cannot_delete_project_b_document(self, db_session, tmp_path, monkeypatch):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        doc_b = make_document(db_session, proj_b.id, "b.pdf")
        ctx_a = make_ctx(db_session, "analyst_a", UserRole.ANALYST, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            DocumentService.delete_document(
                db_session,
                doc_b.id,
                delete_stored_file=False,
                user_context=ctx_a,
            )
        assert db_session.query(Document).filter(Document.id == doc_b.id).count() == 1

    def test_cannot_approve_project_b_assessment(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        make_assessment(db_session, proj_b.id, "A.5.15")
        ctx_a = make_ctx(db_session, "auditor_a", UserRole.AUDITOR, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            GapAnalysisService().approve_human_assessment(
                db=db_session,
                project_id=proj_b.id,
                control_id="A.5.15",
                status=ComplianceStatus.COMPLIANT,
                compliance_score=1.0,
                notes="Cross-project approval",
                user_context=ctx_a,
            )

    def test_cannot_inspect_project_b_assessment(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        assessment_b = make_assessment(db_session, proj_b.id, "A.5.15")
        ctx_a = make_ctx(db_session, "auditor_a", UserRole.AUDITOR, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            GapAnalysisService().get_assessment_with_evidence(
                db_session, assessment_b.id, user_context=ctx_a
            )

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            GapAnalysisService().get_assessment_history(
                db_session, assessment_b.id, user_context=ctx_a
            )

    def test_cannot_read_project_b_compliance_metrics(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        ctx_a = make_ctx(db_session, "auditor_a", UserRole.AUDITOR, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            GapAnalysisService().get_compliance_metrics(db_session, proj_b.id, user_context=ctx_a)

    def test_cannot_review_project_b_mapping(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        doc_b = make_document(db_session, proj_b.id, "b.pdf")
        link_b = make_mapping(db_session, proj_b.id, doc_b.id)
        ctx_a = make_ctx(db_session, "auditor_a", UserRole.AUDITOR, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            ControlMappingService.review_mapping(
                db=db_session,
                mapping_id=link_b.id,
                decision="ACCEPTED",
                user_context=ctx_a,
            )

    def test_cannot_read_project_b_evidence(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        ctx_a = make_ctx(db_session, "auditor_a", UserRole.AUDITOR, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            ControlMappingService.get_evidence_for_control(
                db=db_session,
                project_id=proj_b.id,
                control_id="A.5.15",
                user_context=ctx_a,
            )

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            ControlMappingService.get_controls_for_evidence(
                db=db_session,
                project_id=proj_b.id,
                evidence_id="missing",
                user_context=ctx_a,
            )

    def test_cannot_create_risk_in_project_b(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        ctx_a = make_ctx(db_session, "analyst_a", UserRole.ANALYST, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            RiskService.create_risk(
                db=db_session,
                project_id=proj_b.id,
                risk_title="Cross-project",
                asset_or_process="X",
                threat="T",
                vulnerability="V",
                impacted_cia="C",
                inherent_likelihood=1,
                inherent_impact=1,
                treatment_strategy="Accept",
                user_context=ctx_a,
            )

    def test_cannot_run_ai_assessment_in_project_b(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        ctx_a = make_ctx(db_session, "analyst_a", UserRole.ANALYST, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            GapAnalysisService().run_ai_assessment_for_control(
                db=db_session,
                project_id=proj_b.id,
                control_id="A.5.15",
                user_context=ctx_a,
            )


# ---------------------------------------------------------------------------
# PART 3 — Atomic audit transactions
# ---------------------------------------------------------------------------


class TestAtomicAuditTransactions:
    def test_log_action_does_not_commit_pending_changes(self, db_session, sample_project):
        ghost = RiskItem(
            project_id=sample_project.id,
            risk_title="Ghost",
            asset_or_process="X",
            threat="T",
            vulnerability="V",
            impacted_cia="C",
            inherent_likelihood=1,
            inherent_impact=1,
            inherent_risk_score=1,
            inherent_risk_level="Very Low",
            treatment_strategy="Accept",
            status=RiskStatus.OPEN.value,
        )
        db_session.add(ghost)

        AuditLogger.log_action(
            db=db_session,
            project_id=sample_project.id,
            action=AuditAction.RISK_CREATED,
            entity_type="RiskItem",
            entity_id="ghost-id",
            performed_by="analyst",
        )
        db_session.rollback()

        assert db_session.query(RiskItem).filter(RiskItem.risk_title == "Ghost").count() == 0
        assert db_session.query(AuditLog).filter(AuditLog.entity_id == "ghost-id").count() == 0

    def test_audit_failure_rolls_back_risk_creation(self, db_session, sample_project, monkeypatch):
        def fail(*args, **kwargs):
            raise RuntimeError("audit sink unavailable")

        monkeypatch.setattr(
            "iso_assistant.services.risk_service.AuditLogger.log_action", fail
        )
        ctx = make_ctx(db_session, "analyst", UserRole.ANALYST, {sample_project.id})

        with pytest.raises(RuntimeError, match="audit sink unavailable"):
            RiskService.create_risk(
                db=db_session,
                project_id=sample_project.id,
                risk_title="Rolled back risk",
                asset_or_process="X",
                threat="T",
                vulnerability="V",
                impacted_cia="C",
                inherent_likelihood=1,
                inherent_impact=1,
                treatment_strategy="Accept",
                user_context=ctx,
            )

        assert db_session.query(RiskItem).filter(RiskItem.risk_title == "Rolled back risk").count() == 0
        assert db_session.query(AuditLog).filter(AuditLog.action == AuditAction.RISK_CREATED.value).count() == 0

    def test_audit_failure_rolls_back_risk_update(self, db_session, sample_project, monkeypatch):
        risk = make_risk(db_session, sample_project.id)
        original_status = risk.status
        ctx = make_ctx(db_session, "analyst", UserRole.ANALYST, {sample_project.id})

        def fail(*args, **kwargs):
            raise RuntimeError("audit sink unavailable")

        monkeypatch.setattr(
            "iso_assistant.services.risk_service.AuditLogger.log_action", fail
        )

        with pytest.raises(RuntimeError, match="audit sink unavailable"):
            RiskService.transition_status(
                db=db_session,
                risk_id=risk.id,
                new_status=RiskStatus.IN_PROGRESS.value,
                user_context=ctx,
            )

        db_session.refresh(risk)
        assert risk.status == original_status
        assert db_session.query(AuditLog).filter(AuditLog.entity_id == risk.id).count() == 0

    def test_audit_failure_rolls_back_mapping_review(self, db_session, sample_project, monkeypatch):
        doc = make_document(db_session, sample_project.id)
        link = make_mapping(db_session, sample_project.id, doc.id)
        ctx = make_ctx(db_session, "auditor", UserRole.AUDITOR, {sample_project.id})

        def fail(*args, **kwargs):
            raise RuntimeError("audit sink unavailable")

        monkeypatch.setattr(
            "iso_assistant.services.control_mapping.AuditLogger.log_action", fail
        )

        with pytest.raises(RuntimeError, match="audit sink unavailable"):
            ControlMappingService.review_mapping(
                db=db_session,
                mapping_id=link.id,
                decision="ACCEPTED",
                user_context=ctx,
            )

        db_session.refresh(link)
        assert link.review_status == "PROPOSED"
        assert db_session.query(AuditLog).filter(AuditLog.entity_id == link.id).count() == 0

    def test_business_change_and_audit_commit_together(self, db_session, sample_project):
        ctx = make_ctx(db_session, "analyst", UserRole.ANALYST, {sample_project.id})
        risk = RiskService.create_risk(
            db=db_session,
            project_id=sample_project.id,
            risk_title="Committed risk",
            asset_or_process="X",
            threat="T",
            vulnerability="V",
            impacted_cia="C",
            inherent_likelihood=2,
            inherent_impact=2,
            treatment_strategy="Accept",
            user_context=ctx,
        )

        assert db_session.query(RiskItem).filter(RiskItem.id == risk.id).count() == 1
        logs = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.project_id == sample_project.id,
                AuditLog.entity_type == "RiskItem",
                AuditLog.entity_id == risk.id,
                AuditLog.action == AuditAction.RISK_CREATED.value,
            )
            .all()
        )
        assert len(logs) == 1
        assert logs[0].performed_by == "analyst"

    def test_rollback_leaves_neither_change_nor_audit(self, db_session, sample_project, monkeypatch):
        ensure_control(db_session, "A.5.15")
        ctx = make_ctx(db_session, "analyst", UserRole.ANALYST, {sample_project.id})

        def fail(*args, **kwargs):
            raise RuntimeError("audit sink unavailable")

        monkeypatch.setattr(
            "iso_assistant.services.gap_analysis.AuditLogger.log_action", fail
        )

        with pytest.raises(RuntimeError, match="audit sink unavailable"):
            GapAnalysisService().run_ai_assessment_for_control(
                db=db_session,
                project_id=sample_project.id,
                control_id="A.5.15",
                user_context=ctx,
            )

        assert db_session.query(GapAssessment).filter(GapAssessment.control_id == "A.5.15").count() == 0
        assert db_session.query(AuditLog).filter(AuditLog.action == AuditAction.ASSESSMENT_AI_GENERATED.value).count() == 0

    def test_audit_failure_rolls_back_document_ingest(self, db_session, sample_project, tmp_path, monkeypatch):
        ctx = make_ctx(db_session, "analyst", UserRole.ANALYST, {sample_project.id})

        def fail(*args, **kwargs):
            raise RuntimeError("audit sink unavailable")

        monkeypatch.setattr(
            "iso_assistant.services.document_service.AuditLogger.log_action", fail
        )

        with pytest.raises(DocumentValidationError, match="Failed to persist document\\."):
            DocumentService.ingest_document(
                db=db_session,
                project_id=sample_project.id,
                filename="rollback.pdf",
                content=synthetic_pdf_bytes(),
                upload_dir=tmp_path,
                user_context=ctx,
            )

        assert db_session.query(Document).filter(Document.filename == "rollback.pdf").count() == 0
        assert db_session.query(AuditLog).filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value).count() == 0


# ---------------------------------------------------------------------------
# PART 4 — Project deletion and audit retention
# ---------------------------------------------------------------------------


class TestAuditRetentionOnProjectDeletion:
    def test_delete_project_refuses_when_audit_history_exists(self, db_session):
        project = make_project(db_session, "Retention")
        AuditLogger.log_action(
            db=db_session,
            project_id=project.id,
            action=AuditAction.DOCUMENT_UPLOAD,
            entity_type="Document",
            entity_id="doc-1",
            performed_by="analyst",
        )
        db_session.commit()
        ctx = make_ctx(db_session, "admin", UserRole.ADMINISTRATOR, {project.id})

        with pytest.raises(DomainValidationError, match="audit log record"):
            ProjectRepository.delete_project(db_session, project.id, user_context=ctx)

        assert db_session.query(Project).filter(Project.id == project.id).count() == 1
        assert db_session.query(AuditLog).filter(AuditLog.project_id == project.id).count() == 1

    def test_direct_orm_delete_does_not_remove_audit_history(self, db_session):
        project = make_project(db_session, "Retention")
        AuditLogger.log_action(
            db=db_session,
            project_id=project.id,
            action=AuditAction.RISK_CREATED,
            entity_type="RiskItem",
            entity_id="risk-1",
            performed_by="analyst",
        )
        db_session.commit()

        with pytest.raises(SQLAlchemyError):
            db_session.delete(project)
            db_session.commit()

        db_session.rollback()
        assert db_session.query(AuditLog).filter(AuditLog.project_id == project.id).count() == 1
        assert db_session.query(Project).filter(Project.id == project.id).count() == 1

    def test_delete_project_without_audit_history_succeeds(self, db_session):
        project = make_project(db_session, "Disposable")
        make_risk(db_session, project.id, "Disposable risk")
        ctx = make_ctx(db_session, "admin", UserRole.ADMINISTRATOR, {project.id})

        ProjectRepository.delete_project(db_session, project.id, user_context=ctx)

        assert db_session.query(Project).filter(Project.id == project.id).count() == 0
        assert db_session.query(RiskItem).filter(RiskItem.project_id == project.id).count() == 0

    def test_delete_project_requires_admin_permission(self, db_session):
        project = make_project(db_session, "Retention")
        ctx = make_ctx(db_session, "analyst", UserRole.ANALYST, {project.id})

        with pytest.raises(UnauthorizedActionError, match="lacks required permission"):
            ProjectRepository.delete_project(db_session, project.id, user_context=ctx)

    def test_delete_project_requires_project_access(self, db_session):
        proj_a = make_project(db_session, "A")
        proj_b = make_project(db_session, "B")
        ctx = make_ctx(db_session, "admin", UserRole.ADMINISTRATOR, {proj_a.id})

        with pytest.raises(UnauthorizedActionError, match="not authorized to access project"):
            ProjectRepository.delete_project(db_session, proj_b.id, user_context=ctx)

    def test_audit_history_is_ordered_and_complete_after_retains(self, db_session):
        project = make_project(db_session, "Retention")
        for idx in range(3):
            AuditLogger.log_action(
                db=db_session,
                project_id=project.id,
                action=AuditAction.RISK_CREATED,
                entity_type="RiskItem",
                entity_id=f"risk-{idx}",
                performed_by="analyst",
            )
        db_session.commit()

        ctx = make_ctx(db_session, "admin", UserRole.ADMINISTRATOR, {project.id})
        with pytest.raises(DomainValidationError):
            ProjectRepository.delete_project(db_session, project.id, user_context=ctx)

        history = AuditLogger.get_entity_history(
            db=db_session,
            entity_type="RiskItem",
            entity_id="risk-1",
            project_id=project.id,
            user_context=ctx,
        )
        assert len(history) == 1
        assert history[0].action == AuditAction.RISK_CREATED.value
        assert history[0].timestamp is not None