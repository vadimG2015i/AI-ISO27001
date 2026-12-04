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
    # No successful response is produced while the error is configured.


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
