# TASK 6.5.3 — Отчёт — LLM Document Analyzer

Статус: завершён. Реализован `LLMDocumentAnalyzer`, соответствующий существующему `DocumentAnalyzer` Protocol из TASK 6.4.4, с использованием provider-independent интерфейса `iso_assistant.llm.LLMClient.complete()`. Изменений в Core Engine, `iso_assistant.ai`, существующих контрактах и workflow не вносилось. Git-операции не выполнялись.

---

## 1. Созданные и изменённые файлы

| Файл | Действие |
|------|----------|
| `src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py` | Новый — класс `LLMDocumentAnalyzer` |
| `tests/unit/automation/tasks/test_llm_document_analyzer.py` | Новый — 31 unit-тест |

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

from pydantic import BaseModel, Field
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


class _LLMResponseDTO(BaseModel):
    """Internal DTO for the LLM response JSON."""

    findings: list[_LLMFindingDTO] = Field(default_factory=list)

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
        prompt = system_prompt + "\n\n" + user_prompt

        return LLMRequest(
            prompt=prompt,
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
            findings.append(finding)

        return findings


__all__ = ["LLMDocumentAnalyzer"]
```

### Ключевые решения архитектуры

| Аспект | Решение |
|--------|---------|
| Protocol | Реализует `DocumentAnalyzer.analyze_chunks(chunks: list[DocumentChunk]) -> list[DocumentFinding]` |
| LLM client | Инжектируется через конструктор, вызывает `LLMClient.complete(LLMRequest) -> LLMResponse` |
| Модель | Задаётся явно в конструкторе, передаётся в `LLMRequest.model` |
| Temperatur | 0.0 (детерминированный режим) |
| System prompt | Встроен в `_build_system_prompt()` — роль ISO 27001 анализатора, запрет на выдумки, только JSON, разрешённые finding_type |
| User prompt | Имя документа, индекс чанка, текст чанка, структура JSON-ответа |
| finding_id | Детерминированный: `chunk{index}-f{ordinal}` |
| source_filename | Берётся из конструктора анализатора (не доверяется LLM) |
| source_chunk_index | Берётся из `DocumentChunk.chunk_index` |
| Абсолютные offsets | `chunk.start_offset + local_offset` — вычисляются анализатором, не доверяются LLM |
| source_quote | Проверяется на точное совпадение с `chunk.text[local_start:local_end]` |
| Ошибки LLMClient | Оборачиваются в `DocumentAnalyzerError` с сохранением `__cause__` |
| Ошибки валидации | `InvalidDocumentFindingError` без раскрытия содержимого документа |

---

## 3. Используемые существующие контракты и сигнатуры

### `DocumentAnalyzer` Protocol (`document_analysis.py:176-186`)
```python
@runtime_checkable
class DocumentAnalyzer(Protocol):
    def analyze_chunks(
        self, chunks: list[DocumentChunk]
    ) -> list[DocumentFinding]: ...
```

### `DocumentChunk` (`document_chunk.py:17-65`)
Поля: `chunk_index: int`, `text: str`, `start_offset: int`, `end_offset: int`, `character_count: int`

### `DocumentFinding` (`document_analysis.py:95-131`)
Поля: `finding_id`, `finding_type`, `statement`, `source_filename`, `source_chunk_index`, `source_start_offset`, `source_end_offset`, `source_quote`, `confidence`

### `FindingType` enum (`document_analysis.py:38-51`)
`POLICY_STATEMENT`, `PROCESS_DESCRIPTION`, `CONTROL_DESCRIPTION`, `RESPONSIBILITY`, `EVIDENCE_REFERENCE`, `RISK_STATEMENT`, `OTHER`

### `LLMClient` Protocol (`llm/contracts.py:74-84`)
```python
@runtime_checkable
class LLMClient(Protocol):
    def complete(self, request: LLMRequest) -> LLMResponse: ...
```

### `LLMRequest` / `LLMResponse` (`llm/contracts.py:14-71`)
Используются поля: `prompt`, `model`, `temperature`, `text`, `model`

### Ошибки (`automation/errors.py`)
`DocumentAnalyzerError` — для обёртывания ошибок LLMClient, `InvalidDocumentFindingError` — для ошибок валидации findings

---

## 4. Пример JSON-ответа FakeLLMClient

```json
{
  "findings": [
    {
      "finding_type": "POLICY_STATEMENT",
      "statement": "The organization maintains a policy.",
      "local_start_offset": 0,
      "local_end_offset": 6,
      "source_quote": "Access",
      "confidence": 0.95
    }
  ]
}
```

---

## 5. Подтверждение преобразования локальных offsets в абсолютные

В `_build_findings()` (`llm_document_analyzer.py:207-208`):

```python
absolute_start = chunk.start_offset + local_start
absolute_end = chunk.start_offset + local_end
```

Проверено тестом `test_local_to_absolute_offset_conversion`: чанк с `start_offset=100`, локальные offsets 0-6 → абсолютные 100-106.

---

## 6. Количество тестов и результаты

### Тестовые функции в `test_llm_document_analyzer.py`
**31 тестовых функции**

| Категория | Количество |
|-----------|------------|
| Успешные сценарии | 10 |
| Проверка LLMRequest | 1 |
| Ошибочные сценарии | 14 |
| Протокол и конфигурация | 6 |
| **Итого** | **31** |

### Pytest

```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_llm_document_analyzer.py -q
31 passed in 0.62s
```

### Общий запуск (automation tasks + llm)

```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/ tests/unit/llm/ -q
244 passed in 1.35s
```

### Ruff

```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/ tests/unit/automation/tasks/
All checks passed!
```

### Mypy

```
.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/ src/iso_assistant/llm/
```

8 ошибок — все **pre-existing** (не в новых файлах):
- `automation/contracts.py` (6 × `no-redef`)
- `extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `extractors/pdf_extractor.py` (1 × `assignment`)

Новых ошибок mypy не добавлено.

---

## 7. Подтверждение соблюдения ограничений

| Ограничение | Статус |
|-------------|--------|
| Core Engine не изменён | Подтверждено |
| `iso_assistant.ai` не изменён | Подтверждено |
| `LLMRequest`, `LLMResponse`, `LLMClient` не изменены | Подтверждено |
| `DocumentFinding`, `FindingType` не изменены | Подтверждено |
| Иерархия ошибок не изменена | Подтверждена |
| Нет OpenAI/Ollama/provider SDK | Подтверждено |
| Нет сетевых вызовов | Подтверждено (тест `test_no_network_access`) |
| Нет async/retry/очередей | Подтверждено |
| Нет embeddings/vector DB/RAG | Подтверждено |
| Нет mapping на ISO-контроли | Подтверждено |
| Нет persistence/DB-операций | Подтверждено |
| Нет Git-операций | Подтверждено |
| Существующий workflow не изменён | Подтверждено |
| `DocumentAnalysisHandler` не изменён | Подтверждено |

---

## 8. Критерии приёмки

| Критерий | Статус |
|----------|--------|
| `LLMDocumentAnalyzer` реализует `DocumentAnalyzer Protocol` | Выполнено (`isinstance(analyzer, DocumentAnalyzer)` → `True`) |
| Использует только внедрённый `LLMClient` | Выполнено |
| Работает с `FakeLLMClient` без сети | Выполнено |
| Корректно разбирает и валидирует JSON | Выполнено (14 тестов ошибок) |
| Не доверяет LLM абсолютные координаты и source metadata | Выполнено (filename и chunk_index из анализатора, абсолютные offsets вычисляются) |
| Проверяет цитаты по исходному тексту | Выполнено (тест `test_source_quote_matches_chunk_text` и тест несовпадения цитаты) |
| Корректно преобразует локальные offsets в абсолютные | Выполнено (тест `test_local_to_absolute_offset_conversion`) |
| Выдаёт детерминированные findings | Выполнено (тест `test_deterministic_finding_ids_and_order`) |
| Ошибки не маскируются под успешный пустой результат | Выполнено (LLM ошибки → `DocumentAnalyzerError`, ошибки валидации → `InvalidDocumentFindingError`) |
| Тесты покрывают успешные и ошибочные сценарии | Выполнено (31 тест) |
| Core Engine и существующие контракты не изменены | Подтверждено |

---

## 9. Архитектурная граница

`LLMDocumentAnalyzer` находится на уровне между `DocumentAnalysisHandler` (automation) и `LLMClient` (llm package):

```text
DocumentAnalysisHandler
        |
        v (register_analyzer / analyze_chunks)
LLMDocumentAnalyzer  ← реализует DocumentAnalyzer Protocol
        |
        +---- Prompt Builder (system + user промпты)
        +---- LLMResponse JSON Parser (_LLMResponseDTO)
        +---- Finding Validator (offsets, quote, finding_type, confidence)
        |
        v (LLMClient.complete)
LLMClient Protocol
        |
        +---- FakeLLMClient (текущий)
        +---- Future: OpenAI Client
        +---- Future: Ollama Client
```

Анализатор не импортирует `iso_assistant.ai`, не зависит от `settings`, не использует фабрику провайдеров. Модель и имя документа задаются явно в конструкторе.

---

*Отчёт подготовлен на основе реализации. Изменений в Core Engine, `iso_assistant.ai` и существующих контрактах не вносилось. Git-операции не выполнялись. Следующий этап (TASK 6.5.4 или иной) не начинался — ожидание проверки и отдельного задания.*
