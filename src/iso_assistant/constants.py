"""Domain constants and enumerations for ISO/IEC 27001:2022 Compliance.

Note: In accordance with copyright compliance, this module contains only public
taxonomies, structural clause numbers, standard control identifiers, and domain enums.
No copyrighted verbatim standard text is contained here.
"""

from enum import Enum


class StandardClause(str, Enum):
    """Mandatory Management System clauses in ISO/IEC 27001:2022."""

    CLAUSE_4 = "Clause 4: Context of the Organization"
    CLAUSE_5 = "Clause 5: Leadership"
    CLAUSE_6 = "Clause 6: Planning"
    CLAUSE_7 = "Clause 7: Support"
    CLAUSE_8 = "Clause 8: Operation"
    CLAUSE_9 = "Clause 9: Performance Evaluation"
    CLAUSE_10 = "Clause 10: Improvement"


class AnnexATheme(str, Enum):
    """The 4 reorganized control themes of ISO/IEC 27001:2022 Annex A."""

    ORGANIZATIONAL = "Organizational Controls (A.5)"
    PEOPLE = "People Controls (A.6)"
    PHYSICAL = "Physical Controls (A.7)"
    TECHNOLOGICAL = "Technological Controls (A.8)"


class ComplianceStatus(str, Enum):
    """Compliance assessment result for an individual control or clause.

    Supports both legacy values (Compliant, Partially Compliant, Non-Compliant, Not Applicable)
    and full Phase 3 evidence-first target taxonomy.
    """

    COMPLIANT = "Compliant"
    PARTIALLY_COMPLIANT = "Partially Compliant"
    NON_COMPLIANT = "Non-Compliant"
    NOT_APPLICABLE = "Not Applicable"
    NOT_ASSESSED = "Not Assessed"
    INFORMATION_ABSENT = "Information Absent"
    INSUFFICIENT_EVIDENCE = "Insufficient Evidence"
    OUT_OF_SCOPE = "Out of Scope"


class GapAssessmentWorkflowStatus(str, Enum):
    """Lifecycle workflow state for Gap Assessment evaluations."""

    NOT_ASSESSED = "NOT_ASSESSED"
    AI_DRAFT = "AI_DRAFT"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED_HUMAN = "APPROVED_HUMAN"
    REJECTED_HUMAN = "REJECTED_HUMAN"


class RiskStatus(str, Enum):
    """Lifecycle status of an identified security risk."""

    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    PENDING_EFFECTIVENESS_REVIEW = "Pending Effectiveness Review"
    TREATED = "Treated"
    ACCEPTED = "Accepted"
    CLOSED = "Closed"


class SoAWorkflowStatus(str, Enum):
    """Lifecycle workflow status for Statement of Applicability items."""

    DRAFT = "Draft"
    UNDER_REVIEW = "Under Review"
    APPROVED = "Approved"
    SUPERSEDED = "Superseded"


class UserRole(str, Enum):
    """Role-based access control roles for ISMS management."""

    ANALYST = "ISMS_ANALYST"
    RISK_OWNER = "RISK_OWNER"
    AUDITOR = "ISMS_AUDITOR"
    ADMINISTRATOR = "ADMINISTRATOR"


class Permission(str, Enum):
    """Granular permissions governing compliance actions."""

    VIEW_PROJECT = "VIEW_PROJECT"
    UPLOAD_DOCUMENT = "UPLOAD_DOCUMENT"
    DELETE_DOCUMENT = "DELETE_DOCUMENT"
    RUN_ANALYSIS = "RUN_ANALYSIS"
    REVIEW_GAP_ASSESSMENT = "REVIEW_GAP_ASSESSMENT"
    APPROVE_GAP_ASSESSMENT = "APPROVE_GAP_ASSESSMENT"
    CREATE_RISK = "CREATE_RISK"
    UPDATE_RISK = "UPDATE_RISK"
    ACCEPT_RISK = "ACCEPT_RISK"
    UPDATE_SOA = "UPDATE_SOA"
    VERIFY_SOA = "VERIFY_SOA"
    MANAGE_ASSETS = "MANAGE_ASSETS"
    MANAGE_ISMS_GOVERNANCE = "MANAGE_ISMS_GOVERNANCE"
    REVIEW_ISMS_GOVERNANCE = "REVIEW_ISMS_GOVERNANCE"
    MANAGE_INTERNAL_AUDITS = "MANAGE_INTERNAL_AUDITS"
    CONDUCT_INTERNAL_AUDIT = "CONDUCT_INTERNAL_AUDIT"
    APPROVE_INTERNAL_AUDIT = "APPROVE_INTERNAL_AUDIT"
    MANAGE_NONCONFORMITIES = "MANAGE_NONCONFORMITIES"
    MANAGE_CORRECTIVE_ACTIONS = "MANAGE_CORRECTIVE_ACTIONS"
    VERIFY_CORRECTIVE_ACTION = "VERIFY_CORRECTIVE_ACTION"
    PREPARE_MANAGEMENT_REVIEW = "PREPARE_MANAGEMENT_REVIEW"
    APPROVE_MANAGEMENT_REVIEW = "APPROVE_MANAGEMENT_REVIEW"
    ADMIN_CONFIG = "ADMIN_CONFIG"
    RESTORE_EXECUTE = "RESTORE_EXECUTE"


