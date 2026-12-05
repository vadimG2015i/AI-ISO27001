# TASK 6.5.5-R2 — Отчёт — Зажигание live-тестов OpenAI

Статус: завершён. Live-тесты зажещены: адаптер гарантированно закрывается через
публичный `close()` в `finally`, а тесты Analyzer и Handler требуют непустой
список findings. Production-код не изменялся.

---

## 1. Изменённые файлы

| Файл | Действие |
|------|----------|
| `tests/integration/llm_live/conftest.py` | Изменён — фикстура `live_adapter` теперь yield-fixture с `close()` в `finally` |
| `tests/integration/llm_live/test_openai_live_integration.py` | Изменён — добавлены проверки `len(findings) >= 1` и `output.finding_count >= 1` |

Не изменялись: любой production-код, Core Engine, контракты `LLMRequest`/`LLMResponse`/`LLMClient`, `OpenAIAdapter`, `LLMDocumentAnalyzer`, `DocumentAnalysisHandler`, `pyproject.toml`, существующие SDK/adapter-тесты (`tests/integration/llm/`).

---

## 2. Полный исходный код изменённых файлов

### `tests/integration/llm_live/conftest.py`

```python
"""Pytest configuration for live OpenAI integration tests (tests/integration/llm_live/).

All tests are gated behind the ISO_ASSISTANT_RUN_LLM_INTEGRATION environment
variable. Without it, every test is skipped and no OpenAI client is created and
no network call is made.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from iso_assistant.llm.openai_adapter import OpenAIAdapter

RUN_LIVE = os.environ.get("ISO_ASSISTANT_RUN_LLM_INTEGRATION") == "1"


@pytest.fixture(autouse=True)
def live_config() -> dict[str, str]:
    """Validate live-test configuration for every test in this package.

    * opt-in off  → skip the test (no client, no network)
    * opt-in on, missing key/model → explicit configuration error
    * opt-in on, all present → return {api_key, model}
    """

    if not RUN_LIVE:
        pytest.skip(
            "Live OpenAI integration tests require ISO_ASSISTANT_RUN_LLM_INTEGRATION=1"
        )

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        pytest.fail(
            "ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but OPENAI_API_KEY is missing or empty"
        )

    model = os.environ.get("ISO_ASSISTANT_OPENAI_MODEL", "")
    if not model:
        pytest.fail(
            "ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but ISO_ASSISTANT_OPENAI_MODEL is missing or empty"
        )

    return {"api_key": api_key, "model": model}


@pytest.fixture
def live_api_key(live_config: dict[str, str]) -> str:
    """Return the OpenAI API key from validated live configuration."""
    return live_config["api_key"]


@pytest.fixture
def live_model(live_config: dict[str, str]) -> str:
    """Return the OpenAI model from validated live configuration."""
    return live_config["model"]


@pytest.fixture
def live_adapter(live_api_key: str) -> Iterator[OpenAIAdapter]:
    """Create a real OpenAIAdapter configured with the live API key.

    The adapter uses max_retries=0 (default) — no retry logic is added.
    No API call is made during construction. The adapter is closed after
    the test completes, including when the test fails.
    """

    adapter = OpenAIAdapter(api_key=live_api_key)
    try:
        yield adapter
    finally:
        adapter.close()


__all__ = []
```

### `tests/integration/llm_live/test_openai_live_integration.py`

