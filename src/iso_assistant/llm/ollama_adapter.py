"""Ollama adapter implementing the provider-independent ``LLMClient`` contract.

This adapter extends the existing LLM abstraction (it does not create a second
provider registry). It wraps the Ollama HTTP chat API and normalises the result
into :class:`~iso_assistant.llm.contracts.LLMResponse`.

No secrets, full prompts, document content, or raw provider bodies are included
in exceptions or logs.
"""

from __future__ import annotations

import json
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import (
    LLMConfigurationError,
    LLMProviderError,
    LLMTimeoutError,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

_MAX_ERROR_DETAIL = 200


def _safe_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except (ValueError, httpx.DecodingError, json.JSONDecodeError):
        payload = None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, str) and error.strip():
            return error.strip().replace("\n", " ")[:_MAX_ERROR_DETAIL]
    return f"HTTP {response.status_code}"


def _is_model_not_found(response: httpx.Response) -> bool:
    try:
        payload = response.json()
    except (ValueError, httpx.DecodingError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    error = payload.get("error")
    if not isinstance(error, str):
        return False
    lowered = error.lower()
    return "model" in lowered and "not found" in lowered


class OllamaAdapter:
    """Ollama HTTP client satisfying the ``LLMClient`` Protocol.

    Structurally implements ``complete(request) -> LLMResponse`` without
    inheriting from the ``ai`` layer's ``AbstractLLMProvider``.
    """

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        connect_timeout: float = 10.0,
        read_timeout: float = 180.0,
    ) -> None:
        self.base_url = self._validate_base_url(base_url)
        self.model = self._validate_model(model)
        if connect_timeout <= 0 or read_timeout <= 0:
            raise LLMConfigurationError("Ollama timeouts must be greater than zero.")
        self._timeout = httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=read_timeout,
            pool=connect_timeout,
        )

    @staticmethod
    def _validate_base_url(base_url: str) -> str:
        if not isinstance(base_url, str) or not base_url.strip():
            raise LLMConfigurationError("base_url is required for OllamaAdapter.")
        candidate = base_url.strip().rstrip("/")
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise LLMConfigurationError(
                "base_url must be a valid http(s) URL including host and port."
            )
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise LLMConfigurationError(
                "base_url must point to the Ollama server root (no path/query/fragment)."
            )
        return candidate

    @staticmethod
    def _validate_model(model: str) -> str:
        if not isinstance(model, str) or not model.strip():
            raise LLMConfigurationError("model is required for OllamaAdapter.")
        return model.strip()

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url, timeout=self._timeout, trust_env=False
        )

    def is_available(self) -> bool:
        """Return True when the Ollama server responds to a lightweight request."""

        try:
            with self._client() as client:
                response = client.get("/api/tags")
            return response.status_code < 400
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama availability check timed out.") from exc
        except httpx.RequestError as exc:
            raise LLMProviderError("Ollama server is unavailable.") from exc

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a single synchronous completion request via Ollama."""

        if request.stream:
            raise LLMConfigurationError("stream=True is not supported by OllamaAdapter")

        payload: dict[str, Any] = {
            "model": request.model or self.model,
            "stream": False,
            "messages": [],
            "options": {"temperature": request.temperature},
        }
        if request.system is not None:
            payload["messages"].append({"role": "system", "content": request.system})
        payload["messages"].append({"role": "user", "content": request.prompt})
        if request.max_tokens is not None:
            payload["options"]["num_predict"] = request.max_tokens

        start = time.perf_counter()
        logger.info("LLM request started provider=ollama operation=complete")
        try:
            with self._client() as client:
                response = client.post("/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama request timed out.") from exc
        except httpx.RequestError as exc:
            raise LLMProviderError("Ollama server is unavailable.") from exc

        if response.status_code == 404 or _is_model_not_found(response):
            raise LLMProviderError(
                "Ollama endpoint or model was not found: "
                + _safe_error_detail(response)
            )
        if response.status_code >= 400:
            raise LLMProviderError(
                "Ollama returned an HTTP error: " + _safe_error_detail(response)
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMProviderError("Ollama returned a non-JSON response.") from exc

        text = self._extract_content(body)
        if not text or not text.strip():
            raise LLMProviderError("Ollama returned an empty response.")

        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "LLM request succeeded provider=ollama operation=complete duration_ms=%d",
            duration_ms,
        )
        return LLMResponse(
            text=text,
            model=str(body.get("model") or request.model or self.model),
            finish_reason="stop",
            request_id=None,
            provider="ollama",
        )

    @staticmethod
    def _extract_content(body: Any) -> str | None:
        if not isinstance(body, dict):
            raise LLMProviderError("Ollama response format is invalid.")
        message = body.get("message")
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                return content
            raise LLMProviderError("Ollama response content has an unsupported format.")
        response_text = body.get("response")
        if isinstance(response_text, str):
            return response_text
        raise LLMProviderError("Ollama response did not include generated content.")


__all__ = ["OllamaAdapter"]
