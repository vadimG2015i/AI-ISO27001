"""Provider-independent LLM client contracts.

Defines the canonical request/response models and the sync client Protocol
that all LLM backends must satisfy. No provider SDKs or secrets are referenced.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field


class LLMRequest(BaseModel):
    """Canonical text request sent to an LLM provider.

    Provider-agnostic: implementations translate this into their native
    request format without leaking provider-specific schema details upward.
    """

    prompt: str = Field(
        min_length=1,
        description="User-facing prompt text to send to the model.",
    )
    model: str = Field(min_length=1, description="Model identifier to use for generation.")
    temperature: float = Field(
        default=0.0,
        ge=0.0,
        le=2.0,
        description="Sampling temperature (0.0 = deterministic).",
    )
    max_tokens: int | None = Field(
        default=None,
        gt=0,
        description="Maximum tokens to generate; None uses provider default.",
    )
    system: str | None = Field(
        default=None,
        description="Optional system instruction/context prepended to the prompt.",
    )
    stream: bool = Field(
        default=False,
        description="Whether to stream the response (ignored by sync clients).",
    )


class LLMResponse(BaseModel):
    """Canonical text response returned by an LLM provider.

    Provider-agnostic: implementations normalize their native response into
    this shape without exposing raw provider bodies.
    """

    text: str = Field(min_length=1, description="Generated completion text.")
    model: str = Field(description="Model that produced the response.")
    finish_reason: str | None = Field(
        default=None,
        description="Reason generation stopped (e.g. 'stop', 'length', 'content_filter').",
    )
    request_id: str | None = Field(
        default=None,
        description="Provider-assigned or client-generated request identifier.",
    )
    provider: str | None = Field(
        default=None,
        description="Provider name that served the request (e.g. 'ollama', 'openai').",
    )
    usage: dict[str, int] | None = Field(
        default=None,
        description="Token usage counts if reported by the provider.",
    )


@runtime_checkable
class LLMClient(Protocol):
    """Synchronous LLM client Protocol.

    Any object implementing ``complete`` with this signature is an LLMClient.
    Implementations may raise :class:`iso_assistant.llm.exceptions.LLMError`
    subclasses on failure.
    """

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a single synchronous completion request."""


__all__ = ["LLMClient", "LLMRequest", "LLMResponse"]
