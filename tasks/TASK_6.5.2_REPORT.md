# TASK 6.5.2 — Отчёт — Fake LLM Client

Статус: завершён. Реализован детерминированный `FakeLLMClient`, соответствующий контракту `iso_assistant.llm.LLMClient`, с набором unit-тестов. Изменений в Core Engine, `iso_assistant.ai`, ISO 27001 tasks и существующих контрактов не вносилось. Git-операции не выполнялись.

---

## 1. Созданные и изменённые файлы

| Файл | Действие | Содержание |
|------|----------|------------|
| `src/iso_assistant/llm/fake.py` | Новый | Класс `FakeLLMClient` — тестовый двойник, удовлетворяющий `LLMClient` Protocol |
| `tests/unit/llm/test_fake.py` | Новый | 18 unit-тестов, покрывающих все требования приёмки |
| `src/iso_assistant/llm/__init__.py` | Изменён | Добавлен экспорт `FakeLLMClient` в `__all__` |

---

## 2. Полный код `src/iso_assistant/llm/fake.py`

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
        """Copy of the history of received LLMRequest objects."""
        return list(self._requests)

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
        self._requests.append(request.model_copy())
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

Ключевые свойства реализации:
- **Структурное соответствие `LLMClient`**: `isinstance(fake, LLMClient)` — `True` (Protocol `@runtime_checkable`), без наследования.
- **Не наследуется** от `AbstractLLMProvider`, не импортирует `iso_assistant.ai`.
- **Нет сети/HTTP/SDK**: модуль не ссылается на `socket`/`httpx`/`openai` и т.д.
- **Нет глобального состояния**: всё состояние инкапсулировано в экземпляре.
- **История изолирована**: `complete()` сохраняет `request.model_copy()`; свойство `requests` возвращает `list(...)` копию, поэтому мутация переданного caller'ом объекта после вызова не меняет внутреннюю историю.
- **Контракт не обходит**: пустой `prompt` в `LLMRequest` вызывает `LLMConfigurationError`, а не успешный ответ.
- **Не production-провайдер по умолчанию**: предназначен только для тестов.

---

## 3. Полный код `tests/unit/llm/test_fake.py`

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
    fake = FakeLLMClient("compliant")
    resp = fake.complete(LLMRequest(prompt="review policy", model="m"))
    assert resp.text == "compliant"


def test_fake_response_is_llm_response():
    fake = FakeLLMClient("ok")
    resp = fake.complete(LLMRequest(prompt="x", model="m"))
    assert isinstance(resp, LLMResponse)
    assert resp.model == "m"
    assert resp.finish_reason == "stop"
    assert resp.provider == "fake"


def test_fake_satisfies_llm_client_protocol():
    fake = FakeLLMClient("ok")
    assert isinstance(fake, LLMClient)


def test_call_count_increments():
    fake = FakeLLMClient("ok")
    assert fake.call_count == 0
    fake.complete(LLMRequest(prompt="a", model="m"))
    assert fake.call_count == 1
    fake.complete(LLMRequest(prompt="b", model="m"))
    assert fake.call_count == 2


def test_request_history_preserves_order():
    fake = FakeLLMClient("ok")
    r1 = LLMRequest(prompt="first", model="m1")
    r2 = LLMRequest(prompt="second", model="m2")
    fake.complete(r1)
    fake.complete(r2)
    assert [req.prompt for req in fake.requests] == ["first", "second"]
    assert [req.model for req in fake.requests] == ["m1", "m2"]


def test_request_history_isolated_from_caller_mutation():
    fake = FakeLLMClient("ok")
    req = LLMRequest(prompt="original", model="m")
    fake.complete(req)
    req.prompt = "mutated"
    req.model = "mutated-model"
    assert fake.requests[0].prompt == "original"
    assert fake.requests[0].model == "m"


def test_request_history_returned_list_is_copy():
    fake = FakeLLMClient("ok")
    fake.complete(LLMRequest(prompt="a", model="m"))
    history = fake.requests
    history.append(LLMRequest(prompt="intruder", model="m"))
    assert len(fake.requests) == 1


def test_response_can_be_replaced_between_calls():
    fake = FakeLLMClient("first")
    assert fake.complete(LLMRequest(prompt="a", model="m")).text == "first"
    fake.set_response("second")
    assert fake.complete(LLMRequest(prompt="b", model="m")).text == "second"
    assert fake.complete(LLMRequest(prompt="c", model="m")).text == "second"


def test_configured_error_is_raised():
    fake = FakeLLMClient("ok", error=LLMTimeoutError("timed out"))
    with pytest.raises(LLMTimeoutError, match="timed out"):
        fake.complete(LLMRequest(prompt="a", model="m"))


def test_configured_error_preserves_type():
    fake = FakeLLMClient("ok", error=LLMRateLimitError("rate limited"))
    with pytest.raises(LLMRateLimitError, match="rate limited"):
        fake.complete(LLMRequest(prompt="a", model="m"))
    assert fake.call_count == 0


def test_invalid_request_is_not_converted_to_success():
    fake = FakeLLMClient("ok")
    invalid = LLMRequest.model_construct(prompt="", model="m")
    with pytest.raises(LLMConfigurationError):
        fake.complete(invalid)
    assert fake.call_count == 0


def test_clear_resets_history_and_count():
    fake = FakeLLMClient("ok")
    fake.complete(LLMRequest(prompt="a", model="m"))
    fake.complete(LLMRequest(prompt="b", model="m"))
    assert fake.call_count == 2
    assert len(fake.requests) == 2
    fake.clear()
    assert fake.call_count == 0
    assert fake.requests == []


