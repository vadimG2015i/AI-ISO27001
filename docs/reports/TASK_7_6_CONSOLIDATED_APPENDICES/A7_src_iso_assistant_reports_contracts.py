"""Structured ISO 27001 Assessment Report domain (TASK 6.2.5).

The report engine is a *read model* over already-persisted Findings, Evidence,
source locations, semantic analysis runs and the human review Audit Log. It does
not duplicate findings/evidence/RBAC/audit and it never calls an LLM.

All contracts are Pydantic v2 models with closed schemas (``extra="forbid"``).
The snapshot is the immutable, versioned content of a report; it is validated on
read so an unknown ``snapshot_version`` fails closed instead of being rendered.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ReportStatus(str, Enum):
    """Formation status of an assessment report.

    A generated report is an immutable snapshot. A newer version is a *new*
    report row that references its predecessor via ``supersedes_report_id``; the
    older snapshot is never rewritten.
    """

    FINAL = "FINAL"


class ReportType(str, Enum):
    """Report type discriminator (extensible without schema changes)."""

    ISO27001_ASSESSMENT = "ISO27001_ASSESSMENT"


class ReportSourceLocation(BaseModel):
    """A source coordinate inside the original document (never fabricated)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    element_type: str
    page_number: int | None = None
    paragraph_index: int | None = None
    sheet_name: str | None = None
    cell_address: str | None = None
    table_index: int | None = None
    row_index: int | None = None
    column_index: int | None = None
    prepared_start: int | None = None
    prepared_end: int | None = None


class ReportEvidenceType(str, Enum):
    """Origin of an evidence record embedded in a report snapshot."""

    PASSAGE = "PASSAGE"
    LEGACY_DOCUMENT = "LEGACY_DOCUMENT"


class ReportSourceIntegrity(str, Enum):
    """Source integrity at snapshot formation time."""

    CURRENT = "CURRENT"
    STALE = "STALE"
    MISSING = "MISSING"
    LEGACY = "LEGACY"


class ReportEvidenceReviewStatus(str, Enum):
    """Review status preserved in the snapshot."""

    PROPOSED = "PROPOSED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    MODIFIED = "MODIFIED"


class ReportPassageEvidenceProvenance(BaseModel):
    """Immutable passage/document provenance for one control association."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provenance_id: str
    evidence_id: str
    evidence_type: ReportEvidenceType

    control_id: str
    control_title: str | None

    document_id: str | None
    document_filename: str | None
    section_id: str | None
    section_key: str | None
    passage_id: str | None
    passage_key: str | None

    start_offset: int | None
    end_offset: int | None
    content_hash: str | None
    excerpt: str | None
    source_quote: str | None

    evidence_status: ReportEvidenceReviewStatus
    source_integrity: ReportSourceIntegrity
    origin: str | None

    created_by: str | None
    created_at: datetime | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_notes: str | None

    link_id: str | None
    mapping_source: str | None
    mapping_reason: str | None
    confidence_score: float | None
    link_review_status: ReportEvidenceReviewStatus | None
    link_reviewed_by: str | None
    link_reviewed_at: datetime | None
    link_created_by: str | None
    link_created_at: datetime | None


class ReportControlProvenance(BaseModel):
    """Passage and legacy evidence provenance grouped by ISO control."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    control_id: str
    control_title: str | None
    evidence: list[ReportPassageEvidenceProvenance] = Field(default_factory=list)


class ReportEvidence(BaseModel):
    """One evidence reference with its provenance and availability."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    finding_id: str
    document_id: str | None
    document_filename: str | None
    chunk_index: int
    chunk_id: str
    source_quote: str
    start_offset: int
    end_offset: int
    page_number: int | None
    section: str | None
    source_locations: list[ReportSourceLocation] = Field(default_factory=list)
    source_available: bool


class ReportReviewEvent(BaseModel):
    """One human review decision, sourced from the Audit Log."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: str
    actor_user_id: str
    previous_status: str | None
    new_status: str | None
    comment: str | None
    timestamp: datetime


