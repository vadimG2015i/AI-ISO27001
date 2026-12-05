# Source appendix: TASK_6_4_4_FULL_SOURCES_PART_1_SOURCE.md


## `src/iso_assistant/config.py`

````python
"""Application configuration module.

Defines strongly-typed configuration settings using Pydantic Settings,
supporting loading from environment variables, .env files, and runtime overrides.
"""

from pathlib import Path

from pydantic import AliasChoices, Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class DatabaseConfigurationError(RuntimeError):
    """Raised when database configuration cannot initialize the SQLAlchemy engine."""


class Settings(BaseSettings):
    """Global application settings and security thresholds."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # General
    app_name: str = Field(
        default="AI ISO 27001 Compliance Assistant",
        description="Application display name",
    )
    debug: bool = Field(
        default=False, description="Enable debug mode and verbose logging"
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    log_format: str = Field(
        default="text", description="Operational logging format (text or json)"
    )

    # Storage & Persistence (SQLite initial database)
    database_url: str = Field(
        default=f"sqlite:///{BASE_DIR}/data/app.db",
        min_length=1,
        description="SQLAlchemy database connection URI (SQLite default)",
    )
    upload_dir: Path = Field(
        default=BASE_DIR / "data" / "uploads",
        description="Local directory for temporary or persistent storage of uploaded files",
    )
    export_dir: Path = Field(
        default=BASE_DIR / "data" / "exports",
        description="Local directory for generated assessment report export artifacts",
    )
    standards_dir: Path = Field(
        default=BASE_DIR / "data" / "standards",
        description="Directory containing non-copyrighted structural standard references",
    )
    backup_root: Path = Field(
        default=BASE_DIR / "data" / "backups",
        description="Root directory that contains Backup Sets",
    )
    restore_staging_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-staging",
        description="Parent directory for isolated restore staging candidates",
    )
    restore_safety_backup_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-safety",
        description="Parent directory for pre-activation safety Backup Sets",
    )
    restore_recovery_journal: Path = Field(
        default=BASE_DIR / "data" / "restore-journal.jsonl",
        description="External append-only recovery journal path",
    )

    # Backup & Restore Operational Readiness (Stage 5.3)
    # All automation is disabled by default. Enabling scheduling, retention or
    # drills requires explicit administrative configuration; the application
    # never deletes backups or runs drills implicitly.
    backup_operations_dir: Path = Field(
        default=BASE_DIR / "data" / "operations",
        description="Directory for the append-only operations log, scheduler "
        "state, notifications, and inter-process operation locks",
    )
    backup_scheduler_enabled: bool = Field(
        default=False,
        description="Enable the Backup scheduler tick (still requires "
        "BACKUP_SCHEDULER_ADMIN_ENABLED to actually run)",
    )
    backup_scheduler_admin_enabled: bool = Field(
        default=False,
        description="Explicit administrative approval for automatic Backup. "
        "This is an operator assertion, not a technical write/quiescence gate.",
    )
    backup_schedule: str = Field(
        default="daily",
        description="Backup schedule frequency: 'daily' or 'weekly'",
    )
    backup_schedule_time: str = Field(
        default="02:00",
        description="Backup time of day in HH:MM (24h), interpreted in BACKUP_TIMEZONE",
    )
    backup_schedule_weekday: int = Field(
        default=0,
        ge=0,
        le=6,
        description="Weekday for weekly schedule (0=Monday .. 6=Sunday)",
    )
    backup_timezone: str = Field(
        default="UTC",
        description="IANA timezone name used for schedule evaluation",
    )
    backup_retention_enabled: bool = Field(
        default=False,
        description="Enable retention evaluation. When disabled, automatic "
        "deletion is forbidden.",
    )
    backup_retention_min_count: int = Field(
        default=3,
        ge=1,
        description="Minimum number of Backup Sets always retained",
    )
    backup_retention_max_age_days: int | None = Field(
        default=None,
        ge=1,
        description="Optional maximum Backup Set age in days (None disables age limit)",
    )
    backup_retention_max_storage_bytes: int | None = Field(
        default=None,
        ge=1,
        description="Optional maximum total Backup Set storage in bytes (None disables)",
    )
    restore_drill_enabled: bool = Field(
        default=False,
        description="Enable scheduled Restore Drills (manual drills remain available)",
    )
    restore_drill_interval_hours: int = Field(
        default=168,
        ge=1,
        description="Minimum interval between automatic Restore Drills in hours",
    )
    restore_drill_root: Path = Field(
        default=BASE_DIR / "data" / "restore-drills",
        description="Parent directory for isolated Restore Drill artifacts",
    )
    operational_notification_enabled: bool = Field(
        default=True,
        description="Enable internal operational notifications for administrators",
    )
    operational_notification_dedup_seconds: int = Field(
        default=3600,
        ge=0,
        description="Deduplication window in seconds for identical notifications",
    )

    # Data Integrity & Lifecycle Management (Milestone 6.4.4)
    data_integrity_quarantine_dir: Path = Field(
        default=BASE_DIR / "data" / "quarantine",
        description="Destination directory for orphan files moved during "
        "controlled reconciliation. Files are never deleted automatically.",
    )

    # File Upload Security Settings
    max_file_size_bytes: int = Field(
        default=25 * 1024 * 1024,  # 25 MB
        gt=0,
        description="Maximum allowed upload file size in bytes",
    )
    allowed_extensions: tuple[str, ...] = Field(
        default=(".pdf", ".docx", ".xlsx"),
        description="Permitted document file extensions",
    )
    allowed_mime_types: tuple[str, ...] = Field(
        default=(
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        description="Permitted MIME types verified against file headers",
    )

    # AI / LLM Configuration (Optional & Configurable)
    llm_provider: str = Field(
        default="mock",
        validation_alias=AliasChoices("AI_PROVIDER", "LLM_PROVIDER", "llm_provider"),
        description=(
            "Active AI provider backend. Supported: 'mock' (explicit test/local mode) and 'ollama'. "
            "Unsupported providers fail closed."
        ),
    )
    llm_model: str = Field(
        default="mock-audit-v1",
        validation_alias=AliasChoices("OLLAMA_MODEL", "LLM_MODEL", "llm_model"),
        description="Model identifier to invoke for the configured provider",
    )
    llm_temperature: float = Field(
        default=0.1,
        ge=0.0,
        description="Sampling temperature for deterministic audit output",
    )
    llm_request_timeout: int = Field(
        default=60,
        gt=0,
        description="Legacy LLM request timeout (seconds); retained for compatibility",
    )

    # Local Authentication & Session Policy
    auth_password_min_length: int = Field(
        default=12,
        ge=8,
        description="Minimum accepted password length for local accounts",
    )
    auth_password_max_length: int = Field(
        default=128,
        ge=1,
        description="Maximum accepted password length; bounds input processing cost",
    )
    auth_max_failed_logins: int = Field(
        default=5,
        ge=1,
        description="Consecutive failed local logins before the account is locked",
    )
    auth_lockout_minutes: int = Field(
        default=15,
        ge=1,
        description="Duration of the local login lockout window",
    )
    auth_session_ttl_minutes: int = Field(
        default=720,
        ge=1,
        description="Lifetime of a newly issued server-side auth session",
    )
    auth_argon2_time_cost: int = Field(
        default=3, ge=1, description="Argon2id time cost"
    )
    auth_argon2_memory_cost_kib: int = Field(
        default=64 * 1024,
        ge=8,
        description="Argon2id memory cost in KiB",
    )
    auth_argon2_parallelism: int = Field(
        default=2, ge=1, description="Argon2id parallelism lanes"
    )
    auth_argon2_hash_len: int = Field(
        default=32, ge=16, description="Argon2id output length in bytes"
    )
    auth_argon2_salt_len: int = Field(
        default=16, ge=8, description="Argon2id salt length in bytes"
    )

    # Provider Credentials / Endpoints (Optional unless required by selected provider)
    openai_api_key: str | None = Field(
        default=None, description="OpenAI API Key (unsupported provider in this build)"
    )
    gemini_api_key: str | None = Field(
        default=None,
        description="Google Gemini API Key (unsupported provider in this build)",
    )
    anthropic_api_key: str | None = Field(
        default=None,
        description="Anthropic API Key (unsupported provider in this build)",
    )
    ollama_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
        description="Ollama server base URL, e.g. http://192.168.1.100:11434",
    )
    ollama_connect_timeout: float = Field(
        default=10.0,
        gt=0,
        validation_alias=AliasChoices(
            "OLLAMA_CONNECT_TIMEOUT", "ollama_connect_timeout"
        ),
        description="Ollama HTTP connect timeout in seconds",
    )
    ollama_read_timeout: float = Field(
        default=180.0,
        gt=0,
        validation_alias=AliasChoices("OLLAMA_READ_TIMEOUT", "ollama_read_timeout"),
        description="Ollama HTTP read/write timeout in seconds",
    )
    azure_openai_endpoint: str | None = Field(
        default=None,
        description="Azure OpenAI Endpoint (unsupported provider in this build)",
    )
    azure_openai_api_key: str | None = Field(
        default=None,
        description="Azure OpenAI Key (unsupported provider in this build)",
    )

    @field_validator("auth_password_max_length")
    @classmethod
    def _validate_password_length_order(cls, value: int, info: ValidationInfo) -> int:
        min_length = info.data.get("auth_password_min_length")
        if min_length is not None and value < min_length:
            raise ValueError(
                "AUTH_PASSWORD_MAX_LENGTH must be greater than or equal to "
                "AUTH_PASSWORD_MIN_LENGTH."
            )
        return value

    @field_validator("backup_schedule")
    @classmethod
    def _validate_backup_schedule(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in {"daily", "weekly"}:
            raise ValueError("BACKUP_SCHEDULE must be 'daily' or 'weekly'.")
        return normalized

    @field_validator("backup_schedule_time")
    @classmethod
    def _validate_backup_schedule_time(cls, value: str) -> str:
        text = (value or "").strip()
        parts = text.split(":")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ValueError("BACKUP_SCHEDULE_TIME must be in HH:MM (24h) format.")
        hour, minute = int(parts[0]), int(parts[1])
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("BACKUP_SCHEDULE_TIME must be a valid 24h time.")
        return f"{hour:02d}:{minute:02d}"

    @field_validator("backup_timezone")
    @classmethod
    def _validate_backup_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        name = (value or "").strip()
        if not name:
            raise ValueError("BACKUP_TIMEZONE must be a non-empty IANA timezone name.")
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(
                f"BACKUP_TIMEZONE {value!r} is not a valid IANA timezone."
            ) from None
        return name


settings = Settings()

````


## `src/iso_assistant/constants.py`

````python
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
    },
    UserRole.RISK_OWNER: {
        Permission.VIEW_PROJECT,
        Permission.CREATE_RISK,
        Permission.UPDATE_RISK,
        Permission.ACCEPT_RISK,
    },
    UserRole.AUDITOR: {
        Permission.VIEW_PROJECT,
        Permission.REVIEW_GAP_ASSESSMENT,
        Permission.APPROVE_GAP_ASSESSMENT,
        Permission.VERIFY_SOA,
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


class AuditAction(str, Enum):
    """Action types recorded in the tamper-evident audit log."""

    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    DOCUMENT_DELETE = "DOCUMENT_DELETE"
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

````


## `src/iso_assistant/services/__init__.py`

````python
"""Core business services for compliance document processing, gap assessment, and risk management."""

from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import (
    AssessmentReportService,
    ReportSnapshotBuilder,
)
from iso_assistant.services.automation_center_service import (
    AutomationCenterService,
    WorkflowCatalogueEntry,
    WorkflowNotRegisteredError,
)
from iso_assistant.services.automation_service import (
    AutomationService,
    AutomationServiceError,
    InvalidExecutionContextError,
)
from iso_assistant.services.data_integrity_service import (
    DataIntegrityService,
    IntegrityInventory,
    IntegrityIssue,
    IntegrityIssueCode,
)
from iso_assistant.services.data_lifecycle_service import (
    DataLifecycleService,
    DeletionPlan,
    DeletionResult,
    DependencyReport,
    ReconciliationPlan,
    ReconciliationResult,
    lifecycle_map,
)
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.gap_analysis import GapAnalysisService
from iso_assistant.services.report_service import ReportService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.services.risk_service import RiskService
from iso_assistant.services.workflow_history_service import (
    WorkflowHistoryService,
    WorkflowRunNotFoundError,
)
from iso_assistant.services.workflow_persistence_observer import (
    DatabasePersistenceObserver,
)
from iso_assistant.services.workflow_recovery_service import (
    RECOVERY_ACTIVE,
    RECOVERY_INTERRUPTED,
    RECOVERY_NONE,
    RECOVERY_UNKNOWN,
    WorkflowRecoveryService,
    WorkflowRunRecoveryDiagnostics,
)

__all__ = [
    "RECOVERY_ACTIVE",
    "RECOVERY_INTERRUPTED",
    "RECOVERY_NONE",
    "RECOVERY_UNKNOWN",
    "AssessmentReportExportService",
    "AssessmentReportService",
    "AutomationCenterService",
    "AutomationService",
    "AutomationServiceError",
    "DataIntegrityService",
    "DataLifecycleService",
    "DatabasePersistenceObserver",
    "DeletionPlan",
    "DeletionResult",
    "DependencyReport",
    "DocumentService",
    "GapAnalysisService",
    "IntegrityInventory",
    "IntegrityIssue",
    "IntegrityIssueCode",
    "InvalidExecutionContextError",
    "ReconciliationPlan",
    "ReconciliationResult",
    "ReportService",
    "ReportSnapshotBuilder",
    "RiskAssessmentService",
    "RiskService",
    "WorkflowCatalogueEntry",
    "WorkflowHistoryService",
    "WorkflowNotRegisteredError",
    "WorkflowRecoveryService",
    "WorkflowRunNotFoundError",
    "WorkflowRunRecoveryDiagnostics",
    "lifecycle_map",
]
````


## `src/iso_assistant/services/data_integrity_service.py`

````python
"""Read-only Data Integrity inventory and verification (Milestone 6.4.4).

