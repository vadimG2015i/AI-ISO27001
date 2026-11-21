"""AI provider error hierarchy.

All exceptions are safe to surface to callers: they must not contain secrets,
full prompts, document content, or raw HTTP response bodies.
"""

from __future__ import annotations


class AIProviderError(Exception):
    """Base class for AI provider failures."""


class UnsupportedProviderError(AIProviderError):
    """Raised when the configured provider is not implemented/supported."""


class AIConfigurationError(AIProviderError):
    """Raised when provider configuration is missing or invalid."""


class ProviderUnavailableError(AIProviderError):
    """Raised when the provider endpoint cannot be reached."""


class ProviderTimeoutError(AIProviderError):
    """Raised when the provider request exceeds configured timeouts."""


class ProviderResponseError(AIProviderError):
    """Raised when the provider returns an invalid, empty, or unusable response."""
