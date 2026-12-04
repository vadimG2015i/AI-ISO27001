"""Deterministic fake LLM client implementing iso_assistant.llm.contracts.LLMClient.

Intended for tests only: no network, no SDK, no secrets, deterministic responses.
Does not inherit from iso_assistant.ai.AbstractLLMProvider and does not import
iso_assistant.ai.
"""

from __future__ import annotations

from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import LLMConfigurationError, LLMError


class FakeLLMClient:
    """Deterministic test double satisfying the LLMClient Protocol.

    Returns a pre-configured LLMResponse for every complete() call unless an
    error is configured, in which case that error is raised. No network, no
    provider SDK, no global state.
    """

    def __init__(
        self,
        response_text: str,
        *,
        model: str = "fake-model",
        finish_reason: str | None = "stop",
        usage: dict[str, int] | None = None,
        error: LLMError | None = None,
    ) -> None:
        if not response_text or not response_text.strip():
            raise LLMConfigurationError("FakeLLMClient response text must not be empty.")
        self._response_text = response_text
        self._model = model
        self._finish_reason = finish_reason
        self._usage = dict(usage) if usage is not None else None
        self._error: LLMError | None = error
        self._call_count = 0
        self._requests: list[LLMRequest] = []

    @property
    def call_count(self) -> int:
        """Number of complete() calls made so far."""
        return self._call_count

    @property
    def requests(self) -> list[LLMRequest]:
        """Deep copies of the history of received LLMRequest objects.

        Returned as a new list of new model copies so callers cannot alter the
        internal history by mutating the returned list or any returned object.
        """
        return [request.model_copy(deep=True) for request in self._requests]

    @property
    def error(self) -> LLMError | None:
        """Configured error raised by complete(), or None."""
        return self._error

    @error.setter
    def error(self, value: LLMError | None) -> None:
        self._error = value

    def set_response(self, response_text: str) -> None:
        """Replace the response text returned by subsequent complete() calls."""

        if not response_text or not response_text.strip():
            raise LLMConfigurationError("FakeLLMClient response text must not be empty.")
        self._response_text = response_text

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a single synchronous completion request (deterministic)."""

        if self._error is not None:
            raise self._error
        if not request.prompt or not request.prompt.strip():
            raise LLMConfigurationError("LLMRequest prompt must not be empty.")
        self._call_count += 1
        self._requests.append(request.model_copy(deep=True))
        return LLMResponse(
            text=self._response_text,
            model=request.model or self._model,
            finish_reason=self._finish_reason,
            request_id=None,
            provider="fake",
            usage=self._usage,
        )

    def clear(self) -> None:
        """Reset call count and request history."""
        self._call_count = 0
        self._requests.clear()


__all__ = ["FakeLLMClient"]