# Mapping from UserRole to granted Permissions
ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.ANALYST: {
        Permission.VIEW_PROJECT,
        Permission.UPLOAD_DOCUMENT,
        Permission.DELETE_DOCUMENT,
        Permission.RUN_ANALYSIS,
        Permission.CREATE_RISK,
        Permission.UPDATE_RISK,
        Permission.UPDATE_SOA,
        Permission.MANAGE_ASSETS,
        Permission.MANAGE_ISMS_GOVERNANCE,
        Permission.MANAGE_INTERNAL_AUDITS,
        Permission.MANAGE_NONCONFORMITIES,
        Permission.MANAGE_CORRECTIVE_ACTIONS,
        Permission.PREPARE_MANAGEMENT_REVIEW,
    },
    UserRole.RISK_OWNER: {
        Permission.VIEW_PROJECT,
        Permission.CREATE_RISK,
        Permission.UPDATE_RISK,
        Permission.ACCEPT_RISK,
        Permission.MANAGE_ASSETS,
    },
    UserRole.AUDITOR: {
        Permission.VIEW_PROJECT,
        Permission.REVIEW_GAP_ASSESSMENT,
        Permission.APPROVE_GAP_ASSESSMENT,
        Permission.VERIFY_SOA,
        Permission.REVIEW_ISMS_GOVERNANCE,
        Permission.CONDUCT_INTERNAL_AUDIT,
        Permission.APPROVE_INTERNAL_AUDIT,
        Permission.VERIFY_CORRECTIVE_ACTION,
        Permission.APPROVE_MANAGEMENT_REVIEW,
    },
    UserRole.ADMINISTRATOR: set(Permission),
}


class MembershipStatus(str, Enum):
    """Lifecycle status of a user's membership in a project."""

    ACTIVE = "ACTIVE"
    INVITED = "INVITED"
    SUSPENDED = "SUSPENDED"
    REVOKED = "REVOKED"


class AuthMethod(str, Enum):
    """Authentication method associated with a local user identity."""

    LOCAL_PASSWORD = "LOCAL_PASSWORD"
    OIDC = "OIDC"
    LDAP = "LDAP"


class SecurityEventType(str, Enum):
    """Security events recorded outside the project-scoped compliance audit log."""

    LOGIN_SUCCEEDED = "LOGIN_SUCCEEDED"
    LOGIN_FAILED = "LOGIN_FAILED"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    LOGOUT = "LOGOUT"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    PASSWORD_RESET_BY_ADMIN = "PASSWORD_RESET_BY_ADMIN"
    ADMIN_BOOTSTRAPPED = "ADMIN_BOOTSTRAPPED"
    USER_CREATED = "USER_CREATED"
    USER_ACTIVATED = "USER_ACTIVATED"
    USER_DEACTIVATED = "USER_DEACTIVATED"
    MEMBERSHIP_GRANTED = "MEMBERSHIP_GRANTED"
    MEMBERSHIP_REVOKED = "MEMBERSHIP_REVOKED"
    ROLE_CHANGED = "ROLE_CHANGED"


class RiskLikelihood(int, Enum):
    """Likelihood rating 1-5 aligned with ISO 27005 5x5 matrix."""

    RARE = 1
    UNLIKELY = 2
    POSSIBLE = 3
    LIKELY = 4
    ALMOST_CERTAIN = 5


class RiskImpact(int, Enum):
    """Impact rating 1-5 aligned with ISO 27005 5x5 matrix."""

    INSIGNIFICANT = 1
    MINOR = 2
    MODERATE = 3
    MAJOR = 4
    CATASTROPHIC = 5


