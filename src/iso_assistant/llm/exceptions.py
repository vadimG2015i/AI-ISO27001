"""LLM client error hierarchy for the provider-independent LLM contract.

All exceptions are safe to surface to callers: they must not contain secrets,
full prompts, document content, or raw provider response bodies.
"""

from __future__ import annotations


class LLMError(Exception):
    """Base class for all LLM client failures."""


class LLMConfigurationError(LLMError):
    """Raised when LLM client configuration is missing or invalid."""


class LLMProviderError(LLMError):
    """Raised when the LLM provider is unreachable or returns an error."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM request exceeds configured timeouts."""


class LLMAuthenticationError(LLMError):
    """Raised when authentication with the LLM provider fails."""


class LLMRateLimitError(LLMError):
    """Raised when the LLM provider rate limits the client."""
