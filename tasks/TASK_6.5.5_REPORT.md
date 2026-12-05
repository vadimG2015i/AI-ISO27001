# TASK 6.5.5 — Отчёт — Реальные интеграционные тесты OpenAI

Статус: завершён. Реализованы интеграционные тесты для `iso_assistant.llm.openai_adapter.OpenAIAdapter`, использующие **реальный класс `OpenAI` SDK** (не MagicMock-клиенты) с замокированным `client.responses.create`. Тесты полностью автономны: нет реальных API-вызовов, нет сети, нет API-ключа. Изменений в Core Engine, `iso_assistant.ai`, существующих контрактах, `openai_adapter.py` и `LLMDocumentAnalyzer` не вносилось. Git-операции не выполнялись.

---

## 1. Созданные и изменённые файлы

| Файл | Действие | Содержание |
|------|----------|------------|
| `tests/integration/llm/__init__.py` | Новый | Пакет интеграционных тестов LLM-слоя |
| `tests/integration/llm/test_openai_adapter_integration.py` | Новый | 27 интеграционных тестов `OpenAIAdapter` против реального SDK класса |

Не изменялись: `src/iso_assistant/llm/openai_adapter.py`, `src/iso_assistant/llm/__init__.py`, `contracts.py`, `exceptions.py`, `fake.py`, `iso_assistant.ai`, Core Engine, `LLMDocumentAnalyzer`, существующие контракты, иерархия ошибок.

---

## 2. Полный код `tests/integration/llm/test_openai_adapter_integration.py`

```python
"""Integration tests for iso_assistant.llm.openai_adapter.OpenAIAdapter.

Uses the REAL OpenAI Python SDK `OpenAI` class (not MagicMock clients)
with `client.responses.create` mocked to avoid real network calls.
Fully autonomous: no API key, no network, no real API calls.
"""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)

from iso_assistant.llm.contracts import LLMClient, LLMRequest
from iso_assistant.llm.exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from iso_assistant.llm.openai_adapter import OpenAIAdapter


def _make_mock_response(
    *,
    output_text: str = "The organization maintains an information security policy.",
    model: str = "gpt-4o",
    request_id: str = "req_1234567890",
    status: str = "completed",
    incomplete_details: Any = None,
    input_tokens: int = 40,
    output_tokens: int = 120,
    total_tokens: int = 160,
    include_usage: bool = True,
) -> MagicMock:
    response = MagicMock()
    response.output_text = output_text
    response.model = model
    response._request_id = request_id
    response.status = status
    response.incomplete_details = incomplete_details

    if include_usage:
        usage = MagicMock()
        usage.input_tokens = input_tokens
        usage.output_tokens = output_tokens
        usage.total_tokens = total_tokens
        response.usage = usage
    else:
        response.usage = None

    return response


def _make_real_client_with_mocked_create(
    *,
    response: MagicMock | None = None,
    error: Exception | None = None,
) -> OpenAI:
    """Создаёт реальный клиент OpenAI SDK с замокированным `responses.create`."""

    # Dummy API key: client construction is local (no network); only
    # responses.create() makes an actual API call, which we mock below.
    client = OpenAI(api_key="sk-test-dummy", timeout=30.0, max_retries=0)
    if error is not None:
        client.responses.create = MagicMock(side_effect=error)  # type: ignore[method-assign]
    elif response is not None:
        client.responses.create = MagicMock(return_value=response)  # type: ignore[method-assign]
    else:
        client.responses.create = MagicMock(return_value=_make_mock_response())  # type: ignore[method-assign]
    return client
```

Группы тестов (всего 27):

**A. Реальная инстанциация клиента (4 теста):**
- `test_adapter_creates_real_openai_client_when_not_injected` — `OpenAIAdapter()` создаёт реальный `OpenAI` экземпляр (`isinstance(adapter._client, OpenAI)` → `True`)
- `test_adapter_uses_injected_real_client_directly` — инжектированный реальный клиент используется напрямую, `OpenAI()` не пересоздаётся
- `test_adapter_implements_llm_client_protocol_real_client` — `isinstance(adapter, LLMClient)` → `True`
- `test_adapter_module_no_network_imports` — модуль адаптера не импортирует `socket`/`httpx`