This module implements the *read-only* half of Milestone 6.4.4:

* inventory the real links between the relational database and the file system;
* verify existence, size, SHA-256 and path safety of stored artifacts;
* detect broken references, orphan files, duplicates and inconsistent state.

It never mutates the database or the file system, never deletes or moves files
and never repairs anything. Controlled lifecycle actions live in
``data_lifecycle_service`` and are exposed to the UI through
``data_integrity_app_service``.

Security notes:

* Callers must pass a trusted ``UserContext``; the service revalidates it and
  requires ``Permission.ADMIN_CONFIG`` (administrator only).
* Diagnostic messages never contain document content, secrets or absolute
  server paths. File references are reported relative to their storage root.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path

from sqlalchemy.orm import Session

from iso_assistant.constants import Permission
from iso_assistant.domain_config import UserContext, require_admin_permission
from iso_assistant.services.backup_set_service import (
    _is_temp_name,
    _lstat_regular_file,
    _path_is_symlink_or_reparse,
    _sha256_file,
)

# Categories are stable identifiers used by the dashboard and the report.
CATEGORY_DOCUMENT = "document"
CATEGORY_EXPORT = "assessment_report_export"
CATEGORY_FILE = "filesystem"


class IntegrityIssueCode(str, Enum):
    """Stable problem codes required by the specification."""

    MISSING_FILE = "MISSING_FILE"
    ORPHAN_FILE = "ORPHAN_FILE"
    HASH_MISMATCH = "HASH_MISMATCH"
    SIZE_MISMATCH = "SIZE_MISMATCH"
    BROKEN_REFERENCE = "BROKEN_REFERENCE"
    INVALID_PATH = "INVALID_PATH"
    DUPLICATE_REFERENCE = "DUPLICATE_REFERENCE"
    INCONSISTENT_STATE = "INCONSISTENT_STATE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class IntegrityIssue:
    """A single, safe-to-display integrity finding."""

    code: IntegrityIssueCode
    category: str
    entity_type: str
    entity_id: str
    project_id: str | None
    path: str | None
    detail: str