class ReportFinding(BaseModel):
    """A detailed finding with evidence, provenance and review history."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str
    analysis_id: str
    document_id: str | None
    document_filename: str | None
    category: str
    title: str
    description: str
    justification: str
    confidence: float | None
    status: str
    requirement_refs: list[str] = Field(default_factory=list)
    standard_edition: str
    evidence: list[ReportEvidence] = Field(default_factory=list)
    review_history: list[ReportReviewEvent] = Field(default_factory=list)
    has_evidence: bool
    human_reviewed: bool


class ReportDocument(BaseModel):
    """A document included in the assessment scope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    document_id: str
    filename: str
    file_type: str
    extraction_status: str
    available: bool


class ReportAnalysis(BaseModel):
    """A semantic analysis run included in the assessment scope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    analysis_id: str
    analysis_run_id: str
    document_id: str | None
    filename: str
    provider: str
    model: str
    profile_id: str
    profile_version: str
    status: str
    analyzed_chunk_count: int
    finding_count: int


class ExecutiveSummary(BaseModel):
    """Section A — factual counts only, never a compliance percentage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_name: str
    scope_description: str | None
    analyzed_document_count: int
    analysis_count: int
    finding_count: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    status_counts: dict[str, int] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    generated_at: datetime
    report_version: int
    standard_edition: str


class AssessmentScope(BaseModel):
    """Section B — what was and was not available for this assessment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    documents: list[ReportDocument] = Field(default_factory=list)
    analyses: list[ReportAnalysis] = Field(default_factory=list)
    standard_edition: str
    profile_id: str
    profile_version: str
    available_sources: list[str] = Field(default_factory=list)
    unavailable_sources: list[str] = Field(default_factory=list)
    processing_limitations: list[str] = Field(default_factory=list)


class FindingsOverview(BaseModel):
    """Section C — category counts and human review status counts, kept apart."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    status_counts: dict[str, int] = Field(default_factory=dict)


class ReportRisk(BaseModel):
    """One project risk included in the report's risk overview."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_id: str
    title: str
    risk_category: str
    inherent_risk_level: str | None
    treatment_status: str
    last_review_at: datetime | None = None
    next_review_at: datetime | None = None
    review_required: bool = False
    review_reason: str = ""
    reassessment_required: bool = False
    methodology_id: str | None = None
    methodology_version: str | None = None
    appetite_profile_id: str | None = None
    appetite_profile_version: str | None = None
    acceptance_criterion_id: str | None = None
    acceptance_criterion_version: str | None = None
    criterion_status: str = "NOT_AVAILABLE"
    criterion_result: str = "NOT_EVALUATED"
    risk_owner_id: str | None
    source_finding_count: int
    residual_risk_level: str | None
    residual_likelihood: int | None = None
    residual_impact: int | None = None
    residual_confidence: str | None = None
    treatment_effectiveness_result: str | None = None
    acceptance_status: str | None = None
    residual_assessed_at: datetime | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    current_risk_level: str | None = None
    treatment_progress: int = 0
    next_review_at: datetime | None = None
    review_required: bool = False
    overdue_actions: int = 0
    assets: list[ReportAssetContext] = Field(default_factory=list)


class RiskOverview(BaseModel):
    """Risk summary derived from stored risks; never an ISO conformity verdict."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: int
    level_counts: dict[str, int] = Field(default_factory=dict)
    status_counts: dict[str, int] = Field(default_factory=dict)
    risks: list[ReportRisk] = Field(default_factory=list)


class ReportAssetContext(BaseModel):
    """Immutable asset context captured in a report snapshot (TASK 7.6.1).

    Captured at assessment time from the asset registry. Historical snapshots
    keep these values even if the live asset later changes.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str
    asset_code: str
    name: str
    category: str
    business_criticality: str
    information_classification: str
    confidentiality: str
    integrity: str
    availability: str
    relation_type: str
    asset_fingerprint: str


class ReportLimitations(BaseModel):
    """Section F — explicit, factual limitations of this report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    items: list[str] = Field(default_factory=list)


