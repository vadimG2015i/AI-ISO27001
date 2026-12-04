"""Unit tests for iso_assistant.llm.contracts.

Verifies LLMRequest/LLMResponse model validation, defaults, and that the
LLMClient Protocol is satisfied by duck-typed implementations.
"""

import uuid

import pytest
from pydantic import ValidationError

from iso_assistant.llm.contracts import LLMClient, LLMRequest, LLMResponse


def test_llm_request_defaults():
    """LLMRequest should construct with required fields and sensible defaults."""

    req = LLMRequest(prompt="review this policy", model="ollama:default")
    assert req.prompt == "review this policy"
    assert req.model == "ollama:default"
    assert req.temperature == 0.0
    assert req.max_tokens is None
    assert req.system is None
    assert req.stream is False


def test_llm_request_full_values():
    """LLMRequest should accept all optional fields."""

    req = LLMRequest(
        prompt="draft a gap assessment",
        model="mistral",
        temperature=0.7,
        max_tokens=1024,
        system="You are an ISO 27001 auditor.",
        stream=True,
    )
    assert req.temperature == 0.7
    assert req.max_tokens == 1024
    assert req.system == "You are an ISO 27001 auditor."
    assert req.stream is True


def test_llm_request_rejects_empty_prompt():
    """Empty prompts must be rejected."""

    with pytest.raises(ValidationError):
        LLMRequest(prompt="", model="m")


def test_llm_request_rejects_bad_temperature():
    """Temperature out of [0, 2] must be rejected."""

    with pytest.raises(ValidationError):
        LLMRequest(prompt="x", model="m", temperature=5.0)
    with pytest.raises(ValidationError):
        LLMRequest(prompt="x", model="m", temperature=-0.1)


def test_llm_request_rejects_zero_max_tokens():
    """max_tokens must be greater than zero when provided."""

    with pytest.raises(ValidationError):
        LLMRequest(prompt="x", model="m", max_tokens=0)


def test_llm_response_defaults():
    """LLMResponse should construct with required text/model fields."""

    resp = LLMResponse(text="compliant", model="mistral")
    assert resp.text == "compliant"
    assert resp.model == "mistral"
    assert resp.finish_reason is None
    assert resp.request_id is None
    assert resp.provider is None
    assert resp.usage is None


def test_llm_response_full_values():
    """LLMResponse should accept all optional fields."""

    resp = LLMResponse(
        text="Partially Compliant",
        model="mistral",
        finish_reason="stop",
        request_id=str(uuid.uuid4()),
        provider="ollama",
        usage={"prompt_tokens": 40, "completion_tokens": 120, "total_tokens": 160},
    )
    assert resp.finish_reason == "stop"
    assert resp.provider == "ollama"
    assert resp.usage == {"prompt_tokens": 40, "completion_tokens": 120, "total_tokens": 160}


def test_llm_response_rejects_empty_text():
    """Empty response text must be rejected."""

    with pytest.raises(ValidationError):
        LLMResponse(text="", model="m")


def test_llm_client_protocol_satisfied_by_duck_typing():
    """LLMClient (runtime_checkable Protocol) should accept duck-typed objects."""

    class _StubClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            return LLMResponse(text=f"echo:{request.prompt}", model=request.model)

    stub = _StubClient()
    assert isinstance(stub, LLMClient)
    resp = stub.complete(LLMRequest(prompt="hi", model="m"))
    assert resp.text == "echo:hi"
    assert resp.model == "m"


def test_llm_client_protocol_rejects_missing_complete():
    """Objects without complete should not satisfy LLMClient."""

    class _NotClient:
        pass

    assert not isinstance(_NotClient(), LLMClient)