```python
"""Live OpenAI integration tests for the full LLM document analysis chain.

Chain under test:

    OpenAI API → OpenAIAdapter → LLMClient → LLMDocumentAnalyzer → DocumentAnalysisHandler

These tests make REAL network calls to the OpenAI API. They are gated behind the
ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 environment variable and require OPENAI_API_KEY
and ISO_ASSISTANT_OPENAI_MODEL. Without the opt-in, all tests are skipped.

No mocks, no monkeypatch, no fake transport and no substitution of
client.responses.create are used in live scenarios.
"""

from __future__ import annotations

import uuid

import pytest

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentAnalysisInput,
    DocumentAnalysisOutput,
    DocumentFinding,
    FindingType,
    analyze_document_handler,
    register_analyzer,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)
from iso_assistant.automation.tasks.iso27001.llm_document_analyzer import (
    LLMDocumentAnalyzer,
)
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.openai_adapter import OpenAIAdapter

SOURCE_TEXT = (
    "Access Control Policy\n"
    "\n"
    "1. POLICY_STATEMENT: The organization maintains an access control policy.\n"
    "2. PROCESS_DESCRIPTION: User access is granted based on business need.\n"
    "3. CONTROL_DESCRIPTION: Access rights are reviewed on a quarterly basis.\n"
    "4. RESPONSIBILITY: The information security officer manages access reviews.\n"
)

FILENAME = "live-access-control-policy.txt"


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


def _make_chunks(source_text: str, num_chunks: int) -> list[DocumentChunk]:
    """Split source_text into ``num_chunks`` consecutive equal chunks."""

    total = len(source_text)
    chunk_size = total // num_chunks
    chunks: list[DocumentChunk] = []
    offset = 0
    for i in range(num_chunks):
        end = total if i == num_chunks - 1 else offset + chunk_size
        text = source_text[offset:end]
        chunks.append(
            DocumentChunk(
                chunk_index=i,
                text=text,
                start_offset=offset,
                end_offset=end,
                character_count=len(text),
            )
        )
        offset = end
    return chunks


def _assert_finding_traceable(finding: DocumentFinding, source_text: str) -> None:
    """Independent traceability checks for a single finding."""

    assert finding.source_start_offset >= 0
    assert finding.source_end_offset <= len(source_text)
    assert finding.source_start_offset < finding.source_end_offset
    assert (
        source_text[finding.source_start_offset : finding.source_end_offset]
        == finding.source_quote
    )
    assert finding.source_quote.strip() != ""
    assert finding.statement.strip() != ""
    assert finding.finding_id.strip() != ""


@pytest.fixture
def registered_llm_analyzer(
    live_adapter: OpenAIAdapter, live_model: str
) -> LLMDocumentAnalyzer:
    """Register a real LLMDocumentAnalyzer backed by the live OpenAI adapter.

    Clears the registration after the test to avoid leaking global state.
    """

    analyzer = LLMDocumentAnalyzer(
        llm_client=live_adapter,
        model=live_model,
        filename=FILENAME,
    )
    register_analyzer(analyzer)
    yield analyzer
    register_analyzer(None)


# ---------------------------------------------------------------------------
# 6.1 Real API smoke test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_openai_adapter_complete_live(live_adapter: OpenAIAdapter, live_model: str):
    """Real OpenAI API call via OpenAIAdapter.complete()."""

    request = LLMRequest(
        prompt="Reply with exactly this sentence: ISO 27001 access control policy.",
        model=live_model,
        temperature=0.0,
    )

    response = live_adapter.complete(request)

    assert isinstance(response, LLMResponse)
    assert response.text is not None and response.text.strip() != ""
    assert response.model is not None and response.model.strip() != ""
    assert response.provider == "openai"

    if response.usage is not None:
        assert isinstance(response.usage, dict)
        for key, value in response.usage.items():
            assert isinstance(key, str)
            assert isinstance(value, int)


# ---------------------------------------------------------------------------
# 6.2 Real LLMDocumentAnalyzer test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_llm_document_analyzer_live(
    live_adapter: OpenAIAdapter,
    live_model: str,
    registered_llm_analyzer: LLMDocumentAnalyzer,
):
    """Real LLMDocumentAnalyzer against OpenAI API with a single chunk."""

    chunks = _make_chunks(SOURCE_TEXT, num_chunks=1)
    analyzer = registered_llm_analyzer

    findings = analyzer.analyze_chunks(chunks)

    assert isinstance(findings, list)
    assert len(findings) >= 1, "Analyzer must return at least one finding"
    for finding in findings:
        assert isinstance(finding, DocumentFinding)
        assert finding.finding_type in FindingType
        assert finding.source_filename == FILENAME
        assert 0 <= finding.source_chunk_index < len(chunks)
        _assert_finding_traceable(finding, SOURCE_TEXT)


# ---------------------------------------------------------------------------
# 6.3 Real DocumentAnalysisHandler test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_document_analysis_handler_live(
    live_adapter: OpenAIAdapter,
    live_model: str,
    registered_llm_analyzer: LLMDocumentAnalyzer,
):
    """Real DocumentAnalysisHandler through the full chain."""

    chunks = _make_chunks(SOURCE_TEXT, num_chunks=1)
    input_model = DocumentAnalysisInput(
        filename=FILENAME,
        chunk_batch=DocumentChunkBatch(chunks=chunks),
    )

    output = analyze_document_handler(_context(), input_model)

    assert isinstance(output, DocumentAnalysisOutput)
    assert output.finding_count >= 1, "Handler must return at least one finding"
    assert len(output.findings) >= 1, "Handler findings list must not be empty"
    assert output.filename == FILENAME
    assert output.analyzed_chunk_count == len(chunks)
    assert output.finding_count == len(output.findings)

    for finding in output.findings:
        assert isinstance(finding, DocumentFinding)
        assert finding.finding_type in FindingType
        assert finding.source_filename == FILENAME
        _assert_finding_traceable(finding, SOURCE_TEXT)


# ---------------------------------------------------------------------------
# 6.4 Multi-chunk live test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_llm_document_analyzer_multi_chunk_live(
    live_adapter: OpenAIAdapter,
    live_model: str,
    registered_llm_analyzer: LLMDocumentAnalyzer,
):
    """Real LLMDocumentAnalyzer across multiple chunks of one document."""

    num_chunks = 2
    chunks = _make_chunks(SOURCE_TEXT, num_chunks=num_chunks)
    analyzer = registered_llm_analyzer

    findings = analyzer.analyze_chunks(chunks)

    assert isinstance(findings, list)

    for finding in findings:
        assert isinstance(finding, DocumentFinding)
        assert finding.finding_type in FindingType
        assert finding.source_filename == FILENAME
        assert 0 <= finding.source_chunk_index < num_chunks
        _assert_finding_traceable(finding, SOURCE_TEXT)

    chunk_indices_seen = {finding.source_chunk_index for finding in findings}
    assert chunk_indices_seen.issubset({i for i in range(num_chunks)})


__all__ = []
```

