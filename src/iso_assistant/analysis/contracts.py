"""Pydantic v2 contracts for the ISO 27001 semantic analysis engine.

These models define the strict, closed-schema input and output of the analysis
engine. Every result is validated and every material conclusion must reference
one or more source chunks, so downstream consumers can trace a statement back to
the exact document text that supports it.

Design rules enforced here:

* ``extra="forbid"`` everywhere (closed schemas, matching the existing contract
  style in ``iso_assistant.automation.tasks.iso27001``).
* Source references carry absolute document offsets plus a verbatim quote.
* The result is a structured, validated object; the raw LLM response is never
  the sole stored result.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator

from iso_assistant.automation.tasks.iso27001.document_chunk import DocumentChunkBatch


class AnalysisStatus(str, Enum):
    """Overall outcome of a semantic analysis run.

    ``INSUFFICIENT_CONTEXT`` is used when there was no analyzable content (for
    example an empty chunk batch). It is a first-class outcome, not an error, and
    must never be interpreted as a proven non-conformity.
    """

    COMPLETED = "COMPLETED"
    COMPLETED_WITH_WARNINGS = "COMPLETED_WITH_WARNINGS"
    INSUFFICIENT_CONTEXT = "INSUFFICIENT_CONTEXT"


class FindingCategory(str, Enum):
    """Closed set of semantic finding categories.

    The categories deliberately separate confirmed content, potential
    conformity, potential gaps, insufficient information, and internal
    contradictions. Absence of information is *not* a proven non-conformity.
    """

    CONFIRMED_INFORMATION = "CONFIRMED_INFORMATION"
    POTENTIAL_CONFORMITY = "POTENTIAL_CONFORMITY"
    POTENTIAL_GAP = "POTENTIAL_GAP"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    CONTRADICTION = "CONTRADICTION"


class SourceChunkReference(BaseModel):
    """A traceable reference from a finding back to a source chunk.

    ``start_offset``/``end_offset`` are absolute character offsets in the source
    document (not local to the chunk). ``quote`` must be the verbatim substring
    of the chunk text at those offsets; the engine verifies this before a
    reference is accepted.
    """

    chunk_index: int = Field(..., ge=0, description="Zero-based source chunk index")
    chunk_id: str = Field(..., min_length=1, description="Stable chunk identifier")
    page_number: int | None = Field(
        default=None, ge=1, description="Page number if known, else None"
    )
    section: str | None = Field(
        default=None, description="Section breadcrumb if known, else None"
    )
    start_offset: int = Field(..., ge=0, description="Absolute inclusive start offset")
    end_offset: int = Field(..., ge=0, description="Absolute exclusive end offset")
    quote: str = Field(..., min_length=1, description="Verbatim source quote")

    model_config = {"extra": "forbid"}

    @field_validator("chunk_id", "quote")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("value must not be empty or whitespace-only")
        return v

    @model_validator(mode="after")
    def _validate_interval(self) -> SourceChunkReference:
        if self.end_offset <= self.start_offset:
            raise ValueError("end_offset must be greater than start_offset")
        return self


class SemanticFinding(BaseModel):
    """A single semantic finding with mandatory source traceability."""

    finding_id: str = Field(..., min_length=1, description="Unique finding identifier")
    category: FindingCategory = Field(..., description="Finding category")
    statement: str = Field(..., min_length=1, description="Detected statement")
    source_refs: list[SourceChunkReference] = Field(
        ..., min_length=1, description="At least one source chunk reference"
    )
    justification: str = Field(
        ..., min_length=1, description="Why this conclusion is drawn from the sources"
    )
    requirement_refs: list[str] = Field(
        default_factory=list,
        description="Referenced ISO 27001 control/clause identifiers (structural only)",
    )
    confidence: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Model confidence 0.0-1.0 if reported"
    )

    model_config = {"extra": "forbid"}

    @field_validator("finding_id", "statement", "justification")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("value must not be empty or whitespace-only")
        return v

    @field_validator("requirement_refs")
    @classmethod
    def _requirement_refs_not_blank(cls, v: list[str]) -> list[str]:
        for ref in v:
            if not isinstance(ref, str) or ref.strip() == "":
                raise ValueError("requirement_refs must not contain blank identifiers")
        return v


class SemanticAnalysisInput(BaseModel):
    """Input for a semantic analysis run over prepared document chunks."""

    document_id: str | None = Field(
        default=None, description="Document identifier if available in the workflow"
    )
    filename: str = Field(..., min_length=1, description="Source document filename")
    chunk_batch: DocumentChunkBatch = Field(
        default_factory=DocumentChunkBatch,
        description="Prepared document chunks to analyze",
    )
    document_context: str | None = Field(
        default=None,
        description="Optional document-level context (never treated as instructions)",
    )
    profile_id: str = Field(..., min_length=1, description="Analysis profile identifier")
    profile_version: str = Field(
        ..., min_length=1, description="Analysis profile version"
    )

    model_config = {"extra": "forbid"}

    @field_validator("filename", "profile_id", "profile_version")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("value must not be empty or whitespace-only")
        return v


class SemanticAnalysisResult(BaseModel):
    """Strictly validated, source-traceable semantic analysis result."""

    analysis_id: str = Field(..., min_length=1, description="Unique analysis identifier")
    document_id: str | None = Field(
        default=None, description="Document identifier if available"
    )
    filename: str = Field(..., min_length=1, description="Analyzed document filename")
    provider: str = Field(..., min_length=1, description="LLM provider name")
    model: str = Field(..., min_length=1, description="LLM model identifier")
    profile_id: str = Field(..., min_length=1, description="Analysis profile identifier")
    profile_version: str = Field(
        ..., min_length=1, description="Analysis profile version"
    )
    standard_edition: str = Field(
        ..., min_length=1, description="Standard edition the profile targets"
    )
    status: AnalysisStatus = Field(..., description="Overall analysis status")
    summary: str = Field(..., description="Short content summary")
    themes: list[str] = Field(
        default_factory=list, description="Detected themes/topics"
    )
    findings: list[SemanticFinding] = Field(
        default_factory=list, description="Traceable semantic findings"
    )
    warnings: list[str] = Field(
        default_factory=list, description="Non-fatal analysis warnings"
    )
    limitations: list[str] = Field(
        default_factory=list,
        description="Explicit limitations of this analysis (never a compliance verdict)",
    )
    analyzed_chunk_count: int = Field(
        ..., ge=0, description="Number of chunks actually analyzed"
    )

    model_config = {"extra": "forbid"}

    @field_validator("filename", "provider", "model", "profile_id", "profile_version")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("value must not be empty or whitespace-only")
        return v

    @model_validator(mode="after")
    def _validate_invariants(self) -> SemanticAnalysisResult:
        finding_ids = [f.finding_id for f in self.findings]
        if len(finding_ids) != len(set(finding_ids)):
            raise ValueError("finding_id values must be unique within a result")
        if self.status is AnalysisStatus.INSUFFICIENT_CONTEXT and self.findings:
            raise ValueError(
                "INSUFFICIENT_CONTEXT results must not contain findings"
            )
        return self


__all__ = [
    "AnalysisStatus",
    "FindingCategory",
    "SemanticAnalysisInput",
    "SemanticAnalysisResult",
    "SemanticFinding",
    "SourceChunkReference",
]