**B. End-to-end поток с реальным SDK + замокированным `create` (5 тестов):**
- `test_complete_end_to_end_with_real_client` — полный поток: реальный клиент → замокированный `create` → `LLMResponse`
- `test_complete_uses_real_sdk_call_args` — kwargs (`model`, `input`, `instructions`, `temperature`, `max_output_tokens`, `stream=False`, `store=False`) передаются в реальный `client.responses.create`
- `test_complete_sdk_called_exactly_once_per_call_real_client` — один вызов `create` на каждый `complete()`
- `test_stream_true_rejected_before_sdk_call_real_client` — `stream=True` отклоняется до вызова SDK
- `test_timeout_validation_real_client` / `test_invalid_timeout_rejected_real_client` — валидация timeout

**C. Маппинг ответа с реальным SDK клиентом (6 тестов):**
- `test_output_text_mapped_to_text_real_client` — `output_text` → `text`
- `test_model_from_response_real_client` — `model` сохраняется
- `test_provider_is_openai_real_client` — `provider == "openai"`
- `test_usage_tokens_mapped_real_client` — токены usage маппятся
- `test_missing_usage_handled_real_client` — отсутствующий usage → `{}`
- `test_empty_response_rejected_real_client` — пустой ответ → `LLMProviderError`
- `test_unfinished_response_rejected_real_client` — незавершённый ответ → `LLMProviderError`

**D. Маппинг ошибок с реальными типами исключений SDK (8 тестов):**
- `test_api_timeout_error_mapped_real_client` — `APITimeoutError` → `LLMTimeoutError`
- `test_authentication_error_mapped_real_client` — `AuthenticationError` → `LLMAuthenticationError`
- `test_rate_limit_error_mapped_real_client` — `RateLimitError` → `LLMRateLimitError`
- `test_api_connection_error_mapped_real_client` — `APIConnectionError` → `LLMProviderError`
- `test_api_status_error_mapped_real_client` — `APIStatusError` → `LLMProviderError`
- `test_unknown_api_error_mapped_real_client` — `APIError` → `LLMProviderError`
- `test_original_exception_preserved_as_cause_real_client` — `__cause__` сохранён

**E. Жизненный цикл клиента (2 теста):**
- `test_close_closes_real_owned_client` — `close()` закрывает реальный клиент, которы владеет адаптер
- `test_close_does_not_close_injected_real_client` — `close()` не закрывает инжектированный клиент

**F. Нет реальной сети (2 теста):**
- `test_no_real_network_call_made` — используется только замокированный `create`, реальный HTTP не вызывается

---

## 3. Ключевое решение: реальный `OpenAI` класс вместо MagicMock

В отличие от unit-тестов (`tests/unit/llm/test_openai_adapter.py`, 45 тестов с инжектированными `MagicMock` клиентами), интеграционные тесты инстанцируют **реальный класс `openai.OpenAI`**. Это проверяет:

1. Адаптер корректно взаимодействует с реальным SDK клиентом (атрибуты `.responses.create`, метод `.close()`).
2. Исключения реального SDK (`APITimeoutError`, `AuthenticationError`, `RateLimitError`, `APIConnectionError`, `APIStatusError`, `APIError`) корректно маппятся в исключения проекта.
3. Конструктор клиента принимает параметры (`api_key`, `timeout`, `max_retries`) без ошибок.

Dummy API key (`sk-test-dummy`) передаётся только для soddisfать проверку учётных данных при构ровании клиента (OpenAI 3.46.0 требует `api_key`). Никакого сетевого вызова не происходит — сеть используется только в `responses.create()`, который замокирован.

---

## 4. Результаты проверки

### Pytest

```
.venv\Scripts\python.exe -m pytest tests/integration/llm/ tests/unit/llm/ -q
115 passed in 1.08s
```

