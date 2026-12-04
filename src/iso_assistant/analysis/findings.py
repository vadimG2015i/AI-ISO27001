"""Domain contracts for the Findings & Evidence engine (TASK 6.2.2).

These are read/persistence DTOs and the finding lifecycle definition. They are
Pydantic v2 models with closed schemas (``extra="forbid"``) and never expose
secrets or raw provider output.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from iso_assistant.analysis.contracts import FindingCategory


class FindingStatus(str, Enum):
    """Lifecycle status of a finding (Human Review is a later task)."""

    NEW = "NEW"
    UNDER_REVIEW = "UNDER_REVIEW"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"


# Allowed manual status transitions. The LLM can never set ACCEPTED/REJECTED;
# only an authorized human reviewer through the Service Layer can.
STATUS_TRANSITIONS: dict[FindingStatus, frozenset[FindingStatus]] = {
    FindingStatus.NEW: frozenset(
        {
            FindingStatus.UNDER_REVIEW,
            FindingStatus.NEEDS_MORE_EVIDENCE,
            FindingStatus.ACCEPTED,
            FindingStatus.REJECTED,
        }
    ),
    FindingStatus.UNDER_REVIEW: frozenset(
        {
            FindingStatus.ACCEPTED,
            FindingStatus.REJECTED,
            FindingStatus.NEEDS_MORE_EVIDENCE,
            FindingStatus.NEW,
        }
    ),
    FindingStatus.NEEDS_MORE_EVIDENCE: frozenset(
        {
            FindingStatus.UNDER_REVIEW,
            FindingStatus.NEW,
            FindingStatus.ACCEPTED,
            FindingStatus.REJECTED,
        }
    ),
    FindingStatus.ACCEPTED: frozenset(
        {FindingStatus.UNDER_REVIEW, FindingStatus.REJECTED}
    ),
    FindingStatus.REJECTED: frozenset(
        {FindingStatus.UNDER_REVIEW, FindingStatus.NEW}
    ),
}


class EvidenceView(BaseModel):
    """Read-only evidence reference."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    finding_id: str
    document_id: str | None
    chunk_index: int
    chunk_id: str
    source_quote: str
    start_offset: int
    end_offset: int
    page_number: int | None
    section: str | None


class FindingView(BaseModel):
    """Read-only finding with its evidence references."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str
    project_id: str
    document_id: str | None
    document_filename: str | None = None
    analysis_id: str
    workflow_run_id: str | None = None
    category: FindingCategory
    title: str
    description: str
    justification: str
    severity: str | None
    confidence: float | None
    status: FindingStatus
    requirement_refs: list[str]
    standard_edition: str
    created_at: datetime
    updated_at: datetime
    evidence: list[EvidenceView] = Field(default_factory=list)


class FindingsPersistenceResult(BaseModel):
    """Outcome of persisting one analysis result into findings/evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    analysis_id: str
    analysis_run_id: str
    finding_count: int
    evidence_count: int
    created: bool


class ReviewHistoryEntry(BaseModel):
    """One human review decision for a finding, sourced from the Audit Log."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: str
    actor_user_id: str
    previous_status: str | None
    new_status: str | None
    comment: str | None
    timestamp: datetime


class EvidenceSourceLocationView(BaseModel):
    """A safe, UI-facing source location for an evidence quote (TASK 6.2.4)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    document_id: str | None
    element_type: str
    page_number: int | None
    paragraph_index: int | None
    sheet_name: str | None
    cell_address: str | None
    table_index: int | None
    row_index: int | None
    column_index: int | None
    prepared_start: int | None
    prepared_end: int | None


class FindingStatusChangeError(ValueError):
    """Raised when a requested finding status transition is not allowed."""


class FindingNotFoundError(LookupError):
    """Raised when a finding does not exist within the project."""


__all__ = [
    "STATUS_TRANSITIONS",
    "EvidenceSourceLocationView",
    "EvidenceView",
    "FindingNotFoundError",
    "FindingStatus",
    "FindingStatusChangeError",
    "FindingView",
    "FindingsPersistenceResult",
    "ReviewHistoryEntry",
]