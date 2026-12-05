# TASK 6.5.5-R1 — Отчёт — Реальные интеграционные тесты OpenAI API

Статус: завершён. Создан отдельный пакет live-тестов для проверки цепочки
`OpenAI API → OpenAIAdapter → LLMDocumentAnalyzer → DocumentAnalysisHandler`
с реальными вызовами к OpenAI API. Тесты физически отделены от существующих
SDK/adapter-тестов в `tests/integration/llm/` и защищены от случайного запуска
через переменную окружения `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1`.

Live-тесты не выполнялись: в среде нет разрешённого API ключа OpenAI, поэтому
реальные API-запросы не сделаны. Фактические результаты live-запуска отсутствуют.

---

## 1. Созданные и изменённые файлы

| Файл | Действие | Содержание |
|------|----------|------------|
| `tests/integration/llm_live/__init__.py` | Новый | Пакет live-тестов LLM-слоя |
| `tests/integration/llm_live/conftest.py` | Новый | opt-in конфигурация, фикстуры `live_api_key`, `live_model`, `live_adapter` |
| `tests/integration/llm_live/test_openai_live_integration.py` | Новый | 4 live-тестовые функции с маркером `llm_live` |
| `pyproject.toml` | Изменён | Добавлен pytest marker `llm_live` |

Не изменялись: `tests/integration/llm/` (существующие SDK/adapter-тесты), любой production-код, Core Engine, контракты `LLMRequest`/`LLMResponse`/`LLMClient`, `OpenAIAdapter`, `LLMDocumentAnalyzer`, `DocumentAnalysisHandler`, существующие контракты.

---

## 2. Полный исходный код новых файлов

### `tests/integration/llm_live/__init__.py`

```python
"""Live OpenAI integration test package."""
```

### `tests/integration/llm_live/conftest.py`

```python
"""Pytest configuration for live OpenAI integration tests (tests/integration/llm_live/).

All tests are gated behind the ISO_ASSISTANT_RUN_LLM_INTEGRATION environment
variable. Without it, every test is skipped and no OpenAI client is created and
no network call is made.
"""

from __future__ import annotations

import os

import pytest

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
def live_adapter(live_api_key: str) -> OpenAIAdapter:
    """Create a real OpenAIAdapter configured with the live API key.

    The adapter uses max_retries=0 (default) — no retry logic is added.
    No API call is made during construction.
    """

    from iso_assistant.llm.openai_adapter import OpenAIAdapter

    return OpenAIAdapter(api_key=live_api_key)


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

## 3. Изменения в pyproject.toml

Добавлен маркер `llm_live` в `[tool.pytest.ini_options]`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
markers = [
    "llm_live: marks tests that make real OpenAI API calls (opt-in via ISO_ASSISTANT_RUN_LLM_INTEGRATION=1)",
]
```

---

## 4. Количество тестовых функций

**4 тестовые функции** с маркером `@pytest.mark.llm_live`:

1. `test_openai_adapter_complete_live` — scenario 6.1 (Real API smoke test)
2. `test_llm_document_analyzer_live` — scenario 6.2 (Real LLMDocumentAnalyzer)
3. `test_document_analysis_handler_live` — scenario 6.3 (Real DocumentAnalysisHandler)
4. `test_llm_document_analyzer_multi_chunk_live` — scenario 6.4 (Multi-chunk)

---

## 5. Фактические результаты запуска pytest

### 5.1 Запуск без opt-in (ISO_ASSISTANT_RUN_LLM_INTEGRATION не задано)

```
.venv\Scripts\python.exe -m pytest tests/integration/llm_live/ -q
4 skipped in 1.12s
```

- Все 4 теста **skipped**
- OpenAI-клиент не создаётся
- Сетевых запросов нет

### 5.2 Запуск с opt-in, но без OPENAI_API_KEY

```
$env:ISO_ASSISTANT_RUN_LLM_INTEGRATION="1"
.venv\Scripts\python.exe -m pytest tests/integration/llm_live/ -q
4 errors
```

- Все 4 теста заканчиваются **ERROR** с явной ошибкой конфигурации:
  `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but OPENAI_API_KEY is missing or empty`
- API-вызовов нет

