"""Journey Orchestration contracts (TASK 7.6.2.2).

Pydantic v2 closed schemas and enums describing the persistent journey state. These
are service/presentation contracts only; the ORM models in ``iso_assistant.db.models``
remain the persistence source of truth. Contracts store identifiers and stage status,
never ORM objects, secrets, document contents or raw tracebacks.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from enum import Enum
from types import MappingProxyType

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


class JourneyStatus(str, Enum):
    """Lifecycle status of a whole journey."""

    DRAFT = "DRAFT"
    READY = "READY"
    RUNNING = "RUNNING"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    PAUSED = "PAUSED"
    FAILED = "FAILED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"


class StageStatus(str, Enum):
    """Lifecycle status of a single executable stage."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"


class StageId(str, Enum):
    """Executable journey stages.

    ``J1_PROJECT`` is intentionally absent: project selection is application
    context, not a persisted executable stage (see TASK 7.6.2.1 / 7.6.2.2 §4).
    """

    J2_UPLOAD = "J2_UPLOAD"
    J3_INTELLIGENCE = "J3_INTELLIGENCE"
    J4_SCOPE = "J4_SCOPE"
    J5_EVIDENCE_DISCOVERY = "J5_EVIDENCE_DISCOVERY"
    J6_EVIDENCE_VERIFICATION = "J6_EVIDENCE_VERIFICATION"
    J7_ASSESSMENT = "J7_ASSESSMENT"
    J8_HUMAN_REVIEW = "J8_HUMAN_REVIEW"
    J9_RISK_TREATMENT = "J9_RISK_TREATMENT"
    J10_REPORT = "J10_REPORT"


# Canonical executable order (J2..J10).
STAGE_ORDER: tuple[StageId, ...] = tuple(StageId)

# Statuses considered "active" for the single-active-journey guard. DRAFT and FAILED
# are excluded so a fresh start or a retry path is not blocked; CANCELLED/COMPLETED
# are terminal.
JOURNEY_ACTIVE_STATUSES: frozenset[JourneyStatus] = frozenset(
    {
        JourneyStatus.READY,
        JourneyStatus.RUNNING,
        JourneyStatus.WAITING_FOR_USER,
        JourneyStatus.PAUSED,
        JourneyStatus.RECOVERY_REQUIRED,
    }
)

# Journey-level transition table. Terminal states (COMPLETED/CANCELLED) have no
# outgoing transitions.
JOURNEY_TRANSITIONS: dict[JourneyStatus, frozenset[JourneyStatus]] = {
    JourneyStatus.DRAFT: frozenset({JourneyStatus.READY, JourneyStatus.CANCELLED}),
    JourneyStatus.READY: frozenset({JourneyStatus.RUNNING, JourneyStatus.CANCELLED}),
    JourneyStatus.RUNNING: frozenset(
        {
            JourneyStatus.WAITING_FOR_USER,
            JourneyStatus.PAUSED,
            JourneyStatus.FAILED,
            JourneyStatus.COMPLETED,
            JourneyStatus.CANCELLED,
            JourneyStatus.RECOVERY_REQUIRED,
        }
    ),
    JourneyStatus.WAITING_FOR_USER: frozenset(
        {JourneyStatus.RUNNING, JourneyStatus.CANCELLED, JourneyStatus.FAILED}
    ),
    JourneyStatus.PAUSED: frozenset({JourneyStatus.RUNNING, JourneyStatus.CANCELLED}),
    JourneyStatus.FAILED: frozenset({JourneyStatus.RUNNING, JourneyStatus.CANCELLED}),
    JourneyStatus.RECOVERY_REQUIRED: frozenset(
        {JourneyStatus.RUNNING, JourneyStatus.CANCELLED}
    ),
    JourneyStatus.COMPLETED: frozenset(),
    JourneyStatus.CANCELLED: frozenset(),
}

# Stage-level transition table.
STAGE_TRANSITIONS: dict[StageStatus, frozenset[StageStatus]] = {
    StageStatus.PENDING: frozenset(
        {StageStatus.RUNNING, StageStatus.SKIPPED}
    ),
    StageStatus.RUNNING: frozenset(
        {
            StageStatus.WAITING_FOR_USER,
            StageStatus.COMPLETED,
            StageStatus.FAILED,
            StageStatus.RECOVERY_REQUIRED,
        }
    ),
    StageStatus.WAITING_FOR_USER: frozenset({StageStatus.RUNNING, StageStatus.FAILED}),
    StageStatus.FAILED: frozenset({StageStatus.RUNNING}),
    StageStatus.RECOVERY_REQUIRED: frozenset({StageStatus.RUNNING}),
    StageStatus.COMPLETED: frozenset(),
    StageStatus.SKIPPED: frozenset(),
}


class StageState(BaseModel):
    """Persisted state of one executable stage (identifiers only)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    stage: StageId
    status: StageStatus
    required_permission: str | None = None
    waiting_reason: str = ""
    result_refs: Mapping[str, str] = Field(default_factory=dict)
    error_code: str | None = None
    sanitized_error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @field_validator("result_refs", mode="after")
    @classmethod
    def _freeze_result_refs(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        # A frozen model does not make a plain dict immutable; wrap it so the
        # snapshot cannot be mutated through the nested mapping.
        return MappingProxyType(dict(value))

    @field_serializer("result_refs")
    def _serialize_result_refs(self, value: Mapping[str, str]) -> dict[str, str]:
        return dict(value)


class JourneyState(BaseModel):
    """Full, session-independent snapshot of a journey."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    journey_id: str
    project_id: str
    document_id: str | None = None
    assessment_id: str | None = None
    report_id: str | None = None
    current_stage: StageId
    status: JourneyStatus
    stage_statuses: tuple[StageState, ...]
    state_version: int
    revision: int
    started_by: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    last_error: str | None = None


class JourneySummary(BaseModel):
    """Lightweight list row for a journey."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    journey_id: str
    project_id: str
    document_id: str | None
    current_stage: StageId
    status: JourneyStatus
    revision: int
    started_by: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


__all__ = [
    "JOURNEY_ACTIVE_STATUSES",
    "JOURNEY_TRANSITIONS",
    "STAGE_ORDER",
    "STAGE_TRANSITIONS",
    "JourneyState",
    "JourneyStatus",
    "JourneySummary",
    "StageId",
    "StageState",
    "StageStatus",
]