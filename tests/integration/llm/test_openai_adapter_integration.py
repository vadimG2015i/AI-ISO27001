"""Integration tests for iso_assistant.llm.openai_adapter.OpenAIAdapter.

These tests use the REAL OpenAI Python SDK `OpenAI` class (not MagicMock
clients) with `client.responses.create` mocked to avoid real network calls.
This verifies the adapter end-to-end against the actual SDK client class
and real SDK exception types, while remaining fully autonomous (no API key,
no network, no real API calls).

Contrast with tests/unit/llm/test_openai_adapter.py which injects
MagicMock clients and tests adapter logic in isolation.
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

# ---------------------------------------------------------------------------
# Helper: build a mock OpenAI response object (simulating a real SDK Response)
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
    """Create a MagicMock simulating an OpenAI Responses API response object."""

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
    """Create a real OpenAI client with `responses.create` mocked.

    The client itself is a real `OpenAI` SDK instance (created locally, no
    network). Only `responses.create` is replaced with a MagicMock so no
    actual API call is ever made.
    """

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


# ---------------------------------------------------------------------------
# A. Real client instantiation (adapter creates real OpenAI client)
# ---------------------------------------------------------------------------

def test_adapter_creates_real_openai_client_when_not_injected():
    """OpenAIAdapter() without client= instantiates a real OpenAI SDK client."""

    with patch(
        "iso_assistant.llm.openai_adapter.OpenAI",
        side_effect=lambda **kwargs: OpenAI(
            api_key="sk-test-dummy",
            timeout=kwargs.get("timeout", 30.0),
            max_retries=kwargs.get("max_retries", 0),
        ),
    ):
        adapter = OpenAIAdapter()
    assert isinstance(adapter._client, OpenAI)
    assert adapter._owns_client is True
    adapter.close()


def test_adapter_uses_injected_real_client_directly():
    """Injected real OpenAI client is used directly; OpenAI() is not re-created."""

    real_client = _make_real_client_with_mocked_create()
    with patch("iso_assistant.llm.openai_adapter.OpenAI") as mock_openai:
        adapter = OpenAIAdapter(client=real_client)
        adapter.complete(LLMRequest(prompt="hello", model="gpt-4o"))
    mock_openai.assert_not_called()
    real_client.responses.create.assert_called_once()


# ---------------------------------------------------------------------------
# B. Full end-to-end flow with real SDK client + mocked create
# ---------------------------------------------------------------------------

def test_complete_end_to_end_with_real_client():
    """Full flow: real OpenAI client → mocked create → LLMResponse."""

    mock_response = _make_mock_response(output_text="Access control policy is documented.")
    client = _make_real_client_with_mocked_create(response=mock_response)
    adapter = OpenAIAdapter(client=client)

    resp = adapter.complete(LLMRequest(prompt="review policy", model="gpt-4o"))

    assert resp.text == "Access control policy is documented."
    assert resp.model == "gpt-4o"
    assert resp.provider == "openai"
    assert resp.finish_reason == "completed"
    assert resp.request_id == "req_1234567890"
    assert resp.usage == {"input_tokens": 40, "output_tokens": 120, "total_tokens": 160}


def test_complete_uses_real_sdk_call_args():
    """SDK kwargs passed to real client.responses.create match LLMRequest fields."""

    client = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=client)

    adapter.complete(
        LLMRequest(
            prompt="user content",
            system="system instructions",
            model="gpt-4o-mini",
            temperature=0.7,
            max_tokens=512,
        )
    )

    _, kwargs = client.responses.create.call_args
    assert kwargs["model"] == "gpt-4o-mini"
    assert kwargs["input"] == "user content"
    assert kwargs["instructions"] == "system instructions"
    assert kwargs["temperature"] == 0.7
    assert kwargs["max_output_tokens"] == 512
    assert kwargs["stream"] is False
    assert kwargs["store"] is False


def test_complete_sdk_called_exactly_once_per_call_real_client():
    """real client.responses.create called exactly once per complete()."""

    client = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="a", model="gpt-4o"))
    adapter.complete(LLMRequest(prompt="b", model="gpt-4o"))
    assert client.responses.create.call_count == 2


# ---------------------------------------------------------------------------
# C. Response mapping with real SDK client
# ---------------------------------------------------------------------------

def test_output_text_mapped_to_text_real_client():
    client = _make_real_client_with_mocked_create(
        response=_make_mock_response(output_text="Policy statement found.")
    )
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.text == "Policy statement found."


def test_model_from_response_real_client():
    client = _make_real_client_with_mocked_create(
        response=_make_mock_response(model="gpt-4o-2024-05-13")
    )
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.model == "gpt-4o-2024-05-13"


def test_provider_is_openai_real_client():
    client = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.provider == "openai"


def test_usage_tokens_mapped_real_client():
    client = _make_real_client_with_mocked_create(
        response=_make_mock_response(input_tokens=50, output_tokens=200, total_tokens=250)
    )
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.usage == {"input_tokens": 50, "output_tokens": 200, "total_tokens": 250}


def test_missing_usage_handled_real_client():
    client = _make_real_client_with_mocked_create(
        response=_make_mock_response(include_usage=False)
    )
    adapter = OpenAIAdapter(client=client)
    resp = adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert resp.usage == {}


def test_empty_response_rejected_real_client():
    client = _make_real_client_with_mocked_create(
        response=_make_mock_response(output_text="   ")
    )
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="no text content"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_unfinished_response_rejected_real_client():
    client = _make_real_client_with_mocked_create(
        response=_make_mock_response(
            status="incomplete",
            incomplete_details=MagicMock(reason="max_tokens"),
        )
    )
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="not completed"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


# ---------------------------------------------------------------------------
# D. Error mapping with real SDK exception types
# ---------------------------------------------------------------------------

def test_api_timeout_error_mapped_real_client():
    exc = APITimeoutError(request=MagicMock())
    client = _make_real_client_with_mocked_create(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMTimeoutError, match="timed out"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_authentication_error_mapped_real_client():
    exc = AuthenticationError("bad key", response=MagicMock(), body=None)
    client = _make_real_client_with_mocked_create(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMAuthenticationError, match="authentication failed"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_rate_limit_error_mapped_real_client():
    exc = RateLimitError("rate limited", response=MagicMock(), body=None)
    client = _make_real_client_with_mocked_create(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMRateLimitError, match="rate limit"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_api_connection_error_mapped_real_client():
    exc = APIConnectionError(message="connection failed", request=MagicMock())
    client = _make_real_client_with_mocked_create(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="connection error"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_api_status_error_mapped_real_client():
    exc = APIStatusError("server error", response=MagicMock(status_code=500), body=None)
    client = _make_real_client_with_mocked_create(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="API error"):
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))


def test_unknown_api_error_mapped_real_client():
    exc = APIError("unexpected sdk failure", request=MagicMock(), body=None)
    client = _make_real_client_with_mocked_create(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMProviderError, match="OpenAI API error") as exc_info:
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert exc_info.value.__cause__ is exc


def test_original_exception_preserved_as_cause_real_client():
    exc = APITimeoutError(request=MagicMock())
    client = _make_real_client_with_mocked_create(error=exc)
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMTimeoutError) as exc_info:
        adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    assert exc_info.value.__cause__ is exc


# ---------------------------------------------------------------------------
# E. stream rejection and configuration (real client)
# ---------------------------------------------------------------------------

def test_stream_true_rejected_before_sdk_call_real_client():
    client = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=client)
    with pytest.raises(LLMConfigurationError, match="stream=True"):
        adapter.complete(LLMRequest(prompt="t", model="gpt-4o", stream=True))
    client.responses.create.assert_not_called()


def test_timeout_validation_real_client():
    for t in (0.1, 1.0, 30.0):
        adapter = OpenAIAdapter(client=_make_real_client_with_mocked_create(), timeout=t)
        assert adapter._timeout == t


def test_invalid_timeout_rejected_real_client():
    with pytest.raises(LLMConfigurationError, match="positive finite"):
        OpenAIAdapter(
            client=_make_real_client_with_mocked_create(), timeout=float("nan")
        )


# ---------------------------------------------------------------------------
# F. Client lifecycle with real OpenAI client
# ---------------------------------------------------------------------------

def test_close_closes_real_owned_client():
    client = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=client)
    # Force owns_client True so close() acts on the real client
    adapter._owns_client = True
    adapter._client = client
    with patch.object(client, "close", wraps=client.close) as mock_close:
        adapter.close()
        mock_close.assert_called_once()


def test_close_does_not_close_injected_real_client():
    injected = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=injected)
    with patch.object(injected, "close", wraps=injected.close) as mock_close:
        adapter.close()
        mock_close.assert_not_called()


# ---------------------------------------------------------------------------
# G. Protocol satisfaction and no network
# ---------------------------------------------------------------------------

def test_adapter_implements_llm_client_protocol_real_client():
    client = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=client)
    assert isinstance(adapter, LLMClient)


def test_no_real_network_call_made():
    """Verify no actual OpenAI API call occurs — only the mocked create is used."""

    client = _make_real_client_with_mocked_create()
    adapter = OpenAIAdapter(client=client)
    adapter.complete(LLMRequest(prompt="hi", model="gpt-4o"))
    # The mocked create was called; no real HTTP transport was invoked.
    client.responses.create.assert_called_once()


def test_adapter_module_no_network_imports():
    import iso_assistant.llm.openai_adapter as adapter_module

    assert not hasattr(adapter_module, "socket")
    assert not hasattr(adapter_module, "httpx")


__all__ = []
