# TASK 6.5.2-R1 — Отчёт — Deep-Copy Isolation of FakeLLMClient Request History

Статус: завершён. Внутренняя история запросов `FakeLLMClient` полностью изолирована через глубокое копирование Pydantic-моделей (`model_copy(deep=True)`).

---

## 1. Изменённые файлы

| Файл | Действие |
|------|----------|
| `src/iso_assistant/llm/fake.py` | Изменён — глубокое копирование при сохранении и чтении истории |
| `tests/unit/llm/test_fake.py` | Изменён — добавлены Test A и Test C |

Не изменялись: `contracts.py`, `exceptions.py`, `__init__.py`, `iso_assistant.ai`, Core Engine, ISO 27001 tasks, существующие контракты и иерархия ошибок.

---

## 2. Итоговый код `src/iso_assistant/llm/fake.py`

```python
"""Deterministic fake LLM client implementing iso_assistant.llm.contracts.LLMClient.

Intended for tests only: no network, no SDK, no secrets, deterministic responses.
Does not inherit from iso_assistant.ai.AbstractLLMProvider and does not import
iso_assistant.ai.
"""

from __future__ import annotations

from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import LLMConfigurationError, LLMError


class FakeLLMClient:
    """Deterministic test double satisfying the LLMClient Protocol.

    Returns a pre-configured LLMResponse for every complete() call unless an
    error is configured, in which case that error is raised. No network, no
    provider SDK, no global state.
    """

    def __init__(
        self,
        response_text: str,
        *,
        model: str = "fake-model",
        finish_reason: str | None = "stop",
        usage: dict[str, int] | None = None,
        error: LLMError | None = None,
    ) -> None:
        if not response_text or not response_text.strip():
            raise LLMConfigurationError("FakeLLMClient response text must not be empty.")
        self._response_text = response_text
        self._model = model
        self._finish_reason = finish_reason
        self._usage = dict(usage) if usage is not None else None
        self._error: LLMError | None = error
        self._call_count = 0
        self._requests: list[LLMRequest] = []

    @property
    def call_count(self) -> int:
        """Number of complete() calls made so far."""
        return self._call_count

    @property
    def requests(self) -> list[LLMRequest]:
        """Deep copies of the history of received LLMRequest objects.

        Returned as a new list of new model copies so callers cannot alter the
        internal history by mutating the returned list or any returned object.
        """
        return [request.model_copy(deep=True) for request in self._requests]

    @property
    def error(self) -> LLMError | None:
        """Configured error raised by complete(), or None."""
        return self._error

    @error.setter
    def error(self, value: LLMError | None) -> None:
        self._error = value

    def set_response(self, response_text: str) -> None:
        """Replace the response text returned by subsequent complete() calls."""

        if not response_text or not response_text.strip():
            raise LLMConfigurationError("FakeLLMClient response text must not be empty.")
        self._response_text = response_text

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a single synchronous completion request (deterministic)."""

        if self._error is not None:
            raise self._error
        if not request.prompt or not request.prompt.strip():
            raise LLMConfigurationError("LLMRequest prompt must not be empty.")
        self._call_count += 1
        self._requests.append(request.model_copy(deep=True))
        return LLMResponse(
            text=self._response_text,
            model=request.model or self._model,
            finish_reason=self._finish_reason,
            request_id=None,
            provider="fake",
            usage=self._usage,
        )

    def clear(self) -> None:
        """Reset call count and request history."""
        self._call_count = 0
        self._requests.clear()


__all__ = ["FakeLLMClient"]
```

### Что изменилось в реализации

1. **`complete()`** (строка 79): `self._requests.append(request.model_copy(deep=True))` — теперь сохраняется глубокая копия запроса. Последующие мутации исходного объекта `LLMRequest` вызывающим кодом не затрагивают сохранённую историю.

2. **`requests` property** (строки 47–53): `return [request.model_copy(deep=True) for request in self._requests]` — каждое обращение возвращает новый список из независимых глубоких копий. Мутация возвращённого списка или любого объекта внутри него не влияет на внутреннюю историю.