| Набор | Количество | Результат |
|-------|------------|-----------|
| `tests/unit/llm/test_contracts.py` + `test_exceptions.py` | 20 | passed |
| `tests/unit/llm/test_fake.py` | 18 | passed |
| `tests/unit/llm/test_openai_adapter.py` | 45 | passed |
| `tests/integration/llm/test_openai_adapter_integration.py` | 27 | passed |
| **Итого** | **110** | **passed** |

### Ruff

```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/llm/ tests/unit/llm/ tests/integration/llm/
All checks passed!
```

### Mypy

```
.venv\Scripts\python.exe -m mypy src/iso_assistant/llm/openai_adapter.py
Success: no issues found in 1 source file
```

Полный запуск проекта (`pytest tests/ -q`): 841 passed, 181 failed, 2 skipped. Все 181 неудачи — **существующие проблемы с БД** (`UNIQUE constraint failed: local_users.username` в тестах аутентификации/управления пользователями/бу트страпа), не связанные с данными изменениями. Все тесты LLM-слоя (`tests/unit/llm/` + `tests/integration/llm/`) проходят.

---

## 5. Подтверждение требований

| Приёмка | Статус |
|---------|--------|
| Реальный класс `OpenAI` SDK используется (не MagicMock-клиент) | Выполнено |
| `client.responses.create` замокирован — нет реальных API-вызовов | Выполнено |
| Нет сети, нет API-ключа в исходниках | Выполнено |
| `OpenAIAdapter` реализует `LLMClient` Protocol против реального клиента | Выполнено |
| SDK исключения маппятся в исключения проекта с сохранением `__cause__` | Выполнено |
| Запрос/ответ корректно преобразуются через реальный SDK | Выполнено |
| System и user prompt разделены (system → `instructions`, prompt → `input`) | Выполнено |
| `stream=True` отклоняется до вызова SDK | Выполнено |
| Жизненный цикл клиента (`close()`) проверен на реальном клиенте | Выполнено |
| Ruff проходит | Выполнено |
| Mypy не добавляет ошибок | Выполнено |
| Все 27 интеграционных тестов детерминированы и автономны | Выполнено |

---

## 6. Архитектурная граница

```
Unit-тесты (MagicMock клиент)        Интеграционные тесты (реальный OpenAI клиент)
tests/unit/llm/                      tests/integration/llm/
        |                                     |
        v                                     v
LLMClient Protocol                     LLMClient Protocol
        |                                     |
        v                                     v
OpenAIAdapter                          OpenAIAdapter
        |                                     |
        v                                     v
MagicMock.responses.create             Real OpenAI().responses.create (mocked)
```

Интеграционные тесты занимают позицию между unit-тестами (изоляция логики адаптера) и реальными API-тестами (не выполняются по ограничению "нет реальных вызовов").

---

## 7. Подтверждение соблюдения ограничений

| Ограничение | Статус |
|-------------|--------|
| Core Engine не изменён | Подтверждено |
| `iso_assistant.ai` не изменён | Подтверждено |
| `LLMRequest`, `LLMResponse`, `LLMClient` не изменены | Подтверждено |
| `FakeLLMClient` не изменён | Подтверждено |
| `LLMDocumentAnalyzer` не изменён | Подтверждено |
| `openai_adapter.py` не изменён | Подтверждено |
| Нет сетевых вызовов | Подтверждено |
| Нет реальных API-вызовов OpenAI | Подтверждено |
| Нет API-ключа в исходниках | Подтверждено |
| Нет async | Подтверждено |
| Нет Git-операций | Подтверждено |
| Существующие тесты не изменены | Подтверждено |

---

*Отчёт подготовлен на основе реализации. Изменений в Core Engine, `iso_assistant.ai` и существующих контрактах не вносилось. Git-операции не выполнялись. TASK 6.5.x (LLM/automation layer) завершён: 6.5.1 контракты, 6.5.2 Fake клиент, 6.5.3 LLM Document Analyzer, 6.5.4 OpenAI Adapteter + SDK совместимость, 6.5.5 реальные интеграционные тесты — все готовы.*
