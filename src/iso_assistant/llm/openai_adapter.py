"""OpenAI adapter implementing iso_assistant.llm.contracts.LLMClient.

Wraps the official OpenAI Python SDK Responses API and maps requests/responses
to the provider-independent LLM contract. No ISO 27001 or business logic here.
"""

from __future__ import annotations

import math
from typing import Any

from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)

from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)


class OpenAIAdapter:
    """OpenAI SDK-backed LLMClient implementation.

    Uses the OpenAI Responses API. Structurally satisfies the LLMClient
    Protocol without inheriting from AbstractLLMProvider.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        timeout: float = 30.0,
        client: Any = None,
    ) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise LLMConfigurationError("timeout must be a positive finite number")

        self._timeout = timeout
        self._owns_client = client is None

        if client is not None:
            self._client = client
        else:
            try:
                self._client = OpenAI(
                    api_key=api_key,
                    timeout=timeout,
                    max_retries=0,
                )
            except Exception as exc:
                raise LLMConfigurationError(
                    f"Failed to create OpenAI client: {type(exc).__name__}"
                ) from exc

    def close(self) -> None:
        """Close the SDK client if this adapter owns it.

        Injected clients are not closed: their lifecycle is owned by the caller.
        """
        if self._owns_client and hasattr(self._client, "close"):
            self._client.close()

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a single synchronous completion request via OpenAI Responses API."""

        if request.stream:
            raise LLMConfigurationError(
                "stream=True is not supported by OpenAIAdapter"
            )

        try:
            kwargs: dict[str, object] = {
                "model": request.model,
                "input": request.prompt,
                "temperature": request.temperature,
                "stream": False,
                "store": False,
            }
            if request.system is not None:
                kwargs["instructions"] = request.system
            if request.max_tokens is not None:
                kwargs["max_output_tokens"] = request.max_tokens

            response = self._client.responses.create(**kwargs)
        except APITimeoutError as exc:
            raise LLMTimeoutError(
                f"OpenAI request timed out: {type(exc).__name__}"
            ) from exc
        except AuthenticationError as exc:
            raise LLMAuthenticationError(
                f"OpenAI authentication failed: {type(exc).__name__}"
            ) from exc
        except RateLimitError as exc:
            raise LLMRateLimitError(
                f"OpenAI rate limit exceeded: {type(exc).__name__}"
            ) from exc
        except APIConnectionError as exc:
            raise LLMProviderError(
                f"OpenAI connection error: {type(exc).__name__}"
            ) from exc
        except APIStatusError as exc:
            raise LLMProviderError(
                f"OpenAI API error: {type(exc).__name__}"
            ) from exc
        except APIError as exc:
            raise LLMProviderError(
                f"OpenAI API error: {type(exc).__name__}"
            ) from exc

        return self._map_response(response, request.model)

    def _map_response(self, response: Any, requested_model: str) -> LLMResponse:
        """Map OpenAI Responses API response to LLMResponse."""

        text = getattr(response, "output_text", None)
        if not text or not text.strip():
            raise LLMProviderError(
                "OpenAI response has no text content"
            )

        status = getattr(response, "status", None)
        if status != "completed":
            finish_detail = getattr(response, "incomplete_details", None)
            detail_str = (
                f" ({finish_detail})" if finish_detail is not None else ""
            )
            raise LLMProviderError(
                f"OpenAI response not completed: {status}{detail_str}"
            )

        model = getattr(response, "model", None) or requested_model
        request_id = getattr(response, "_request_id", None)

        usage = getattr(response, "usage", None)
        usage_dict: dict[str, int] = {}
        if usage is not None:
            for attr in ("input_tokens", "output_tokens", "total_tokens"):
                value = getattr(usage, attr, None)
                if value is not None:
                    usage_dict[attr] = int(value)

        return LLMResponse(
            text=text,
            model=str(model),
            finish_reason="completed",
            request_id=str(request_id) if request_id is not None else None,
            provider="openai",
            usage=usage_dict,
        )


__all__ = ["OpenAIAdapter"]
