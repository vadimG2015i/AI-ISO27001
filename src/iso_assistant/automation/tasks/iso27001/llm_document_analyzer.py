"""LLM-based document analyzer implementing DocumentAnalyzer Protocol.

Uses a provider-independent LLMClient to analyze document chunks and produce
structured ISO 27001 findings with full traceability to source text.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, Field, field_validator
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.errors import (
    DocumentAnalyzerError,
    InvalidDocumentFindingError,
)
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentFinding,
    FindingType,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import DocumentChunk
from iso_assistant.llm.contracts import LLMClient, LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import LLMError


class _LLMFindingDTO(BaseModel):
    """Internal DTO for a single finding returned by the LLM."""

    finding_type: FindingType
    statement: str = Field(..., min_length=1)
    local_start_offset: int = Field(..., ge=0)
    local_end_offset: int = Field(..., gt=0)
    source_quote: str = Field(..., min_length=1)
    confidence: float | None = Field(None, ge=0.0, le=1.0)

    model_config = {"extra": "forbid"}

    @field_validator("local_start_offset", "local_end_offset", mode="before")
    @classmethod
    def _validate_strict_int_offset(cls, v: object) -> int:
        if type(v) is not int:
            raise ValueError("offset must be a strict integer (not bool or float)")
        return v

    @field_validator("statement", mode="after")
    @classmethod
    def _validate_statement_not_whitespace(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("statement must not be empty or whitespace-only")
        return v


class _LLMResponseDTO(BaseModel):
    """Internal DTO for the LLM response JSON."""

    findings: list[_LLMFindingDTO]

    model_config = {"extra": "forbid"}


class LLMDocumentAnalyzer:
    """Document analyzer backed by a provider-independent LLMClient.

    Implements the DocumentAnalyzer Protocol. Delegates LLM calls to an
    injected LLMClient, parses JSON responses, validates findings against
    source chunk text, and converts local offsets to absolute document
    offsets. No provider SDK, no network, no persistence.
    """

    def __init__(
        self,
        llm_client: LLMClient,
        model: str,
        filename: str,
    ) -> None:
        if not model or not model.strip():
            raise ValueError("model must not be empty")
        if not filename or not filename.strip():
            raise ValueError("filename must not be empty")
        self._llm_client = llm_client
        self._model = model.strip()
        self._filename = filename.strip()

    def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentFinding]:
        """Analyze document chunks and return structured findings."""

        findings: list[DocumentFinding] = []
        for chunk in chunks:
            chunk_findings = self._analyze_chunk(chunk)
            findings.extend(chunk_findings)
        return findings

    def _analyze_chunk(self, chunk: DocumentChunk) -> list[DocumentFinding]:
        """Analyze a single chunk and return its findings."""

        request = self._build_request(chunk)
        response = self._call_llm(request)
        dto = self._parse_response(response.text)
        return self._build_findings(chunk, dto)

    def _build_request(self, chunk: DocumentChunk) -> LLMRequest:
        """Build an LLMRequest for a chunk."""

        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(chunk)

        return LLMRequest(
            prompt=user_prompt,
            system=system_prompt,
            model=self._model,
            temperature=0.0,
        )

    def _build_system_prompt(self) -> str:
        """Build the system prompt for the LLM."""

        return (
            "You are an ISO 27001 document analyzer. "
            "Your role is to analyze document text and extract statements "
            "that are directly supported by the source text. "
            "Rules: "
            "1. Find only statements confirmed by the text. "
            "2. Do not invent policies, processes, controls, responsibility, "
            "evidence, or risks not present in the text. "
            "3. Do not make conclusions unsupported by the source text. "
            "4. Return only valid JSON matching the specified structure. "
            "5. Do not include Markdown fences or explanatory text. "
            "6. Use only these finding_type values: "
            "POLICY_STATEMENT, PROCESS_DESCRIPTION, CONTROL_DESCRIPTION, "
            "RESPONSIBILITY, EVIDENCE_REFERENCE, RISK_STATEMENT, OTHER. "
            "7. source_quote must be an exact continuous fragment of the chunk text. "
            "8. local_start_offset and local_end_offset must be Python string "
            "indices into the chunk text. "
            "9. If no significant findings exist, return an empty findings array."
        )

    def _build_user_prompt(self, chunk: DocumentChunk) -> str:
        """Build the user prompt for a chunk."""

        return (
            f"Document: {self._filename}\n"
            f"Chunk index: {chunk.chunk_index}\n"
            f"Chunk text:\n{chunk.text}\n\n"
            "Return JSON with the following structure:\n"
            "{\n"
            '  "findings": [\n'
            "    {\n"
            '      "finding_type": "POLICY_STATEMENT",\n'
            '      "statement": "detected statement",\n'
            '      "local_start_offset": 0,\n'
            '      "local_end_offset": 10,\n'
            '      "source_quote": "exact quote from chunk text",\n'
            '      "confidence": 0.95\n'
            "    }\n"
            "  ]\n"
            "}\n"
        )

    def _call_llm(self, request: LLMRequest) -> LLMResponse:
        """Call the LLM client and handle errors."""

        try:
            return self._llm_client.complete(request)
        except LLMError as exc:
            raise DocumentAnalyzerError(
                f"LLM client failed: {type(exc).__name__}"
            ) from exc

    def _parse_response(self, response_text: str) -> _LLMResponseDTO:
        """Parse and validate the LLM response text."""

        if not response_text or not response_text.strip():
            raise InvalidDocumentFindingError(
                "LLM returned an empty response"
            )

        try:
            data = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise InvalidDocumentFindingError(
                "LLM response is not valid JSON"
            ) from exc

        if not isinstance(data, dict):
            raise InvalidDocumentFindingError(
                "LLM response root is not a JSON object"
            )

        try:
            return _LLMResponseDTO.model_validate(data)
        except PydanticValidationError as exc:
            raise InvalidDocumentFindingError(
                "LLM response failed validation"
            ) from exc

    def _build_findings(
        self, chunk: DocumentChunk, dto: _LLMResponseDTO
    ) -> list[DocumentFinding]:
        """Build DocumentFinding objects from validated DTO."""

        findings: list[DocumentFinding] = []
        for ordinal, finding_dto in enumerate(dto.findings):
            finding_id = f"chunk{chunk.chunk_index}-f{ordinal}"

            local_start = finding_dto.local_start_offset
            local_end = finding_dto.local_end_offset

            if local_start < 0:
                raise InvalidDocumentFindingError(
                    f"finding {finding_id} has negative local_start_offset"
                )
            if local_end <= local_start:
                raise InvalidDocumentFindingError(
                    f"finding {finding_id} local_end_offset must be greater "
                    "than local_start_offset"
                )
            if local_end > len(chunk.text):
                raise InvalidDocumentFindingError(
                    f"finding {finding_id} local_end_offset exceeds "
                    "chunk text length"
                )

            expected_quote = chunk.text[local_start:local_end]
            if finding_dto.source_quote != expected_quote:
                raise InvalidDocumentFindingError(
                    f"finding {finding_id} source_quote does not match "
                    "chunk text at local positions"
                )

            absolute_start = chunk.start_offset + local_start
            absolute_end = chunk.start_offset + local_end

            try:
                finding = DocumentFinding(
                    finding_id=finding_id,
                    finding_type=finding_dto.finding_type,
                    statement=finding_dto.statement,
                    source_filename=self._filename,
                    source_chunk_index=chunk.chunk_index,
                    source_start_offset=absolute_start,
                    source_end_offset=absolute_end,
                    source_quote=finding_dto.source_quote,
                    confidence=finding_dto.confidence,
                )
            except PydanticValidationError as exc:
                raise InvalidDocumentFindingError(
                    f"finding {finding_id} failed DocumentFinding validation: {exc}"
                ) from exc
            findings.append(finding)

        return findings


__all__ = ["LLMDocumentAnalyzer"]
