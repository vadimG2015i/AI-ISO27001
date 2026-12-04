"""Unit tests for iso_assistant.llm.openai_adapter.OpenAIAdapter.

All tests are autonomous: no real API calls, no network, no API key required.
Uses injected mock clients to verify SDK interaction and error mapping.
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

# ---------------------------------------------------------------------------
# Helper: build a mock OpenAI response object
# ---------------------------------------------------------------------------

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
    """Create a MagicMock simulating an OpenAI Responses API response."""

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


def _make_mock_client(
    *,
    response: MagicMock | None = None,
    error: Exception | None = None,
) -> MagicMock:
    """Create a MagicMock simulating an OpenAI SDK client."""

    client = MagicMock()
    if error is not None:
        client.responses.create.side_effect = error
    elif response is not None:
        client.responses.create.return_value = response
    else:
        client.responses.create.return_value = _make_mock_response()
    return client


# ---------------------------------------------------------------------------
# A. Protocol and constructor
# ---------------------------------------------------------------------------

def test_implements_llm_client_protocol():
    """OpenAIAdapter satisfies isinstance(..., LLMClient)."""

    adapter = OpenAIAdapter(client=_make_mock_client())
    assert isinstance(adapter, LLMClient)


def test_uses_injected_client_without_creating_second():
    """Injected client is used directly; OpenAI() is not called."""

    injected = _make_mock_client()
    with patch("iso_assistant.llm.openai_adapter.OpenAI") as mock_openai:
        adapter = OpenAIAdapter(client=injected)
        adapter.complete(LLMRequest(prompt="hello", model="gpt-4o"))
    mock_openai.assert_not_called()
    injected.responses.create.assert_called_once()


def test_timeout_validation_positive():
    """Accepts positive timeout values."""

    for t in (0.1, 1.0, 30.0, 120.0):
        adapter = OpenAIAdapter(client=_make_mock_client(), timeout=t)
        assert adapter._timeout == t


def test_timeout_validation_zero_rejected():
    """Zero timeout is rejected."""

    with pytest.raises(LLMConfigurationError, match="positive finite"):
        OpenAIAdapter(client=_make_mock_client(), timeout=0.0)


def test_timeout_validation_negative_rejected():
    """Negative timeout is rejected."""

    with pytest.raises(LLMConfigurationError, match="positive finite"):
        OpenAIAdapter(client=_make_mock_client(), timeout=-5.0)


def test_timeout_validation_nan_rejected():
    """NaN timeout is rejected."""

    with pytest.raises(LLMConfigurationError, match="positive finite"):
        OpenAIAdapter(client=_make_mock_client(), timeout=float("nan"))


def test_timeout_validation_inf_rejected():
    """Infinity timeout is rejected."""

    with pytest.raises(LLMConfigurationError, match="positive finite"):
        OpenAIAdapter(client=_make_mock_client(), timeout=float("inf"))


def test_client_creation_error_wrapped():
    """OpenAI SDK client creation failure becomes LLMConfigurationError."""

    with patch(
        "iso_assistant.llm.openai_adapter.OpenAI",
        side_effect=RuntimeError("boom"),
    ), pytest.raises(LLMConfigurationError, match="Failed to create OpenAI client"):
        OpenAIAdapter()


def test_close_closes_own_client():
    """close() closes the SDK client when the adapter owns it."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    # Force owns_client True for test by creating without injected client
    adapter._owns_client = True
    adapter._client = client
    adapter.close()
    client.close.assert_called_once()


def test_close_does_not_close_injected_client():
    """close() does not close an externally injected client."""

    injected = _make_mock_client()
    adapter = OpenAIAdapter(client=injected)
    adapter.close()
    injected.close.assert_not_called()


# ---------------------------------------------------------------------------
# B. Request mapping
# ---------------------------------------------------------------------------

def test_model_passed_correctly():
    """model from LLMRequest is passed to SDK."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="test", model="gpt-4o-mini"))
    _, kwargs = client.responses.create.call_args
    assert kwargs["model"] == "gpt-4o-mini"


def test_prompt_passed_as_input():
    """prompt is passed as 'input' to the SDK."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="user prompt text", model="gpt-4o"))
    _, kwargs = client.responses.create.call_args
    assert kwargs["input"] == "user prompt text"


