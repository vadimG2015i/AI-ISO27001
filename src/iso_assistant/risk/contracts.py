"""Risk assessment & treatment domain contracts (TASK 6.3.1).

A Risk is a user-created assessment, independent from a Finding. Contracts are
Pydantic v2 with closed schemas. The numeric methodology lives in
:mod:`iso_assistant.risk.profiles` and is versioned, never hard-coded here.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class RiskLifecycleStatus(str, Enum):
    DRAFT = "DRAFT"
    ASSESSED = "ASSESSED"
    TREATMENT_PLANNED = "TREATMENT_PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_REVIEW = "PENDING_REVIEW"
    TREATED = "TREATED"
    PENDING_ACCEPTANCE = "PENDING_ACCEPTANCE"
    ACCEPTED = "ACCEPTED"
    CLOSED = "CLOSED"


class TreatmentOption(str, Enum):
    MODIFY = "MODIFY"
    AVOID = "AVOID"
    SHARE = "SHARE"
    RETAIN = "RETAIN"


class ImplementationStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TreatmentEffectivenessResult(str, Enum):
    EFFECTIVE = "EFFECTIVE"
    PARTIALLY_EFFECTIVE = "PARTIALLY_EFFECTIVE"
    INEFFECTIVE = "INEFFECTIVE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_REVIEWED = "NOT_REVIEWED"


class RiskAcceptanceDecisionStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RETURNED = "RETURNED"


class ResidualRiskConfidence(str, Enum):
    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TreatmentActionStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class ActionPriority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ReviewFrequency(str, Enum):
    MONTHLY = "MONTHLY"
    QUARTERLY = "QUARTERLY"
    SEMI_ANNUALLY = "SEMI_ANNUALLY"
    ANNUALLY = "ANNUALLY"
    CUSTOM = "CUSTOM"


class ReviewType(str, Enum):
    SCHEDULED = "SCHEDULED"
    EVENT_DRIVEN = "EVENT_DRIVEN"
    POST_TREATMENT = "POST_TREATMENT"
    MANUAL = "MANUAL"
    POST_CHANGE = "POST_CHANGE"
    POST_EFFECTIVENESS = "POST_EFFECTIVENESS"
    POST_RESIDUAL = "POST_RESIDUAL"
    ACCEPTANCE_EXPIRY = "ACCEPTANCE_EXPIRY"


class ReviewTaskStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    RETURNED = "RETURNED"
    CANCELLED = "CANCELLED"


class ReassessmentTriggerStatus(str, Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class GovernanceStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"
    RETIRED = "RETIRED"


class CriterionRuleType(str, Enum):
    MAX_RESIDUAL_LEVEL = "MAX_RESIDUAL_LEVEL"
    MIN_RESIDUAL_CONFIDENCE = "MIN_RESIDUAL_CONFIDENCE"
    QUALITATIVE = "QUALITATIVE"


class CriterionResult(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_EVALUATED = "NOT_EVALUATED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class NotificationType(str, Enum):
    ACTION_DUE_SOON = "ACTION_DUE_SOON"
    ACTION_DUE = "ACTION_DUE"
    ACTION_OVERDUE = "ACTION_OVERDUE"
    ACTION_BLOCKED = "ACTION_BLOCKED"
    REVIEW_DUE = "REVIEW_DUE"
    REVIEW_OVERDUE = "REVIEW_OVERDUE"
    ACCEPTANCE_REVIEW_DUE = "ACCEPTANCE_REVIEW_DUE"


class NotificationStatus(str, Enum):
    UNREAD = "UNREAD"
    READ = "READ"


class EscalationStatus(str, Enum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


class RiskTreatmentView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    treatment_id: str
    risk_id: str
    treatment_option: str
    treatment_plan: str
    responsible_user_id: str | None
    due_date: datetime | None
    implementation_status: str
    expected_residual_likelihood: int | None
    expected_residual_impact: int | None
    residual_risk_level: str | None
    blocked_reason: str = ""
    status_reason: str = ""
    completed_at: datetime | None = None
    latest_effectiveness_result: str = "NOT_REVIEWED"
    effectiveness_review_count: int = 0
    created_at: datetime
    updated_at: datetime


class TreatmentEffectivenessReviewView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    review_id: str
    project_id: str
    risk_id: str
    treatment_id: str
    result: str
    rationale: str
    evidence_ids: list[str] = Field(default_factory=list)
    reviewer_id: str
    reviewed_at: datetime
    next_review_at: datetime | None
    follow_up_required: bool = False


class ResidualRiskAssessmentView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    assessment_id: str
    project_id: str
    risk_id: str
    inherent_likelihood: int | None
    inherent_impact: int | None
    inherent_risk_level: str | None
    current_likelihood: int | None
    current_impact: int | None
    current_risk_level: str | None
    residual_likelihood: int
    residual_impact: int
    residual_risk_level: str
    methodology_id: str
    methodology_version: str
    treatment_ids: list[str] = Field(default_factory=list)
    effectiveness_review_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: str
    rationale: str
    assessed_by: str
    assessed_at: datetime


class RiskAcceptanceDecisionView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: str
    project_id: str
    risk_id: str
    residual_assessment_id: str | None
    status: str
    acceptance_criterion: str
    residual_likelihood: int | None
    residual_impact: int | None
    residual_risk_level: str | None
    residual_acceptable: bool
    methodology_id: str | None = None
    methodology_version: str | None = None
    appetite_profile_id: str | None = None
    appetite_profile_version: str | None = None
    acceptance_criterion_id: str | None = None
    acceptance_criterion_version: str | None = None
    criterion_status: str = "NOT_AVAILABLE"
    criterion_result: str = "NOT_EVALUATED"
    criterion_rule: str = ""
    rationale: str
    evidence_ids: list[str] = Field(default_factory=list)
    treatment_ids: list[str] = Field(default_factory=list)
    submitted_by: str
    submitted_at: datetime
    decided_by: str | None = None
    decided_at: datetime | None = None
    valid_until: datetime | None = None
    review_required: bool = False
    review_reason: str = ""


class RiskReviewView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    review_id: str
    risk_id: str
    reviewer_id: str
    previous_state: str
    new_state: str
    decision: str
    comment: str
    reviewed_at: datetime
    review_type: str = "PERIODIC"
    status: str = "COMPLETED"
    owner_id: str | None = None
    due_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    reason: str = ""
    source_event_type: str = ""
    source_event_id: str | None = None


class ReassessmentTriggerView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    trigger_id: str
    project_id: str
    risk_id: str
    event_type: str
    source_type: str
    source_id: str
    reason: str
    required_action: str
    old_version: str = ""
    new_version: str = ""
    status: str
    created_by: str
    created_at: datetime
    resolved_at: datetime | None = None
    resolved_by: str | None = None
    resolution: str = ""


class RiskAppetiteProfileView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_id: str
    project_id: str
    profile_key: str
    version: str
    name: str
    scope: str
    description: str
    status: str
    author_id: str
    approver_id: str | None = None
    approved_at: datetime | None = None
    effective_from: datetime | None = None
    supersedes_id: str | None = None
    created_at: datetime
    updated_at: datetime


class AcceptanceCriterionView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    criterion_id: str
    project_id: str
    appetite_profile_id: str
    criterion_key: str
    version: str
    meaning: str
    applicability: str
    rule_type: str
    rule_value: str
    basis: str
    source: str
    status: str
    author_id: str
    approver_id: str | None = None
    approved_at: datetime | None = None
    effective_from: datetime | None = None
    supersedes_id: str | None = None
    created_at: datetime
    updated_at: datetime


class ScoringMethodologyVersionView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    methodology_version_id: str
    project_id: str
    methodology_id: str
    version: str
    title: str
    description: str
    calculation_rule: str
    algorithm_version: str
    scope: str
    status: str
    is_active: bool
    author_id: str
    approver_id: str | None = None
    approved_at: datetime | None = None
    effective_from: datetime | None = None
    supersedes_id: str | None = None
    created_at: datetime
    updated_at: datetime


class RiskTreatmentActionView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    action_id: str
    project_id: str
    risk_id: str
    name: str
    description: str
    action_type: str
    expected_result: str
    responsible_user_id: str | None
    planned_start_at: datetime | None
    due_date: datetime | None
    completed_at: datetime | None
    priority: str
    status: str
    progress_percent: int
    comment: str
    blocked_reason: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    overdue: bool


class RiskReviewRecordView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    review_record_id: str
    risk_id: str
    reviewer_id: str
    review_date: datetime
    review_type: str
    review_reason: str
    previous_likelihood: int | None
    previous_impact: int | None
    previous_risk_level: str | None
    new_likelihood: int | None
    new_impact: int | None
    new_risk_level: str | None
    previous_treatment_strategy: str | None
    new_treatment_strategy: str | None
    actions_result: str
    comment: str
    decision: str


class RiskNotificationView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    notification_id: str
    project_id: str
    risk_id: str
    treatment_action_id: str | None
    recipient_id: str
    notification_type: str
    title: str
    message: str
    status: str
    created_at: datetime
    read_at: datetime | None


class RiskEscalationView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    escalation_id: str
    project_id: str
    risk_id: str
    treatment_action_id: str | None
    review_record_id: str | None
    reason: str
    recipient_id: str
    comment: str
    status: str
    created_by: str
    created_at: datetime
    resolved_at: datetime | None
    resolved_by: str | None


class TreatmentProgressView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_id: str
    total_actions: int
    completed_actions: int
    active_actions: int
    blocked_actions: int
    overdue_actions: int
    progress_percent: int
    next_due_at: datetime | None


class RiskView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_id: str
    project_id: str
    title: str
    description: str
    risk_category: str
    source_finding_ids: list[str] = Field(default_factory=list)
    affected_assets: list[str] = Field(default_factory=list)
    threat_description: str
    vulnerability_description: str
    potential_consequences: str
    assessment_methodology_id: str
    assessment_methodology_version: str
    appetite_profile_id: str | None = None
    appetite_profile_version: str | None = None
    likelihood: int | None
    impact: int | None
    inherent_risk_level: str | None
    current_likelihood: int | None = None
    current_impact: int | None = None
    current_risk_level: str | None = None
    residual_likelihood: int | None = None
    residual_impact: int | None = None
    residual_risk_level: str | None = None
    residual_assessed_at: datetime | None = None
    residual_justification: str = ""
    residual_action_ids: list[str] = Field(default_factory=list)
    residual_confidence: str = "INSUFFICIENT_EVIDENCE"
    acceptance_status: str = "NOT_SUBMITTED"
    review_frequency: str = "QUARTERLY"
    review_interval_days: int | None = None
    next_review_at: datetime | None = None
    last_review_at: datetime | None = None
    review_owner_id: str | None = None
    review_required: bool = False
    review_reason: str = ""
    treatment_status: str
    risk_owner_id: str | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    treatments: list[RiskTreatmentView] = Field(default_factory=list)
    treatment_actions: list[RiskTreatmentActionView] = Field(default_factory=list)
    reviews: list[RiskReviewView] = Field(default_factory=list)
    review_records: list[RiskReviewRecordView] = Field(default_factory=list)
    treatment_effectiveness_reviews: list[TreatmentEffectivenessReviewView] = Field(
        default_factory=list
    )
    residual_assessments: list[ResidualRiskAssessmentView] = Field(default_factory=list)
    acceptance_decisions: list[RiskAcceptanceDecisionView] = Field(default_factory=list)
    reassessment_triggers: list[ReassessmentTriggerView] = Field(default_factory=list)


class RiskSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_id: str
    title: str
    risk_category: str
    inherent_risk_level: str | None
    current_risk_level: str | None = None
    residual_risk_level: str | None = None
    residual_likelihood: int | None = None
    residual_impact: int | None = None
    residual_confidence: str = "INSUFFICIENT_EVIDENCE"
    treatment_effectiveness_result: str = "NOT_REVIEWED"
    acceptance_status: str = "NOT_SUBMITTED"
    acceptance_review_required: bool = False
    treatment_status: str
    treatment_progress: int = 0
    treatment_owner_id: str | None = None
    next_review_at: datetime | None = None
    review_required: bool = False
    review_overdue: bool = False
    review_owner_id: str | None = None
    last_review_at: datetime | None = None
    reassessment_required: bool = False
    overdue_actions: int = 0
    risk_owner_id: str | None
    source_finding_count: int
    latest_review_at: datetime | None


class RiskHistoryEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    entry_type: str
    timestamp: datetime
    actor_user_id: str
    action: str
    detail: str


class RiskError(RuntimeError):
    """Base class for risk domain errors (safe messages only)."""


class RiskNotFoundError(LookupError):
    """Raised when a risk does not exist within the project."""


class RiskIntegrityError(RiskError):
    """Raised when source findings or references violate project integrity."""


class RiskTransitionError(RiskError):
    """Raised when a lifecycle transition is not allowed."""


class RiskAcceptanceError(RiskError):
    """Raised when risk acceptance preconditions are not met."""


__all__ = [
    "AcceptanceCriterionView",
    "ActionPriority",
    "CriterionResult",
    "CriterionRuleType",
    "EscalationStatus",
    "GovernanceStatus",
    "ImplementationStatus",
    "NotificationStatus",
    "NotificationType",
    "ReassessmentTriggerStatus",
    "ReassessmentTriggerView",
    "ResidualRiskAssessmentView",
    "ResidualRiskConfidence",
    "ReviewFrequency",
    "ReviewTaskStatus",
    "ReviewType",
    "RiskAcceptanceDecisionStatus",
    "RiskAcceptanceDecisionView",
    "RiskAcceptanceError",
    "RiskAppetiteProfileView",
    "RiskError",
    "RiskEscalationView",
    "RiskHistoryEntry",
    "RiskIntegrityError",
    "RiskLevel",
    "RiskLifecycleStatus",
    "RiskNotFoundError",
    "RiskNotificationView",
    "RiskReviewRecordView",
    "RiskReviewView",
    "RiskSummary",
    "RiskTransitionError",
    "RiskTreatmentActionView",
    "RiskTreatmentView",
    "RiskView",
    "ScoringMethodologyVersionView",
    "TreatmentActionStatus",
    "TreatmentEffectivenessResult",
    "TreatmentOption",
    "TreatmentProgressView",
]