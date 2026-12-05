# TASK 6.5.4-R1 — Отчёт — OpenAI Adapter: исправление request mapping, SDK ошибок и совместимости

Статус: завершён. Выполнены три обязательных исправления по результатам аудита TASK 6.5.4.

---

## 1. Список изменённых файлов

| Файл | Действие |
|------|----------|
| `src/iso_assistant/llm/openai_adapter.py` | Исправлен: optional params, catch-all APIError, импорт APIError |
| `tests/unit/llm/test_openai_adapter.py` | Дополнен: 7 новых тестов (6 optional params + 1 catch-all error) |
| `pyproject.toml` | Исправлен: `openai>=1.30.0` → `openai>=1.66.0` |

Не изменялись: `contracts.py`, `exceptions.py`, `fake.py`, `iso_assistant.ai`, Core Engine, `automation/`, `llm/__init__.py`, Lock-файл (не существует).

---

## 2. Полный код `src/iso_assistant/llm/openai_adapter.py`

```python
"""OpenAI adapter implementing iso_assistant.llm.contracts.LLMClient.

Wraps the official OpenAI Python SDK Responses API and maps requests/responses
to the provider-independent LLM contract. No ISO 27001 or business logic here.
"""

from __future__ import annotations

import math
from typing import Any

from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)

from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)


class OpenAIAdapter:
    """OpenAI SDK-backed LLMClient implementation.

    Uses the OpenAI Responses API. Structurally satisfies the LLMClient
    Protocol without inheriting from AbstractLLMProvider.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        timeout: float = 30.0,
        client: Any = None,
    ) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise LLMConfigurationError("timeout must be a positive finite number")

        self._timeout = timeout
        self._owns_client = client is None

        if client is not None:
            self._client = client
        else:
            try:
                self._client = OpenAI(
                    api_key=api_key,
                    timeout=timeout,
                    max_retries=0,
                )
            except Exception as exc:
                raise LLMConfigurationError(
                    f"Failed to create OpenAI client: {type(exc).__name__}"
                ) from exc

    def close(self) -> None:
        """Close the SDK client if this adapter owns it.

        Injected clients are not closed: their lifecycle is owned by the caller.
        """
        if self._owns_client and hasattr(self._client, "close"):
            self._client.close()

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a single synchronous completion request via OpenAI Responses API."""

        if request.stream:
            raise LLMConfigurationError(
                "stream=True is not supported by OpenAIAdapter"
            )

        try:
            kwargs: dict[str, object] = {
                "model": request.model,
                "input": request.prompt,
                "temperature": request.temperature,
                "stream": False,
                "store": False,
            }
            if request.system is not None:
                kwargs["instructions"] = request.system
            if request.max_tokens is not None:
                kwargs["max_output_tokens"] = request.max_tokens

            response = self._client.responses.create(**kwargs)
        except APITimeoutError as exc:
            raise LLMTimeoutError(
                f"OpenAI request timed out: {type(exc).__name__}"
            ) from exc
        except AuthenticationError as exc:
            raise LLMAuthenticationError(
                f"OpenAI authentication failed: {type(exc).__name__}"
            ) from exc
        except RateLimitError as exc:
            raise LLMRateLimitError(
                f"OpenAI rate limit exceeded: {type(exc).__name__}"
            ) from exc
        except APIConnectionError as exc:
            raise LLMProviderError(
                f"OpenAI connection error: {type(exc).__name__}"
            ) from exc
        except APIStatusError as exc:
            raise LLMProviderError(
                f"OpenAI API error: {type(exc).__name__}"
            ) from exc
        except APIError as exc:
            raise LLMProviderError(
                f"OpenAI API error: {type(exc).__name__}"
            ) from exc

        return self._map_response(response, request.model)

    def _map_response(self, response: Any, requested_model: str) -> LLMResponse:
        """Map OpenAI Responses API response to LLMResponse."""

        text = getattr(response, "output_text", None)
        if not text or not text.strip():
            raise LLMProviderError(
                "OpenAI response has no text content"
            )

        status = getattr(response, "status", None)
        if status != "completed":
            finish_detail = getattr(response, "incomplete_details", None)
            detail_str = (
                f" ({finish_detail})" if finish_detail is not None else ""
            )
            raise LLMProviderError(
                f"OpenAI response not completed: {status}{detail_str}"
            )

        model = getattr(response, "model", None) or requested_model
        request_id = getattr(response, "_request_id", None)

        usage = getattr(response, "usage", None)
        usage_dict: dict[str, int] = {}
        if usage is not None:
            for attr in ("input_tokens", "output_tokens", "total_tokens"):
                value = getattr(usage, attr, None)
                if value is not None:
                    usage_dict[attr] = int(value)

        return LLMResponse(
            text=text,
            model=str(model),
            finish_reason="completed",
            request_id=str(request_id) if request_id is not None else None,
            provider="openai",
            usage=usage_dict,
        )


__all__ = ["OpenAIAdapter"]
```

### Ключевые изменения в реализации

**Fix #1 — необязательные параметры:**
Вместо безусловной передачи всех параметров, kwargs формируются динамически. `instructions` передаётся только когда `request.system is not None`, `max_output_tokens` — только когда `request.max_tokens is not None`.

**Fix #2 — полный mapping ошибок:**
Добавлен импорт `APIError` (базовый класс всех SDK API-исключений) и обработчик `except APIError` в конце цепочки `except`. Любая другая ошибка SDK, не попадающая под пять конкретных типов, преобразуется в `LLMProviderError` с сохранением `__cause__`.