# Descriptive text definitions for 5x5 Likelihood and Impact scales
LIKELIHOOD_DESCRIPTIONS: dict[int, str] = {
    1: "Rare: May occur only in exceptional circumstances (e.g. once every 5+ years)",
    2: "Unlikely: Could occur at some time (e.g. once every 2-5 years)",
    3: "Possible: Might occur at some time (e.g. once a year)",
    4: "Likely: Will probably occur in most circumstances (e.g. multiple times per year)",
    5: "Almost Certain: Expected to occur in most circumstances (e.g. monthly or continuous)",
}

IMPACT_DESCRIPTIONS: dict[int, str] = {
    1: "Insignificant: Negligible financial, operational, or legal impact; no data breach",
    2: "Minor: Minor localized disruption; minor non-sensitive data exposure; low financial loss",
    3: "Moderate: Noticeable operational disruption; localized customer impact; moderate breach",
    4: "Major: Severe operational stoppage; regulatory violation; significant breach of confidential data",
    5: "Catastrophic: Long-term business insolvency; severe regulatory fines; catastrophic multi-system breach",
}


class ReviewStatus(str, Enum):
    """Lifecycle state separating AI-generated assessments from human approvals."""

    AI_DRAFT = "AI Draft"
    UNDER_REVIEW = "Under Review"
    APPROVED_HUMAN = "Human Approved"
    REJECTED_HUMAN = "Human Rejected"


class RiskTreatmentStrategy(str, Enum):
    """ISO 27005 / ISO 31000 aligned risk treatment strategies."""

    MITIGATE = "Mitigate"
    AVOID = "Avoid"
    TRANSFER = "Transfer"
    ACCEPT = "Accept"


class CIAProperty(str, Enum):
    """Information security properties."""

    CONFIDENTIALITY = "Confidentiality"
    INTEGRITY = "Integrity"
    AVAILABILITY = "Availability"
    CONFIDENTIALITY_INTEGRITY = "Confidentiality & Integrity"
    ALL = "Confidentiality, Integrity & Availability"


class AssetCategory(str, Enum):
    """Extensible information-asset categories (TASK 7.6.1).

    Categories are a controlled taxonomy, not a risk score. New categories can be
    added without changing asset business logic; the service treats the value as
    an opaque, validated string.
    """

    INFORMATION_DATA = "Information / Data"
    APPLICATION_SOFTWARE = "Application / Software"
    HARDWARE = "Hardware"
    INFRASTRUCTURE = "Infrastructure"
    NETWORK = "Network"
    CLOUD_SERVICE = "Cloud Service"
    BUSINESS_PROCESS = "Business Process"
    SERVICE = "Service"
    PERSONNEL_HUMAN_RESOURCE = "Personnel / Human Resource"
    THIRD_PARTY_SUPPLIER = "Third-party / Supplier"
    PHYSICAL_ASSET = "Physical Asset"
    OTHER = "Other"


class AssetLifecycleStatus(str, Enum):
    """Lifecycle states for an information asset (TASK 7.6.1)."""

    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    UNDER_REVIEW = "UNDER_REVIEW"
    INACTIVE = "INACTIVE"
    DISPOSED = "DISPOSED"


class AssetCriticality(str, Enum):
    """Qualitative business criticality (no invented numeric scale)."""

    VERY_LOW = "Very Low"
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class InformationClassification(str, Enum):
    """Information classification label for an asset."""

    PUBLIC = "Public"
    INTERNAL = "Internal"
    CONFIDENTIAL = "Confidential"
    RESTRICTED = "Restricted"


class AssetRelationshipType(str, Enum):
    """Managed relationship types between assets (TASK 7.6.1)."""

    PARENT_CHILD = "PARENT_CHILD"
    DEPENDS_ON = "DEPENDS_ON"
    HOSTED_ON = "HOSTED_ON"
    SUPPORTS = "SUPPORTS"
    CONTAINS_STORES_DATA = "CONTAINS_STORES_DATA"
    CONNECTED_TO = "CONNECTED_TO"


class AssetRiskRelationType(str, Enum):
    """Relation type stored on an Asset-Risk link."""

    AFFECTS = "AFFECTS"
    DEPENDS_ON = "DEPENDS_ON"
    SUPPORTS = "SUPPORTS"
    CONTAINS = "CONTAINS"
    OTHER = "OTHER"


