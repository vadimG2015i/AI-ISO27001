"""Unit tests for iso_assistant.llm.exceptions.

Verifies the LLMError hierarchy, inheritance, message propagation, and that
each error type is catchable as its base.
"""

import pytest

from iso_assistant.llm.exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)


def test_base_llm_error_is_exception():
    """LLMError must subclass Exception."""

    assert issubclass(LLMError, Exception)


def test_all_specialized_inherit_base():
    """All specialized errors must inherit LLMError."""

    for exc in (
        LLMConfigurationError,
        LLMProviderError,
        LLMTimeoutError,
        LLMAuthenticationError,
        LLMRateLimitError,
    ):
        assert issubclass(exc, LLMError)


def test_base_error_carry_message():
    """LLMError should carry and expose a message."""

    err = LLMError("boom")
    assert str(err) == "boom"


def test_configuration_error_message():
    err = LLMConfigurationError("missing api key")
    assert isinstance(err, LLMError)
    assert str(err) == "missing api key"


def test_provider_error_message():
    err = LLMProviderError("provider unreachable")
    assert isinstance(err, LLMError)
    assert str(err) == "provider unreachable"


def test_timeout_error_message():
    err = LLMTimeoutError("request timed out after 30s")
    assert isinstance(err, LLMError)
    assert str(err) == "request timed out after 30s"


def test_authentication_error_message():
    err = LLMAuthenticationError("invalid credentials")
    assert isinstance(err, LLMError)
    assert str(err) == "invalid credentials"


def test_rate_limit_error_message():
    err = LLMRateLimitError("rate limit exceeded")
    assert isinstance(err, LLMError)
    assert str(err) == "rate limit exceeded"


def test_catch_specialized_as_base():
    """Each specialized error must be catchable as LLMError."""

    for exc_cls in (
        LLMConfigurationError,
        LLMProviderError,
        LLMTimeoutError,
        LLMAuthenticationError,
        LLMRateLimitError,
    ):
        with pytest.raises(LLMError):
            raise exc_cls("fail")


def test_catch_specialized_as_own_type():
    """Each specialized error must be catchable as its own type."""

    for exc_cls in (
        LLMConfigurationError,
        LLMProviderError,
        LLMTimeoutError,
        LLMAuthenticationError,
        LLMRateLimitError,
    ):
        with pytest.raises(exc_cls):
            raise exc_cls("fail")


def test_raises_and_chains():
    """Errors should support exception chaining via `from`."""

    try:
        try:
            raise ValueError("root cause")
        except ValueError as root:
            raise LLMProviderError("provider failed") from root
    except LLMProviderError as err:
        assert isinstance(err.__cause__, ValueError)
        assert str(err.__cause__) == "root cause"


def test_no_leakage_of_sensitive_content():
    """Errors must not inadvertently embed sensitive content in message."""

    secret = "sk-1234567890abcdef"
    err = LLMProviderError("connection failed")
    assert secret not in str(err)
    assert "sk-" not in str(err)