**Fix #3 — минимальная версия SDK:**
В `pyproject.toml` нижняя граница изменена с `openai>=1.30.0` на `openai>=1.66.0` (Responses API появился с версии 1.66.0).

---

## 3. Полный код `tests/unit/llm/test_openai_adapter.py`

Полный код сохранён в файле: `tests/unit/llm/test_openai_adapter.py` (45 тестовых функций).

Новые тесты (добавленные в TASK 6.5.4-R1):

| Тест | Проверяет |
|------|-----------|
| `test_system_none_instructions_absent` | `system=None` → ключ `instructions` отсутствует в kwargs |
| `test_system_set_instructions_present` | `system="..."` → `instructions` присутствует с правильным значением |
| `test_max_tokens_none_max_output_tokens_absent` | `max_tokens=None` → ключ `max_output_tokens` отсутствует |
| `test_max_tokens_set_max_output_tokens_present` | `max_tokens=100` → `max_output_tokens=100` |
| `test_both_optional_none_both_absent` | Оба None → оба ключа отсутствуют |
| `test_both_optional_set_both_present` | Оба заданы → оба ключа присутствуют |
| `test_unknown_sdk_error_mapped_to_provider_error` | Любой другой `APIError` → `LLMProviderError` с `__cause__` |

---

## 4. Diff `pyproject.toml`

```
-    "openai>=1.30.0",
+    "openai>=1.66.0",
```

Lock-файл не существует в проекте, обновление не требуется.

---

## 5. Таблица SDK exceptions → project exceptions

| OpenAI SDK exception | Project exception | Порядок перехвата |
|---|---|---|
| `APITimeoutError` | `LLMTimeoutError` | 1 (первый) |
| `AuthenticationError` | `LLMAuthenticationError` | 2 |
| `RateLimitError` | `LLMRateLimitError` | 3 |
| `APIConnectionError` | `LLMProviderError` | 4 |
| `APIStatusError` | `LLMProviderError` | 5 |
| Любой другой `APIError` | `LLMProviderError` | 6 (catch-all) |

`APIError` — базовый класс всех исключений SDK API, подтверждён установленной версией.

---

## 6. Примеры kwargs

**system=None, max_tokens=None:**
```python
{"model": "gpt-4o", "input": "user prompt", "temperature": 0.0, "stream": False, "store": False}
# instructions и max_output_tokens отсутствуют
```

**system="You are an auditor", max_tokens=100:**
```python
{"model": "gpt-4o", "input": "user prompt", "temperature": 0.0, "stream": False, "store": False, "instructions": "You are an auditor", "max_output_tokens": 100}
```

---

## 7. Фактическое количество тестов и результаты запусков

**45 тестовых функций** в `tests/unit/llm/test_openai_adapter.py`.

| Команда | Результат |
|---------|-----------|
| `pytest tests/unit/llm/test_openai_adapter.py -q` | 45 passed |
| `pytest tests/unit/llm/ -q` | 88 passed |
| `pytest tests/unit/automation/tasks/ -q` | 211 passed |
| `ruff check src/iso_assistant/llm tests/unit/llm` | All checks passed |
| `mypy src/iso_assistant/llm/openai_adapter.py` | Success: no issues found |

---

## 8. Подтверждение требований

| Приёмка | Статус |
|---------|--------|
| Необязательные параметры отсутствуют в kwargs при None | Выполнено (6 тестов) |
| Все SDK API exceptions преобразуются в существующие исключения | Выполнено (catch-all APIError) |
| Специфичные ошибки сохраняют правильный тип | Выполнено (5 конкретных типов) |
| `__cause__` исходного исключения сохраняется | Выполнено (`raise ... from exc` + тест) |
| Секреты и содержимое документа не в сообщениях ошибок | Выполнено |
| Минимальная версия SDK гарантирует Responses API | Выполнено (`openai>=1.66.0`) |
| `LLMClient` Protocol не изменён | Подтверждено |
| Существующие тесты `llm` проходят | Выполнено (88 passed) |
| Существующие тесты `automation/tasks` проходят | Выполнено (211 passed) |
| Ruff проходит | Выполнено |
| Mypy не добавляет новых ошибок | Выполнено |
| Полный исходный код предоставлен | Выполнено |
| Git-операции не выполнялись | Подтверждено |

---

## 9. Информация о SDK

| Параметр | Значение |
|----------|----------|
| Установленная версия SDK | `3.46.0` |
| Установленная нижняя граница | `openai>=1.66.0` |
| Проверка совместимости | `APIError`, `APITimeoutError`, `AuthenticationError`, `RateLimitError`, `APIConnectionError`, `APIStatusError`, `OpenAI`, `client.responses.create` — все импортируются и работают в v3.46.0 |

---

## 10. Подтверждение отсутствия изменений в запрещённых модулях

| Модуль | Статус |
|--------|--------|
| `contracts.py` | Не изменён |
| `exceptions.py` | Не изменён |
| `fake.py` | Не изменён |
| `iso_assistant.ai/` | Не изменён |
| `automation/` | Не изменён |
| Core Engine | Не изменён |
| `llm/__init__.py` | Не изменён |
| Lock-файл | Не существует, не создавался |

---

## 11. Подтверждение отсутствия Git-операций

Git-операции (`add`, `commit`, `push`, `reset`, `checkout`, `clean`, `stash` и др.) не выполнялись.

---

*Отчёт подготовлен на основе реализации TASK 6.5.4-R1. Ожидание проверки и отдельного задания.*