# Explicit, auditable lifecycle transitions. Any transition not listed is rejected.
ASSET_STATUS_TRANSITIONS: dict[str, set[str]] = {
    AssetLifecycleStatus.DRAFT.value: {
        AssetLifecycleStatus.ACTIVE.value,
        AssetLifecycleStatus.INACTIVE.value,
        AssetLifecycleStatus.DISPOSED.value,
    },
    AssetLifecycleStatus.ACTIVE.value: {
        AssetLifecycleStatus.UNDER_REVIEW.value,
        AssetLifecycleStatus.INACTIVE.value,
        AssetLifecycleStatus.DISPOSED.value,
    },
    AssetLifecycleStatus.UNDER_REVIEW.value: {
        AssetLifecycleStatus.ACTIVE.value,
        AssetLifecycleStatus.INACTIVE.value,
        AssetLifecycleStatus.DISPOSED.value,
    },
    AssetLifecycleStatus.INACTIVE.value: {
        AssetLifecycleStatus.ACTIVE.value,
        AssetLifecycleStatus.DISPOSED.value,
    },
    AssetLifecycleStatus.DISPOSED.value: set(),
}


class AuditAction(str, Enum):
    """Action types recorded in the tamper-evident audit log."""

    INTERNAL_AUDIT_PROGRAM_CREATED = "INTERNAL_AUDIT_PROGRAM_CREATED"
    INTERNAL_AUDIT_PROGRAM_APPROVED = "INTERNAL_AUDIT_PROGRAM_APPROVED"
    INTERNAL_AUDIT_ENGAGEMENT_CREATED = "INTERNAL_AUDIT_ENGAGEMENT_CREATED"
    INTERNAL_AUDIT_ENGAGEMENT_APPROVED = "INTERNAL_AUDIT_ENGAGEMENT_APPROVED"
    INTERNAL_AUDIT_ENGAGEMENT_STARTED = "INTERNAL_AUDIT_ENGAGEMENT_STARTED"
    INTERNAL_AUDIT_ASSIGNMENT_CREATED = "INTERNAL_AUDIT_ASSIGNMENT_CREATED"
    INTERNAL_AUDIT_CRITERION_RECORDED = "INTERNAL_AUDIT_CRITERION_RECORDED"
    INTERNAL_AUDIT_FINDING_CREATED = "INTERNAL_AUDIT_FINDING_CREATED"
    INTERNAL_AUDIT_FINDING_DISPOSITIONED = "INTERNAL_AUDIT_FINDING_DISPOSITIONED"
    INTERNAL_AUDIT_FINDING_CLOSED = "INTERNAL_AUDIT_FINDING_CLOSED"
    INTERNAL_AUDIT_REPORT_COMPLETED = "INTERNAL_AUDIT_REPORT_COMPLETED"
    NONCONFORMITY_CREATED = "NONCONFORMITY_CREATED"
    NONCONFORMITY_UPDATED = "NONCONFORMITY_UPDATED"
    CORRECTIVE_ACTION_CREATED = "CORRECTIVE_ACTION_CREATED"
    CORRECTIVE_ACTION_IMPLEMENTED = "CORRECTIVE_ACTION_IMPLEMENTED"
    CORRECTIVE_ACTION_VERIFIED = "CORRECTIVE_ACTION_VERIFIED"
    NONCONFORMITY_CLOSED = "NONCONFORMITY_CLOSED"
    NONCONFORMITY_REOPENED = "NONCONFORMITY_REOPENED"
    MANAGEMENT_REVIEW_CREATED = "MANAGEMENT_REVIEW_CREATED"
    MANAGEMENT_REVIEW_SNAPSHOT_CAPTURED = "MANAGEMENT_REVIEW_SNAPSHOT_CAPTURED"
    MANAGEMENT_REVIEW_HELD = "MANAGEMENT_REVIEW_HELD"
    MANAGEMENT_REVIEW_APPROVED = "MANAGEMENT_REVIEW_APPROVED"
    MANAGEMENT_REVIEW_DECISION_CREATED = "MANAGEMENT_REVIEW_DECISION_CREATED"
    MANAGEMENT_REVIEW_DECISION_LINKED = "MANAGEMENT_REVIEW_DECISION_LINKED"
    MANAGEMENT_REVIEW_DECISION_UPDATED = "MANAGEMENT_REVIEW_DECISION_UPDATED"
    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    DOCUMENT_DELETE = "DOCUMENT_DELETE"
    PROJECT_CREATED = "PROJECT_CREATED"
    ASSESSMENT_AI_GENERATED = "ASSESSMENT_AI_GENERATED"
    ASSESSMENT_HUMAN_APPROVED = "ASSESSMENT_HUMAN_APPROVED"
    ASSESSMENT_HUMAN_REVISED = "ASSESSMENT_HUMAN_REVISED"
    ASSESSMENT_HUMAN_REJECTED = "ASSESSMENT_HUMAN_REJECTED"
    ASSESSMENT_REPORT_GENERATED = "ASSESSMENT_REPORT_GENERATED"
    ASSESSMENT_REPORT_EXPORTED = "ASSESSMENT_REPORT_EXPORTED"
    ASSESSMENT_REPORT_EXPORT_DOWNLOADED = "ASSESSMENT_REPORT_EXPORT_DOWNLOADED"
    ASSESSMENT_REPORT_EXPORT_FAILED = "ASSESSMENT_REPORT_EXPORT_FAILED"
    RISK_CREATED = "RISK_CREATED"
    RISK_ASSESSED = "RISK_ASSESSED"
    RISK_TREATMENT_PLANNED = "RISK_TREATMENT_PLANNED"
    RISK_SUBMITTED_FOR_REVIEW = "RISK_SUBMITTED_FOR_REVIEW"
    RISK_TREATMENT_REVIEWED = "RISK_TREATMENT_REVIEWED"
    RISK_ACCEPTED = "RISK_ACCEPTED"
    RISK_CLOSED = "RISK_CLOSED"
    RISK_FINDING_LINKED = "RISK_FINDING_LINKED"
    RISK_FINDING_UNLINKED = "RISK_FINDING_UNLINKED"
    TREATMENT_ACTION_CREATED = "TREATMENT_ACTION_CREATED"
    TREATMENT_ACTION_UPDATED = "TREATMENT_ACTION_UPDATED"
    TREATMENT_ACTION_ASSIGNED = "TREATMENT_ACTION_ASSIGNED"
    TREATMENT_ACTION_STATUS_CHANGED = "TREATMENT_ACTION_STATUS_CHANGED"
    TREATMENT_ACTION_COMPLETED = "TREATMENT_ACTION_COMPLETED"
    TREATMENT_ACTION_BLOCKED = "TREATMENT_ACTION_BLOCKED"
    RISK_REVIEW_SCHEDULED = "RISK_REVIEW_SCHEDULED"
    RISK_REVIEW_PERFORMED = "RISK_REVIEW_PERFORMED"
    RESIDUAL_RISK_ASSESSED = "RESIDUAL_RISK_ASSESSED"
    RISK_ACCEPTANCE_REVIEWED = "RISK_ACCEPTANCE_REVIEWED"
    RISK_ESCALATED = "RISK_ESCALATED"
    RISK_ESCALATION_RESOLVED = "RISK_ESCALATION_RESOLVED"
    RISK_UPDATED = "RISK_UPDATED"
    RISK_TREATED = "RISK_TREATED"
    RISK_AI_DRAFT_GENERATED = "RISK_AI_DRAFT_GENERATED"
    RISK_AI_DRAFT_FAILED = "RISK_AI_DRAFT_FAILED"
    SOA_INITIALIZED = "SOA_INITIALIZED"
    SOA_DECISION_UPDATED = "SOA_DECISION_UPDATED"
    SOA_VERIFIED = "SOA_VERIFIED"
    CONTROL_MAPPED = "CONTROL_MAPPED"
    WORKFLOW_STARTED = "WORKFLOW_STARTED"
    WORKFLOW_COMPLETED = "WORKFLOW_COMPLETED"
    WORKFLOW_FAILED = "WORKFLOW_FAILED"
    WORKFLOW_RECOVERED = "WORKFLOW_RECOVERED"
    DATA_LIFECYCLE_DELETION = "DATA_LIFECYCLE_DELETION"
    DATA_FILE_QUARANTINED = "DATA_FILE_QUARANTINED"
    DOCUMENT_CLASSIFIED = "DOCUMENT_CLASSIFIED"
    DOCUMENT_CLASSIFICATION_CORRECTED = "DOCUMENT_CLASSIFICATION_CORRECTED"
    DOCUMENT_INDEXED = "DOCUMENT_INDEXED"
    EVIDENCE_CREATED_FROM_PASSAGE = "EVIDENCE_CREATED_FROM_PASSAGE"
    EVIDENCE_SUGGESTED = "EVIDENCE_SUGGESTED"
    EVIDENCE_ACCEPTED = "EVIDENCE_ACCEPTED"
    EVIDENCE_REJECTED = "EVIDENCE_REJECTED"
    EVIDENCE_CONTROL_ASSOCIATED = "EVIDENCE_CONTROL_ASSOCIATED"
    EVIDENCE_CONTROL_REMOVED = "EVIDENCE_CONTROL_REMOVED"
    ASSET_CREATED = "ASSET_CREATED"
    ASSET_UPDATED = "ASSET_UPDATED"
    ASSET_STATUS_CHANGED = "ASSET_STATUS_CHANGED"
    ASSET_ARCHIVED = "ASSET_ARCHIVED"
    ASSET_RELATIONSHIP_ADDED = "ASSET_RELATIONSHIP_ADDED"
    ASSET_RELATIONSHIP_REMOVED = "ASSET_RELATIONSHIP_REMOVED"
    ASSET_RISK_LINKED = "ASSET_RISK_LINKED"
    ASSET_RISK_UNLINKED = "ASSET_RISK_UNLINKED"
    ASSET_CONTROL_LINKED = "ASSET_CONTROL_LINKED"
    ASSET_CONTROL_UNLINKED = "ASSET_CONTROL_UNLINKED"
    ASSET_EVIDENCE_LINKED = "ASSET_EVIDENCE_LINKED"
    ASSET_EVIDENCE_UNLINKED = "ASSET_EVIDENCE_UNLINKED"
    JOURNEY_CREATED = "JOURNEY_CREATED"
    JOURNEY_STARTED = "JOURNEY_STARTED"
    JOURNEY_STAGE_STARTED = "JOURNEY_STAGE_STARTED"
    JOURNEY_STAGE_COMPLETED = "JOURNEY_STAGE_COMPLETED"
    JOURNEY_STAGE_SKIPPED = "JOURNEY_STAGE_SKIPPED"
    JOURNEY_STAGE_FAILED = "JOURNEY_STAGE_FAILED"
    JOURNEY_WAITING_FOR_USER = "JOURNEY_WAITING_FOR_USER"
    JOURNEY_PAUSED = "JOURNEY_PAUSED"
    JOURNEY_RESUMED = "JOURNEY_RESUMED"
    JOURNEY_RECOVERY_REQUIRED = "JOURNEY_RECOVERY_REQUIRED"
    JOURNEY_CANCELLED = "JOURNEY_CANCELLED"
    JOURNEY_COMPLETED = "JOURNEY_COMPLETED"
    ISMS_OBJECTIVE_CREATED = "ISMS_OBJECTIVE_CREATED"
    ISMS_OBJECTIVE_UPDATED = "ISMS_OBJECTIVE_UPDATED"
    ISMS_OBJECTIVE_APPROVED = "ISMS_OBJECTIVE_APPROVED"
    ISMS_OBJECTIVE_STATUS_CHANGED = "ISMS_OBJECTIVE_STATUS_CHANGED"
    ISMS_OBJECTIVE_LINKED = "ISMS_OBJECTIVE_LINKED"
    ISMS_METRIC_CREATED = "ISMS_METRIC_CREATED"
    ISMS_METRIC_UPDATED = "ISMS_METRIC_UPDATED"
    ISMS_MEASUREMENT_RECORDED = "ISMS_MEASUREMENT_RECORDED"
    ISMS_MEASUREMENT_VERIFIED = "ISMS_MEASUREMENT_VERIFIED"


class RiskLevel(str, Enum):
    """Qualitative risk categorization based on inherent/residual score."""

    VERY_LOW = "Very Low"  # 1 - 4
    LOW = "Low"  # 5 - 8
    MEDIUM = "Medium"  # 9 - 14
    HIGH = "High"  # 15 - 19
    CRITICAL = "Critical"  # 20 - 25


def calculate_risk_level(score: int) -> RiskLevel:
    """Classify a 1-25 risk score into a qualitative risk band."""
    if score >= 20:
        return RiskLevel.CRITICAL
    if score >= 15:
        return RiskLevel.HIGH
    if score >= 9:
        return RiskLevel.MEDIUM
    if score >= 5:
        return RiskLevel.LOW
    return RiskLevel.VERY_LOW
