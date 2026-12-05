"""Versioned contracts for the document-intelligence pipeline.

Version 1 formalizes the existing synchronous stages without changing their
persistence models or business rules. Contract payloads intentionally contain
identifiers and counts, not document text, credentials or provider responses.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


DOCUMENT_PIPELINE_CONTRACT_VERSION = "1.0"


class PipelineStage(StrEnum):
    INGESTION = "INGESTION"
    INDEXING = "INDEXING"
    EVIDENCE = "EVIDENCE"


class PipelineStageStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class PipelineExecutionStatus(StrEnum):
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class PipelineErrorCategory(StrEnum):
    VALIDATION = "VALIDATION"
    DUPLICATE = "DUPLICATE"
    AUTHORIZATION = "AUTHORIZATION"
    EXTRACTION = "EXTRACTION"
    PROVIDER = "PROVIDER"
    NOT_FOUND = "NOT_FOUND"
    UNEXPECTED = "UNEXPECTED"


class DocumentPipelineRequest(BaseModel):
    """Input for ingestion followed by deterministic document indexing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: str = Field(min_length=1)
    filename: str = Field(min_length=1)
    content: bytes = Field(repr=False, exclude=True, min_length=1)
    use_ai: bool = False
    force_reindex: bool = False


class DocumentIndexRequest(BaseModel):
    """Retryable indexing request for an already persisted document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    document_id: str = Field(min_length=1)
    use_ai: bool = False
    force_reindex: bool = False


class PassageEvidenceRequest(BaseModel):
    """Create provenance-backed evidence and optional control associations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: str = Field(min_length=1)
    passage_id: str = Field(min_length=1)
    control_ids: tuple[str, ...] = ()
    origin: str = "MANUAL"
    mapping_reason: str | None = None


class PipelineStageError(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    category: PipelineErrorCategory
    code: str = Field(min_length=1)
    retryable: bool = False
    message: str = Field(min_length=1)


class PipelineStageResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = DOCUMENT_PIPELINE_CONTRACT_VERSION
    stage: PipelineStage
    status: PipelineStageStatus
    document_id: str | None = None
    output: dict[str, Any] = Field(default_factory=dict)
    error: PipelineStageError | None = None

    @model_validator(mode="after")
    def validate_error_state(self) -> "PipelineStageResult":
        if self.status is PipelineStageStatus.SUCCEEDED and self.error is not None:
            raise ValueError("A successful stage cannot contain an error.")
        if self.status is PipelineStageStatus.FAILED and self.error is None:
            raise ValueError("A failed stage must contain a structured error.")
        return self


class DocumentPipelineResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = DOCUMENT_PIPELINE_CONTRACT_VERSION
    status: PipelineExecutionStatus
    document_id: str | None = None
    stages: tuple[PipelineStageResult, ...]
    completed_stages: tuple[PipelineStage, ...] = ()
    failed_stage: PipelineStage | None = None

    @model_validator(mode="after")
    def validate_execution_state(self) -> "DocumentPipelineResult":
        failed = [stage for stage in self.stages if stage.status is PipelineStageStatus.FAILED]
        completed = tuple(stage.stage for stage in self.stages if stage.status is PipelineStageStatus.SUCCEEDED)
        if completed != self.completed_stages:
            raise ValueError("completed_stages must match successful stage results.")
        if failed and self.failed_stage is None:
            raise ValueError("failed_stage is required when a stage failed.")
        if not failed and self.failed_stage is not None:
            raise ValueError("failed_stage must be empty when all stages succeeded.")
        return self


__all__ = [
    "DOCUMENT_PIPELINE_CONTRACT_VERSION",
    "DocumentIndexRequest",
    "DocumentPipelineRequest",
    "DocumentPipelineResult",
    "PassageEvidenceRequest",
    "PipelineErrorCategory",
    "PipelineExecutionStatus",
    "PipelineStage",
    "PipelineStageError",
    "PipelineStageResult",
    "PipelineStageStatus",
]
