"""SQLAlchemy 2.0 declarative database entities for ISO 27001 compliance management."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect as sa_inspect,
    text,
)
from sqlalchemy.orm import relationship

from iso_assistant.db.connection import Base


def generate_uuid() -> str:
    """Generates unique primary key identifier."""
    return str(uuid.uuid4())


class Project(Base):
    """Represents an organization or distinct compliance audit engagement."""

    __tablename__ = "projects"

    __table_args__ = (
        UniqueConstraint("name", "organization_name", name="uq_projects_name_org"),
    )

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

    # Information assets (TASK 7.6.1). No delete-orphan: assets are archived
    # (status DISPOSED / INACTIVE) rather than physically removed when they have
    # links, so history is never destroyed.
    assets = relationship(
        "InformationAsset",
        back_populates="project",
        cascade="save-update, merge",
        passive_deletes=True,
    )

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


class SoAVersion(Base):
    """Immutable approved Statement of Applicability version header.

    Draft versions are mutable through the service. Once approved, the version
    and its items are retained as history; changes require a new version.
    """

    __tablename__ = "soa_versions"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "version_number", name="uq_soa_versions_project_number"
        ),
        Index("ix_soa_versions_project_status", "project_id", "workflow_status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    supersedes_version_id = Column(
        String(36),
        ForeignKey("soa_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    version_number = Column(Integer, nullable=False)
    catalog_version = Column(String(32), nullable=False)
    workflow_status = Column(String(32), nullable=False, default="Draft")
    fingerprint = Column(String(64), nullable=False)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    submitted_by = Column(String(128), nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approval_rationale = Column(Text, nullable=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    project = relationship("Project")
    items = relationship(
        "SoAVersionItem",
        back_populates="version",
        cascade="all, delete-orphan",
    )


class SoAVersionItem(Base):
    """One control decision inside a versioned SoA."""

    __tablename__ = "soa_version_items"
    __table_args__ = (
        UniqueConstraint(
            "soa_version_id", "control_id", name="uq_soa_version_items_control"
        ),
        Index("ix_soa_version_items_project_control", "project_id", "control_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    soa_version_id = Column(
        String(36),
        ForeignKey("soa_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    control_id = Column(
        String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False
    )

    is_applicable = Column(Boolean, nullable=False, default=True)
    justification = Column(Text, nullable=False, default="")
    implementation_status = Column(String(64), nullable=False, default="Planned")
    responsible_role = Column(String(128), nullable=True)
    target_date = Column(String(32), nullable=True)

    risk_ids_json = Column(Text, nullable=False, default="[]")
    treatment_ids_json = Column(Text, nullable=False, default="[]")
    evidence_ids_json = Column(Text, nullable=False, default="[]")
    assessment_snapshot_id = Column(
        String(36),
        ForeignKey("assessment_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )

    review_status = Column(String(32), nullable=False, default="Draft")
    updated_by = Column(String(128), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    version = relationship("SoAVersion", back_populates="items")
    project = relationship("Project")
    control = relationship("ISOControl")


class ControlImplementation(Base):
    """Operational implementation state for an approved applicable control.

    Approved SoA versions are immutable, so ownership, plan and implementation
    progress live in this current operational row. It references the approved SoA
    version that authorized the control's applicability.
    """

    __tablename__ = "control_implementations"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "control_id", name="uq_control_implementations_control"
        ),
        Index(
            "ix_control_implementations_project_status",
            "project_id",
            "implementation_status",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    control_id = Column(
        String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False
    )
    soa_version_id = Column(
        String(36),
        ForeignKey("soa_versions.id", ondelete="SET NULL"),
        nullable=True,
    )

    owner_user_id = Column(
        String(36),
        ForeignKey("local_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assignment_rationale = Column(Text, nullable=False, default="")
    assigned_at = Column(DateTime, nullable=True)
    start_date = Column(DateTime, nullable=True)
    target_date = Column(DateTime, nullable=True)
    last_reviewed_at = Column(DateTime, nullable=True)
    next_review_at = Column(DateTime, nullable=True)

    implementation_status = Column(String(32), nullable=False, default="Not Started")
    implementation_rationale = Column(Text, nullable=False, default="")
    evidence_ids_json = Column(Text, nullable=False, default="[]")
    blocked_reason = Column(Text, nullable=True)

    updated_by = Column(String(128), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    project = relationship("Project")
    control = relationship("ISOControl")
    owner = relationship("LocalUser", foreign_keys=[owner_user_id])


class ControlEffectivenessReview(Base):
    """Immutable effectiveness review for an implemented control."""

    __tablename__ = "control_effectiveness_reviews"
    __table_args__ = (
        Index(
            "ix_control_effectiveness_project_control",
            "project_id",
            "control_id",
        ),
        Index(
            "ix_control_effectiveness_result",
            "project_id",
            "result",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    control_id = Column(
        String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False
    )
    implementation_id = Column(
        String(36),
        ForeignKey("control_implementations.id", ondelete="CASCADE"),
        nullable=False,
    )
    soa_version_id = Column(
        String(36),
        ForeignKey("soa_versions.id", ondelete="SET NULL"),
        nullable=True,
    )

    review_period_start = Column(DateTime, nullable=False)
    review_period_end = Column(DateTime, nullable=False)
    reviewed_at = Column(DateTime, nullable=False)
    reviewer_id = Column(String(128), nullable=False)
    evidence_ids_json = Column(Text, nullable=False, default="[]")
    result = Column(String(32), nullable=False)
    rationale = Column(Text, nullable=False)
    deficiencies = Column(Text, nullable=False, default="")
    follow_up_required = Column(Boolean, nullable=False, default=False)
    next_review_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    project = relationship("Project")
    control = relationship("ISOControl")
    implementation = relationship("ControlImplementation")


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


class SemanticAnalysisRun(Base):
    """Persisted result of a semantic analysis run (TASK 6.2.1).

    Stores safe provenance and the validated, structured analysis result as
    JSON. It never stores API keys, secrets, raw prompts, or raw provider
    response bodies. Project isolation is enforced by the ``project_id`` foreign
    key; the run is linked to its source document and (optionally) the workflow
    run that produced it.

    Deletion rules:
    - Rows are project-scoped and cascade on project deletion, matching the
      lifecycle of the compliance data they describe.
    - ``document_id`` is SET NULL if the source document is removed, so the
      analysis history survives document deletion.
    """

    __tablename__ = "semantic_analysis_runs"
    __table_args__ = (
        Index(
            "ix_semantic_analysis_runs_project_created",
            "project_id",
            "created_at",
        ),
        Index("ix_semantic_analysis_runs_document", "document_id"),
        UniqueConstraint(
            "project_id", "analysis_id", name="uq_semantic_analysis_runs_project_analysis"
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    analysis_id = Column(String(36), nullable=False)
    project_id = Column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    workflow_run_id = Column(
        String(36),
        ForeignKey("workflow_runs.run_id", ondelete="SET NULL"),
        nullable=True,
    )

    provider = Column(String(32), nullable=False)
    model = Column(String(128), nullable=False)
    profile_id = Column(String(64), nullable=False)
    profile_version = Column(String(32), nullable=False)
    standard_edition = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)

    # Validated structured result (JSON). Never the raw LLM response.
    result_json = Column(Text, nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    project = relationship("Project", backref="semantic_analysis_runs")


class Finding(Base):
    """A persistable ISO 27001 finding derived from a semantic analysis (TASK 6.2.2).

    A finding is a first-class, reviewable domain object. It is always linked to
    its source document and project, keeps the originating ``analysis_id`` for
    idempotency, and carries a lifecycle ``status`` that is only advanced by
    authorized human review (never by the LLM).

    ``category`` mirrors :class:`iso_assistant.analysis.contracts.FindingCategory`.
    ``severity`` is intentionally nullable: it is only populated by explicit,
    justified rules, never auto-assigned from a potential gap.

    Deletion rules:
    - Project-scoped; cascades on project deletion.
    - ``document_id`` is SET NULL on document deletion so findings survive.
    - Evidence rows cascade on finding deletion.
    """

    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_findings_project_status", "project_id", "status"),
        Index("ix_findings_document", "document_id"),
        UniqueConstraint(
            "analysis_id", "finding_key", name="uq_findings_analysis_key"
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    analysis_id = Column(String(36), nullable=False)
    workflow_run_id = Column(
        String(36),
        ForeignKey("workflow_runs.run_id", ondelete="SET NULL"),
        nullable=True,
    )

    # Stable per-analysis finding key (the SemanticFinding.finding_id).
    finding_key = Column(String(64), nullable=False)
    category = Column(String(32), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    justification = Column(Text, nullable=False)
    severity = Column(String(32), nullable=True)
    confidence = Column(Float, nullable=True)
    status = Column(String(32), nullable=False, default="NEW")
    requirement_refs = Column(Text, nullable=False, default="[]")
    standard_edition = Column(String(64), nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False
    )

    project = relationship("Project", backref="findings")
    evidence = relationship(
        "Evidence", backref="finding", cascade="all, delete-orphan"
    )


class Evidence(Base):
    """A traceable evidence reference for a finding (TASK 6.2.2).

    Evidence is always tied to a concrete source document and finding. The quote
    is validated against the source chunk text before persistence, and offsets are
    stored as absolute document offsets (not chunk-local). ``page_number`` and
    ``section`` are stored only when genuinely available; otherwise they are NULL
    (never fabricated).
    """

    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_finding", "finding_id"),
        Index("ix_evidence_project_document", "project_id", "document_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    finding_id = Column(
        String(36), ForeignKey("findings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )

    chunk_index = Column(Integer, nullable=False)
    chunk_id = Column(String(64), nullable=False)
    source_quote = Column(Text, nullable=False)
    start_offset = Column(Integer, nullable=False)
    end_offset = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=True)
    section = Column(String(255), nullable=True)
    reference_metadata = Column(Text, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    source_locations = relationship(
        "EvidenceSourceLocation", backref="evidence", cascade="all, delete-orphan"
    )


class EvidenceSourceLocation(Base):
    """Provenance of an evidence quote within the original document (TASK 6.2.4).

    One evidence may have several source locations (e.g. a quote spanning a page
    boundary). Only coordinates the extractor could determine reliably are set;
    unknown coordinates stay NULL. ``prepared_*`` offsets are relative to the
    normalized prepared text; ``raw_*`` to the extractor's raw text.
    """

    __tablename__ = "evidence_source_locations"
    __table_args__ = (
        Index("ix_evidence_source_locations_evidence", "evidence_id"),
        Index("ix_evidence_source_locations_document", "document_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    evidence_id = Column(
        String(36), ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )

    segment_index = Column(Integer, nullable=False)
    element_type = Column(String(32), nullable=False)
    page_number = Column(Integer, nullable=True)
    paragraph_index = Column(Integer, nullable=True)
    sheet_name = Column(String(255), nullable=True)
    cell_address = Column(String(32), nullable=True)
    table_index = Column(Integer, nullable=True)
    row_index = Column(Integer, nullable=True)
    column_index = Column(Integer, nullable=True)

    raw_start = Column(Integer, nullable=False)
    raw_end = Column(Integer, nullable=False)
    prepared_start = Column(Integer, nullable=True)
    prepared_end = Column(Integer, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class AssessmentReport(Base):
    """An immutable, versioned ISO 27001 assessment report (TASK 6.2.5).

    The report is a read model over persisted findings/evidence/analyses and the
    human review Audit Log. ``snapshot_json`` is the validated, versioned report
    content; it is never rewritten. A new version is a new row that references
    its predecessor through ``supersedes_report_id``.

    Deletion rules:
    - Project-scoped; cascades on project deletion.
    - Source findings/evidence/analyses are referenced by identifier in the
      snapshot, so deleting a source document does not rewrite the snapshot.
    """

    __tablename__ = "assessment_reports"
    __table_args__ = (
        Index("ix_assessment_reports_project_created", "project_id", "created_at"),
        Index("ix_assessment_reports_project_type", "project_id", "report_type"),
        Index("ix_assessment_reports_supersedes", "supersedes_report_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supersedes_report_id = Column(
        String(36),
        ForeignKey("assessment_reports.id", ondelete="SET NULL"),
        nullable=True,
    )

    title = Column(String(255), nullable=False)
    report_type = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False, default="FINAL")
    version = Column(Integer, nullable=False, default=1)
    author_user_id = Column(String(128), nullable=False)

    standard_edition = Column(String(64), nullable=False)
    profile_id = Column(String(64), nullable=False)
    profile_version = Column(String(32), nullable=False)

    # Scope identifiers (JSON arrays) for reproducibility and traceability.
    analysis_ids_json = Column(Text, nullable=False, default="[]")
    document_ids_json = Column(Text, nullable=False, default="[]")

    # Validated, versioned snapshot content. Never the raw LLM output.
    snapshot_json = Column(Text, nullable=False)
    snapshot_version = Column(String(32), nullable=False)
    content_fingerprint = Column(String(64), nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    project = relationship("Project", backref="assessment_reports")


class AssessmentReportExport(Base):
    """A stored export artifact of a specific assessment report version (TASK 6.2.6).

    The artifact is bound to the report version and the snapshot fingerprint it
    was rendered from. ``storage_path`` is an internal server-side reference and
    is never exposed through the UI. The file is immutable: a new report version
    produces a new export, never an overwrite.
    """

    __tablename__ = "assessment_report_exports"
    __table_args__ = (
        Index("ix_assessment_report_exports_project", "project_id"),
        Index("ix_assessment_report_exports_report", "report_id", "report_version"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_id = Column(
        String(36),
        ForeignKey("assessment_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_version = Column(Integer, nullable=False)

    format = Column(String(16), nullable=False)
    filename = Column(String(255), nullable=False)
    storage_path = Column(String(512), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    mime_type = Column(String(128), nullable=False)
    sha256 = Column(String(64), nullable=False)
    snapshot_fingerprint = Column(String(64), nullable=False)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    project = relationship("Project", backref="assessment_report_exports")
    report = relationship("AssessmentReport", backref="exports")


class RiskAppetiteProfile(Base):
    """Governed risk appetite profile version (TASK 7.5.3)."""

    __tablename__ = "risk_appetite_profiles"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "profile_key", "version", name="uq_risk_appetite_profile_version"
        ),
        Index("ix_risk_appetite_profiles_project_status", "project_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    profile_key = Column(String(64), nullable=False)
    version = Column(String(32), nullable=False)
    name = Column(String(255), nullable=False)
    scope = Column(Text, nullable=False, default="")
    description = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="DRAFT")
    author_id = Column(String(128), nullable=False)
    approver_id = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    effective_from = Column(DateTime, nullable=True)
    supersedes_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False
    )


class RiskAcceptanceCriterion(Base):
    """Governed acceptance criterion version linked to an appetite profile (7.5.3)."""

    __tablename__ = "risk_acceptance_criteria"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "criterion_key", "version", name="uq_risk_acceptance_criterion_version"
        ),
        Index("ix_risk_acceptance_criteria_profile", "appetite_profile_id"),
        Index("ix_risk_acceptance_criteria_project_status", "project_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    appetite_profile_id = Column(
        String(36),
        ForeignKey("risk_appetite_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    criterion_key = Column(String(64), nullable=False)
    version = Column(String(32), nullable=False)
    meaning = Column(Text, nullable=False, default="")
    applicability = Column(Text, nullable=False, default="")
    rule_type = Column(String(32), nullable=False, default="QUALITATIVE")
    rule_value = Column(Text, nullable=False, default="")
    basis = Column(Text, nullable=False, default="")
    source = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="DRAFT")
    author_id = Column(String(128), nullable=False)
    approver_id = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    effective_from = Column(DateTime, nullable=True)
    supersedes_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False
    )


class RiskScoringMethodologyVersion(Base):
    """Governed scoring methodology version (TASK 7.5.3)."""

    __tablename__ = "risk_scoring_methodology_versions"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "methodology_id", "version", name="uq_risk_scoring_methodology_version"
        ),
        Index("ix_risk_scoring_methodology_project_status", "project_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    methodology_id = Column(String(64), nullable=False)
    version = Column(String(32), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    likelihood_scale_json = Column(Text, nullable=False, default="{}")
    impact_scale_json = Column(Text, nullable=False, default="{}")
    thresholds_json = Column(Text, nullable=False, default="[]")
    calculation_rule = Column(Text, nullable=False, default="likelihood * impact")
    algorithm_version = Column(String(32), nullable=False, default="1.0")
    scope = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="DRAFT")
    is_active = Column(Boolean, nullable=False, default=False)
    author_id = Column(String(128), nullable=False)
    approver_id = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    effective_from = Column(DateTime, nullable=True)
    supersedes_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False
    )


class Risk(Base):
    """A project risk assessment, independent from any single Finding (TASK 6.3.1).

    A Finding is a detected statement; a Risk is a user-created assessment with a
    versioned methodology, likelihood/impact and a treatment lifecycle. The
    source finding ids are stored as a JSON array for traceability; the findings
    themselves remain the source of truth and are never copied wholesale.
    """

    __tablename__ = "risks"
    __table_args__ = (
        Index("ix_risks_project_status", "project_id", "treatment_status"),
        Index("ix_risks_project_level", "project_id", "inherent_risk_level"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )

    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    risk_category = Column(String(64), nullable=False, default="")
    source_finding_ids_json = Column(Text, nullable=False, default="[]")
    affected_assets_json = Column(Text, nullable=False, default="[]")
    threat_description = Column(Text, nullable=False, default="")
    vulnerability_description = Column(Text, nullable=False, default="")
    potential_consequences = Column(Text, nullable=False, default="")

    assessment_methodology_id = Column(String(64), nullable=False)
    assessment_methodology_version = Column(String(32), nullable=False)
    appetite_profile_id = Column(String(64), nullable=True)
    appetite_profile_version = Column(String(32), nullable=True)
    likelihood = Column(Integer, nullable=True)
    impact = Column(Integer, nullable=True)
    inherent_risk_level = Column(String(32), nullable=True)

    current_likelihood = Column(Integer, nullable=True)
    current_impact = Column(Integer, nullable=True)
    current_risk_level = Column(String(32), nullable=True)
    residual_likelihood = Column(Integer, nullable=True)
    residual_impact = Column(Integer, nullable=True)
    residual_risk_level = Column(String(32), nullable=True)
    residual_assessed_at = Column(DateTime, nullable=True)
    residual_justification = Column(Text, nullable=False, default="")
    residual_action_ids_json = Column(Text, nullable=False, default="[]")

    review_frequency = Column(String(32), nullable=False, default="QUARTERLY")
    review_interval_days = Column(Integer, nullable=True)
    next_review_at = Column(DateTime, nullable=True)
    last_review_at = Column(DateTime, nullable=True)
    review_owner_id = Column(String(128), nullable=True)
    review_required = Column(Boolean, nullable=False, default=False)
    review_reason = Column(Text, nullable=False, default="")

    treatment_status = Column(String(32), nullable=False, default="DRAFT")
    risk_owner_id = Column(String(128), nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False
    )

    project = relationship("Project", backref="risks")
    treatments = relationship(
        "RiskTreatment", backref="risk", cascade="all, delete-orphan"
    )
    reviews = relationship("RiskReview", backref="risk", cascade="all, delete-orphan")
    treatment_actions = relationship(
        "RiskTreatmentAction", backref="risk", cascade="all, delete-orphan"
    )
    review_records = relationship(
        "RiskReviewRecord", backref="risk", cascade="all, delete-orphan"
    )
    treatment_effectiveness_reviews = relationship(
        "RiskTreatmentEffectivenessReview",
        backref="risk",
        cascade="all, delete-orphan",
    )
    residual_assessments = relationship(
        "RiskResidualAssessment", backref="risk", cascade="all, delete-orphan"
    )
    acceptance_decisions = relationship(
        "RiskAcceptanceDecision", backref="risk", cascade="all, delete-orphan"
    )
    reassessment_triggers = relationship(
        "RiskReassessmentTrigger", backref="risk", cascade="all, delete-orphan"
    )
    notifications = relationship(
        "RiskNotification", backref="risk", cascade="all, delete-orphan"
    )
    escalations = relationship(
        "RiskEscalation", backref="risk", cascade="all, delete-orphan"
    )


class RiskTreatment(Base):
    """A treatment plan for a risk (TASK 6.3.1)."""

    __tablename__ = "risk_treatments"
    __table_args__ = (Index("ix_risk_treatments_risk", "risk_id"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    treatment_option = Column(String(32), nullable=False)
    treatment_plan = Column(Text, nullable=False, default="")
    responsible_user_id = Column(String(128), nullable=True)
    due_date = Column(DateTime, nullable=True)
    implementation_status = Column(String(32), nullable=False, default="PLANNED")
    expected_residual_likelihood = Column(Integer, nullable=True)
    expected_residual_impact = Column(Integer, nullable=True)
    residual_risk_level = Column(String(32), nullable=True)
    blocked_reason = Column(Text, nullable=False, default="")
    status_reason = Column(Text, nullable=False, default="")
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False
    )


class RiskTreatmentEffectivenessReview(Base):
    """Immutable assessment of whether a risk treatment actually works (7.5.1)."""

    __tablename__ = "risk_treatment_effectiveness_reviews"
    __table_args__ = (
        Index(
            "ix_risk_treatment_effectiveness_project",
            "project_id",
            "reviewed_at",
        ),
        Index(
            "ix_risk_treatment_effectiveness_treatment",
            "treatment_id",
            "reviewed_at",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    treatment_id = Column(
        String(36),
        ForeignKey("risk_treatments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    result = Column(String(32), nullable=False)
    rationale = Column(Text, nullable=False, default="")
    evidence_ids_json = Column(Text, nullable=False, default="[]")
    reviewer_id = Column(String(128), nullable=False)
    reviewed_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    next_review_at = Column(DateTime, nullable=True)
    follow_up_required = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class RiskResidualAssessment(Base):
    """Immutable residual risk reassessment after treatment (7.5.1)."""

    __tablename__ = "risk_residual_assessments"
    __table_args__ = (
        Index(
            "ix_risk_residual_assessments_project_date",
            "project_id",
            "assessed_at",
        ),
        Index("ix_risk_residual_assessments_risk", "risk_id", "assessed_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    inherent_likelihood = Column(Integer, nullable=True)
    inherent_impact = Column(Integer, nullable=True)
    inherent_risk_level = Column(String(32), nullable=True)
    current_likelihood = Column(Integer, nullable=True)
    current_impact = Column(Integer, nullable=True)
    current_risk_level = Column(String(32), nullable=True)
    residual_likelihood = Column(Integer, nullable=False)
    residual_impact = Column(Integer, nullable=False)
    residual_risk_level = Column(String(32), nullable=False)
    methodology_id = Column(String(64), nullable=False)
    methodology_version = Column(String(32), nullable=False)
    treatment_ids_json = Column(Text, nullable=False, default="[]")
    effectiveness_review_ids_json = Column(Text, nullable=False, default="[]")
    evidence_ids_json = Column(Text, nullable=False, default="[]")
    confidence = Column(String(32), nullable=False)
    rationale = Column(Text, nullable=False, default="")
    assessed_by = Column(String(128), nullable=False)
    assessed_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class RiskAcceptanceDecision(Base):
    """Immutable risk acceptance workflow decision (7.5.1)."""

    __tablename__ = "risk_acceptance_decisions"
    __table_args__ = (
        Index(
            "ix_risk_acceptance_decisions_project_status",
            "project_id",
            "status",
        ),
        Index("ix_risk_acceptance_decisions_risk", "risk_id", "submitted_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    residual_assessment_id = Column(
        String(36),
        ForeignKey("risk_residual_assessments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status = Column(String(32), nullable=False, default="PENDING")
    acceptance_criterion = Column(Text, nullable=False, default="")
    residual_likelihood = Column(Integer, nullable=True)
    residual_impact = Column(Integer, nullable=True)
    residual_risk_level = Column(String(32), nullable=True)
    residual_acceptable = Column(Boolean, nullable=False, default=False)
    methodology_id = Column(String(64), nullable=True)
    methodology_version = Column(String(32), nullable=True)
    appetite_profile_id = Column(String(64), nullable=True)
    appetite_profile_version = Column(String(32), nullable=True)
    acceptance_criterion_id = Column(String(36), nullable=True)
    acceptance_criterion_version = Column(String(32), nullable=True)
    criterion_status = Column(String(32), nullable=False, default="NOT_AVAILABLE")
    criterion_result = Column(String(32), nullable=False, default="NOT_EVALUATED")
    criterion_rule = Column(Text, nullable=False, default="")
    rationale = Column(Text, nullable=False, default="")
    evidence_ids_json = Column(Text, nullable=False, default="[]")
    treatment_ids_json = Column(Text, nullable=False, default="[]")
    submitted_by = Column(String(128), nullable=False)
    submitted_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    decided_by = Column(String(128), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    valid_until = Column(DateTime, nullable=True)
    review_required = Column(Boolean, nullable=False, default=False)
    review_reason = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class RiskReview(Base):
    """A human review/decision on a risk (TASK 6.3.1)."""

    __tablename__ = "risk_reviews"
    __table_args__ = (Index("ix_risk_reviews_risk", "risk_id"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id = Column(String(128), nullable=False)
    previous_state = Column(String(32), nullable=False)
    new_state = Column(String(32), nullable=False)
    decision = Column(String(64), nullable=False)
    comment = Column(Text, nullable=False, default="")
    review_type = Column(String(32), nullable=False, default="PERIODIC")
    status = Column(String(32), nullable=False, default="COMPLETED")
    owner_id = Column(String(128), nullable=True)
    due_at = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    reason = Column(Text, nullable=False, default="")
    source_event_type = Column(String(64), nullable=False, default="")
    source_event_id = Column(String(36), nullable=True)
    reviewed_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class RiskReassessmentTrigger(Base):
    """Immutable reassessment trigger event (TASK 7.5.2)."""

    __tablename__ = "risk_reassessment_triggers"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "dedupe_key",
            name="uq_risk_reassessment_trigger_dedupe",
        ),
        Index(
            "ix_risk_reassessment_triggers_project_status",
            "project_id",
            "status",
        ),
        Index("ix_risk_reassessment_triggers_risk", "risk_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type = Column(String(64), nullable=False)
    source_type = Column(String(64), nullable=False, default="")
    source_id = Column(String(64), nullable=False, default="")
    reason = Column(Text, nullable=False, default="")
    required_action = Column(String(64), nullable=False, default="REASSESS")
    old_version = Column(Text, nullable=False, default="")
    new_version = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="OPEN")
    dedupe_key = Column(String(255), nullable=False)
    created_by = Column(String(128), nullable=False, default="system")
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(128), nullable=True)
    resolution = Column(Text, nullable=False, default="")


class RiskTreatmentAction(Base):
    """A concrete treatment action for a risk (TASK 6.3.2)."""

    __tablename__ = "risk_treatment_actions"
    __table_args__ = (
        Index("ix_risk_treatment_actions_project_status", "project_id", "status"),
        Index("ix_risk_treatment_actions_risk_due", "risk_id", "due_date"),
        CheckConstraint(
            "progress_percent BETWEEN 0 AND 100", name="ck_risk_action_progress"
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    action_type = Column(String(32), nullable=False)
    expected_result = Column(Text, nullable=False, default="")
    responsible_user_id = Column(String(128), nullable=True)
    planned_start_at = Column(DateTime, nullable=True)
    due_date = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    priority = Column(String(16), nullable=False, default="MEDIUM")
    status = Column(String(32), nullable=False, default="PLANNED")
    progress_percent = Column(Integer, nullable=False, default=0)
    comment = Column(Text, nullable=False, default="")
    blocked_reason = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False
    )


class RiskReviewRecord(Base):
    """An immutable periodic/event-driven risk review record (TASK 6.3.2)."""

    __tablename__ = "risk_review_records"
    __table_args__ = (
        Index("ix_risk_review_records_project_date", "project_id", "review_date"),
        Index("ix_risk_review_records_risk_date", "risk_id", "review_date"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id = Column(String(128), nullable=False)
    review_date = Column(DateTime, nullable=False)
    review_type = Column(String(32), nullable=False)
    review_reason = Column(Text, nullable=False, default="")
    previous_likelihood = Column(Integer, nullable=True)
    previous_impact = Column(Integer, nullable=True)
    previous_risk_level = Column(String(32), nullable=True)
    new_likelihood = Column(Integer, nullable=True)
    new_impact = Column(Integer, nullable=True)
    new_risk_level = Column(String(32), nullable=True)
    previous_treatment_strategy = Column(String(32), nullable=True)
    new_treatment_strategy = Column(String(32), nullable=True)
    actions_result = Column(Text, nullable=False, default="")
    comment = Column(Text, nullable=False, default="")
    decision = Column(String(64), nullable=False, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class RiskNotification(Base):
    """Internal risk notification; no external delivery (TASK 6.3.2)."""

    __tablename__ = "risk_notifications"
    __table_args__ = (
        Index("ix_risk_notifications_project_status", "project_id", "status"),
        Index("ix_risk_notifications_risk", "risk_id"),
        UniqueConstraint(
            "project_id", "dedupe_key", name="uq_risk_notifications_dedupe"
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    treatment_action_id = Column(
        String(36),
        ForeignKey("risk_treatment_actions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    recipient_id = Column(String(128), nullable=False)
    notification_type = Column(String(48), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default="UNREAD")
    dedupe_key = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    read_at = Column(DateTime, nullable=True)


class RiskEscalation(Base):
    """Internal escalation for overdue/blocked treatments or reviews (TASK 6.3.2)."""

    __tablename__ = "risk_escalations"
    __table_args__ = (
        Index("ix_risk_escalations_project_status", "project_id", "status"),
        Index("ix_risk_escalations_risk", "risk_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id = Column(
        String(36), ForeignKey("risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    treatment_action_id = Column(
        String(36),
        ForeignKey("risk_treatment_actions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    review_record_id = Column(
        String(36),
        ForeignKey("risk_review_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reason = Column(Text, nullable=False)
    recipient_id = Column(String(128), nullable=False)
    comment = Column(Text, nullable=False, default="")
    status = Column(String(16), nullable=False, default="OPEN")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(128), nullable=True)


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


class WorkflowRun(Base):
    """Durable record of a single workflow execution.

    Persisted by the database-backed
    :class:`~iso_assistant.services.workflow_persistence_observer.DatabasePersistenceObserver`
    through the Automation Core lifecycle callbacks. Contains no task payloads
    other than the primary identifiers; node-level outputs live on
    :class:`WorkflowNodeRun` and are subject to an explicit serialization policy.

    Deletion rules:
    - Rows are project-scoped and cascade on project deletion, matching the
      lifecycle of the compliance data they describe.
    """

    __tablename__ = "workflow_runs"
    __table_args__ = (
        Index("ix_workflow_runs_project_created", "project_id", "created_at"),
        Index("ix_workflow_runs_status", "status"),
        Index("ix_workflow_runs_correlation", "correlation_id"),
        Index("ix_workflow_runs_recovery", "recovery_state"),
    )

    run_id = Column(String(36), primary_key=True)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id = Column(String(128), nullable=False)
    workflow_id = Column(String(128), nullable=False)
    workflow_version = Column(String(32), nullable=False)

    status = Column(String(32), nullable=False)  # WorkflowRunStatus value
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)

    error_type = Column(String(128), nullable=True)
    error_message = Column(Text, nullable=True)

    correlation_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    # --- Recovery / activity tracking (TASK 6.1.14) ------------------------
    # ``owner_id`` identifies the process/execution that owns the run.
    # ``heartbeat_at`` is the last confirmed activity; ``lease_expires_at`` bounds
    # how long the owner may stay silent before the run is considered possibly
    # interrupted. ``recovery_state`` is a persistence-level classification
    # (none/active/interrupted/unknown) that never rewrites the core ``status``.
    owner_id = Column(String(36), nullable=True)
    heartbeat_at = Column(DateTime, nullable=True)
    lease_expires_at = Column(DateTime, nullable=True)
    recovery_state = Column(String(32), nullable=False, default="none")
    recovery_attempted_at = Column(DateTime, nullable=True)

    project = relationship("Project", backref="workflow_runs")
    nodes = relationship(
        "WorkflowNodeRun",
        back_populates="workflow_run",
        cascade="all, delete-orphan",
        order_by="WorkflowNodeRun.created_at",
    )


class WorkflowNodeRun(Base):
    """Durable record of a single node execution within a :class:`WorkflowRun`.

    One row per ``(workflow_run_id, node_id)``; the unique constraint makes
    lifecycle updates idempotent. ``task_run_id`` is only populated for nodes
    that actually started (execution stage); resolution-stage failures leave it
    ``NULL`` rather than fabricating an identifier.
    """

    __tablename__ = "workflow_node_runs"
    __table_args__ = (
        UniqueConstraint("workflow_run_id", "node_id", name="uq_workflow_node_run"),
        Index("ix_workflow_node_runs_run", "workflow_run_id"),
        Index("ix_workflow_node_runs_task_run", "task_run_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    workflow_run_id = Column(
        String(36),
        ForeignKey("workflow_runs.run_id", ondelete="CASCADE"),
        nullable=False,
    )

    node_id = Column(String(128), nullable=False)
    task_type = Column(String(128), nullable=False)
    task_version = Column(String(32), nullable=False)
    task_run_id = Column(String(36), nullable=True)

    status = Column(String(32), nullable=False)  # NodeRunStatus value
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)

    error_type = Column(String(128), nullable=True)
    error_message = Column(Text, nullable=True)

    # Safe, size-bounded serialized output. ``output_truncated`` is True when the
    # output was deliberately NOT stored (serialization failure or size limit) so
    # a stored result is never silently partial.
    output_json = Column(Text, nullable=True)
    output_truncated = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

    workflow_run = relationship("WorkflowRun", back_populates="nodes")


class DocumentClassification(Base):
    """Validated document classification (Milestone 7.1.2).

    One current classification per document. Reprocessing updates the row
    instead of creating duplicates. ``category`` is always validated against the
    application taxonomy; arbitrary model output is never trusted. A
    classification is a recommendation until ``review_status`` is ACCEPTED by an
    authorized reviewer.
    """

    __tablename__ = "document_classifications"
    __table_args__ = (
        UniqueConstraint("document_id", name="uq_document_classification_document"),
        Index("ix_document_classifications_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )

    category = Column(String(64), nullable=False)
    secondary_categories = Column(Text, nullable=False, default="[]")
    confidence = Column(Float, nullable=True)
    method = Column(String(32), nullable=False, default="RULE")
    explanation = Column(Text, nullable=True)

    status = Column(String(32), nullable=False, default="PENDING")
    review_status = Column(String(32), nullable=False, default="PROPOSED")

    provider = Column(String(32), nullable=True)
    model = Column(String(128), nullable=True)
    classifier_version = Column(String(32), nullable=False, default="1.0")

    reviewed_by = Column(String(128), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class DocumentSection(Base):
    """Logical section detected in a document (Milestone 7.1.2).

    ``section_key`` is stable for unchanged content and segmentation version.
    ``page_number`` is only set when the extractor actually provided it; it is
    never fabricated. ``parent_key`` references another section key in the same
    document (no self-referential FK, to keep ordering simple).
    """

    __tablename__ = "document_sections"
    __table_args__ = (
        UniqueConstraint("document_id", "section_key", name="uq_document_section_key"),
        Index("ix_document_sections_document_order", "document_id", "order_index"),
        Index("ix_document_sections_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )

    section_key = Column(String(64), nullable=False)
    title = Column(String(255), nullable=True)
    level = Column(Integer, nullable=False, default=0)
    parent_key = Column(String(64), nullable=True)
    order_index = Column(Integer, nullable=False, default=0)

    start_offset = Column(Integer, nullable=False)
    end_offset = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=True)
    extraction_version = Column(String(32), nullable=False, default="1.0")

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class DocumentPassage(Base):
    """A traceable, section-aware passage of a document (Milestone 7.1.2).

    Passages are derived from the stored ``Document.raw_text``; offsets are
    absolute character offsets into that text. ``content_hash`` binds the passage
    to its exact text. ``passage_key`` is stable for unchanged content and
    segmentation version, so reprocessing does not create uncontrolled
    duplicates.
    """

    __tablename__ = "document_passages"
    __table_args__ = (
        UniqueConstraint("document_id", "passage_key", name="uq_document_passage_key"),
        Index("ix_document_passages_document_order", "document_id", "order_index"),
        Index("ix_document_passages_project_order", "project_id", "order_index"),
        Index("ix_document_passages_section", "section_key"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    section_key = Column(String(64), nullable=True)

    passage_key = Column(String(64), nullable=False)
    text = Column(Text, nullable=False)
    order_index = Column(Integer, nullable=False, default=0)

    start_offset = Column(Integer, nullable=False)
    end_offset = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=True)
    content_hash = Column(String(64), nullable=False)
    segmentation_version = Column(String(32), nullable=False, default="1.0")

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class PassageEvidence(Base):
    """Passage-backed evidence with immutable source provenance (Milestone 7.2.1).

    This is the passage-level extension of the existing evidence model. The
    original finding-scoped :class:`Evidence` table is intentionally unchanged;
    passage evidence does not require a finding and therefore lives in its own
    table rather than forcing a destructive change to ``evidence.finding_id``.

    The source snapshot (``passage_key``, ``source_quote``, offsets and
    ``content_hash``) is immutable. ``passage_id`` is a convenience link that is
    set to NULL if the derived passage is replaced; the snapshot remains and the
    evidence is reported as stale/missing rather than silently re-pointed.
    """

    __tablename__ = "passage_evidence"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "passage_key",
            "content_hash",
            "origin",
            name="uq_passage_evidence_identity",
        ),
        Index("ix_passage_evidence_project_status", "project_id", "status"),
        Index("ix_passage_evidence_document", "document_id"),
        Index("ix_passage_evidence_passage", "passage_id"),
        Index("ix_passage_evidence_review", "project_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    passage_id = Column(
        String(36),
        ForeignKey("document_passages.id", ondelete="SET NULL"),
        nullable=True,
    )
    finding_id = Column(
        String(36),
        ForeignKey("findings.id", ondelete="SET NULL"),
        nullable=True,
    )

    passage_key = Column(String(64), nullable=False)
    section_key = Column(String(64), nullable=True)
    source_quote = Column(Text, nullable=False)
    start_offset = Column(Integer, nullable=False)
    end_offset = Column(Integer, nullable=False)
    content_hash = Column(String(64), nullable=False)

    origin = Column(String(32), nullable=False, default="MANUAL")
    status = Column(String(32), nullable=False, default="PROPOSED")
    review_notes = Column(Text, nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    reviewed_by = Column(String(128), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class PassageEvidenceControlLink(Base):
    """Association between passage-backed evidence and an ISO control (7.2.1).

    Legacy document-level :class:`ControlEvidenceLink` rows are untouched. This
    table provides the same review semantics for passage evidence without
    changing the legacy unique constraint or its document FK.
    """

    __tablename__ = "passage_evidence_control_links"
    __table_args__ = (
        UniqueConstraint(
            "passage_evidence_id",
            "control_id",
            name="uq_passage_evidence_control",
        ),
        Index("ix_passage_evidence_control_project", "project_id"),
        Index("ix_passage_evidence_control_control", "control_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    passage_evidence_id = Column(
        String(36),
        ForeignKey("passage_evidence.id", ondelete="CASCADE"),
        nullable=False,
    )
    control_id = Column(
        String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False
    )

    mapping_source = Column(String(64), nullable=False, default="MANUAL_AUDITOR")
    mapping_reason = Column(Text, nullable=False)
    confidence_score = Column(Float, nullable=True)
    review_status = Column(String(32), nullable=False, default="PROPOSED")
    reviewed_by = Column(String(128), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_notes = Column(Text, nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class AssessmentCriterionSet(Base):
    """Versioned criterion set with source provenance and completeness review.

    A criterion set is the only source of criteria used for a conformity decision.
    Caller-supplied ``normative`` booleans are stored as claims, not proof. A set
    must be explicitly reviewed before it can support COMPLIANT.
    """

    __tablename__ = "assessment_criterion_sets"
    __table_args__ = (
        Index(
            "ix_assessment_criterion_sets_project_control",
            "project_id",
            "control_id",
        ),
        Index(
            "ix_assessment_criterion_sets_scope",
            "project_id",
            "control_id",
            "scope",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    control_id = Column(
        String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False
    )
    supersedes_set_id = Column(
        String(36),
        ForeignKey("assessment_criterion_sets.id", ondelete="SET NULL"),
        nullable=True,
    )

    scope = Column(String(64), nullable=False, default="CONTROL")
    set_version = Column(String(32), nullable=False)
    source_type = Column(String(32), nullable=False)
    source_title = Column(String(255), nullable=False)
    source_document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    source_document_version = Column(String(32), nullable=True)
    source_location = Column(Text, nullable=True)

    criteria_json = Column(Text, nullable=False, default="[]")
    criteria_fingerprint = Column(String(64), nullable=False)

    completeness_status = Column(String(32), nullable=False, default="UNVERIFIED")
    source_verification_status = Column(
        String(32), nullable=False, default="UNVERIFIED"
    )
    normative_basis = Column(Text, nullable=True)
    verified_by = Column(String(128), nullable=True)
    verified_at = Column(DateTime, nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class AssessmentCriterionEvidenceLink(Base):
    """Reviewed association between a criterion and passage evidence.

    A caller-provided evidence id is only a proposal. The association becomes
    usable for assessment only after an authorized reviewer accepts it and the
    evidence is accepted/current at assessment time.
    """

    __tablename__ = "assessment_criterion_evidence_links"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "criterion_set_id",
            "criterion_id",
            "passage_evidence_id",
            "relation",
            name="uq_assessment_criterion_evidence",
        ),
        Index(
            "ix_assessment_criterion_evidence_set",
            "criterion_set_id",
            "criterion_id",
        ),
        Index(
            "ix_assessment_criterion_evidence_project",
            "project_id",
            "review_status",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    control_id = Column(
        String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False
    )
    criterion_set_id = Column(
        String(36),
        ForeignKey("assessment_criterion_sets.id", ondelete="CASCADE"),
        nullable=False,
    )
    criterion_id = Column(String(64), nullable=False)
    passage_evidence_id = Column(
        String(36),
        ForeignKey("passage_evidence.id", ondelete="CASCADE"),
        nullable=False,
    )

    relation = Column(String(16), nullable=False)
    review_status = Column(String(32), nullable=False, default="PROPOSED")
    rationale = Column(Text, nullable=False, default="")
    reviewed_by = Column(String(128), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class AssessmentSnapshot(Base):
    """Immutable, versioned control assessment decision (Task 7.3.1).

    A snapshot is never updated or deleted through the application. Reassessment
    and human approval create a new row with the next version. The unique
    constraint makes version allocation safe for one project/control pair.
    """

    __tablename__ = "assessment_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "control_id",
            "snapshot_version",
            name="uq_assessment_snapshots_project_control_version",
        ),
        Index("ix_assessment_snapshots_project_control", "project_id", "control_id"),
        Index("ix_assessment_snapshots_project_created", "project_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    control_id = Column(
        String(32), ForeignKey("iso_controls.id", ondelete="CASCADE"), nullable=False
    )
    supersedes_snapshot_id = Column(
        String(36),
        ForeignKey("assessment_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )

    snapshot_version = Column(Integer, nullable=False)
    schema_version = Column(String(32), nullable=False)
    algorithm_version = Column(String(32), nullable=False)

    status = Column(String(32), nullable=False)
    preliminary_status = Column(String(32), nullable=True)
    rationale = Column(Text, nullable=False)
    evidence_fingerprint = Column(String(64), nullable=False)
    evidence_provenance_json = Column(Text, nullable=False, default="[]")
    finding_ids_json = Column(Text, nullable=False, default="[]")
    criteria_json = Column(Text, nullable=False, default="[]")
    criterion_set_id = Column(
        String(36),
        ForeignKey("assessment_criterion_sets.id", ondelete="SET NULL"),
        nullable=True,
    )
    criterion_set_version = Column(String(32), nullable=True)
    criterion_set_fingerprint = Column(String(64), nullable=True)
    completeness_status = Column(String(32), nullable=True)
    source_verification_status = Column(String(32), nullable=True)
    conflicts_json = Column(Text, nullable=False, default="[]")
    soa_version_id = Column(
        String(36),
        ForeignKey("soa_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    soa_fingerprint = Column(String(64), nullable=True)
    soa_workflow_status = Column(String(32), nullable=True)
    implementation_fingerprint = Column(String(64), nullable=True)
    implementation_status = Column(String(32), nullable=True)
    control_owner_id = Column(String(36), nullable=True)
    effectiveness_result = Column(String(32), nullable=True)

    approval_status = Column(String(32), nullable=False, default="PENDING_HUMAN")
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approval_notes = Column(Text, nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


@event.listens_for(AssessmentSnapshot, "before_update")
def _assessment_snapshot_immutable(mapper, connection, target):
    raise RuntimeError("AssessmentSnapshot rows are immutable; create a new version.")


@event.listens_for(AssessmentSnapshot, "before_delete")
def _assessment_snapshot_delete_protected(mapper, connection, target):
    raise RuntimeError("AssessmentSnapshot rows cannot be deleted through the ORM.")


# ---------------------------------------------------------------------------
# Asset Inventory (TASK 7.6.1)
# ---------------------------------------------------------------------------


class InformationAsset(Base):
    """A managed information asset (TASK 7.6.1).

    An asset is a first-class domain entity, not free text on a risk. It carries
    ownership, classification/criticality, an explicit lifecycle and managed
    relationships to other assets, risks, controls and evidence. Assets are
    project-scoped and never physically deleted when linked; the lifecycle moves
    them to INACTIVE/DISPOSED instead so history is preserved.
    """

    __tablename__ = "information_assets"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "asset_code", name="uq_information_assets_project_code"
        ),
        Index("ix_information_assets_project_status", "project_id", "status"),
        Index("ix_information_assets_project_category", "project_id", "category"),
        Index("ix_information_assets_project_owner", "project_id", "owner_user_id"),
        Index(
            "ix_information_assets_project_criticality",
            "project_id",
            "business_criticality",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_code = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    category = Column(String(64), nullable=False)
    asset_type = Column(String(64), nullable=False, default="")

    owner_user_id = Column(
        String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True
    )
    custodian_user_id = Column(
        String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True
    )
    organizational_area = Column(String(128), nullable=False, default="")
    registration_source = Column(String(64), nullable=False, default="MANUAL")

    confidentiality = Column(String(32), nullable=False, default="")
    integrity = Column(String(32), nullable=False, default="")
    availability = Column(String(32), nullable=False, default="")
    business_criticality = Column(String(32), nullable=False, default="")
    information_classification = Column(String(32), nullable=False, default="")
    regulatory_relevance = Column(Text, nullable=False, default="")

    status = Column(String(32), nullable=False, default="DRAFT")
    archived_at = Column(DateTime, nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    project = relationship("Project", back_populates="assets")


class AssetRelationship(Base):
    """A managed relationship between two assets in the same project."""

    __tablename__ = "asset_relationships"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "related_asset_id",
            "relationship_type",
            name="uq_asset_relationships_identity",
        ),
        Index("ix_asset_relationships_asset", "asset_id"),
        Index("ix_asset_relationships_related", "related_asset_id"),
        Index("ix_asset_relationships_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    related_asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    relationship_type = Column(String(32), nullable=False)
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class AssetRiskLink(Base):
    """A managed link between an asset and a risk, with relation + rationale."""

    __tablename__ = "asset_risk_links"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "risk_id",
            name="uq_asset_risk_links_identity",
        ),
        Index("ix_asset_risk_links_asset", "asset_id"),
        Index("ix_asset_risk_links_risk", "risk_id"),
        Index("ix_asset_risk_links_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    risk_id = Column(
        String(36),
        ForeignKey("risks.id", ondelete="CASCADE"),
        nullable=False,
    )
    relation_type = Column(String(32), nullable=False, default="AFFECTS")
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class AssetControlLink(Base):
    """A managed association between an asset and an ISO control (catalog entry).

    This is a *catalog association* to an :class:`ISOControl`. It does NOT assert
    that the control is implemented: implementation state lives independently in
    :class:`ControlImplementation`, and applicability/justification lives in the SoA
    domain. Adding or removing this link never creates, mutates or deletes a
    ``ControlImplementation`` or SoA record.
    """

    __tablename__ = "asset_control_links"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "control_id",
            name="uq_asset_control_links_identity",
        ),
        Index("ix_asset_control_links_asset", "asset_id"),
        Index("ix_asset_control_links_control", "control_id"),
        Index("ix_asset_control_links_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    control_id = Column(
        String(32),
        ForeignKey("iso_controls.id", ondelete="CASCADE"),
        nullable=False,
    )
    purpose = Column(Text, nullable=False, default="")
    provenance = Column(String(64), nullable=False, default="MANUAL")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


# ---------------------------------------------------------------------------
# Journey Orchestration (TASK 7.6.2.2)
# ---------------------------------------------------------------------------


class AssessmentJob(Base):
    """A persistent, resumable Compliance Workspace Journey.

    This is a cross-domain *orchestration* record. It stores identifiers and stage
    status only; it never duplicates domain truth (documents, evidence, findings,
    risks, reports). Project-scoped and never physically duplicated per active
    project/document (guarded at the service layer).
    """

    __tablename__ = "assessment_jobs"
    __table_args__ = (
        Index("ix_assessment_jobs_project", "project_id"),
        Index("ix_assessment_jobs_project_status", "project_id", "status"),
        Index("ix_assessment_jobs_updated", "updated_at"),
        # At most one ACTIVE journey per (project, document). Partial unique index:
        # terminal rows (COMPLETED/CANCELLED) and DRAFT/FAILED are excluded, so
        # historical journeys are never blocked. NULL document_id rows are distinct
        # in SQLite (multiple active journeys without a document are allowed).
        Index(
            "uq_assessment_jobs_active_document",
            "project_id",
            "document_id",
            unique=True,
            sqlite_where=text(
                "status IN "
                "('READY','RUNNING','WAITING_FOR_USER','PAUSED','RECOVERY_REQUIRED')"
            ),
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    document_id = Column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    assessment_id = Column(String(36), nullable=True)
    report_id = Column(String(36), nullable=True)

    status = Column(String(32), nullable=False, default="DRAFT")
    current_stage = Column(String(32), nullable=False, default="J2_UPLOAD")
    stage_state = Column(Text, nullable=False, default="[]")
    state_version = Column(Integer, nullable=False, default=1)
    revision = Column(Integer, nullable=False, default=1)

    started_by = Column(String(128), nullable=False)
    last_error = Column(Text, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    completed_at = Column(DateTime, nullable=True)

    operations = relationship(
        "AssessmentJobOperation",
        back_populates="journey",
        cascade="all, delete-orphan",
    )


class AssessmentJobOperation(Base):
    """A durable stage-operation record providing idempotency and concurrency safety.

    ``operation_key`` is a stable identity derived from the journey, stage, operation
    type and a stable input identity (never a fresh random value per retry). The
    unique ``(journey_id, operation_key)`` constraint guarantees that only one
    operation row exists per logical operation, so retries and concurrent requests
    cannot create duplicate domain records or double-apply a stage.
    """

    __tablename__ = "assessment_job_operations"
    __table_args__ = (
        UniqueConstraint(
            "journey_id", "operation_key", name="uq_assessment_job_operations_identity"
        ),
        Index("ix_assessment_job_operations_project", "project_id"),
        Index("ix_assessment_job_operations_journey", "journey_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    journey_id = Column(
        String(36),
        ForeignKey("assessment_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    stage = Column(String(32), nullable=False)
    operation_type = Column(String(64), nullable=False)
    operation_key = Column(String(160), nullable=False)
    status = Column(String(32), nullable=False, default="PENDING")
    result_refs = Column(Text, nullable=True)
    error_code = Column(String(64), nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    journey = relationship("AssessmentJob", back_populates="operations")


class AssetEvidenceLink(Base):
    """A managed link between an asset and passage evidence.

    This does not duplicate Evidence/PassageEvidence; it only records an
    asset-to-evidence association with provenance. It never asserts conformity.
    """

    __tablename__ = "asset_evidence_links"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "passage_evidence_id",
            name="uq_asset_evidence_links_identity",
        ),
        Index("ix_asset_evidence_links_asset", "asset_id"),
        Index("ix_asset_evidence_links_evidence", "passage_evidence_id"),
        Index("ix_asset_evidence_links_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    passage_evidence_id = Column(
        String(36),
        ForeignKey("passage_evidence.id", ondelete="CASCADE"),
        nullable=False,
    )
    purpose = Column(Text, nullable=False, default="")
    provenance = Column(String(64), nullable=False, default="MANUAL")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

class ISMSObjective(Base):
    """A measurable, project-scoped information-security objective."""

    __tablename__ = "isms_objectives"
    __table_args__ = (
        UniqueConstraint("project_id", "objective_code", name="uq_isms_objectives_project_code"),
        CheckConstraint("priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')", name="ck_isms_objectives_priority"),
        CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'ON_HOLD', 'ACHIEVED', 'CANCELLED')", name="ck_isms_objectives_status"),
        CheckConstraint("revision_number >= 1", name="ck_isms_objectives_revision_positive"),
        Index("ix_isms_objectives_project_status", "project_id", "status"),
        Index("ix_isms_objectives_project_due", "project_id", "due_date"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    objective_code = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    intended_outcome = Column(Text, nullable=False, default="")
    scope = Column(Text, nullable=False, default="")
    owner_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True)
    priority = Column(String(16), nullable=False, default="MEDIUM")
    status = Column(String(24), nullable=False, default="DRAFT")
    revision_number = Column(Integer, nullable=False, default=1)
    start_date = Column(Date, nullable=True)
    due_date = Column(Date, nullable=True)
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    closed_at = Column(DateTime, nullable=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class ISMSObjectiveRevision(Base):
    """Immutable content snapshot for each objective revision."""

    __tablename__ = "isms_objective_revisions"
    __table_args__ = (
        UniqueConstraint("project_id", "objective_id", "revision_number", name="uq_isms_objective_revisions_number"),
        Index("ix_isms_objective_revisions_objective", "project_id", "objective_id", "revision_number"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    objective_id = Column(String(36), ForeignKey("isms_objectives.id", ondelete="CASCADE"), nullable=False)
    revision_number = Column(Integer, nullable=False)
    snapshot_json = Column(Text, nullable=False)
    change_reason = Column(Text, nullable=False, default="")
    changed_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class ISMSObjectiveMetric(Base):
    """A quantitative or qualitative indicator used to evaluate an objective."""

    __tablename__ = "isms_objective_metrics"
    __table_args__ = (
        UniqueConstraint("project_id", "objective_id", "metric_code", name="uq_isms_objective_metrics_code"),
        CheckConstraint("target_operator IN ('AT_LEAST', 'AT_MOST', 'EQUALS')", name="ck_isms_objective_metrics_operator"),
        CheckConstraint("frequency IN ('WEEKLY', 'MONTHLY', 'QUARTERLY', 'ANNUALLY', 'AD_HOC')", name="ck_isms_objective_metrics_frequency"),
        CheckConstraint("aggregation IN ('LATEST', 'AVERAGE', 'SUM', 'MIN', 'MAX')", name="ck_isms_objective_metrics_aggregation"),
        Index("ix_isms_objective_metrics_project_objective", "project_id", "objective_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    objective_id = Column(String(36), ForeignKey("isms_objectives.id", ondelete="CASCADE"), nullable=False)
    metric_code = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    unit = Column(String(64), nullable=False)
    baseline_value = Column(Float, nullable=True)
    target_value = Column(Float, nullable=False)
    target_operator = Column(String(16), nullable=False, default="AT_LEAST")
    frequency = Column(String(24), nullable=False, default="MONTHLY")
    aggregation = Column(String(16), nullable=False, default="LATEST")
    is_active = Column(Boolean, nullable=False, default=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class ISMSObjectiveMeasurement(Base):
    """An immutable measurement event with optional evidence references."""

    __tablename__ = "isms_objective_measurements"
    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="ck_isms_objective_measurements_period"),
        Index("ix_isms_objective_measurements_metric_time", "project_id", "metric_id", "measured_at"),
        Index("ix_isms_objective_measurements_objective", "project_id", "objective_id", "measured_at"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    objective_id = Column(String(36), ForeignKey("isms_objectives.id", ondelete="CASCADE"), nullable=False)
    metric_id = Column(String(36), ForeignKey("isms_objective_metrics.id", ondelete="CASCADE"), nullable=False)
    measured_value = Column(Float, nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    measured_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    source = Column(String(64), nullable=False, default="MANUAL")
    notes = Column(Text, nullable=False, default="")
    evidence_document_ids_json = Column(Text, nullable=False, default="[]")
    recorded_by = Column(String(128), nullable=False)
    verified_by = Column(String(128), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class ISMSObjectiveLink(Base):
    """A validated, project-scoped link from an objective to an ISMS entity."""

    __tablename__ = "isms_objective_links"
    __table_args__ = (
        UniqueConstraint("project_id", "objective_id", "entity_type", "entity_id", name="uq_isms_objective_links_identity"),
        CheckConstraint("entity_type IN ('ASSET', 'RISK', 'GAP_ASSESSMENT', 'SOA_ITEM', 'DOCUMENT', 'CONTROL')", name="ck_isms_objective_links_entity_type"),
        CheckConstraint("relationship IN ('SUPPORTS', 'MEASURES', 'MITIGATES', 'DEPENDS_ON', 'EVIDENCES')", name="ck_isms_objective_links_relationship"),
        Index("ix_isms_objective_links_entity", "project_id", "entity_type", "entity_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    objective_id = Column(String(36), ForeignKey("isms_objectives.id", ondelete="CASCADE"), nullable=False)
    entity_type = Column(String(32), nullable=False)
    entity_id = Column(String(36), nullable=False)
    relationship = Column(String(32), nullable=False, default="SUPPORTS")
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

# ---------------------------------------------------------------------------
# Milestone 7.9.2â€“7.9.4: internal audit, corrective action and management review
# ---------------------------------------------------------------------------

class InternalAuditProgram(Base):
    """Risk-based, period-bound internal audit programme."""
    __tablename__ = "internal_audit_programs"
    __table_args__ = (
        UniqueConstraint("project_id", "program_code", name="uq_internal_audit_program_code"),
        CheckConstraint("period_end >= period_start", name="ck_internal_audit_program_period"),
        CheckConstraint("status IN ('DRAFT','APPROVED','CLOSED')", name="ck_internal_audit_program_status"),
        Index("ix_internal_audit_program_project_status", "project_id", "status"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    program_code = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    frequency = Column(String(32), nullable=False, default="ANNUAL")
    risk_based_rationale = Column(Text, nullable=False)
    coverage_json = Column(Text, nullable=False, default="[]")
    owner_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(16), nullable=False, default="DRAFT")
    revision_number = Column(Integer, nullable=False, default=1)
    created_by = Column(String(128), nullable=False)
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class InternalAuditEngagement(Base):
    """An individual audit engagement under an approved programme."""
    __tablename__ = "internal_audit_engagements"
    __table_args__ = (
        UniqueConstraint("project_id", "program_id", "engagement_code", name="uq_internal_audit_engagement_code"),
        CheckConstraint("planned_end >= planned_start", name="ck_internal_audit_engagement_planned_period"),
        CheckConstraint("status IN ('DRAFT','APPROVED','IN_PROGRESS','REPORT_DRAFT','COMPLETED','CLOSED','CANCELLED')", name="ck_internal_audit_engagement_status"),
        Index("ix_internal_audit_engagement_project_status", "project_id", "status"),
        Index("ix_internal_audit_engagement_program", "project_id", "program_id"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    program_id = Column(String(36), ForeignKey("internal_audit_programs.id", ondelete="RESTRICT"), nullable=False)
    engagement_code = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    audit_objective = Column(Text, nullable=False)
    scope = Column(Text, nullable=False)
    criteria = Column(Text, nullable=False)
    method = Column(Text, nullable=False)
    scope_refs_json = Column(Text, nullable=False, default="[]")
    planned_start = Column(Date, nullable=False)
    planned_end = Column(Date, nullable=False)
    actual_start = Column(Date, nullable=True)
    actual_end = Column(Date, nullable=True)
    lead_auditor_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(24), nullable=False, default="DRAFT")
    report_version = Column(Integer, nullable=False, default=0)
    report_snapshot_json = Column(Text, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_by = Column(String(128), nullable=False)
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class InternalAuditAssignment(Base):
    """Auditor assignment and explicit independence assessment."""
    __tablename__ = "internal_audit_assignments"
    __table_args__ = (
        UniqueConstraint("project_id", "engagement_id", "auditor_user_id", name="uq_internal_audit_assignment"),
        CheckConstraint("assignment_role IN ('LEAD','AUDITOR','OBSERVER')", name="ck_internal_audit_assignment_role"),
        CheckConstraint("independence_status IN ('PENDING','CLEARED','CONFLICT','EXCEPTION_APPROVED')", name="ck_internal_audit_assignment_independence"),
        Index("ix_internal_audit_assignment_engagement", "project_id", "engagement_id"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    engagement_id = Column(String(36), ForeignKey("internal_audit_engagements.id", ondelete="CASCADE"), nullable=False)
    auditor_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="RESTRICT"), nullable=False)
    assignment_role = Column(String(16), nullable=False, default="AUDITOR")
    independence_status = Column(String(24), nullable=False, default="PENDING")
    conflict_reason = Column(Text, nullable=False, default="")
    assessed_by = Column(String(128), nullable=False)
    assessed_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class InternalAuditCriterionResult(Base):
    """Auditor's result for one engagement criterion."""
    __tablename__ = "internal_audit_criterion_results"
    __table_args__ = (
        UniqueConstraint("project_id", "engagement_id", "criterion_code", name="uq_internal_audit_criterion_result"),
        CheckConstraint("result IN ('PASS','FAIL','PARTIAL','NOT_APPLICABLE')", name="ck_internal_audit_criterion_result"),
        Index("ix_internal_audit_criterion_engagement", "project_id", "engagement_id"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    engagement_id = Column(String(36), ForeignKey("internal_audit_engagements.id", ondelete="CASCADE"), nullable=False)
    criterion_code = Column(String(64), nullable=False)
    criterion_title = Column(String(255), nullable=False)
    result = Column(String(24), nullable=False)
    rationale = Column(Text, nullable=False)
    evidence_refs_json = Column(Text, nullable=False, default="[]")
    recorded_by = Column(String(128), nullable=False)
    reviewed_by = Column(String(128), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class InternalAuditFinding(Base):
    """A finding, observation or improvement opportunity from an audit."""
    __tablename__ = "internal_audit_findings"
    __table_args__ = (
        UniqueConstraint("project_id", "engagement_id", "finding_code", name="uq_internal_audit_finding_code"),
        CheckConstraint("finding_type IN ('NONCONFORMITY','OBSERVATION','IMPROVEMENT_OPPORTUNITY')", name="ck_internal_audit_finding_type"),
        CheckConstraint("severity IN ('LOW','MEDIUM','HIGH','CRITICAL')", name="ck_internal_audit_finding_severity"),
        CheckConstraint("status IN ('OPEN','DISPOSITIONED','LINKED_TO_NC','CLOSED')", name="ck_internal_audit_finding_status"),
        Index("ix_internal_audit_finding_project_status", "project_id", "status"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    engagement_id = Column(String(36), ForeignKey("internal_audit_engagements.id", ondelete="CASCADE"), nullable=False)
    finding_code = Column(String(64), nullable=False)
    finding_type = Column(String(32), nullable=False)
    severity = Column(String(16), nullable=False, default="MEDIUM")
    criterion_code = Column(String(64), nullable=False, default="")
    requirement_reference = Column(Text, nullable=False, default="")
    description = Column(Text, nullable=False)
    objective_evidence = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="OPEN")
    disposition = Column(Text, nullable=False, default="")
    nonconformity_id = Column(String(36), ForeignKey("isms_nonconformities.id", ondelete="SET NULL"), nullable=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class ISMSNonconformity(Base):
    """A recorded failure to meet an ISMS requirement or other defined criterion."""
    __tablename__ = "isms_nonconformities"
    __table_args__ = (
        UniqueConstraint("project_id", "nonconformity_code", name="uq_isms_nonconformity_code"),
        UniqueConstraint("project_id", "source_type", "source_id", name="uq_isms_nonconformity_source"),
        CheckConstraint("source_type IN ('MANUAL','INTERNAL_AUDIT_FINDING','EXISTING_FINDING','ASSESSMENT_SNAPSHOT','CONTROL_EFFECTIVENESS_REVIEW')", name="ck_isms_nonconformity_source_type"),
        CheckConstraint("status IN ('OPEN','CONTAINED','CAUSE_ANALYSIS','ACTION_PLANNED','IMPLEMENTING','EFFECTIVENESS_REVIEW','CLOSED','CANCELLED')", name="ck_isms_nonconformity_status"),
        CheckConstraint("severity IN ('LOW','MEDIUM','HIGH','CRITICAL')", name="ck_isms_nonconformity_severity"),
        Index("ix_isms_nonconformity_project_status", "project_id", "status"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    nonconformity_code = Column(String(64), nullable=False)
    source_type = Column(String(32), nullable=False)
    source_id = Column(String(36), nullable=True)
    requirement_reference = Column(Text, nullable=False)
    description = Column(Text, nullable=False)
    objective_evidence = Column(Text, nullable=False)
    impact = Column(Text, nullable=False, default="")
    severity = Column(String(16), nullable=False, default="MEDIUM")
    detected_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    owner_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True)
    correction = Column(Text, nullable=False, default="")
    containment = Column(Text, nullable=False, default="")
    cause_analysis = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="OPEN")
    closure_rationale = Column(Text, nullable=False, default="")
    closed_by = Column(String(128), nullable=True)
    closed_at = Column(DateTime, nullable=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class ISMSCorrectiveAction(Base):
    """An assigned corrective action; distinct from risk-treatment actions."""
    __tablename__ = "isms_corrective_actions"
    __table_args__ = (
        UniqueConstraint("project_id", "nonconformity_id", "action_code", name="uq_isms_corrective_action_code"),
        CheckConstraint("status IN ('OPEN','IN_PROGRESS','IMPLEMENTED','EFFECTIVE','INEFFECTIVE','CANCELLED')", name="ck_isms_corrective_action_status"),
        Index("ix_isms_corrective_action_project_status", "project_id", "status"),
        Index("ix_isms_corrective_action_due", "project_id", "due_date"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    nonconformity_id = Column(String(36), ForeignKey("isms_nonconformities.id", ondelete="RESTRICT"), nullable=False)
    action_code = Column(String(64), nullable=False)
    description = Column(Text, nullable=False)
    owner_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True)
    due_date = Column(Date, nullable=False)
    status = Column(String(16), nullable=False, default="OPEN")
    implementation_notes = Column(Text, nullable=False, default="")
    implemented_by = Column(String(128), nullable=True)
    implemented_at = Column(DateTime, nullable=True)
    verification_notes = Column(Text, nullable=False, default="")
    verified_by = Column(String(128), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    effectiveness_passed = Column(Boolean, nullable=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class ManagementReview(Base):
    """A period-bound management review with immutable approved versions."""
    __tablename__ = "isms_management_reviews"
    __table_args__ = (
        UniqueConstraint("project_id", "review_code", "version_number", name="uq_isms_management_review_version"),
        CheckConstraint("period_end >= period_start", name="ck_isms_management_review_period"),
        CheckConstraint("status IN ('DRAFT','PREPARED','HELD','APPROVED','SUPERSEDED')", name="ck_isms_management_review_status"),
        Index("ix_isms_management_review_project_status", "project_id", "status"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    review_code = Column(String(64), nullable=False)
    version_number = Column(Integer, nullable=False, default=1)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    scope = Column(Text, nullable=False)
    chair_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(16), nullable=False, default="DRAFT")
    meeting_date = Column(DateTime, nullable=True)
    attendees_json = Column(Text, nullable=False, default="[]")
    minutes = Column(Text, nullable=False, default="")
    approved_by = Column(String(128), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    completeness_acknowledged_by = Column(String(128), nullable=True)
    completeness_acknowledged_at = Column(DateTime, nullable=True)
    supersedes_review_id = Column(String(36), ForeignKey("isms_management_reviews.id", ondelete="SET NULL"), nullable=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)


class ManagementReviewSnapshot(Base):
    """Append-only source snapshot captured for a management review."""
    __tablename__ = "isms_management_review_snapshots"
    __table_args__ = (
        UniqueConstraint("project_id", "review_id", "snapshot_version", name="uq_isms_management_review_snapshot_version"),
        Index("ix_isms_management_review_snapshot_review", "project_id", "review_id", "snapshot_version"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    review_id = Column(String(36), ForeignKey("isms_management_reviews.id", ondelete="CASCADE"), nullable=False)
    snapshot_version = Column(Integer, nullable=False)
    schema_version = Column(Integer, nullable=False, default=1)
    captured_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    source_fingerprint = Column(String(64), nullable=False)
    payload_json = Column(Text, nullable=False)
    completeness_status = Column(String(16), nullable=False)
    missing_inputs_json = Column(Text, nullable=False, default="[]")
    created_by = Column(String(128), nullable=False)


class ManagementReviewDecision(Base):
    """An attributable management-review decision or action."""
    __tablename__ = "isms_management_review_decisions"
    __table_args__ = (
        CheckConstraint("category IN ('SUITABILITY','ADEQUACY','EFFECTIVENESS','CHANGE','RESOURCE','IMPROVEMENT','RISK','OTHER')", name="ck_isms_management_review_decision_category"),
        CheckConstraint("status IN ('OPEN','IN_PROGRESS','COMPLETED','CANCELLED')", name="ck_isms_management_review_decision_status"),
        Index("ix_isms_management_review_decision_project_status", "project_id", "status"),
        Index("ix_isms_management_review_decision_due", "project_id", "due_date"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    review_id = Column(String(36), ForeignKey("isms_management_reviews.id", ondelete="RESTRICT"), nullable=False)
    category = Column(String(24), nullable=False)
    description = Column(Text, nullable=False)
    rationale = Column(Text, nullable=False, default="")
    owner_user_id = Column(String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True)
    due_date = Column(Date, nullable=True)
    status = Column(String(16), nullable=False, default="OPEN")
    completed_by = Column(String(128), nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC), nullable=False)

class ISMSGovernanceEvidenceLink(Base):
    """Validated project-scoped evidence association for audit and CAPA records."""
    __tablename__ = "isms_governance_evidence_links"
    __table_args__ = (
        UniqueConstraint("project_id", "entity_type", "entity_id", "source_type", "source_id", name="uq_isms_governance_evidence_link"),
        CheckConstraint("entity_type IN ('AUDIT_CRITERION','AUDIT_FINDING','NONCONFORMITY','CORRECTIVE_ACTION')", name="ck_isms_governance_evidence_entity_type"),
        CheckConstraint("source_type IN ('DOCUMENT','PASSAGE_EVIDENCE','ASSESSMENT_SNAPSHOT','CONTROL_EVIDENCE')", name="ck_isms_governance_evidence_source_type"),
        Index("ix_isms_governance_evidence_entity", "project_id", "entity_type", "entity_id"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    entity_type = Column(String(24), nullable=False)
    entity_id = Column(String(36), nullable=False)
    source_type = Column(String(32), nullable=False)
    source_id = Column(String(36), nullable=False)
    purpose = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

class InternalAuditProgramCoverageLink(Base):
    """Normalized link from a risk-based audit programme to covered ISMS records."""
    __tablename__ = "internal_audit_program_coverage_links"
    __table_args__ = (
        UniqueConstraint("project_id", "program_id", "entity_type", "entity_id", name="uq_internal_audit_program_coverage"),
        CheckConstraint("entity_type IN ('OBJECTIVE','RISK','ASSET','CONTROL_IMPLEMENTATION','SOA_ITEM')", name="ck_internal_audit_program_coverage_type"),
        Index("ix_internal_audit_program_coverage_entity", "project_id", "entity_type", "entity_id"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    program_id = Column(String(36), ForeignKey("internal_audit_programs.id", ondelete="CASCADE"), nullable=False)
    entity_type = Column(String(32), nullable=False)
    entity_id = Column(String(36), nullable=False)
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class InternalAuditEngagementScopeLink(Base):
    """Normalized engagement scope references to project-owned records."""
    __tablename__ = "internal_audit_engagement_scope_links"
    __table_args__ = (
        UniqueConstraint("project_id", "engagement_id", "entity_type", "entity_id", name="uq_internal_audit_engagement_scope"),
        CheckConstraint("entity_type IN ('OBJECTIVE','RISK','ASSET','CONTROL_IMPLEMENTATION','SOA_ITEM')", name="ck_internal_audit_engagement_scope_type"),
        Index("ix_internal_audit_engagement_scope_entity", "project_id", "entity_type", "entity_id"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    engagement_id = Column(String(36), ForeignKey("internal_audit_engagements.id", ondelete="CASCADE"), nullable=False)
    entity_type = Column(String(32), nullable=False)
    entity_id = Column(String(36), nullable=False)
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class ManagementReviewDecisionLink(Base):
    """Normalized traceability from a management decision to its source record."""
    __tablename__ = "isms_management_review_decision_links"
    __table_args__ = (
        UniqueConstraint("project_id", "decision_id", "entity_type", "entity_id", name="uq_isms_management_review_decision_link"),
        CheckConstraint("entity_type IN ('OBJECTIVE','RISK','AUDIT_ENGAGEMENT','NONCONFORMITY','CORRECTIVE_ACTION')", name="ck_isms_management_review_decision_link_type"),
        CheckConstraint("relationship IN ('ADDRESSES','TRACKS','REQUIRES')", name="ck_isms_management_review_decision_link_relationship"),
        Index("ix_isms_management_review_decision_link_entity", "project_id", "entity_type", "entity_id"),
    )
    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    decision_id = Column(String(36), ForeignKey("isms_management_review_decisions.id", ondelete="CASCADE"), nullable=False)
    entity_type = Column(String(32), nullable=False)
    entity_id = Column(String(36), nullable=False)
    relationship = Column(String(24), nullable=False, default="ADDRESSES")
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)

@event.listens_for(InternalAuditEngagement, "before_update")
def _internal_audit_report_snapshot_immutable(mapper, connection, target):
    state = sa_inspect(target)
    history = state.attrs.report_snapshot_json.history
    if history.has_changes():
        previous_versions = state.attrs.report_version.history.deleted
        if (previous_versions and int(previous_versions[0] or 0) >= 1) or (not previous_versions and int(target.report_version or 0) >= 1):
            raise RuntimeError("Completed internal-audit report snapshots are immutable; create a new engagement version.")


@event.listens_for(ManagementReviewSnapshot, "before_update")
def _management_review_snapshot_immutable(mapper, connection, target):
    raise RuntimeError("Management-review snapshots are immutable; capture a new snapshot version.")


@event.listens_for(ManagementReviewSnapshot, "before_delete")
def _management_review_snapshot_delete_protected(mapper, connection, target):
    raise RuntimeError("Management-review snapshots cannot be deleted through the ORM.")