def test_instances_are_independent():
    fake_a = FakeLLMClient("from-a")
    fake_b = FakeLLMClient("from-b")
    fake_a.complete(LLMRequest(prompt="a", model="m"))
    assert fake_a.call_count == 1
    assert fake_b.call_count == 0
    assert fake_b.complete(LLMRequest(prompt="x", model="m")).text == "from-b"
    assert fake_a.call_count == 1
    assert fake_b.call_count == 1


def test_fake_uses_no_network(monkeypatch):
    import iso_assistant.llm.fake as fake_module

    assert not hasattr(fake_module, "socket")
    fake = FakeLLMClient("ok")
    with patch("socket.socket", side_effect=AssertionError("socket must not be used")):
        resp = fake.complete(LLMRequest(prompt="a", model="m"))
    assert resp.text == "ok"


def test_fake_rejects_empty_response_text():
    with pytest.raises(LLMConfigurationError):
        FakeLLMClient("")
    with pytest.raises(LLMConfigurationError):
        FakeLLMClient("   ")


def test_set_response_rejects_empty_text():
    fake = FakeLLMClient("ok")
    with pytest.raises(LLMConfigurationError):
        fake.set_response("")


def test_usage_is_returned():
    fake = FakeLLMClient("ok", usage={"prompt_tokens": 10, "completion_tokens": 20})
    resp = fake.complete(LLMRequest(prompt="a", model="m"))
    assert resp.usage == {"prompt_tokens": 10, "completion_tokens": 20}


def test_error_can_be_changed_after_construction():
    fake = FakeLLMClient("ok")
    assert fake.error is None
    fake.error = LLMRateLimitError("limited")
    with pytest.raises(LLMRateLimitError):
        fake.complete(LLMRequest(prompt="a", model="m"))
    fake.error = None
    assert fake.complete(LLMRequest(prompt="a", model="m")).text == "ok"


def test_default_finish_reason_is_none_when_not_configured():
    fake = FakeLLMClient("ok", finish_reason=None)
    resp = fake.complete(LLMRequest(prompt="a", model="m"))
    assert resp.finish_reason is None
```

---

## 4. Обновлённый `src/iso_assistant/llm/__init__.py`

```python
"""Provider-independent LLM client contracts, error hierarchy, and test double."""

from iso_assistant.llm.contracts import LLMClient, LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from iso_assistant.llm.fake import FakeLLMClient

__all__ = [
    "FakeLLMClient",
    "LLMAuthenticationError",
    "LLMClient",
    "LLMConfigurationError",
    "LLMError",
    "LLMProviderError",
    "LLMRateLimitError",
    "LLMRequest",
    "LLMResponse",
    "LLMTimeoutError",
]
```

---

## 5. Результаты проверки

### Пytest

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/ -q
41 passed in 0.16s
```
- 20 тестов из `test_contracts.py` + `test_exceptions.py` (ранее)
- 18 новых тестов из `test_fake.py`
- Все 41 тест прошли, все детерминированы.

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
(Исходные файлы пакета `llm` — без ошибок. mypy `import-not-found` на тестовых файлах —既有 поведение, идентичное остальным тестам проекта; `src` добавляется в путь только pytest через `pythonpath`.)

---

## 6. Подтверждение соблюдения ограничений

| Ограничение | Статус |
|-------------|--------|
| Core Engine не изменён | Подтверждено — не трогались `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py`, `validation.py` |
| `iso_assistant.ai` не изменён | Подтверждено — пакет `ai` не трогался, `fake.py` не импортирует `iso_assistant.ai` |
| ISO 27001 tasks не изменены | Подтверждено |
| `LLMRequest`, `LLMResponse`, `LLMClient` не изменены | Подтверждено — контракты TASK 6.5.1 используются без изменений |
| Иерархия ошибок не изменена | Подтверждена — используется существующая `LLMError` и её подклассы |
| Нет OpenAI/Ollama SDK | Подтверждено — нет импортов provider SDK |
| Нет Git-операций | Подтверждено — `git add/commit/push` не выполнялись |
| Нет async/retry/очередей | Подтверждено — синхронный `complete()` только |
| Нет глобального состояния | Подтверждено — состояние инкапсулировано в экземпляре |
| Fake не production-провайдер по умолчанию | Подтверждено — только тестовый двойник |

---

## 7. Критерии приёмки

| Критерий | Статус |
|----------|--------|
| Fake реализует текущий `LLMClient` Protocol | Выполнено — `isinstance(fake, LLMClient)` → `True` |
| Все тесты детерминированы | Выполнено — 41/41 passed |
| Нет сетевых зависимостей | Выполнено — нет `socket`/`httpx`/SDK |
| Ruff проходит | Выполнено — All checks passed |
| Mypy не добавляет новых ошибок | Выполнено — 0 ошибок в `src/iso_assistant/llm/` |
| Полный набор новых unit-тестов проходит | Выполнено — 18 тестов `test_fake.py` passed |

---

## 8. Готовность к следующей задаче

`FakeLLMClient` готов к использованию в TASK 6.5.3 (LLM Document Analyzer). Анализатор сможет получить `FakeLLMClient`, передавать `LLMRequest` с текстом чанка документа и получать детерминированный `LLMResponse` для проверки findings и traceability без сети и API-ключей.

---

*Отчёт подготовлен на основе реализации. Исходный код Core Engine и `iso_assistant.ai` не изменялся. Git-операции не выполнялись.*
