"""Unit tests for the Ollama LLMClient adapter (TASK 6.2.1).

No network: the adapter's HTTP client is replaced with a fake.
"""

import httpx
import pytest

from iso_assistant.llm.contracts import LLMRequest
from iso_assistant.llm.exceptions import (
    LLMConfigurationError,
    LLMProviderError,
    LLMTimeoutError,
)
from iso_assistant.llm.ollama_adapter import OllamaAdapter


class _FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class _FakeClient:
    def __init__(self, response=None, exc=None):
        self._response = response
        self._exc = exc
        self.posts = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url):
        return self._response

    def post(self, url, json=None):
        self.posts.append((url, json))
        if self._exc is not None:
            raise self._exc
        return self._response


def _adapter(fake: _FakeClient) -> OllamaAdapter:
    adapter = OllamaAdapter(base_url="http://localhost:11434", model="llama3")
    adapter._client = lambda: fake  # type: ignore[method-assign]
    return adapter


def _request(**overrides) -> LLMRequest:
    data = {"prompt": "hello", "model": "llama3"}
    data.update(overrides)
    return LLMRequest(**data)


def test_complete_maps_content():
    fake = _FakeClient(_FakeResponse(payload={"message": {"content": "hi"}, "model": "llama3"}))
    response = _adapter(fake).complete(_request())
    assert response.text == "hi"
    assert response.provider == "ollama"
    assert response.model == "llama3"


def test_complete_posts_chat_payload():
    fake = _FakeClient(_FakeResponse(payload={"message": {"content": "hi"}}))
    _adapter(fake).complete(_request(system="sys", temperature=0.0))
    url, payload = fake.posts[0]
    assert url == "/api/chat"
    assert payload["stream"] is False
    assert payload["messages"][0] == {"role": "system", "content": "sys"}


def test_model_not_found_raises_provider_error():
    fake = _FakeClient(_FakeResponse(status_code=404, payload={"error": "model not found"}))
    with pytest.raises(LLMProviderError, match="not found"):
        _adapter(fake).complete(_request())


def test_http_error_raises_provider_error():
    fake = _FakeClient(_FakeResponse(status_code=500, payload={"error": "boom"}))
    with pytest.raises(LLMProviderError, match="HTTP error"):
        _adapter(fake).complete(_request())


def test_timeout_raises_timeout_error():
    fake = _FakeClient(exc=httpx.TimeoutException("t"))
    with pytest.raises(LLMTimeoutError):
        _adapter(fake).complete(_request())


def test_connection_error_raises_provider_error():
    fake = _FakeClient(exc=httpx.RequestError("c"))
    with pytest.raises(LLMProviderError, match="unavailable"):
        _adapter(fake).complete(_request())


def test_empty_content_raises_provider_error():
    fake = _FakeClient(_FakeResponse(payload={"message": {"content": "   "}}))
    with pytest.raises(LLMProviderError, match="empty"):
        _adapter(fake).complete(_request())


def test_stream_not_supported():
    with pytest.raises(LLMConfigurationError):
        _adapter(_FakeClient()).complete(_request(stream=True))


def test_invalid_base_url_rejected():
    with pytest.raises(LLMConfigurationError):
        OllamaAdapter(base_url="not-a-url", model="m")


def test_base_url_with_path_rejected():
    with pytest.raises(LLMConfigurationError):
        OllamaAdapter(base_url="http://host:11434/api", model="m")


def test_empty_model_rejected():
    with pytest.raises(LLMConfigurationError):
        OllamaAdapter(base_url="http://host:11434", model=" ")