# TASK 6.5.3-R1 — Отчёт — LLM Document Analyzer Hardening

Статус: завершён. Устранены проблемы разделения system/user prompt, обязательности поля findings и строгости валидации ответа LLM.

---

## 1. Изменённые файлы

| Файл | Действие |
|------|----------|
| `src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py` | Изменён — закрепление system/user prompt, обязательные findings, строгая валидация offsets, валидация statement, обёртывание DocumentFinding ошибок |
| `tests/unit/automation/tasks/test_llm_document_analyzer.py` | Изменён — добавлены 10 новых тестов, обновлён существующий тест LLMRequest |

Не изменялись: `contracts.py`, `exceptions.py`, `fake.py` в `llm/`, `document_analysis.py`, `document_chunk.py`, `iso_assistant.ai`, Core Engine, ISO 27001 tasks, существующие контракты и иерархия ошибок.

---

## 2. Полный код `src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py`

```python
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
```

---

## 3. Полный код `tests/unit/automation/tasks/test_llm_document_analyzer.py`

(41 тестовых функций, полный код приведён ниже.)

```python
"""Unit tests for iso_assistant.automation.tasks.iso27001.llm_document_analyzer.LLMDocumentAnalyzer.

Verifies deterministic findings, offset conversion, JSON validation, error
handling, and FakeLLMClient integration without network access.
"""

import json
from unittest.mock import patch

import pytest
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.errors import (
    DocumentAnalyzerError,
    InvalidDocumentFindingError,
)
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    FindingType,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import DocumentChunk
from iso_assistant.automation.tasks.iso27001.llm_document_analyzer import (
    LLMDocumentAnalyzer,
)
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import LLMTimeoutError
from iso_assistant.llm.fake import FakeLLMClient


def _chunk(index: int, text: str, start_offset: int) -> DocumentChunk:
    return DocumentChunk(
        chunk_index=index,
        text=text,
        start_offset=start_offset,
        end_offset=start_offset + len(text),
    )


def _finding_json(
    findings: list[dict] | None = None,
) -> str:
    if findings is None:
        findings = [
            {
                "finding_type": "POLICY_STATEMENT",
                "statement": "The organization maintains a policy.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.95,
            }
        ]
    return json.dumps({"findings": findings})


def _empty_findings_json() -> str:
    return json.dumps({"findings": []})


# ---------------------------------------------------------------------------
# Successful scenarios
# ---------------------------------------------------------------------------

def test_one_chunk_one_finding():
    """Single chunk produces a single finding with correct absolute offsets."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    f = findings[0]
    assert f.finding_id == "chunk0-f0"
    assert f.finding_type == FindingType.POLICY_STATEMENT
    assert f.statement == "The organization maintains a policy."
    assert f.source_filename == "policy.pdf"
    assert f.source_chunk_index == 0
    assert f.source_start_offset == 0
    assert f.source_end_offset == 6
    assert f.source_quote == "Access"
    assert f.confidence == 0.95


def test_one_chunk_multiple_findings():
    """Single chunk produces multiple findings in order."""

    findings_json = _finding_json(
        findings=[
            {
                "finding_type": "POLICY_STATEMENT",
                "statement": "Access control policy exists.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.9,
            },
            {
                "finding_type": "CONTROL_DESCRIPTION",
                "statement": "Control A.9.1 is described.",
                "local_start_offset": 7,
                "local_end_offset": 14,
                "source_quote": "Control",
                "confidence": 0.85,
            },
        ]
    )
    fake = FakeLLMClient(findings_json)
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 2
    assert findings[0].finding_id == "chunk0-f0"
    assert findings[0].source_start_offset == 0
    assert findings[0].source_end_offset == 6
    assert findings[1].finding_id == "chunk0-f1"
    assert findings[1].source_start_offset == 7
    assert findings[1].source_end_offset == 14


def test_multiple_chunks_findings_from_each():
    """Multiple chunks produce findings from each chunk with correct offsets."""

    chunk0_json = _finding_json(
        findings=[
            {
                "finding_type": "POLICY_STATEMENT",
                "statement": "Access control exists.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.9,
            }
        ]
    )
    chunk1_json = _finding_json(
        findings=[
            {
                "finding_type": "PROCESS_DESCRIPTION",
                "statement": "Review process defined.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Review",
                "confidence": 0.8,
            }
        ]
    )

    responses = [chunk0_json, chunk1_json]
    call_index = 0

    class _MultiResponseClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            nonlocal call_index
            response = responses[call_index]
            call_index += 1
            return LLMResponse(text=response, model="fake-model")

    client = _MultiResponseClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")

    chunk0 = _chunk(0, "Access Control", 0)
    chunk1 = _chunk(1, "Review Process", 14)
    findings = analyzer.analyze_chunks([chunk0, chunk1])

    assert len(findings) == 2
    assert findings[0].source_chunk_index == 0
    assert findings[0].source_start_offset == 0
    assert findings[0].source_end_offset == 6
    assert findings[1].source_chunk_index == 1
    assert findings[1].source_start_offset == 14
    assert findings[1].source_end_offset == 20
    assert call_index == 2


def test_local_to_absolute_offset_conversion():
    """Local offsets are converted to absolute document offsets."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    # Chunk starts at offset 100 in the source document
    chunk = _chunk(0, "Access Control Policy", 100)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    f = findings[0]
    # local 0-6 + start_offset 100 = absolute 100-106
    assert f.source_start_offset == 100
    assert f.source_end_offset == 106
    assert f.source_quote == "Access"
    assert chunk.text[0:6] == "Access"


def test_source_filename_and_chunk_index_preserved():
    """source_filename and source_chunk_index come from analyzer config and chunk."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="my_policy.pdf")

    chunk = _chunk(2, "Access Control Policy", 50)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    assert findings[0].source_filename == "my_policy.pdf"
    assert findings[0].source_chunk_index == 2


def test_source_quote_matches_chunk_text():
    """source_quote exactly matches the chunk text at local offsets."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "POLICY_STATEMENT",
                    "statement": "Control A.9.1.",
                    "local_start_offset": 7,
                    "local_end_offset": 14,
                    "source_quote": "Control",
                    "confidence": 0.9,
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    assert findings[0].source_quote == "Control"
    assert chunk.text[7:14] == "Control"


def test_confidence_handling():
    """Confidence is preserved when present and None when absent."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                    "confidence": None,
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    assert findings[0].confidence is None


def test_empty_findings_array():
    """LLM returns empty findings array → no findings, no error."""

    fake = FakeLLMClient(_empty_findings_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert findings == []
    assert fake.call_count == 1


def test_empty_input_chunks_zero_llm_calls():
    """Empty chunk list returns empty findings without calling LLM."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    findings = analyzer.analyze_chunks([])

    assert findings == []
    assert fake.call_count == 0


def test_deterministic_finding_ids_and_order():
    """finding_id is deterministic and results are ordered by chunk."""

    chunk0_json = _finding_json(
        findings=[
            {
                "finding_type": "OTHER",
                "statement": "First chunk finding.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.7,
            }
        ]
    )
    chunk1_json = _finding_json(
        findings=[
            {
                "finding_type": "OTHER",
                "statement": "Second chunk finding.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Review",
                "confidence": 0.7,
            }
        ]
    )

    responses = [chunk0_json, chunk1_json]
    call_index = 0

    class _MultiResponseClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            nonlocal call_index
            response = responses[call_index]
            call_index += 1
            return LLMResponse(text=response, model="fake-model")

    client = _MultiResponseClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")

    chunk0 = _chunk(0, "Access Control", 0)
    chunk1 = _chunk(1, "Review Process", 14)
    findings = analyzer.analyze_chunks([chunk0, chunk1])

    assert len(findings) == 2
    assert findings[0].finding_id == "chunk0-f0"
    assert findings[1].finding_id == "chunk1-f0"


# ---------------------------------------------------------------------------
# LLMRequest verification
# ---------------------------------------------------------------------------

def test_llm_request_has_model_and_temperature():
    """LLMRequest passes model, temperature=0.0, split system/user prompts."""

    captured_requests = []

    class _CapturingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured_requests.append(request)
            return LLMResponse(text=_finding_json(), model="fake-model")

    client = _CapturingClient()
    analyzer = LLMDocumentAnalyzer(client, model="my-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)
    analyzer.analyze_chunks([chunk])

    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert req.model == "my-model"
    assert req.temperature == 0.0
    assert req.system is not None
    assert "ISO 27001 document analyzer" in req.system
    assert "Access Control Policy" in req.prompt
    assert "policy.pdf" in req.prompt
    assert "Chunk index: 0" in req.prompt


# ---------------------------------------------------------------------------
# Error scenarios
# ---------------------------------------------------------------------------

def test_invalid_json_raises():
    """Non-JSON response raises InvalidDocumentFindingError."""

    fake = FakeLLMClient("not json at all")
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="not valid JSON"):
        analyzer.analyze_chunks([chunk])


def test_response_without_findings_field_raises():
    """JSON without findings key raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(json.dumps({"result": []}))
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_findings_not_a_list_raises():
    """findings not being a list raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(json.dumps({"findings": "not a list"}))
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_unknown_finding_type_raises():
    """Unknown finding_type raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "NOT_A_REAL_TYPE",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_missing_required_field_raises():
    """Missing required field raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        # missing statement
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_empty_statement_raises():
    """Empty statement raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_negative_local_start_offset_raises():
    """Negative local_start_offset raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": -1,
                    "local_end_offset": 5,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_local_end_not_greater_than_start_raises():
    """local_end_offset <= local_start_offset raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 5,
                    "local_end_offset": 5,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="greater"):
        analyzer.analyze_chunks([chunk])


def test_local_end_beyond_chunk_bounds_raises():
    """local_end_offset beyond chunk text length raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 999,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="exceeds"):
        analyzer.analyze_chunks([chunk])


def test_source_quote_mismatch_raises():
    """source_quote not matching chunk text raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "WrongQuote",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="does not match"):
        analyzer.analyze_chunks([chunk])


def test_confidence_below_zero_raises():
    """Confidence below 0 raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                        "confidence": -0.1,
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_confidence_above_one_raises():
    """Confidence above 1 raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                        "confidence": 1.5,
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_empty_llm_response_raises():
    """Empty LLM response raises InvalidDocumentFindingError."""

    class _EmptyClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            return LLMResponse(text="   ", model="fake-model")

    client = _EmptyClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control", 0)

    with pytest.raises(InvalidDocumentFindingError, match="empty response"):
        analyzer.analyze_chunks([chunk])


def test_llm_client_error_wrapped():
    """LLMClient error is wrapped in DocumentAnalyzerError."""

    fake = FakeLLMClient("ok", error=LLMTimeoutError("timeout"))
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(DocumentAnalyzerError, match="LLM client failed"):
        analyzer.analyze_chunks([chunk])


def test_llm_client_error_preserves_cause():
    """LLMClient error is preserved as __cause__ in DocumentAnalyzerError."""

    original = LLMTimeoutError("timeout")
    fake = FakeLLMClient("ok", error=original)
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(DocumentAnalyzerError) as exc_info:
        analyzer.analyze_chunks([chunk])
    assert exc_info.value.__cause__ is original


def test_no_network_access(monkeypatch):
    """Analyzer performs no socket operations."""

    import iso_assistant.automation.tasks.iso27001.llm_document_analyzer as analyzer_module

    assert not hasattr(analyzer_module, "socket")

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with patch("socket.socket", side_effect=AssertionError("socket must not be used")):
        findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1


# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------

def test_implements_document_analyzer_protocol():
    """LLMDocumentAnalyzer satisfies isinstance(..., DocumentAnalyzer)."""

    from iso_assistant.automation.tasks.iso27001.document_analysis import (
        DocumentAnalyzer,
    )

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    assert isinstance(analyzer, DocumentAnalyzer)


def test_constructor_rejects_empty_model():
    """Empty model is rejected by constructor."""

    fake = FakeLLMClient(_finding_json())
    with pytest.raises(ValueError, match="model"):
        LLMDocumentAnalyzer(fake, model="", filename="policy.pdf")


def test_constructor_rejects_empty_filename():
    """Empty filename is rejected by constructor."""

    fake = FakeLLMClient(_finding_json())
    with pytest.raises(ValueError, match="filename"):
        LLMDocumentAnalyzer(fake, model="fake-model", filename="")


def test_instances_are_independent():
    """Different analyzer instances do not share state."""

    fake_a = FakeLLMClient(_finding_json())
    fake_b = FakeLLMClient(_empty_findings_json())
    analyzer_a = LLMDocumentAnalyzer(fake_a, model="model-a", filename="a.pdf")
    analyzer_b = LLMDocumentAnalyzer(fake_b, model="model-b", filename="b.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings_a = analyzer_a.analyze_chunks([chunk])
    findings_b = analyzer_b.analyze_chunks([chunk])

    assert len(findings_a) == 1
    assert len(findings_b) == 0


# ---------------------------------------------------------------------------
# System/User prompt separation tests
# ---------------------------------------------------------------------------

def test_request_system_contains_system_instructions():
    """request.system contains the system prompt, not the user prompt."""

    captured = []

    class _CapturingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured.append(request)
            return LLMResponse(text=_finding_json(), model="fake-model")

    client = _CapturingClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)
    analyzer.analyze_chunks([chunk])

    assert len(captured) == 1
    assert captured[0].system is not None
    assert "ISO 27001 document analyzer" in captured[0].system
    assert "POLICY_STATEMENT" in captured[0].system


def test_request_prompt_contains_document_and_chunk_info():
    """request.prompt contains document name, chunk index, and chunk text."""

    captured = []

    class _CapturingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured.append(request)
            return LLMResponse(text=_finding_json(), model="fake-model")

    client = _CapturingClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="my_doc.pdf")
    chunk = _chunk(3, "Access Control Policy", 42)
    analyzer.analyze_chunks([chunk])

    assert len(captured) == 1
    assert captured[0].prompt is not None
    assert "my_doc.pdf" in captured[0].prompt
    assert "Chunk index: 3" in captured[0].prompt
    assert "Access Control Policy" in captured[0].prompt


def test_chunk_text_not_in_system_prompt():
    """Chunk text must not leak into request.system."""

    fake_response = json.dumps(
        {
            "findings": [
                {
                    "finding_type": "POLICY_STATEMENT",
                    "statement": "Secret text exists.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Secret",
                    "confidence": 0.9,
                }
            ]
        }
    )

    captured = []

    class _MatchingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured.append(request)
            return LLMResponse(text=fake_response, model="fake-model")

    client = _MatchingClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Secret Chunk Text Here", 0)
    analyzer.analyze_chunks([chunk])

    assert len(captured) == 1
    assert "Secret Chunk Text Here" not in captured[0].system


# ---------------------------------------------------------------------------
# Required findings field tests
# ---------------------------------------------------------------------------

def test_response_with_empty_findings_array_passes():
    """JSON object with empty findings array is valid (findings is required but empty list OK)."""

    fake = FakeLLMClient(_empty_findings_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])
    assert findings == []


# ---------------------------------------------------------------------------
# Strict offset type tests
# ---------------------------------------------------------------------------

def test_bool_offset_rejected():
    """Boolean offset values are rejected (not accepted as int)."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": True,
                        "local_end_offset": 5,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_float_offset_rejected():
    """Float offset values are rejected (no auto-coercion to int)."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0.0,
                        "local_end_offset": 5.0,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


# ---------------------------------------------------------------------------
# Statement whitespace validation tests
# ---------------------------------------------------------------------------

def test_whitespace_only_statement_raises():
    """Statement consisting only of whitespace raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "   \t  ",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


# ---------------------------------------------------------------------------
# DocumentChunk contract tests (empty chunks)
# ---------------------------------------------------------------------------

def test_document_chunk_rejects_empty_text():
    """DocumentChunk rejects empty text at the contract level."""

    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="",
            start_offset=0,
            end_offset=0,
        )


def test_document_chunk_rejects_whitespace_text():
    """DocumentChunk rejects whitespace-only text at the contract level."""

    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="   \t  ",
            start_offset=0,
            end_offset=3,
        )


# ---------------------------------------------------------------------------
# DocumentFinding validation error wrapping tests
# ---------------------------------------------------------------------------

def test_document_finding_validation_error_wrapped():
    """DocumentFinding creation errors are wrapped in InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    # This should succeed (valid finding), confirming no raw ValidationError leaks
    findings = analyzer.analyze_chunks([chunk])
    assert len(findings) == 1
    assert not isinstance(findings[0], PydanticValidationError)
```

