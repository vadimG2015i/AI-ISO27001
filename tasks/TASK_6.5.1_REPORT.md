# TASK 6.5.1 Report — LLM Client Contracts

Status: Complete. New provider-independent `iso_assistant.llm` package with `LLMRequest`/`LLMResponse` models, sync `LLMClient` Protocol, typed `LLMError` hierarchy, unit tests, and package exports. Complementary to the existing `ai` package (ABC-based structured output) — no duplication.

---

## 1. Summary of Changes

### 1.1 `src/iso_assistant/llm/exceptions.py` (new)

**File:** `src/iso_assistant/llm/exceptions.py`

Typed error hierarchy for LLM client failures. All exceptions are safe to surface to callers (no secrets, prompts, document content, or raw provider bodies).

| Class | Base | Purpose |
|-------|------|---------|
| `LLMError` | `Exception` | Base class for all LLM client failures |
| `LLMConfigurationError` | `LLMError` | Missing or invalid client configuration |
| `LLMProviderError` | `LLMError` | Provider unreachable or returned an error |
| `LLMTimeoutError` | `LLMError` | Request exceeded configured timeouts |
| `LLMAuthenticationError` | `LLMError` | Authentication with provider failed |
| `LLMRateLimitError` | `LLMError` | Provider rate limited the client |

Base + 5 specialized errors, each carrying a message and supporting exception chaining (`raise ... from ...`).

### 1.2 `src/iso_assistant/llm/contracts.py` (new)

**File:** `src/iso_assistant/llm/contracts.py`

Provider-agnostic request/response models and the sync client Protocol.

- `LLMRequest` (Pydantic BaseModel): `prompt` (min_length=1), `model` (min_length=1), `temperature` (ge=0.0, le=2.0, default 0.0), `max_tokens` (gt=0, optional), `system` (optional str), `stream` (bool, default False).
- `LLMResponse` (Pydantic BaseModel): `text` (min_length=1), `model`, `finish_reason` (optional), `request_id` (optional), `provider` (optional), `usage` (optional dict[str, int]).
- `LLMClient` (`@runtime_checkable` Protocol): `complete(self, request: LLMRequest) -> LLMResponse`. Any object implementing `complete` with a compatible signature satisfies the Protocol via duck typing.

### 1.3 `src/iso_assistant/llm/__init__.py` (new)

**File:** `src/iso_assistant/llm/__init__.py`

Re-exports all contract models, the `LLMClient` Protocol, and all exception types with `__all__`.

---

## 2. What Was NOT Changed (Constraints Honored)

| Constraint | Status |
|------------|--------|
| Core Engine files unchanged | Confirmed — no modifications |
| Automation `contracts.py` / `task_registry.py` unchanged | Confirmed — no modifications |
| Existing ISO 27001 tasks unchanged | Confirmed — no modifications |
| Existing `ai` package untouched | Confirmed — complementary, not duplicative |
| No provider SDKs (OpenAI, Ollama, etc.) | Confirmed |
| No API keys / `.env` | Confirmed |
| No Fake Client | Confirmed |
| No DocumentAnalyzer / LLMDocumentAnalyzer | Confirmed |
| No async / parallel / retry / queue / Celery / Redis | Confirmed |
| No Git operations | Confirmed |

---

## 3. Verification Results

### Tests

| Suite | Tests | Result |
|-------|-------|--------|
| Unit — `tests/unit/llm/test_contracts.py` | 11 | All passed |
| Unit — `tests/unit/llm/test_exceptions.py` | 11 | All passed |
| Combined | 22 | All passed |

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/llm/ -q
```
Result: 22 passed in 0.16s.

Key assertions verified:
- `LLMRequest`/`LLMResponse` reject empty strings (`min_length=1`), out-of-range temperature, and zero/negative `max_tokens`.
- `LLMClient` Protocol is `runtime_checkable`: satisfied by duck-typed objects with a `complete(request: LLMRequest) -> LLMResponse` method; not satisfied by objects missing `complete`.
- All 6 exception types are catchable as `LLMError` and as their own type; support `__cause__` chaining; do not leak secrets.

### Ruff

**All checks passed.**

Command:
```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/llm/ tests/unit/llm/
```
Result: No issues found.

### Mypy

**0 errors in `src/iso_assistant/llm/` (3 source files).**

Command:
```
.venv\Scripts\python.exe -m mypy src/iso_assistant/llm/
```
Result: Success: no issues found.

Note: mypy `import-not-found` on `tests/unit/llm/` test files is pre-existing behavior identical to existing test files (mypy does not add `src` to its path; only pytest does via `pythonpath`). Source files pass cleanly.

### Full suite

The 181 failures in the full suite are all pre-existing `sqlite3.IntegrityError: UNIQUE constraint failed: local_users.username` test-isolation issues in unrelated files (`test_authentication.py`, `test_bootstrap.py`, `test_user_management.py`, etc.). None relate to the new `llm` package.

---

## 4. Changed Files — Summary

| File | Change |
|------|--------|
| `src/iso_assistant/llm/__init__.py` | New — package exports |
| `src/iso_assistant/llm/contracts.py` | New — `LLMRequest`, `LLMResponse`, `LLMClient` Protocol |
| `src/iso_assistant/llm/exceptions.py` | New — `LLMError` base + 5 specialized errors |
| `tests/unit/llm/__init__.py` | New — test package init |
| `tests/unit/llm/test_contracts.py` | New — 11 contract tests |
| `tests/unit/llm/test_exceptions.py` | New — 11 exception tests |

---

## 5. Key Design Decision

The `llm` package uses **Pydantic models + a Protocol** rather than ABCs. This is complementary to the existing `ai` package (which uses `AbstractLLMProvider` ABC with `generate_structured` returning Pydantic response models). The `llm.Protocol`-based `LLMClient` enables structural duck typing — any object with a compatible `complete` method is an `LLMClient` without inheritance — while the `ai` package retains its ABC-based, fail-closed provider resolution. No duplication; both can coexist.

---

*End of report.*