---

## 3. Количество тестовых функций

**4 тестовые функции** с маркером `@pytest.mark.llm_live`:

1. `test_openai_adapter_complete_live` — scenario 6.1 (Real API smoke test)
2. `test_llm_document_analyzer_live` — scenario 6.2 (Real LLMDocumentAnalyzer, с проверкой `len(findings) >= 1`)
3. `test_document_analysis_handler_live` — scenario 6.3 (Real DocumentAnalysisHandler, с проверкой `output.finding_count >= 1` и `len(output.findings) >= 1`)
4. `test_llm_document_analyzer_multi_chunk_live` — scenario 6.4 (Multi-chunk)

---

## 4. Фактические результаты запуска pytest

### 4.1 Запуск без opt-in (ISO_ASSISTANT_RUN_LLM_INTEGRATION не задано)

```
.venv\Scripts\python.exe -m pytest tests/integration/llm_live/ -q
4 skipped in 0.65s
```

- Все 4 теста **skipped**
- OpenAI-клиент не создаётся (фикстура `live_adapter` не инстанцируется, так как `live_config` делает `pytest.skip` до создания клиента)
- Сетевых запросов нет

### 4.2 Запуск с opt-in, но без OPENAI_API_KEY

```
$env:ISO_ASSISTANT_RUN_LLM_INTEGRATION="1"
.venv\Scripts\python.exe -m pytest tests/integration/llm_live/ -q
4 errors
```

- Все 4 теста заканчиваются **ERROR** с явной ошибкой конфигурации:
  `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but OPENAI_API_KEY is missing or empty`
- API-вызовов нет

### 4.3 Запуск с opt-in и OPENAI_API_KEY, но без ISO_ASSISTANT_OPENAI_MODEL

```
$env:ISO_ASSISTANT_RUN_LLM_INTEGRATION="1"
$env:OPENAI_API_KEY="sk-dummy"
.venv\Scripts\python.exe -m pytest tests/integration/llm_live/ -q
4 errors
```

- Все 4 теста заканчиваются **ERROR** с явной ошибкой конфигурации:
  `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but ISO_ASSISTANT_OPENAI_MODEL is missing or empty`
- API-вызовов нет

### 4.4 Реальные API-тесты

**Не выполнены.** В среде нет разрешённого API ключа OpenAI, поэтому live-тесты
с реальными вызовами к API не запускались. Фактическое количество API-вызовов: **0**.

---

## 5. Результаты обычных тестов (без API ключа, без сети)

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/ tests/integration/llm/ tests/unit/automation/tasks/ -q
326 passed in 2.07s
```

- Все 326 тестов прошли
- Не требуют API ключа
- Не обращаются к OpenAI API

---

## 6. Ruff

```
.venv\Scripts\python.exe -m ruff check tests/integration/llm_live/
All checks passed!
```

---

## 7. Mypy

```
.venv\Scripts\python.exe -m mypy tests/integration/llm_live/conftest.py tests/integration/llm_live/test_openai_live_integration.py
```

Все ошибки — `import-not-found` для модулей `iso_assistant.*`, что является
существующим поведением проекта для тестовых файлов (`src` добавляется в путь
через `pythonpath` только во время pytest, а не при standalone mypy). Аналогичные
ошибки были до изменений. Новых ошибок не добавлено.

---

## 8. Подтверждение требований

| Приёмка | Статус |
|---------|--------|
| `live_adapter` — yield-fixture с `close()` в `finally` | Выполнено |
| Закрытие через публичный `OpenAIAdapter.close()` | Выполнено |
| Не используются приватные атрибуты адаптера | Выполнено |
| Production-код не изменён | Подтверждено |
| Core Engine и контракты не изменены | Подтверждено |
| Другие тесты не изменены | Подтверждено |
| Analyzer тест требует `len(findings) >= 1` | Выполнено (строка 166) |
| Handler тест требует `output.finding_count >= 1` и `len(output.findings) >= 1` | Выполнено (строки 197-198) |
| Без opt-in: 4 skipped, без клиента и сети | Подтверждено |
| При отсутствии API key: явная ошибка конфигурации | Подтверждено |
| При отсутствии model: явная ошибка конфигурации | Подтверждено |
| Ruff проходит | Подтверждено |
| Mypy не добавляет новых ошибок | Подтверждено |
| Обычные тесты не обращаются к сети | Подтверждено (326 passed) |

---

## 9. Обнаруженные проблемы

1. Live-тесты не выполнены (нет API ключа OpenAI в среде). Фактическое количество
   API-вызовов: 0.
2. Ошибки `import-not-found` от mypy для тестовых файлов — существующее поведение
   проекта, не регрессия.