@dataclass(frozen=True)
class IntegrityInventory:
    """Structured, immutable result of one inventory run."""

    run_id: str
    checked_at: str
    project_id: str | None
    issues: tuple[IntegrityIssue, ...]
    files_scanned: int
    references_checked: int
    counts: dict[str, int] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _safe_relative(root: Path, path: Path) -> str | None:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


def _walk_regular_files(root: Path) -> list[tuple[str, Path]]:
    """Return ``(relative_posix, path)`` for regular, non-symlink files."""

    results: list[tuple[str, Path]] = []
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            if _is_temp_name(entry.name):
                                continue
                            results.append(
                                (Path(entry.path).relative_to(root).as_posix(), Path(entry.path))
                            )
                    except OSError:
                        continue
        except OSError:
            continue
    return results


class DataIntegrityService:
    """Read-only inventory of database/file-system consistency."""

    def __init__(self, upload_dir: Path, export_dir: Path) -> None:
        self.upload_dir = Path(os.path.abspath(upload_dir.expanduser())).resolve(strict=False)
        self.export_dir = Path(os.path.abspath(export_dir.expanduser())).resolve(strict=False)

    # -- public API ---------------------------------------------------------

    def inventory(
        self,
        db: Session,
        user_context: UserContext | None,
        project_id: str | None = None,
    ) -> IntegrityInventory:
        """Run a read-only integrity inventory.

        The operation is scoped to ``project_id`` when supplied. A system-wide
        inventory (``project_id is None``) requires an administrator and is
        explicitly marked as such in the result.
        """

        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        if project_id is not None:
            context.require_project_access(project_id)

        run_id = uuid.uuid4().hex
        issues: list[IntegrityIssue] = []
        warnings: list[str] = []
        files_scanned = 0
        references_checked = 0

        referenced_paths: set[str] = set()
        duplicate_paths: dict[str, list[tuple[str, str]]] = {}

        # 1. Documents and their original files.
        document_rows = self._query_documents(db, project_id)
        for row in document_rows:
            references_checked += 1
            self._verify_file_reference(
                issues=issues,
                category=CATEGORY_DOCUMENT,
                entity_type="Document",
                entity_id=str(row.id),
                project_id=row.project_id,
                raw_path=row.stored_path,
                root=self.upload_dir,
                expected_hash=row.file_hash,
                expected_size=row.file_size_bytes,
                referenced_paths=referenced_paths,
                duplicate_paths=duplicate_paths,
            )

        # 2. Assessment report exports and their artifacts.
        export_rows = self._query_exports(db, project_id)
        for row in export_rows:
            references_checked += 1
            self._verify_file_reference(
                issues=issues,
                category=CATEGORY_EXPORT,
                entity_type="AssessmentReportExport",
                entity_id=str(row.id),
                project_id=row.project_id,
                raw_path=row.storage_path,
                root=self.export_dir,
                expected_hash=row.sha256,
                expected_size=row.size_bytes,
                referenced_paths=referenced_paths,
                duplicate_paths=duplicate_paths,
            )
            # An export must point at an existing report version.
            if not self._report_exists(db, str(row.report_id)):
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.BROKEN_REFERENCE,
                        category=CATEGORY_EXPORT,
                        entity_type="AssessmentReportExport",
                        entity_id=str(row.id),
                        project_id=row.project_id,
                        path=None,
                        detail="Export references a missing assessment report.",
                    )
                )

        # 3. Evidence / finding / analysis references to documents.
        references_checked += self._verify_document_references(db, project_id, issues)

        # 4. Orphan files (present on disk, not referenced by any row).
        files_scanned = self._scan_orphans(issues, referenced_paths, project_id)

        # 5. Duplicate references to the same physical file.
        for relative, owners in duplicate_paths.items():
            if len(owners) > 1:
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.DUPLICATE_REFERENCE,
                        category=CATEGORY_FILE,
                        entity_type="File",
                        entity_id=relative,
                        project_id=None,
                        path=relative,
                        detail="Multiple records reference the same stored file.",
                    )
                )

        if project_id is None:
            warnings.append("system_wide_inventory")
        if not self.upload_dir.is_dir():
            warnings.append("upload_root_missing")
        if not self.export_dir.is_dir():
            warnings.append("export_root_missing")

        counts: dict[str, int] = {}
        for issue in issues:
            counts[issue.code.value] = counts.get(issue.code.value, 0) + 1

        issues.sort(key=lambda item: (item.code.value, item.category, item.entity_id))
        return IntegrityInventory(
            run_id=run_id,
            checked_at=_now(),
            project_id=project_id,
            issues=tuple(issues),
            files_scanned=files_scanned,
            references_checked=references_checked,
            counts=counts,
            warnings=tuple(warnings),
        )

    # -- query helpers ------------------------------------------------------

    @staticmethod
    def _query_documents(db: Session, project_id: str | None):
        from iso_assistant.db.models import Document

        query = db.query(Document)
        if project_id is not None:
            query = query.filter(Document.project_id == project_id)
        return query.all()

    @staticmethod
    def _query_exports(db: Session, project_id: str | None):
        from iso_assistant.db.models import AssessmentReportExport

        query = db.query(AssessmentReportExport)
        if project_id is not None:
            query = query.filter(AssessmentReportExport.project_id == project_id)
        return query.all()

    @staticmethod
    def _report_exists(db: Session, report_id: str) -> bool:
        from iso_assistant.db.models import AssessmentReport

        return (
            db.query(AssessmentReport.id)
            .filter(AssessmentReport.id == report_id)
            .first()
            is not None
        )

    # -- verification helpers ----------------------------------------------

    def _verify_file_reference(
        self,
        *,
        issues: list[IntegrityIssue],
        category: str,
        entity_type: str,
        entity_id: str,
        project_id: str | None,
        raw_path: str | None,
        root: Path,
        expected_hash: str | None,
        expected_size: int | None,
        referenced_paths: set[str],
        duplicate_paths: dict[str, list[tuple[str, str]]],
    ) -> None:
        if raw_path is None or not str(raw_path).strip():
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.BROKEN_REFERENCE,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=None,
                    detail="Record has no stored file reference.",
                )
            )
            return

        resolved, relative, problem = self._resolve_under_root(root, str(raw_path))
        if problem is not None:
            issues.append(
                IntegrityIssue(
                    code=problem,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=None,
                    detail="Stored path is unsafe or escapes the storage root.",
                )
            )
            return

        assert resolved is not None and relative is not None
        referenced_paths.add(relative)
        duplicate_paths.setdefault(relative, []).append((entity_type, entity_id))

        if not _lstat_regular_file(resolved):
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.MISSING_FILE,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=relative,
                    detail="Referenced file does not exist or is not a regular file.",
                )
            )
            return

        try:
            actual_size = resolved.stat().st_size
        except OSError:
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.UNKNOWN,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=relative,
                    detail="Referenced file could not be inspected.",
                )
            )
            return

        if expected_size is not None and actual_size != expected_size:
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.SIZE_MISMATCH,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=relative,
                    detail="File size differs from the stored metadata.",
                )
            )

        if expected_hash:
            try:
                actual_hash = _sha256_file(resolved)
            except Exception:  # noqa: BLE001 - unsafe/unreadable file
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.UNKNOWN,
                        category=category,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        project_id=project_id,
                        path=relative,
                        detail="File could not be hashed safely.",
                    )
                )
                return
            if actual_hash.lower() != str(expected_hash).lower():
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.HASH_MISMATCH,
                        category=category,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        project_id=project_id,
                        path=relative,
                        detail="SHA-256 differs from the stored checksum.",
                    )
                )

    def _resolve_under_root(
        self, root: Path, raw: str
    ) -> tuple[Path | None, str | None, IntegrityIssueCode | None]:
        """Resolve ``raw`` inside ``root`` without following unsafe links."""

        if _path_is_symlink_or_reparse(root):
            return None, None, IntegrityIssueCode.INVALID_PATH
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return None, None, IntegrityIssueCode.INVALID_PATH
        if candidate != resolved or not resolved.is_relative_to(root):
            return None, None, IntegrityIssueCode.INVALID_PATH
        relative = _safe_relative(root, resolved)
        if relative is None or not relative:
            return None, None, IntegrityIssueCode.INVALID_PATH
        if _path_is_symlink_or_reparse(resolved):
            return None, None, IntegrityIssueCode.INVALID_PATH
        return resolved, relative, None

    def _verify_document_references(
        self, db: Session, project_id: str | None, issues: list[IntegrityIssue]
    ) -> int:
        """Verify that rows referencing documents point at existing documents."""

        from iso_assistant.db.models import (
            AssessmentReport,
            ControlEvidenceLink,
            Evidence,
            EvidenceSourceLocation,
            Finding,
            SemanticAnalysisRun,
        )

        checked = 0
        document_ids = self._document_ids(db, project_id)

        def add(entity_type: str, entity_id: object, ref_project: object, document_id: object) -> None:
            nonlocal checked
            checked += 1
            if document_id is None:
                return
            if str(document_id) not in document_ids:
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.BROKEN_REFERENCE,
                        category=CATEGORY_DOCUMENT,
                        entity_type=entity_type,
                        entity_id=str(entity_id),
                        project_id=str(ref_project) if ref_project else None,
                        path=None,
                        detail="Record references a missing document.",
                    )
                )

        evidence_query = db.query(Evidence)
        location_query = db.query(EvidenceSourceLocation)
        finding_query = db.query(Finding)
        link_query = db.query(ControlEvidenceLink)
        analysis_query = db.query(SemanticAnalysisRun)
        report_query = db.query(AssessmentReport)
        if project_id is not None:
            evidence_query = evidence_query.filter(Evidence.project_id == project_id)
            location_query = location_query.join(Evidence, Evidence.id == EvidenceSourceLocation.evidence_id).filter(
                Evidence.project_id == project_id
            )
            finding_query = finding_query.filter(Finding.project_id == project_id)
            link_query = link_query.filter(ControlEvidenceLink.project_id == project_id)
            analysis_query = analysis_query.filter(SemanticAnalysisRun.project_id == project_id)
            report_query = report_query.filter(AssessmentReport.project_id == project_id)

        for row in evidence_query.all():
            add("Evidence", row.id, row.project_id, row.document_id)
        for row in location_query.all():
            add("EvidenceSourceLocation", row.id, None, row.document_id)
        for row in finding_query.all():
            add("Finding", row.id, row.project_id, row.document_id)
        for row in link_query.all():
            # ``evidence_id`` is a FK to documents.id (historical naming).
            add("ControlEvidenceLink", row.id, row.project_id, row.evidence_id)
        for row in analysis_query.all():
            add("SemanticAnalysisRun", row.analysis_id, row.project_id, row.document_id)

        for row in report_query.all():
            for document_id in self._json_id_list(str(row.document_ids_json)):
                add("AssessmentReport", row.id, row.project_id, document_id)
        return checked

    @staticmethod
    def _document_ids(db: Session, project_id: str | None) -> set[str]:
        from typing import Any

        from iso_assistant.db.models import Document

        query: Any = db.query(Document.id)
        if project_id is not None:
            query = query.filter(Document.project_id == project_id)
        return {str(row[0]) for row in query.all()}

    @staticmethod
    def _json_id_list(raw: str | None) -> list[str]:
        if not raw:
            return []
        import json

        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return []
        if isinstance(value, list):
            return [str(item) for item in value if item]
        return []

    def _scan_orphans(
        self,
        issues: list[IntegrityIssue],
        referenced_paths: set[str],
        project_id: str | None,
    ) -> int:
        scanned = 0
        for category, root in (
            (CATEGORY_DOCUMENT, self.upload_dir),
            (CATEGORY_EXPORT, self.export_dir),
        ):
            if not root.is_dir():
                continue
            for relative, path in _walk_regular_files(root):
                scanned += 1
                key = f"{category}/{relative}"
                if key in referenced_paths or relative in referenced_paths:
                    continue
                if not _lstat_regular_file(path):
                    continue
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.ORPHAN_FILE,
                        category=CATEGORY_FILE,
                        entity_type="File",
                        entity_id=key,
                        project_id=project_id,
                        path=key,
                        detail="File exists but no database record references it.",
                    )
                )
        return scanned