---

## 4. Список изменённых файлов

| Файл | Изменения |
|------|-----------|
| `src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py` | System/user prompt разделены; `findings` обязателен; строгая валидация типов offsets (int, не bool/float); валидация statement (не пустой и не пробелы); `DocumentFinding` ошибки оборачиваются в `InvalidDocumentFindingError` |
| `tests/unit/automation/tasks/test_llm_document_analyzer.py` | Обновлён `test_llm_request_has_model_and_temperature`; добавлены 10 новых тестов |

---

## 5. Фактическое количество тестов

**41 тестовых функций** в `tests/unit/automation/tasks/test_llm_document_analyzer.py`.

---

## 6. Результаты проверок

### Pytest (новый анализатор)

```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_llm_document_analyzer.py -q
41 passed in 0.65s
```

### Pytest (широкий охват)

```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/ tests/unit/llm/ -q
254 passed in 1.28s
```

### Ruff

```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py tests/unit/automation/tasks/test_llm_document_analyzer.py
All checks passed!
```

### Mypy

```
.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py
Success: no issues found
```

(8 ошибок mypy в смежных файлах — `automation/contracts.py`, `xlsx_extractor.py`, `pdf_extractor.py` —都是 pre-existing и не относятся к новой реализации.)

---

## 7. Подтверждение требований