Публичный API не изменён: сигнатура конструктора, `complete()`, `call_count`, `error`, `set_response()`, `clear()`, `LLMResponse` — без изменений. Новых абстракций не введено.

---

## 3. Итоговый код `tests/unit/llm/test_fake.py`

```python
"""Unit tests for iso_assistant.llm.fake.FakeLLMClient.

Verifies deterministic responses, Protocol satisfaction, call counting,
request history isolation, response replacement, error simulation, clearing,
instance independence, and absence of network usage.
"""

from unittest.mock import patch

import pytest

from iso_assistant.llm.contracts import LLMClient, LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from iso_assistant.llm.fake import FakeLLMClient


def test_fake_returns_expected_text():
    """Fake returns the configured response text."""

    fake = FakeLLMClient("compliant")
    resp = fake.complete(LLMRequest(prompt="review policy", model="m"))
    assert resp.text == "compliant"


def test_fake_response_is_llm_response():
    """complete() returns an LLMResponse instance."""

    fake = FakeLLMClient("ok")
    resp = fake.complete(LLMRequest(prompt="x", model="m"))
    assert isinstance(resp, LLMResponse)
    assert resp.model == "m"
    assert resp.finish_reason == "stop"
    assert resp.provider == "fake"


def test_fake_satisfies_llm_client_protocol():
    """FakeLLMClient satisfies isinstance(..., LLMClient) structurally."""

    fake = FakeLLMClient("ok")
    assert isinstance(fake, LLMClient)


def test_call_count_increments():
    """call_count increases after each complete() call."""

    fake = FakeLLMClient("ok")
    assert fake.call_count == 0
    fake.complete(LLMRequest(prompt="a", model="m"))
    assert fake.call_count == 1
    fake.complete(LLMRequest(prompt="b", model="m"))
    assert fake.call_count == 2


def test_request_history_preserves_order():
    """requests stores all received LLMRequest objects in call order."""

    fake = FakeLLMClient("ok")
    r1 = LLMRequest(prompt="first", model="m1")
    r2 = LLMRequest(prompt="second", model="m2")
    fake.complete(r1)
    fake.complete(r2)
    assert [req.prompt for req in fake.requests] == ["first", "second"]
    assert [req.model for req in fake.requests] == ["m1", "m2"]


def test_request_history_isolated_from_caller_mutation():
    """Mutating the caller's request object after complete() does not alter history."""

    fake = FakeLLMClient("ok")
    req = LLMRequest(prompt="original", model="m")
    fake.complete(req)
    req.prompt = "mutated"
    req.model = "mutated-model"
    assert fake.requests[0].prompt == "original"
    assert fake.requests[0].model == "m"


def test_request_history_returned_list_is_copy():
    """The returned requests list is a copy; appending to it does not affect history."""

    fake = FakeLLMClient("ok")
    fake.complete(LLMRequest(prompt="a", model="m"))
    history = fake.requests
    history.append(LLMRequest(prompt="intruder", model="m"))
    assert len(fake.requests) == 1


def test_returned_history_objects_are_deeply_isolated():
    """Test A: mutating objects obtained via requests does not alter internal history."""

    fake = FakeLLMClient("ok")
    fake.complete(LLMRequest(prompt="original", model="m"))
    history = fake.requests
    history[0].prompt = "modified via history"
    history[0].model = "modified-model"
    again = fake.requests
    assert again[0].prompt == "original"
    assert again[0].model == "m"


def test_original_request_mutation_after_complete_is_isolated():
    """Test C: mutating the caller's request object after complete() does not alter history."""

    fake = FakeLLMClient("ok")
    req = LLMRequest(prompt="original", model="m")
    fake.complete(req)
    req.prompt = "mutated"
    req.model = "mutated-model"
    assert fake.requests[0].prompt == "original"
    assert fake.requests[0].model == "m"


def test_response_can_be_replaced_between_calls():
    """set_response() changes the text returned by subsequent complete() calls."""

    fake = FakeLLMClient("first")
    assert fake.complete(LLMRequest(prompt="a", model="m")).text == "first"
    fake.set_response("second")
    assert fake.complete(LLMRequest(prompt="b", model="m")).text == "second"
    assert fake.complete(LLMRequest(prompt="c", model="m")).text == "second"


def test_configured_error_is_raised():
    """When an error is configured, complete() raises it instead of returning a response."""

    fake = FakeLLMClient("ok", error=LLMTimeoutError("timed out"))
    with pytest.raises(LLMTimeoutError, match="timed out"):
        fake.complete(LLMRequest(prompt="a", model="m"))


def test_configured_error_preserves_type():
    """The raised error keeps its type and is not converted into a successful response."""

    fake = FakeLLMClient("ok", error=LLMRateLimitError("rate limited"))
    with pytest.raises(LLMRateLimitError, match="rate limited"):
        fake.complete(LLMRequest(prompt="a", model="m"))
    assert fake.call_count == 0


def test_invalid_request_is_not_converted_to_success():
    """An LLMRequest with an empty prompt raises instead of returning a successful response."""

    fake = FakeLLMClient("ok")
    invalid = LLMRequest.model_construct(prompt="", model="m")
    with pytest.raises(LLMConfigurationError):
        fake.complete(invalid)
    assert fake.call_count == 0


def test_clear_resets_history_and_count():
    """clear() resets call_count and request history."""

    fake = FakeLLMClient("ok")
    fake.complete(LLMRequest(prompt="a", model="m"))
    fake.complete(LLMRequest(prompt="b", model="m"))
    assert fake.call_count == 2
    assert len(fake.requests) == 2
    fake.clear()
    assert fake.call_count == 0
    assert fake.requests == []


def test_instances_are_independent():
    """Different FakeLLMClient instances do not share state."""

    fake_a = FakeLLMClient("from-a")
    fake_b = FakeLLMClient("from-b")
    fake_a.complete(LLMRequest(prompt="a", model="m"))
    assert fake_a.call_count == 1
    assert fake_b.call_count == 0
    assert fake_b.complete(LLMRequest(prompt="x", model="m")).text == "from-b"
    assert fake_a.call_count == 1
    assert fake_b.call_count == 1


def test_fake_uses_no_network(monkeypatch):
    """Fake performs no socket/HTTP operations (socket module is unused)."""

    import iso_assistant.llm.fake as fake_module

    assert not hasattr(fake_module, "socket")
    fake = FakeLLMClient("ok")
    with patch("socket.socket", side_effect=AssertionError("socket must not be used")):
        resp = fake.complete(LLMRequest(prompt="a", model="m"))
    assert resp.text == "ok"


def test_fake_rejects_empty_response_text():
    """Constructor rejects empty response text."""

    with pytest.raises(LLMConfigurationError):
        FakeLLMClient("")
    with pytest.raises(LLMConfigurationError):
        FakeLLMClient("   ")


def test_set_response_rejects_empty_text():
    """set_response() rejects empty text."""

    fake = FakeLLMClient("ok")
    with pytest.raises(LLMConfigurationError):
        fake.set_response("")


def test_usage_is_returned():
    """Configured token usage is present in the response."""

    fake = FakeLLMClient("ok", usage={"prompt_tokens": 10, "completion_tokens": 20})
    resp = fake.complete(LLMRequest(prompt="a", model="m"))
    assert resp.usage == {"prompt_tokens": 10, "completion_tokens": 20}


def test_error_can_be_changed_after_construction():
    """The error attribute can be set or cleared after construction."""

    fake = FakeLLMClient("ok")
    assert fake.error is None
    fake.error = LLMRateLimitError("limited")
    with pytest.raises(LLMRateLimitError):
        fake.complete(LLMRequest(prompt="a", model="m"))
    fake.error = None
    assert fake.complete(LLMRequest(prompt="a", model="m")).text == "ok"


def test_default_finish_reason_is_none_when_not_configured():
    """finish_reason defaults to None when not provided."""

    fake = FakeLLMClient("ok", finish_reason=None)
    resp = fake.complete(LLMRequest(prompt="a", model="m"))
    assert resp.finish_reason is None
```

