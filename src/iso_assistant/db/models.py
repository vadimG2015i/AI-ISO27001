"""SQLAlchemy 2.0 declarative database entities for ISO 27001 compliance management."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from iso_assistant.db.connection import Base


def generate_uuid() -> str:
    """Generates unique primary key identifier."""
    return str(uuid.uuid4())


class Project(Base):
    """Represents an organization or distinct compliance audit engagement."""

    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(128), nullable=False)
    organization_name = Column(String(128), nullable=False)
    scope_description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    documents = relationship("Document", back_populates="project", cascade="all, delete-orphan")
    gap_assessments = relationship("GapAssessment", back_populates="project", cascade="all, delete-orphan")
    risk_items = relationship("RiskItem", back_populates="project", cascade="all, delete-orphan")
    soa_items = relationship("StatementOfApplicabilityItem", back_populates="project", cascade="all, delete-orphan")
    # Audit history must never be removed with the project. No delete-orphan
    # cascade is declared here; ProjectRepository.delete_project refuses to
    # delete a project that still has audit records.
    audit_logs = relationship(
        "AuditLog",
        back_populates="project",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    evidence_mappings = relationship("ControlEvidenceLink", back_populates="project", cascade="all, delete-orphan")

    # Memberships are project-scoped access records. No delete-orphan cascade:
    # removing a membership must be an explicit status change, not a side effect.
    memberships = relationship(
        "ProjectMembership",
        back_populates="project",
        cascade="save-update, merge",
        passive_deletes=True,
    )


class Document(Base):
    """Metadata and extracted content of uploaded compliance documents."""

    __tablename__ = "documents"
    __table_args__ = (
        # Enforce per-project document deduplication at the database level.
        # Prevents duplicate inserts even under concurrent uploads (race condition guard).
        UniqueConstraint("project_id", "file_hash", name="uq_document_project_hash"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(255), nullable=False)
    stored_path = Column(String(512), nullable=True)  # Safe stored filename or storage reference
    file_type = Column(String(16), nullable=False)  # PDF, DOCX, XLSX
    file_extension = Column(String(16), nullable=True)  # .pdf, .docx, .xlsx
    file_hash = Column(String(64), nullable=False, index=True)  # SHA-256
    file_size_bytes = Column(Integer, nullable=False)
    extraction_status = Column(String(32), nullable=False, default="SUCCESS")  # SUCCESS, EMPTY, FAILED, DUPLICATE
    raw_text = Column(Text, nullable=True)
    extracted_metadata = Column(Text, nullable=True)  # JSON-serialized metadata
    processing_error = Column(Text, nullable=True)  # Detailed error trace or failure reason if any
    uploaded_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    project = relationship("Project", back_populates="documents")
    control_mappings = relationship("ControlEvidenceLink", back_populates="document", cascade="all, delete-orphan")


class ISOControl(Base):
    """Structural baseline reference for ISO/IEC 27001:2022 clauses and Annex A controls.

    Contains non-copyrighted structural descriptors, identifiers, and public themes.
    """

    __tablename__ = "iso_controls"

    id = Column(String(32), primary_key=True)  # e.g., "A.5.1", "Clause.4.1"
    category = Column(String(32), nullable=False)  # "Clause" or "Annex A"
    theme = Column(String(64), nullable=False)  # "Organizational", "People", etc.
    title = Column(String(255), nullable=False)
    summary = Column(Text, nullable=True)
    guidance = Column(Text, nullable=True)
    standard_version = Column(String(32), nullable=False, default="ISO/IEC 27001:2022")
    is_active = Column(Boolean, nullable=False, default=True)

    assessments = relationship("GapAssessment", back_populates="control")
    soa_entries = relationship("StatementOfApplicabilityItem", back_populates="control")
    evidence_mappings = relationship("ControlEvidenceLink", back_populates="control", cascade="all, delete-orphan")


class ControlEvidenceLink(Base):
    """Many-to-many traceable mapping between ISO Controls and Document Evidence.

    Enforces:
    - Many-to-many relationship (one evidence can map to multiple controls; one control can have multiple evidences).
    - Provenance: stores source, reason, confidence_score, and audit status.
    - Separation: automated mapping does NOT equal compliance approval.
    - Human Review: tracks reviewer approval, rejection, or override.
    - Idempotency & deduplication: UniqueConstraint on (project_id, control_id, evidence_id).
    """

    __tablename__ = "control_evidence_links"
    __table_args__ = (
        UniqueConstraint("project_id", "control_id", "evidence_id", name="uq_control_evidence_link"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    control_id = Column(String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False)
    evidence_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)

    mapping_source = Column(String(64), nullable=False, default="AUTOMATED_RULE")  # AUTOMATED_RULE, AI_RECOMMENDED, MANUAL_AUDITOR
    mapping_reason = Column(Text, nullable=False)
    confidence_score = Column(Float, nullable=True)  # 0.0 to 1.0 if derived from deterministic scoring
    review_status = Column(String(32), nullable=False, default="PROPOSED")  # PROPOSED, ACCEPTED, REJECTED, MODIFIED

    # Human Review Audit Fields
    reviewed_by = Column(String(128), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    project = relationship("Project", back_populates="evidence_mappings")
    control = relationship("ISOControl", back_populates="evidence_mappings")
    document = relationship("Document", back_populates="control_mappings")


class GapAssessment(Base):
    """ISO 27001 gap assessment record with strict separation between AI draft and Human approved states."""

    __tablename__ = "gap_assessments"
    __table_args__ = (
        UniqueConstraint("project_id", "control_id", name="uq_project_control_gap_assessment"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    control_id = Column(String(32), ForeignKey("iso_controls.id"), nullable=False)

    # Lifecycle Review Status (e.g. AI Draft, Under Review, Human Approved, Human Rejected)
    review_status = Column(String(32), nullable=False, default="AI Draft")

    # AI Draft Assessment Fields
    ai_status = Column(String(32), nullable=True)  # Compliant, Partially Compliant, Non-Compliant, Insufficient Evidence, etc.
    ai_compliance_score = Column(Float, nullable=True)  # 0.0 to 1.0
    ai_evidence_found = Column(Text, nullable=True)
    ai_evidence_references = Column(Text, nullable=True)  # JSON-encoded array of cited Document IDs
    ai_identified_gaps = Column(Text, nullable=True)
    ai_missing_information = Column(Text, nullable=True)
    ai_remediation_plan = Column(Text, nullable=True)
    ai_confidence_score = Column(Float, nullable=True)  # Heuristic confidence score 0.0 to 1.0
    ai_reasoning = Column(Text, nullable=True)
    ai_limitations = Column(Text, nullable=True)
    ai_provider = Column(String(32), nullable=True)  # e.g. mock, ollama
    ai_model_name = Column(String(128), nullable=True)
    ai_model_version = Column(String(128), nullable=True)  # only if provider reports it
    ai_is_mock = Column(Boolean, nullable=True)
    ai_generated_at = Column(DateTime, nullable=True)
    ai_generation_status = Column(String(32), nullable=True)  # e.g. SUCCESS, FAILED
    ai_assessed_at = Column(DateTime, nullable=True)
    ai_request_id = Column(String(64), nullable=True)
    ai_duration_ms = Column(Integer, nullable=True)
    ai_schema_version = Column(String(64), nullable=True)

    # Human Auditor Overrides & Approval
    human_status = Column(String(32), nullable=True)
    human_compliance_score = Column(Float, nullable=True)
    human_notes = Column(Text, nullable=True)
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    project = relationship("Project", back_populates="gap_assessments")
    control = relationship("ISOControl", back_populates="assessments")


class RiskItem(Base):
    """Information security risk register item aligned with ISO/IEC 27005."""

    __tablename__ = "risk_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    risk_title = Column(String(255), nullable=False)
    asset_or_process = Column(String(255), nullable=False)
    threat = Column(Text, nullable=False)
    vulnerability = Column(Text, nullable=False)
    impacted_cia = Column(String(64), nullable=False)  # CIAProperty

    # Inherent Risk (1-5 scale)
    inherent_likelihood = Column(Integer, CheckConstraint("inherent_likelihood BETWEEN 1 AND 5"), nullable=False)
    inherent_impact = Column(Integer, CheckConstraint("inherent_impact BETWEEN 1 AND 5"), nullable=False)
    inherent_risk_score = Column(Integer, nullable=False)  # likelihood * impact
    inherent_risk_level = Column(String(32), nullable=False)

    # Treatment & Mitigations
    treatment_strategy = Column(String(32), nullable=False)  # Mitigate, Avoid, Transfer, Accept
    treatment_details = Column(Text, nullable=True)
    mapped_controls = Column(Text, nullable=True)  # JSON-encoded array of Annex A control IDs

    # Residual Risk (1-5 scale)
    residual_likelihood = Column(Integer, CheckConstraint("residual_likelihood BETWEEN 1 AND 5"), nullable=True)
    residual_impact = Column(Integer, CheckConstraint("residual_impact BETWEEN 1 AND 5"), nullable=True)
    residual_risk_score = Column(Integer, nullable=True)
    residual_risk_level = Column(String(32), nullable=True)

    # Governance
    risk_owner = Column(String(128), nullable=True)
    status = Column(String(32), nullable=False, default="Open")  # Open, In Progress, Pending Effectiveness Review, Treated, Accepted, Closed
    risk_source = Column(String(255), nullable=True)  # e.g. "GAP_ASSESSMENT:A.5.15", "MANUAL", "AUDIT"
    gap_assessment_id = Column(String(36), ForeignKey("gap_assessments.id", ondelete="SET NULL"), nullable=True)
    evidence_ids = Column(Text, nullable=True)  # JSON-encoded array of cited Document IDs
    treatment_assignee = Column(String(128), nullable=True)
    treatment_due_date = Column(DateTime, nullable=True)
    treatment_status = Column(String(32), nullable=True, default="PLANNED")  # PLANNED, IN_PROGRESS, COMPLETED, VERIFIED
    effectiveness_notes = Column(Text, nullable=True)
    effectiveness_verified_by = Column(String(128), nullable=True)
    effectiveness_verified_at = Column(DateTime, nullable=True)
    acceptance_justification = Column(Text, nullable=True)
    accepted_by = Column(String(128), nullable=True)
    accepted_at = Column(DateTime, nullable=True)
    review_due_date = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    project = relationship("Project", back_populates="risk_items")
    gap_assessment = relationship("GapAssessment", backref="derived_risks")


class StatementOfApplicabilityItem(Base):
    """Statement of Applicability (SoA) entry for ISO 27001:2022 Annex A controls."""

    __tablename__ = "soa_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    control_id = Column(String(32), ForeignKey("iso_controls.id"), nullable=False)
    is_applicable = Column(Boolean, nullable=False, default=True)
    justification = Column(Text, nullable=False)  # Required justification for inclusion or exclusion
    implementation_status = Column(String(64), nullable=False, default="Planned")
    responsible_role = Column(String(128), nullable=True)
    target_date = Column(String(32), nullable=True)
    auditor_verified = Column(Boolean, nullable=False, default=False)
    verified_by = Column(String(128), nullable=True)
    verified_at = Column(DateTime, nullable=True)

    project = relationship("Project", back_populates="soa_items")
    control = relationship("ISOControl", back_populates="soa_entries")


class AuditLog(Base):
    """Tamper-evident audit trail capturing compliance modifications and approvals."""

    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    action = Column(String(64), nullable=False)  # AuditAction enum
    entity_type = Column(String(64), nullable=False)  # Document, GapAssessment, RiskItem, SoA
    entity_id = Column(String(36), nullable=False)
    performed_by = Column(String(128), nullable=False)
    previous_state = Column(Text, nullable=True)  # JSON representation
    new_state = Column(Text, nullable=True)       # JSON representation
    comment = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False, index=True)

    project = relationship("Project", back_populates="audit_logs")


class AIRiskDraftRun(Base):
    """Auditable AI risk draft generation run (draft suggestions only, no RiskItem mutation).

    Stores safe provenance/metadata and structured draft outputs without raw prompts,
    document texts, secrets, or full provider responses.
    """

    __tablename__ = "ai_risk_draft_runs"
    __table_args__ = (
        Index("ix_ai_risk_draft_runs_project_created", "project_id", "created_at"),
        Index("ix_ai_risk_draft_runs_gap", "gap_assessment_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    gap_assessment_id = Column(String(36), ForeignKey("gap_assessments.id", ondelete="SET NULL"), nullable=True)

    actor_user_id = Column(String(128), nullable=False)
    ai_provider = Column(String(32), nullable=True)
    ai_model_name = Column(String(128), nullable=True)
    ai_model_version = Column(String(128), nullable=True)
    ai_is_mock = Column(Boolean, nullable=True)
    ai_generated_at = Column(DateTime, nullable=True)
    ai_generation_status = Column(String(32), nullable=False, default="FAILED")  # SUCCESS/FAILED
    ai_request_id = Column(String(64), nullable=True)
    ai_duration_ms = Column(Integer, nullable=True)
    ai_schema_version = Column(String(64), nullable=True)

    # Safe structured metadata only: gap/evidence references, context limits, draft payloads, error type.
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    project = relationship("Project", backref="ai_risk_draft_runs")
    gap_assessment = relationship("GapAssessment", backref="ai_risk_draft_runs")


class LocalUser(Base):
    """Local-first identity record for an ISMS operator.

    ``id`` is the stable identifier used by :class:`UserContext` and by audit
    records. ``username`` is stored normalized (lower-case, trimmed) by the
    service layer; the unique constraint below enforces uniqueness of that
    normalized value.

    Deletion rules:
    - Prefer deactivation (``is_active = False``, ``deactivated_at``) over DELETE.
    - ``project_memberships.user_id`` and ``auth_sessions.user_id`` cascade on
      user deletion (access records and transient sessions are meaningless
      without the user).
    - ``security_events.user_id`` is SET NULL on user deletion so security
      history is never destroyed.
    """

    __tablename__ = "local_users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_local_users_username"),
        CheckConstraint(
            "global_role IN ('ISMS_ANALYST', 'RISK_OWNER', 'ISMS_AUDITOR', 'ADMINISTRATOR')",
            name="ck_local_users_global_role",
        ),
        CheckConstraint(
            "auth_method IN ('LOCAL_PASSWORD', 'OIDC', 'LDAP')",
            name="ck_local_users_auth_method",
        ),
        CheckConstraint(
            "failed_login_count >= 0",
            name="ck_local_users_failed_login_count_non_negative",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    username = Column(String(64), nullable=False)
    display_name = Column(String(128), nullable=False)
    email = Column(String(255), nullable=True)

    global_role = Column(String(32), nullable=False)  # UserRole value
    auth_method = Column(String(32), nullable=False, default="LOCAL_PASSWORD")

    is_active = Column(Boolean, nullable=False, default=True, index=True)
    password_hash = Column(String(255), nullable=True)  # Argon2id; NULL for SSO-only users
    must_change_password = Column(Boolean, nullable=False, default=False)

    failed_login_count = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    last_login_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    deactivated_at = Column(DateTime, nullable=True)

    # Relationships
    memberships = relationship(
        "ProjectMembership",
        back_populates="user",
        foreign_keys="ProjectMembership.user_id",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    granted_memberships = relationship(
        "ProjectMembership",
        back_populates="added_by_user",
        foreign_keys="ProjectMembership.added_by",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    auth_sessions = relationship(
        "AuthSession",
        back_populates="user",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    security_events = relationship(
        "SecurityEvent",
        back_populates="user",
        cascade="save-update, merge",
        passive_deletes=True,
    )


class ProjectMembership(Base):
    """Association between a local user and a project.

    Membership controls project visibility only. It never grants permissions
    beyond the user's global :class:`UserRole`; ``membership_role`` is optional
    metadata reserved for a future permission-narrowing feature.

    Deletion rules:
    - ``user_id`` and ``project_id`` cascade when the user or project is deleted.
    - ``added_by`` is SET NULL when the granting user is deleted.
    """

    __tablename__ = "project_memberships"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "project_id",
            name="uq_project_memberships_user_project",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INVITED', 'SUSPENDED', 'REVOKED')",
            name="ck_project_memberships_status",
        ),
        Index("ix_project_memberships_user_status", "user_id", "status"),
        Index("ix_project_memberships_project_status", "project_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(
        String(36),
        ForeignKey("local_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )

    membership_role = Column(String(32), nullable=True)  # optional metadata only
    status = Column(String(16), nullable=False, default="ACTIVE")

    added_by = Column(
        String(36),
        ForeignKey("local_users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    user = relationship(
        "LocalUser",
        back_populates="memberships",
        foreign_keys=[user_id],
    )
    added_by_user = relationship(
        "LocalUser",
        back_populates="granted_memberships",
        foreign_keys=[added_by],
    )
    project = relationship("Project", back_populates="memberships")


class AuthSession(Base):
    """Server-side session record for an authenticated local user.

    Only the SHA-256 hash of the opaque bearer token is stored; the raw token is
    never persisted. Sessions are revocable and expire.

    Deletion rules:
    - ``user_id`` cascades when the user is deleted.
    """

    __tablename__ = "auth_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
        Index("ix_auth_sessions_user_id", "user_id"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(
        String(36),
        ForeignKey("local_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash = Column(String(64), nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    last_seen_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)

    user_agent = Column(String(512), nullable=True)
    ip_address = Column(String(64), nullable=True)

    user = relationship("LocalUser", back_populates="auth_sessions")


class SecurityEvent(Base):
    """Append-only security event, kept separate from project-scoped AuditLog.

    Authentication and membership events are not tied to a project, so they must
    not be written to ``audit_logs`` (whose ``project_id`` is non-null).

    Deletion rules:
    - ``user_id`` is SET NULL when the user is deleted; ``username`` and ``detail``
      are retained so the security history survives user removal.
    """

    __tablename__ = "security_events"
    __table_args__ = (
        Index("ix_security_events_created_at", "created_at"),
        Index("ix_security_events_event_type", "event_type"),
        Index("ix_security_events_user_id", "user_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    event_type = Column(String(64), nullable=False)  # SecurityEventType value

    user_id = Column(
        String(36),
        ForeignKey("local_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    username = Column(String(64), nullable=True)

    success = Column(Boolean, nullable=False, default=True)
    detail = Column(Text, nullable=True)  # JSON-serialized; must not contain secrets
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(512), nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    user = relationship("LocalUser", back_populates="security_events")
