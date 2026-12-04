"""Unit tests for the OllamaProvider HTTP adapter (mocked transport only)."""

import json

import httpx
import pytest
from pydantic import BaseModel, Field

from iso_assistant.ai.errors import (
    AIConfigurationError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from iso_assistant.ai.ollama_provider import OllamaProvider


class SampleSchema(BaseModel):
    status: str = Field(pattern="^(ok|bad)$")
    score: float = Field(ge=0.0, le=1.0)


def _provider(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    original_client = OllamaProvider._client

    def _client(self):
        return httpx.Client(base_url=self.base_url, timeout=self._timeout, transport=transport, trust_env=False)

    OllamaProvider._client = _client  # type: ignore[assignment]
    try:
        return OllamaProvider(
            base_url=kwargs.get("base_url", "http://192.168.1.100:11434"),
            model=kwargs.get("model", "qwen3"),
            connect_timeout=kwargs.get("connect_timeout", 10),
            read_timeout=kwargs.get("read_timeout", 180),
        )
    finally:
        OllamaProvider._client = original_client  # type: ignore[assignment]


def _generate_with_handler(handler, **provider_kwargs):
    provider = _provider(handler, **provider_kwargs)
    transport = httpx.MockTransport(handler)

    def _client(self):
        return httpx.Client(base_url=self.base_url, timeout=self._timeout, transport=transport, trust_env=False)

    original = OllamaProvider._client
    OllamaProvider._client = _client  # type: ignore[assignment]
    try:
        return provider.generate_structured(
            prompt="Evaluate evidence",
            system_instruction="System instruction",
            response_model=SampleSchema,
            temperature=0.1,
        )
    finally:
        OllamaProvider._client = original  # type: ignore[assignment]


class TestOllamaConfiguration:
    def test_requires_base_url_and_model(self):
        with pytest.raises(AIConfigurationError, match="OLLAMA_BASE_URL"):
            OllamaProvider(base_url="", model="qwen3", connect_timeout=10, read_timeout=180)
        with pytest.raises(AIConfigurationError, match="OLLAMA_MODEL"):
            OllamaProvider(base_url="http://host:11434", model="", connect_timeout=10, read_timeout=180)

    def test_rejects_invalid_url_and_timeouts(self):
        with pytest.raises(AIConfigurationError):
            OllamaProvider(base_url="not-a-url", model="qwen3", connect_timeout=10, read_timeout=180)
        with pytest.raises(AIConfigurationError):
            OllamaProvider(base_url="http://host:11434/api", model="qwen3", connect_timeout=10, read_timeout=180)
        with pytest.raises(AIConfigurationError):
            OllamaProvider(base_url="http://host:11434", model="qwen3", connect_timeout=0, read_timeout=180)
        with pytest.raises(AIConfigurationError):
            OllamaProvider(base_url="http://host:11434", model="qwen3", connect_timeout=10, read_timeout=-1)


class TestOllamaGeneration:
    def test_successful_structured_generation(self):
        seen = {}

        def handler(request: httpx.Request):
            seen["url"] = str(request.url)
            seen["json"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": json.dumps({"status": "ok", "score": 0.8})}},
            )

        result = _generate_with_handler(handler)

        assert isinstance(result, SampleSchema)
        assert result.status == "ok"
        assert result.score == 0.8
        assert seen["url"] == "http://192.168.1.100:11434/api/chat"
        assert seen["json"]["model"] == "qwen3"
        assert seen["json"]["stream"] is False
        assert "format" in seen["json"]
        assert seen["json"]["messages"][0]["role"] == "system"
        assert seen["json"]["messages"][1]["role"] == "user"

    def test_invalid_json_and_schema_failures(self):
        def bad_json(request: httpx.Request):
            return httpx.Response(200, content=b"not-json")

        def bad_content_json(request: httpx.Request):
            return httpx.Response(200, json={"message": {"content": "{not json}"}})

        def bad_schema(request: httpx.Request):
            return httpx.Response(200, json={"message": {"content": json.dumps({"status": "ok", "score": 2})}})

        def empty_content(request: httpx.Request):
            return httpx.Response(200, json={"message": {"content": ""}})

        def missing_fields(request: httpx.Request):
            return httpx.Response(200, json={})

        for handler in (bad_json, bad_content_json, bad_schema, empty_content, missing_fields):
            with pytest.raises(ProviderResponseError):
                _generate_with_handler(handler)

    def test_http_and_model_errors(self):
        def not_found(request: httpx.Request):
            return httpx.Response(404, json={"error": "model 'qwen3' not found"})

        def server_error(request: httpx.Request):
            return httpx.Response(500, json={"error": "internal error"})

        with pytest.raises(ProviderResponseError, match="model was not found"):
            _generate_with_handler(not_found)
        with pytest.raises(ProviderResponseError, match="HTTP error"):
            _generate_with_handler(server_error)

    def test_timeout_and_unavailable(self):
        def timeout_handler(request: httpx.Request):
            raise httpx.ReadTimeout("timeout", request=request)

        def unavailable_handler(request: httpx.Request):
            raise httpx.ConnectError("connection refused", request=request)

        with pytest.raises(ProviderTimeoutError):
            _generate_with_handler(timeout_handler)
        with pytest.raises(ProviderUnavailableError):
            _generate_with_handler(unavailable_handler)

    def test_availability_check(self):
        def ok(request: httpx.Request):
            assert request.url.path == "/api/tags"
            return httpx.Response(200, json={"models": []})

        def down(request: httpx.Request):
            raise httpx.ConnectError("refused", request=request)

        provider = _provider(ok)
        transport_ok = httpx.MockTransport(ok)
        transport_down = httpx.MockTransport(down)

        original = OllamaProvider._client
        try:
            OllamaProvider._client = lambda self: httpx.Client(base_url=self.base_url, timeout=self._timeout, transport=transport_ok, trust_env=False)  # type: ignore[assignment]
            assert provider.is_available() is True

            OllamaProvider._client = lambda self: httpx.Client(base_url=self.base_url, timeout=self._timeout, transport=transport_down, trust_env=False)  # type: ignore[assignment]
            with pytest.raises(ProviderUnavailableError):
                provider.is_available()
        finally:
            OllamaProvider._client = original  # type: ignore[assignment]

    def test_errors_do_not_leak_prompt_or_response_body(self):
        secret_prompt = "SECRET_PROMPT_TEXT"
        secret_body = "SECRET_RESPONSE_BODY"

        def handler(request: httpx.Request):
            return httpx.Response(500, json={"error": secret_body})

        provider = OllamaProvider(base_url="http://host:11434", model="qwen3", connect_timeout=10, read_timeout=180)
        transport = httpx.MockTransport(handler)
        original = OllamaProvider._client
        OllamaProvider._client = lambda self: httpx.Client(base_url=self.base_url, timeout=self._timeout, transport=transport, trust_env=False)  # type: ignore[assignment]
        try:
            with pytest.raises(ProviderResponseError) as exc_info:
                provider.generate_structured(secret_prompt, "system", SampleSchema)
            assert secret_prompt not in str(exc_info.value)
            assert secret_body not in str(exc_info.value)
        finally:
            OllamaProvider._client = original  # type: ignore[assignment]