### Test B — вложенные изменяемые поля

Модель `LLMRequest` (из `contracts.py`) содержит только неизменяемые примитивы:
`prompt: str`, `model: str`, `temperature: float`, `max_tokens: int | None`, `system: str | None`, `stream: bool`.

Вложенных изменяемых полей нет, поэтому отдельный тест для вложенных изменяемых данных неприменим к текущей схеме. Контракт не менялся ради этого теста. Глубокое копирование (`model_copy(deep=True)`) nevertheless применено и обеспечивает изоляцию на случай будущих изменений схемы.

---

## 4. Количество тестовых функций

| Файл | Количество `def test_` |
|------|------------------------|
| `tests/unit/llm/test_fake.py` | **21** |

### Общее количество тестов пакета `tests/unit/llm/`

| Файл | Тестов |
|------|--------|
| `test_contracts.py` | 10 |
| `test_exceptions.py` | 12 |
| `test_fake.py` | 21 |
| **Итого** | **43** |

**Исправление арифметики:** в предыдущем отчёте TASK 6.5.2 указывалось "20 прежних + 18 новых = 41". Фактически: 10 + 12 + 21 = **43** теста (подтверждено выводом pytest: `43 passed`). Предыдущий отчёт содержал неточную цифру 18 для `test_fake.py` — на деле 21 тестовая функция.