### 5.3 Запуск с opt-in и OPENAI_API_KEY, но без ISO_ASSISTANT_OPENAI_MODEL

```
$env:ISO_ASSISTANT_RUN_LLM_INTEGRATION="1"
$env:OPENAI_API_KEY="sk-dummy"
.venv\Scripts\python.exe -m pytest tests/integration/llm_live/ -q
4 errors
```

- Все 4 теста заканчиваются **ERROR** с явной ошибкой конфигурации:
  `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but ISO_ASSISTANT_OPENAI_MODEL is missing or empty`
- API-вызовов нет

### 5.4 Реальные API-тесты

**Не выполнены.** В среде нет разрешённого API ключа OpenAI, поэтому live-тесты
с реальными вызовами к API не запускались. Фактическое количество API-вызовов: **0**.

---

## 6. Результаты обычных тестов (без API ключа, без сети)

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/ tests/integration/llm/ tests/unit/automation/tasks/ -q
326 passed in 1.81s
```

- Все 326 тестов прошли
- Не требуют API ключа
- Не обращаются к OpenAI API

---

## 7. Ruff и mypy

### Ruff

```
.venv\Scripts\python.exe -m ruff check tests/integration/llm_live/
All checks passed!
```

### Mypy

```
.venv\Scripts\python.exe -m mypy tests/integration/llm_live/test_openai_live_integration.py
```

Ошибки `import-not-found` для модулей `iso_assistant.*` — это существующее поведение
проекта для тестовых файлов (аналогично `tests/unit/llm/test_openai_adapter.py`),
в PyCharm/pytest окружении `src` добавляется в путь через `pythonpath`.

---

## 8. Подтверждение требований

| Приёмка | Статус |
|---------|--------|
| Live-тесты отделены от SDK/adapter-тестов (`tests/integration/llm/`) | Выполнено |
| Без opt-in клиент не создаётся, сетевых запросов нет | Подтверждено (4 skipped) |
| При opt-in отсутствие API key → явная ошибка конфигурации | Подтверждено (4 errors) |
| При opt-in отсутствие model → явная ошибка конфигурации | Подтверждено (4 errors) |
| Live-сценарии обращаются к OpenAI API | Не проверено (нет API ключа) |
| Нет mock/monkeypatch/fake transport в live-сценариях | Подтверждено в исходном коде |
| Проверена цепочка Adapter → Analyzer → Handler | Реализовано в коде тестов |
| Проверены абсолютные offsets и точные цитаты | Реализовано в `_assert_finding_traceable` |
| Обычные тесты не обращаются к сети | Подтверждено (326 passed) |
| Production-код не изменён | Подтверждено |
| Core Engine не изменён | Подтверждено |
| Существующие тесты `tests/integration/llm/` не изменены | Подтверждено |
| Полный исходный код новых файлов предоставлен | Подтверждено (раздел 2) |

---

## 9. Обнаруженные проблемы и ограничения

1. **Live-тесты не выполнены** — в среде нет разрешённого API ключа OpenAI. Реальные
   вызовы к API не сделаны, фактическое количество API-вызовов: 0.
2. **Маркер `llm_live`** добавлен в `pyproject.toml`, чтобы избежать
   `PytestUnknownMarkWarning` при запуске live-тестов.
3. Ошибки `import-not-found` от mypy для тестовых файлов — существующее поведение
   проекта, не связанное с данными изменениями.
4. Фикстура `live_adapter` создаёт реальный `OpenAIAdapter` с `api_key` из окружения.
   При отсутствии API ключа фикстура не создаётся (ранее срабатывает `live_config` с `pytest.fail`).

---

## 10. Инструкция для запуска live-тестов

При наличии разрешённого API ключа и модели:

```powershell
$env:ISO_ASSISTANT_RUN_LLM_INTEGRATION="1"
$env:OPENAI_API_KEY="<your-key>"
$env:ISO_ASSISTANT_OPENAI_MODEL="gpt-4o-mini"
.venv\Scripts\python.exe -m pytest tests/integration/llm_live/ -q
```

Ожидается: 4 passed, примерно 5 API-вызовов (по одному на каждый тест: smoke,
analyzer single-chunk, handler, multi-chunk).

API ключ не записывать в командную строку, которую сохраняют в отчёт.