def test_system_passed_as_instructions():
    """system is passed separately as 'instructions'."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(
        LLMRequest(prompt="user", system="system instructions", model="gpt-4o")
    )
    _, kwargs = client.responses.create.call_args
    assert kwargs["instructions"] == "system instructions"


def test_system_not_concatenated_with_prompt():
    """system and prompt are not merged into a single field."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(
        LLMRequest(
            prompt="user content",
            system="system content",
            model="gpt-4o",
        )
    )
    _, kwargs = client.responses.create.call_args
    assert kwargs["input"] == "user content"
    assert kwargs["instructions"] == "system content"
    assert kwargs["input"] != kwargs["instructions"]


def test_temperature_passed_correctly():
    """temperature is passed through to the SDK."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="t", model="gpt-4o", temperature=0.7))
    _, kwargs = client.responses.create.call_args
    assert kwargs["temperature"] == 0.7


def test_max_tokens_mapped_to_max_output_tokens():
    """max_tokens is mapped to max_output_tokens."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="t", model="gpt-4o", max_tokens=1024))
    _, kwargs = client.responses.create.call_args
    assert kwargs["max_output_tokens"] == 1024


def test_system_none_instructions_absent():
    """system=None → instructions key absent from SDK kwargs."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="t", model="gpt-4o", system=None))
    _, kwargs = client.responses.create.call_args
    assert "instructions" not in kwargs


def test_system_set_instructions_present():
    """system="..." → instructions present with correct value."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(
        LLMRequest(prompt="t", model="gpt-4o", system="system instructions")
    )
    _, kwargs = client.responses.create.call_args
    assert kwargs["instructions"] == "system instructions"


def test_max_tokens_none_max_output_tokens_absent():
    """max_tokens=None → max_output_tokens key absent from SDK kwargs."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="t", model="gpt-4o", max_tokens=None))
    _, kwargs = client.responses.create.call_args
    assert "max_output_tokens" not in kwargs


def test_max_tokens_set_max_output_tokens_present():
    """max_tokens=100 → max_output_tokens=100 in SDK kwargs."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="t", model="gpt-4o", max_tokens=100))
    _, kwargs = client.responses.create.call_args
    assert kwargs["max_output_tokens"] == 100


def test_both_optional_none_both_absent():
    """system=None and max_tokens=None → both keys absent."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(
        LLMRequest(prompt="t", model="gpt-4o", system=None, max_tokens=None)
    )
    _, kwargs = client.responses.create.call_args
    assert "instructions" not in kwargs
    assert "max_output_tokens" not in kwargs


def test_both_optional_set_both_present():
    """system="..." and max_tokens=200 → both keys present."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(
        LLMRequest(
            prompt="t",
            model="gpt-4o",
            system="system instructions",
            max_tokens=200,
        )
    )
    _, kwargs = client.responses.create.call_args
    assert kwargs["instructions"] == "system instructions"
    assert kwargs["max_output_tokens"] == 200


def test_store_false():
    """store=False is always set."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="t", model="gpt-4o"))
    _, kwargs = client.responses.create.call_args
    assert kwargs["store"] is False


def test_stream_false():
    """stream=False is always set."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="t", model="gpt-4o"))
    _, kwargs = client.responses.create.call_args
    assert kwargs["stream"] is False


def test_stream_true_rejected_before_sdk_call():
    """stream=True raises LLMConfigurationError before calling the SDK."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMConfigurationError, match="stream=True"):
        adapter.complete(LLMRequest(prompt="t", model="gpt-4o", stream=True))
    client.responses.create.assert_not_called()


def test_sdk_called_exactly_once():
    """SDK create is called exactly once per complete() call."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="a", model="gpt-4o"))
    adapter.complete(LLMRequest(prompt="b", model="gpt-4o"))
    assert client.responses.create.call_count == 2


# ---------------------------------------------------------------------------
# C. Response mapping
# ---------------------------------------------------------------------------

def test_output_text_mapped_to_text():
    """response.output_text becomes LLMResponse.text."""

    client = _make_mock_client(response=_make_mock_response(output_text="Hello world"))
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.text == "Hello world"


def test_model_from_response():
    """response.model becomes LLMResponse.model."""

    client = _make_mock_client(response=_make_mock_response(model="gpt-4o-2024"))
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.model == "gpt-4o-2024"


def test_request_id_from_response():
    """response._request_id becomes LLMResponse.request_id."""

    client = _make_mock_client(response=_make_mock_response(request_id="req_abc"))
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.request_id == "req_abc"