---

## 5. Результаты проверок

### Pytest

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/ -q
43 passed in 0.16s
```

Все 43 теста проходят, включая новые Test A (`test_returned_history_objects_are_deeply_isolated`) и Test C (`test_original_request_mutation_after_complete_is_isolated`).

### Ruff

```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/llm/ tests/unit/llm/
All checks passed!
```

### Mypy

```
.venv\Scripts\python.exe -m mypy src/iso_assistant/llm/
Success: no issues found in 4 source files
```

(4 исходных файла пакета `llm`: `__init__.py`, `contracts.py`, `exceptions.py`, `fake.py`. mypy `import-not-found` на тестовых файлах —既有 поведение проекта, идентичное остальным тестам; `src` добавляется в путь только pytest через `pythonpath`.)

---

## 6. Подтверждение соблюдения ограничений

| Ограничение | Статус |
|-------------|--------|
| Git-операции не выполнялись | Подтверждено |
| Core Engine не изменён | Подтверждено |
| `LLMRequest`, `LLMResponse`, `LLMClient` не изменены | Подтверждено |
| `iso_assistant.ai` не изменён | Подтверждено (и не импортируется в `fake.py`) |
| Иерархия ошибок не изменена | Подтверждена |
| Нет OpenAI/Ollama/provider SDK | Подтверждено |
| Нет сети, async, retry, очередей, глобального состояния | Подтверждено |
| Новые зависимости не добавлены | Подтверждено |
| Публичный API FakeLLMClient сохранён | Подтверждено |

---

## 7. Критерии приёмки

| Критерий | Статус |
|----------|--------|
| История изолирована от изменений исходного запроса | Выполнено (`model_copy(deep=True)` в `complete()`) |
| История изолирована от изменений объектов, возвращённых через `requests` | Выполнено (`model_copy(deep=True)` в property `requests`) |
| Новые тесты проверяют оба направления изоляции | Выполнено (Test A + Test C) |
| Все тесты пакета `llm` проходят | Выполнено — 43 passed |
| Ruff проходит | Выполнено — All checks passed |
| Mypy не добавляет новых ошибок | Выполнено — 0 ошибок |
| Ограничения соблюдены | Подтверждено |
| Отчёт содержит полный исходный код и фактические результаты | Выполнено |

---

*Отчёт подготовлен на основе реализации. Изменений в Core Engine, `iso_assistant.ai` и существующих контрактах не вносилось. Git-операции не выполнялись. Следующий этап (TASK 6.5.3 LLM Document Analyzer) не начинался — ожидание проверки и отдельного задания.*