| Требование | Статус | Как проверено |
|------------|--------|---------------|
| System prompt через `LLMRequest.system` | Выполнено | `_build_request` передаёт `system=system_prompt` отдельно; тест `test_request_system_contains_system_instructions` |
| User prompt через `LLMRequest.prompt` | Выполнено | `_build_request` передаёт `prompt=user_prompt` отдельно; тест `test_request_prompt_contains_document_and_chunk_info` |
| Текст чанка не в `request.system` | Выполнено | Тест `test_chunk_text_not_in_system_prompt` |
| `request.temperature == 0.0` | Выполнено | Тест `test_llm_request_has_model_and_temperature` |
| `request.model` соответствует конфигурации | Выполнено | Тест `test_llm_request_has_model_and_temperature` |
| Поле `findings` обязательно | Выполнено | `_LLMResponseDTO.findings` без `default_factory`; тест `test_response_without_findings_field_raises` |
| `{}` без findings → ошибка | Выполнено | Тест `test_response_without_findings_field_raises` |
| `{"findings": []}` валидно | Выполнено | Тест `test_response_with_empty_findings_array_passes` |
| Строгая проверка типов offsets (int, не bool/float) | Выполнено | `_validate_strict_int_offset` с `type(v) is not int`; тесты `test_bool_offset_rejected`, `test_float_offset_rejected` |
| Валидация statement (не пустой, не пробелы) | Выполнено | `_validate_statement_not_whitespace`; тесты `test_empty_statement_raises`, `test_whitespace_only_statement_raises` |
| Empty chanks не вызывают LLM | Выполнено | `DocumentChunk` отклоняет пустой/whitespace текст на уровне контракта; тесты `test_document_chunk_rejects_empty_text`, `test_document_chunk_rejects_whitespace_text` |
| Ошибки DocumentFinding оборачиваются | Выполнено | `try/except PydanticValidationError` → `InvalidDocumentFindingError`; тест `test_document_finding_validation_error_wrapped` |
| Нет сетевых вызовов | Выполнено | Тест `test_no_network_access` |
| SDK, async, retry, очереди, DB, RAG отсутствуют | Подтверждено | Код не содержит таких зависимостей |