def test_provider_is_openai():
    """provider is always 'openai'."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.provider == "openai"


def test_usage_tokens_mapped():
    """usage input_tokens/output_tokens/total_tokens are mapped."""

    client = _make_mock_client(
        response=_make_mock_response(input_tokens=50, output_tokens=200, total_tokens=250)
    )
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.usage == {"input_tokens": 50, "output_tokens": 200, "total_tokens": 250}


def test_missing_usage_handled():
    """Missing usage results in None usage dict."""

    client = _make_mock_client(response=_make_mock_response(include_usage=False))
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.usage == {}


def test_empty_response_rejected():
    """Response with only whitespace text raises LLMProviderError."""

    client = _make_mock_client(response=_make_mock_response(output_text="   "))
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="no text content"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_unfinished_response_rejected():
    """Response with status != completed raises LLMProviderError."""

    client = _make_mock_client(
        response=_make_mock_response(
            status="incomplete",
            incomplete_details=MagicMock(reason="max_tokens"),
        )
    )
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="not completed"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_completed_response_finish_reason():
    """Completed response gets finish_reason 'completed'."""

    client = _make_mock_client()
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.finish_reason == "completed"


# ---------------------------------------------------------------------------
# D. Error mapping
# ---------------------------------------------------------------------------

def test_api_timeout_error_mapped():
    """APITimeoutError becomes LLMTimeoutError."""

    exc = APITimeoutError(request=MagicMock())
    client = _make_mock_client(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMTimeoutError, match="timed out"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_authentication_error_mapped():
    """AuthenticationError becomes LLMAuthenticationError."""

    exc = AuthenticationError("bad key", response=MagicMock(), body=None)
    client = _make_mock_client(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMAuthenticationError, match="authentication failed"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_rate_limit_error_mapped():
    """RateLimitError becomes LLMRateLimitError."""

    exc = RateLimitError("rate limited", response=MagicMock(), body=None)
    client = _make_mock_client(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMRateLimitError, match="rate limit"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_api_connection_error_mapped():
    """APIConnectionError becomes LLMProviderError."""

    exc = APIConnectionError(message="connection failed", request=MagicMock())
    client = _make_mock_client(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="connection error"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_api_status_error_mapped():
    """APIStatusError becomes LLMProviderError."""

    exc = APIStatusError("server error", response=MagicMock(status_code=500), body=None)
    client = _make_mock_client(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="API error"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_original_exception_preserved_as_cause():
    """Original SDK exception is preserved as __cause__."""

    exc = APITimeoutError(request=MagicMock())
    client = _make_mock_client(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMTimeoutError) as exc_info:
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert exc_info.value.__cause__ is exc


def test_error_message_no_api_key():
    """Error messages do not contain API key."""

    client = _make_mock_client(error=AuthenticationError("bad key", response=MagicMock(), body=None))
    adapter = OpenAIAdapter(client=client, api_key="sk-secret123")
    with pytest.raises(LLMAuthenticationError) as exc_info:
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert "sk-secret123" not in str(exc_info.value)


def test_error_message_no_prompt():
    """Error messages do not contain full prompt text."""

    client = _make_mock_client(error=APIConnectionError(message="down", request=MagicMock()))
    adapter = OpenAIAdapter(client=client)
    long_prompt = "A" * 5000
    with pytest.raises(LLMProviderError) as exc_info:
        adapter.complete(LLMRequest(prompt=long_prompt, model="gpt-4o"))
    assert long_prompt not in str(exc_info.value)


def test_unknown_sdk_error_mapped_to_provider_error():
    """Any other SDK APIError subclass becomes LLMProviderError with preserved __cause__."""

    exc = APIError("unexpected sdk failure", request=MagicMock(), body=None)
    client = _make_mock_client(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="OpenAI API error") as exc_info:
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert exc_info.value.__cause__ is exc


# ---------------------------------------------------------------------------
# E. Network isolation (covered by mock-based tests above)
# ---------------------------------------------------------------------------

def test_no_network_modules_imported():
    """Adapter module does not import socket or raw HTTP clients."""

    import iso_assistant.llm.openai_adapter as adapter_module

    assert not hasattr(adapter_module, "socket")
    assert not hasattr(adapter_module, "httpx")


__all__ = []