````


## `src/iso_assistant/services/data_lifecycle_service.py`

````python
"""Controlled data lifecycle management (Milestone 6.4.4).

Implements the *mutating* half of Milestone 6.4.4 behind explicit,
fail-closed, administrator-only entry points:

* a static lifecycle map of the persistent entities and their file references;
* dependency analysis before any deletion;
* controlled deletion with a preview plan and an exact typed confirmation;
* safe reconciliation that can only *quarantine* orphan files (never delete)
  and only after a fresh re-verification of the inventory.

Nothing in this module deletes data automatically. Deletion requires an
explicit plan, an exact confirmation phrase and a re-check that the target is
still safe to delete. Reconciliation never destroys data: orphan files are
moved into a quarantine directory for manual review.
"""

from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.domain_config import UserContext, require_admin_permission
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.services.backup_set_service import (
    _lstat_regular_file,
    _path_is_symlink_or_reparse,
)
from iso_assistant.services.data_integrity_service import (
    DataIntegrityService,
    IntegrityInventory,
    IntegrityIssue,
    IntegrityIssueCode,
)

_ENTITY_DOCUMENT = "document"
_ENTITY_EXPORT = "assessment_report_export"

# Actions emitted by a deletion plan.
ACTION_DELETE_ROW = "DELETE_ROW"
ACTION_DELETE_FILE = "DELETE_FILE"