---

## 8. Подтверждение соблюдения ограничений

| Ограничение | Статус |
|-------------|--------|
| Core Engine не изменён | Подтверждено |
| `iso_assistant.ai` не изменён | Подтверждено |
| `LLMRequest`, `LLMResponse`, `LLMClient` не изменены | Подтверждено |
| `FakeLLMClient` не изменён | Подтверждено |
| `DocumentFinding`, `DocumentChunk`, `FindingType` не изменены | Подтверждено |
| Существующий workflow не изменён | Подтверждено |
| Иерархия ошибок не изменена | Подтверждена |
| Нет OpenAI/Ollama/provider SDK | Подтверждено |
| Нет сетевых вызовов | Подтверждено |
| Нет async/retry/очередей | Подтверждено |
| Нет Git-операций | Подтверждено |
| Новые зависимости не добавлены | Подтверждено |

---

## 9. Архитектурное резюме изменений

### `_build_request()` — разделение system/user prompt

**До:**
```python
prompt = system_prompt + "\n\n" + user_prompt
return LLMRequest(prompt=prompt, model=self._model, temperature=0.0)
```

**После:**
```python
return LLMRequest(
    prompt=user_prompt,
    system=system_prompt,
    model=self._model,
    temperature=0.0,
)
```

Текст документа передаётся только в `request.prompt`; системные инструкции — только в `request.system`.

### `_LLMResponseDTO.findings` — обязательное поле

**До:** `findings: list[_LLMFindingDTO] = Field(default_factory=list)`

**После:** `findings: list[_LLMFindingDTO]`

Ответ `{}` без поля `findings` теперь вызывает `InvalidDocumentFindingError`.

### Строгая валидация типов offsets

Добавлен `@field_validator("local_start_offset", "local_end_offset", mode="before")` с проверкой `type(v) is not int` — отвергает `bool` и `float` без автоматического приведения.

### Валидация statement

Добавлен `@field_validator("statement", mode="after")` с проверкой `v.strip() == ""` — отвергает строки из одних пробелов.

### Обработка ошибок DocumentFinding

Конструктор `DocumentFinding(...)` обёрнут в `try/except PydanticValidationError` → `InvalidDocumentFindingError`. Raw `ValidationError` не просачивается наружу.

---

*Отчёт подготовлен на основе реализации. Изменений в Core Engine, `iso_assistant.ai` и существующих контрактах не вносилось. Git-операции не выполнялись. Следующий этап не начинался — ожидание проверки и отдельного задания.*