class ReportAssessmentSnapshot(BaseModel):
    """Immutable control assessment state embedded in a report snapshot."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_id: str
    control_id: str
    control_title: str | None
    snapshot_version: int
    schema_version: str
    algorithm_version: str
    status: str
    preliminary_status: str = ""
    rationale: str
    evidence_fingerprint: str
    criteria: list[dict[str, Any]] = Field(default_factory=list)
    criterion_set_id: str | None = None
    criterion_set_version: str | None = None
    criterion_set_fingerprint: str | None = None
    completeness_status: str = ""
    source_verification_status: str = ""
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    soa_version_id: str | None = None
    soa_fingerprint: str | None = None
    soa_workflow_status: str | None = None
    implementation_fingerprint: str | None = None
    implementation_status: str | None = None
    control_owner_id: str | None = None
    effectiveness_result: str | None = None
    approval_status: str
    approved_by: str | None
    approved_at: datetime | None
    created_by: str
    created_at: datetime
    supersedes_snapshot_id: str | None
    finding_ids: list[str] = Field(default_factory=list)
    accepted_evidence_count: int = 0
    stale_source_count: int = 0
    missing_source_count: int = 0
    is_stale: bool = False


class AssessmentReportSnapshot(BaseModel):
    """The immutable, versioned content of an assessment report.

    ``content_fingerprint`` is a SHA-256 over the canonical snapshot with the
    formation timestamp removed, so the same underlying data reproduces the same
    fingerprint (reproducibility) while the report row still records when it was
    formed.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_version: str
    report_id: str | None = None
    report_type: str
    report_title: str
    standard_edition: str
    profile_id: str
    profile_version: str
    generated_at: datetime
    report_version: int
    initiator_user_id: str
    analysis_ids: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    content_fingerprint: str
    executive_summary: ExecutiveSummary
    scope: AssessmentScope
    findings_overview: FindingsOverview
    detailed_findings: list[ReportFinding] = Field(default_factory=list)
    evidence_register: list[ReportEvidence] = Field(default_factory=list)
    evidence_provenance: list[ReportControlProvenance] = Field(default_factory=list)
    excluded_provenance: list[ReportPassageEvidenceProvenance] = Field(
        default_factory=list
    )
    assessment_snapshots: list[ReportAssessmentSnapshot] = Field(default_factory=list)
    risk_overview: RiskOverview | None = None
    limitations: ReportLimitations


class AssessmentReportView(BaseModel):
    """Read-only report metadata plus its validated snapshot."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    report_id: str
    project_id: str
    title: str
    report_type: str
    status: str
    version: int
    supersedes_report_id: str | None
    author_user_id: str
    standard_edition: str
    profile_id: str
    profile_version: str
    created_at: datetime
    snapshot: AssessmentReportSnapshot


class AssessmentReportSummary(BaseModel):
    """Lightweight list row for a project's reports."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    report_id: str
    title: str
    report_type: str
    status: str
    version: int
    supersedes_report_id: str | None
    author_user_id: str
    created_at: datetime
    analysis_count: int
    document_count: int
    finding_count: int
    is_latest: bool


class ReportScopeOption(BaseModel):
    """One selectable document or analysis for report generation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    option_id: str
    label: str
    detail: str


class ReportScopeOptions(BaseModel):
    """Available documents and analyses for a project (UI helper)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    documents: list[ReportScopeOption] = Field(default_factory=list)
    analyses: list[ReportScopeOption] = Field(default_factory=list)


class ReportSources(BaseModel):
    """Traceability index for a report (Section 6 / 7)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    report_id: str
    analysis_ids: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    finding_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    source_location_count: int


class ReportIntegrityError(ValueError):
    """Raised when report source data violates project/integrity invariants."""


class ReportNotFoundError(LookupError):
    """Raised when a report does not exist within the project."""


class ReportSnapshotError(ValueError):
    """Raised when a stored snapshot cannot be validated."""


__all__ = [
    "AssessmentReportSnapshot",
    "AssessmentReportSummary",
    "AssessmentReportView",
    "AssessmentScope",
    "ExecutiveSummary",
    "FindingsOverview",
    "ReportAnalysis",
    "ReportAssessmentSnapshot",
    "ReportControlProvenance",
    "ReportDocument",
    "ReportEvidence",
    "ReportEvidenceReviewStatus",
    "ReportEvidenceType",
    "ReportFinding",
    "ReportIntegrityError",
    "ReportLimitations",
    "ReportNotFoundError",
    "ReportPassageEvidenceProvenance",
    "ReportReviewEvent",
    "ReportRisk",
    "ReportAssetContext",
    "ReportScopeOption",
    "ReportScopeOptions",
    "ReportSnapshotError",
    "ReportSourceIntegrity",
    "ReportSourceLocation",
    "ReportSources",
    "ReportStatus",
    "ReportType",
    "RiskOverview",
]