# Reconciliation actions.
RECONCILE_QUARANTINE = "QUARANTINE_ORPHAN_FILE"
RECONCILE_REPORT_ONLY = "REPORT_ONLY"


@dataclass(frozen=True)
class DependentEdge:
    """One declared dependency of an entity on another table."""

    entity_type: str
    field: str
    on_delete: str
    blocking: bool


@dataclass(frozen=True)
class LifecycleEntity:
    """Static lifecycle descriptor for one persistent entity."""

    entity_type: str
    table: str
    file_field: str | None
    storage_root: str | None
    dependents: tuple[DependentEdge, ...]


def lifecycle_map() -> tuple[LifecycleEntity, ...]:
    """Return the declared lifecycle map (static, read-only)."""

    return (
        LifecycleEntity(
            entity_type=_ENTITY_DOCUMENT,
            table="documents",
            file_field="stored_path",
            storage_root="upload",
            dependents=(
                DependentEdge("evidence", "document_id", "SET NULL", False),
                DependentEdge("evidence_source_location", "document_id", "SET NULL", False),
                DependentEdge("finding", "document_id", "SET NULL", False),
                DependentEdge("semantic_analysis_run", "document_id", "SET NULL", False),
                DependentEdge("control_evidence_link", "evidence_id", "CASCADE", True),
            ),
        ),
        LifecycleEntity(
            entity_type=_ENTITY_EXPORT,
            table="assessment_report_exports",
            file_field="storage_path",
            storage_root="export",
            dependents=(),
        ),
        LifecycleEntity(
            entity_type="assessment_report",
            table="assessment_reports",
            file_field=None,
            storage_root=None,
            dependents=(DependentEdge("assessment_report_export", "report_id", "CASCADE", True),),
        ),
        LifecycleEntity(
            entity_type="finding",
            table="findings",
            file_field=None,
            storage_root=None,
            dependents=(DependentEdge("evidence", "finding_id", "CASCADE", True),),
        ),
        LifecycleEntity(
            entity_type="evidence",
            table="evidence",
            file_field=None,
            storage_root=None,
            dependents=(
                DependentEdge("evidence_source_location", "evidence_id", "CASCADE", True),
            ),
        ),
        LifecycleEntity(
            entity_type="workflow_run",
            table="workflow_runs",
            file_field=None,
            storage_root=None,
            dependents=(
                DependentEdge("workflow_node_run", "run_id", "CASCADE", True),
                DependentEdge("semantic_analysis_run", "workflow_run_id", "SET NULL", False),
                DependentEdge("finding", "workflow_run_id", "SET NULL", False),
            ),
        ),
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class DependencyCount:
    entity_type: str
    field: str
    count: int
    blocking: bool


@dataclass(frozen=True)
class DependencyReport:
    entity_type: str
    entity_id: str
    project_id: str | None
    exists: bool
    checked_at: str
    dependencies: tuple[DependencyCount, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def blocking_count(self) -> int:
        return sum(dep.count for dep in self.dependencies if dep.blocking)

    @property
    def safe_to_delete(self) -> bool:
        return self.exists and self.blocking_count == 0


@dataclass(frozen=True)
class PlannedAction:
    action: str
    entity_type: str
    entity_id: str
    path: str | None
    detail: str


@dataclass(frozen=True)
class DeletionPlan:
    plan_id: str
    entity_type: str
    entity_id: str
    project_id: str | None
    created_at: str
    actions: tuple[PlannedAction, ...]
    safe: bool
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class DeletionResult:
    plan_id: str
    entity_type: str
    entity_id: str
    executed_at: str
    status: str
    actions_taken: tuple[str, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReconciliationAction:
    code: str
    action: str
    entity_type: str
    entity_id: str
    path: str | None
    detail: str


@dataclass(frozen=True)
class ReconciliationPlan:
    plan_id: str
    run_id: str
    created_at: str
    actions: tuple[ReconciliationAction, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReconciliationResult:
    plan_id: str
    executed_at: str
    status: str
    quarantined: tuple[str, ...]
    skipped: tuple[str, ...]
    warnings: tuple[str, ...] = ()


def deletion_confirmation(entity_type: str, entity_id: str) -> str:
    return f"DELETE {entity_type} {entity_id}"


def reconciliation_confirmation(run_id: str) -> str:
    return f"RECONCILE {run_id}"


def _entity(entity_type: str) -> LifecycleEntity | None:
    for item in lifecycle_map():
        if item.entity_type == entity_type:
            return item
    return None


class DataLifecycleService:
    """Dependency analysis, controlled deletion and safe reconciliation."""

    def __init__(
        self,
        upload_dir: Path,
        export_dir: Path,
        quarantine_dir: Path,
        integrity_service: DataIntegrityService | None = None,
    ) -> None:
        self.upload_dir = Path(os.path.abspath(upload_dir.expanduser())).resolve(strict=False)
        self.export_dir = Path(os.path.abspath(export_dir.expanduser())).resolve(strict=False)
        self.quarantine_dir = Path(
            os.path.abspath(quarantine_dir.expanduser())
        ).resolve(strict=False)
        self.integrity = integrity_service or DataIntegrityService(
            self.upload_dir, self.export_dir
        )

    # -- dependency analysis ------------------------------------------------

    def dependency_report(
        self,
        db: Session,
        user_context: UserContext | None,
        entity_type: str,
        entity_id: str,
        project_id: str | None = None,
    ) -> DependencyReport:
        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        descriptor = _entity(entity_type)
        if descriptor is None:
            raise ValueError(f"Unknown entity type: {entity_type!r}")

        exists = self._entity_exists(db, descriptor, entity_id)
        if project_id is not None:
            context.require_project_access(project_id)

        dependencies: list[DependencyCount] = []
        warnings: list[str] = []
        if exists:
            for edge in descriptor.dependents:
                count = self._count_dependents(db, edge, entity_id)
                dependencies.append(
                    DependencyCount(
                        entity_type=edge.entity_type,
                        field=edge.field,
                        count=count,
                        blocking=edge.blocking,
                    )
                )
        else:
            warnings.append("entity_not_found")

        return DependencyReport(
            entity_type=entity_type,
            entity_id=entity_id,
            project_id=project_id,
            exists=exists,
            checked_at=_now(),
            dependencies=tuple(dependencies),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _entity_exists(db: Session, descriptor: LifecycleEntity, entity_id: str) -> bool:
        model = _model_for(descriptor.table)
        return db.query(model.id).filter(model.id == entity_id).first() is not None

    @staticmethod
    def _count_dependents(db: Session, edge: DependentEdge, entity_id: str) -> int:
        model = _model_for(_table_for_entity(edge.entity_type))
        return db.query(model.id).filter(getattr(model, edge.field) == entity_id).count()

    # -- controlled deletion ------------------------------------------------

    def plan_deletion(
        self,
        db: Session,
        user_context: UserContext | None,
        entity_type: str,
        entity_id: str,
        project_id: str | None = None,
    ) -> DeletionPlan:
        require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        if entity_type not in {_ENTITY_DOCUMENT, _ENTITY_EXPORT}:
            raise ValueError(
                "Controlled deletion is only supported for document and "
                "assessment_report_export entities."
            )
        report = self.dependency_report(
            db, user_context, entity_type, entity_id, project_id
        )
        actions: list[PlannedAction] = []
        warnings: list[str] = list(report.warnings)
        if report.exists:
            actions.append(
                PlannedAction(
                    action=ACTION_DELETE_ROW,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    path=None,
                    detail="Delete the database record.",
                )
            )
            raw_path = self._stored_path(db, entity_type, entity_id)
            if raw_path:
                actions.append(
                    PlannedAction(
                        action=ACTION_DELETE_FILE,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        path=raw_path,
                        detail="Delete the stored file inside its storage root.",
                    )
                )
        if report.blocking_count > 0:
            warnings.append("blocking_dependencies_present")
        if not report.safe_to_delete:
            warnings.append("not_safe_to_delete")
        return DeletionPlan(
            plan_id=uuid.uuid4().hex,
            entity_type=entity_type,
            entity_id=entity_id,
            project_id=project_id,
            created_at=_now(),
            actions=tuple(actions),
            safe=report.safe_to_delete,
            warnings=tuple(warnings),
        )

    def execute_deletion(
        self,
        db: Session,
        plan: DeletionPlan,
        confirmation: str,
        user_context: UserContext | None,
    ) -> DeletionResult:
        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        expected = deletion_confirmation(plan.entity_type, plan.entity_id)
        if confirmation != expected:
            raise PermissionError("The deletion confirmation phrase does not match.")

        # Re-verify dependencies at execution time; never trust the preview.
        fresh = self.dependency_report(
            db, context, plan.entity_type, plan.entity_id, plan.project_id
        )
        if not fresh.safe_to_delete:
            raise PermissionError(
                "Deletion refused: the entity is missing or has blocking dependencies."
            )

        actions_taken: list[str] = []
        warnings: list[str] = []
        if plan.entity_type == _ENTITY_DOCUMENT:
            from iso_assistant.services.document_service import DocumentService

            DocumentService.delete_document(
                db,
                plan.entity_id,
                delete_stored_file=True,
                user_context=context,
            )
            actions_taken.extend([ACTION_DELETE_ROW, ACTION_DELETE_FILE])
        else:
            self._delete_export(db, plan, context)
            actions_taken.extend([ACTION_DELETE_ROW, ACTION_DELETE_FILE])

        return DeletionResult(
            plan_id=plan.plan_id,
            entity_type=plan.entity_type,
            entity_id=plan.entity_id,
            executed_at=_now(),
            status="completed",
            actions_taken=tuple(actions_taken),
            warnings=tuple(warnings),
        )

    def _stored_path(
        self, db: Session, entity_type: str, entity_id: str
    ) -> str | None:
        if entity_type == _ENTITY_DOCUMENT:
            from iso_assistant.db.models import Document

            row = db.query(Document.stored_path).filter(Document.id == entity_id).first()
        else:
            from iso_assistant.db.models import AssessmentReportExport

            row = (
                db.query(AssessmentReportExport.storage_path)
                .filter(AssessmentReportExport.id == entity_id)
                .first()
            )
        return row[0] if row else None

    def _delete_export(
        self, db: Session, plan: DeletionPlan, context: UserContext
    ) -> None:
        from iso_assistant.db.models import AssessmentReportExport

        row = (
            db.query(AssessmentReportExport)
            .filter(AssessmentReportExport.id == plan.entity_id)
            .first()
        )
        if row is None:
            raise PermissionError("Export no longer exists.")
        raw_path = str(row.storage_path) if row.storage_path else None
        project_id = str(row.project_id)
        filename = row.filename
        export_format = row.format
        try:
            db.delete(row)
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=AuditAction.DATA_LIFECYCLE_DELETION,
                entity_type="AssessmentReportExport",
                entity_id=plan.entity_id,
                performed_by=context.user_id,
                previous_state={"filename": filename, "format": export_format},
                comment="Controlled deletion of an assessment report export.",
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        self._remove_stored_file(self.export_dir, raw_path)

    @staticmethod
    def _remove_stored_file(root: Path, raw_path: str | None) -> None:
        if not raw_path:
            return
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return
        if not resolved.is_relative_to(root) or not _lstat_regular_file(resolved):
            return
        if _path_is_symlink_or_reparse(resolved):
            return
        try:
            resolved.unlink(missing_ok=True)
        except OSError:
            return

    # -- safe reconciliation ------------------------------------------------

    def plan_reconciliation(self, inventory: IntegrityInventory) -> ReconciliationPlan:
        actions: list[ReconciliationAction] = []
        warnings: list[str] = list(inventory.warnings)
        for issue in inventory.issues:
            if issue.code == IntegrityIssueCode.ORPHAN_FILE and issue.path:
                actions.append(
                    ReconciliationAction(
                        code=issue.code.value,
                        action=RECONCILE_QUARANTINE,
                        entity_type=issue.entity_type,
                        entity_id=issue.entity_id,
                        path=issue.path,
                        detail="Move the orphan file into the quarantine directory.",
                    )
                )
            else:
                actions.append(
                    ReconciliationAction(
                        code=issue.code.value,
                        action=RECONCILE_REPORT_ONLY,
                        entity_type=issue.entity_type,
                        entity_id=issue.entity_id,
                        path=issue.path,
                        detail="No automatic action; manual investigation required.",
                    )
                )
        if not actions:
            warnings.append("no_issues")
        return ReconciliationPlan(
            plan_id=uuid.uuid4().hex,
            run_id=inventory.run_id,
            created_at=_now(),
            actions=tuple(actions),
            warnings=tuple(warnings),
        )

    def execute_reconciliation(
        self,
        db: Session,
        plan: ReconciliationPlan,
        confirmation: str,
        user_context: UserContext | None,
        project_id: str | None = None,
    ) -> ReconciliationResult:
        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        expected = reconciliation_confirmation(plan.run_id)
        if confirmation != expected:
            raise PermissionError(
                "The reconciliation confirmation phrase does not match."
            )

        # Re-verify the inventory from scratch; only still-present orphans are
        # eligible for quarantine.
        fresh = self.integrity.inventory(db, context, project_id)
        orphans = {
            issue.path: issue
            for issue in fresh.issues
            if issue.code == IntegrityIssueCode.ORPHAN_FILE and issue.path
        }

        quarantined: list[str] = []
        skipped: list[str] = []
        warnings: list[str] = []
        audited = False
        for action in plan.actions:
            if action.action != RECONCILE_QUARANTINE or not action.path:
                continue
            issue = orphans.get(action.path)
            if issue is None:
                skipped.append(action.path)
                continue
            moved = self._quarantine(db, issue, context)
            if moved is None:
                skipped.append(action.path)
            else:
                quarantined.append(moved)
                audited = audited or issue.project_id is not None
        if audited:
            db.commit()

        return ReconciliationResult(
            plan_id=plan.plan_id,
            executed_at=_now(),
            status="completed",
            quarantined=tuple(quarantined),
            skipped=tuple(skipped),
            warnings=tuple(warnings),
        )

    def _quarantine(
        self, db: Session, issue: IntegrityIssue, context: UserContext
    ) -> str | None:
        assert issue.path is not None
        category, _, relative = issue.path.partition("/")
        root = self.upload_dir if category == "document" else self.export_dir
        if not relative:
            return None
        candidate = root / relative
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return None
        if not resolved.is_relative_to(root) or not _lstat_regular_file(resolved):
            return None
        if _path_is_symlink_or_reparse(resolved):
            return None

        self.quarantine_dir.mkdir(parents=True, exist_ok=True)
        destination = self.quarantine_dir / f"{category}__{relative.replace('/', '_')}"
        if destination.exists():
            return None
        try:
            shutil.move(str(resolved), str(destination))
        except OSError:
            return None
        if issue.project_id:
            AuditLogger.log_action(
                db=db,
                project_id=issue.project_id,
                action=AuditAction.DATA_FILE_QUARANTINED,
                entity_type="File",
                entity_id=issue.entity_id,
                performed_by=context.user_id,
                new_state={"quarantined": destination.name},
                comment="Orphan file quarantined for manual review.",
            )
        return destination.name


def _model_for(table: str):
    from iso_assistant.db import models

    for model in (
        models.Document,
        models.AssessmentReportExport,
        models.AssessmentReport,
        models.Finding,
        models.Evidence,
        models.EvidenceSourceLocation,
        models.WorkflowRun,
        models.WorkflowNodeRun,
        models.SemanticAnalysisRun,
        models.ControlEvidenceLink,
    ):
        if model.__tablename__ == table:
            return model
    raise ValueError(f"No model registered for table {table!r}")


def _table_for_entity(entity_type: str) -> str:
    mapping = {
        "evidence": "evidence",
        "evidence_source_location": "evidence_source_locations",
        "finding": "findings",
        "semantic_analysis_run": "semantic_analysis_runs",
        "control_evidence_link": "control_evidence_links",
        "assessment_report_export": "assessment_report_exports",
        "workflow_node_run": "workflow_node_runs",
    }
    try:
        return mapping[entity_type]
    except KeyError:
        raise ValueError(f"Unknown dependent entity type: {entity_type!r}") from None
````


## `src/iso_assistant/services/data_integrity_app_service.py`

````python
"""Application-service facade for the Data Integrity dashboard (Milestone 6.4.4).

The Streamlit UI talks to this module only. Every function is fail-closed: it
requires a trusted administrator ``UserContext`` (revalidated against the
database) and delegates all business logic to ``DataIntegrityService`` and
``DataLifecycleService``. The UI never opens the database directly for
integrity work, never touches the file system and never computes hashes.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import Permission
from iso_assistant.domain_config import (
    UserContext,
    require_admin_permission,
)
from iso_assistant.services.data_integrity_service import (
    DataIntegrityService,
    IntegrityInventory,
)
from iso_assistant.services.data_lifecycle_service import (
    DataLifecycleService,
    DeletionPlan,
    DeletionResult,
    DependencyReport,
    ReconciliationPlan,
    ReconciliationResult,
    deletion_confirmation,
    lifecycle_map,
    reconciliation_confirmation,
)


class DataIntegrityAccessError(PermissionError):
    """Raised when the caller is not a trusted administrator."""


def _require_admin(context: UserContext | None, db: Session) -> UserContext:
    if context is None:
        raise DataIntegrityAccessError("Authentication required.")
    try:
        return require_admin_permission(context, Permission.ADMIN_CONFIG, db=db)
    except PermissionError as exc:
        raise DataIntegrityAccessError(
            "Administrator access with ADMIN_CONFIG is required."
        ) from exc


def _integrity_service() -> DataIntegrityService:
    return DataIntegrityService(settings.upload_dir, settings.export_dir)


def _lifecycle_service() -> DataLifecycleService:
    return DataLifecycleService(
        settings.upload_dir,
        settings.export_dir,
        settings.data_integrity_quarantine_dir,
    )


# -- read-only inventory ----------------------------------------------------


def inventory(
    context: UserContext | None, db: Session, project_id: str | None = None
) -> IntegrityInventory:
    _require_admin(context, db)
    return _integrity_service().inventory(db, context, project_id)


def get_lifecycle_map(context: UserContext | None, db: Session) -> tuple[Any, ...]:
    _require_admin(context, db)
    return lifecycle_map()


def dependency_report(
    context: UserContext | None,
    db: Session,
    entity_type: str,
    entity_id: str,
    project_id: str | None = None,
) -> DependencyReport:
    _require_admin(context, db)
    return _lifecycle_service().dependency_report(
        db, context, entity_type, entity_id, project_id
    )


# -- controlled deletion ----------------------------------------------------


def plan_deletion(
    context: UserContext | None,
    db: Session,
    entity_type: str,
    entity_id: str,
    project_id: str | None = None,
) -> DeletionPlan:
    _require_admin(context, db)
    return _lifecycle_service().plan_deletion(
        db, context, entity_type, entity_id, project_id
    )


def execute_deletion(
    context: UserContext | None,
    db: Session,
    plan: DeletionPlan,
    confirmation: str,
) -> DeletionResult:
    _require_admin(context, db)
    return _lifecycle_service().execute_deletion(db, plan, confirmation, context)


def deletion_confirmation_phrase(entity_type: str, entity_id: str) -> str:
    return deletion_confirmation(entity_type, entity_id)


def is_valid_deletion_confirmation(
    entity_type: str, entity_id: str, confirmation: str
) -> bool:
    return confirmation == deletion_confirmation(entity_type, entity_id)


# -- safe reconciliation ----------------------------------------------------


def plan_reconciliation(
    context: UserContext | None, db: Session, project_id: str | None = None
) -> ReconciliationPlan:
    _require_admin(context, db)
    inventory_result = _integrity_service().inventory(db, context, project_id)
    return _lifecycle_service().plan_reconciliation(inventory_result)


def execute_reconciliation(
    context: UserContext | None,
    db: Session,
    plan: ReconciliationPlan,
    confirmation: str,
    project_id: str | None = None,
) -> ReconciliationResult:
    _require_admin(context, db)
    return _lifecycle_service().execute_reconciliation(
        db, plan, confirmation, context, project_id
    )


def reconciliation_confirmation_phrase(run_id: str) -> str:
    return reconciliation_confirmation(run_id)


def is_valid_reconciliation_confirmation(run_id: str, confirmation: str) -> bool:
    return confirmation == reconciliation_confirmation(run_id)
````
