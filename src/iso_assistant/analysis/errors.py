"""Error hierarchy for the semantic analysis engine.

All exceptions are safe to surface to callers: they never contain secrets, API
keys, full prompts, raw document text, or raw provider response bodies.
"""

from __future__ import annotations


class SemanticAnalysisError(Exception):
    """Base class for all semantic analysis failures."""


class SemanticAnalysisConfigurationError(SemanticAnalysisError):
    """Raised when the engine or profile is configured incorrectly."""


class SemanticAnalysisProviderError(SemanticAnalysisError):
    """Raised when the LLM provider is unavailable, times out, or errors.

    Wraps the underlying provider error as ``__cause__`` while exposing only a
    generic, non-sensitive message.
    """


class SemanticAnalysisResponseError(SemanticAnalysisError):
    """Raised when the model returns an empty, malformed, or invalid response."""


__all__ = [
    "SemanticAnalysisConfigurationError",
    "SemanticAnalysisError",
    "SemanticAnalysisProviderError",
    "SemanticAnalysisResponseError",
]