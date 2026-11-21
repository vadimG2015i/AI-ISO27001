"""Remote Ollama LLM provider implementation.

Uses Ollama's HTTP chat API with structured JSON output and validates responses
against the requested Pydantic schema. No secrets, prompts, document content, or
raw response bodies are included in exceptions or logs.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, TypeVar
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ValidationError

from iso_assistant.ai.errors import (
    AIConfigurationError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from iso_assistant.ai.provider_base import AbstractLLMProvider, AIGenerationResult
from iso_assistant.ai.schemas import get_ai_schema_version
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)

_MAX_ERROR_DETAIL = 200


def _safe_http_error_detail(response: httpx.Response) -> str:
    """Extracts a short, non-sensitive error summary from an HTTP response."""

    try:
        payload = response.json()
    except (ValueError, httpx.DecodingError, json.JSONDecodeError):
        payload = None

    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, str) and error.strip():
            detail = error.strip().replace("\n", " ")
            return detail[:_MAX_ERROR_DETAIL]
    return f"HTTP {response.status_code}"


class OllamaProvider(AbstractLLMProvider):
    """LLM provider backed by a remote/local-network Ollama server."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        connect_timeout: float,
        read_timeout: float,
    ) -> None:
        self.base_url = self._validate_base_url(base_url)
        self.model = self._validate_model(model)
        self.connect_timeout = self._validate_timeout(connect_timeout, "connect timeout")
        self.read_timeout = self._validate_timeout(read_timeout, "read timeout")
        self._timeout = httpx.Timeout(
            connect=self.connect_timeout,
            read=self.read_timeout,
            write=self.read_timeout,
            pool=self.connect_timeout,
        )

    @property
    def model_name(self) -> str:
        """Returns the configured Ollama model identifier."""

        return self.model

    @staticmethod
    def _validate_base_url(base_url: str) -> str:
        if not isinstance(base_url, str) or not base_url.strip():
            raise AIConfigurationError("OLLAMA_BASE_URL is required when AI provider is 'ollama'.")
        candidate = base_url.strip().rstrip("/")
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise AIConfigurationError(
                "OLLAMA_BASE_URL must be a valid http(s) URL including host and port."
            )
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise AIConfigurationError(
                "OLLAMA_BASE_URL must point to the Ollama server root (no path, query, or fragment)."
            )
        return candidate

    @staticmethod
    def _validate_model(model: str) -> str:
        if not isinstance(model, str) or not model.strip():
            raise AIConfigurationError("OLLAMA_MODEL is required when AI provider is 'ollama'.")
        return model.strip()

    @staticmethod
    def _validate_timeout(value: float, label: str) -> float:
        try:
            timeout = float(value)
        except (TypeError, ValueError) as exc:
            raise AIConfigurationError(f"Ollama {label} must be a positive number.") from exc
        if timeout <= 0:
            raise AIConfigurationError(f"Ollama {label} must be greater than zero.")
        return timeout

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=self._timeout, trust_env=False)

    @staticmethod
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

    @staticmethod
    def _extract_model_version(body: Any) -> str | None:
        """Extracts a provider-reported model version only when explicitly present."""

        if not isinstance(body, dict):
            return None
        for key in ("model_version", "modelVersion"):
            value = body.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        model_info = body.get("model_info")
        if isinstance(model_info, dict):
            for key in ("version", "model_version"):
                value = model_info.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        details = body.get("details")
        if isinstance(details, dict):
            value = details.get("model_version")
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    def is_available(self) -> bool:
        """Checks Ollama server reachability using a lightweight tags request."""

        try:
            with self._client() as client:
                response = client.get("/api/tags")
            if response.status_code >= 400:
                raise ProviderUnavailableError("Ollama server is reachable but returned an error.")
            return True
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Ollama availability check timed out.") from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError("Ollama server is unavailable.") from exc

    def generate_structured(
        self,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
        temperature: float = 0.1,
    ) -> T:
        """Generates a structured JSON response via Ollama /api/chat."""

        return self.generate_structured_result(
            prompt=prompt,
            system_instruction=system_instruction,
            response_model=response_model,
            temperature=temperature,
        ).output

    def generate_structured_result(
        self,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
        temperature: float = 0.1,
    ) -> AIGenerationResult[T]:
        """Generates a structured JSON response with safe provenance metadata."""

        schema = response_model.model_json_schema()
        schema_version = get_ai_schema_version(response_model)
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": prompt},
            ],
            "format": schema,
            "options": {"temperature": temperature},
        }

        request_id = str(uuid.uuid4())
        start = time.perf_counter()
        logger.info(
            "AI request started provider=%s operation=generate_structured request_id=%s",
            self.provider_name,
            request_id,
        )
        try:
            with self._client() as client:
                response = client.post("/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            logger.warning(
                "AI request timed out provider=%s operation=generate_structured request_id=%s duration_ms=%d",
                self.provider_name,
                request_id,
                duration_ms,
            )
            raise ProviderTimeoutError("Ollama request timed out.") from exc
        except httpx.RequestError as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            logger.warning(
                "AI request unavailable provider=%s operation=generate_structured request_id=%s duration_ms=%d",
                self.provider_name,
                request_id,
                duration_ms,
            )
            raise ProviderUnavailableError("Ollama server is unavailable.") from exc

        duration_ms = int((time.perf_counter() - start) * 1000)

        if response.status_code == 404 or self._is_model_not_found(response):
            detail = _safe_http_error_detail(response)
            logger.warning(
                "AI request failed provider=%s operation=generate_structured request_id=%s status=%s duration_ms=%d",
                self.provider_name,
                request_id,
                "model_not_found",
                duration_ms,
            )
            if "not found" in detail.lower():
                raise ProviderResponseError("Ollama model was not found on the configured server.")
            raise ProviderResponseError("Ollama endpoint or model was not found.")

        if response.status_code >= 400:
            logger.warning(
                "AI request failed provider=%s operation=generate_structured request_id=%s status=%s duration_ms=%d",
                self.provider_name,
                request_id,
                response.status_code,
                duration_ms,
            )
            raise ProviderResponseError("Ollama returned an HTTP error.")

        try:
            body = response.json()
        except ValueError as exc:
            logger.warning(
                "AI request failed provider=%s operation=generate_structured request_id=%s status=invalid_json duration_ms=%d",
                self.provider_name,
                request_id,
                duration_ms,
            )
            raise ProviderResponseError("Ollama returned a non-JSON response.") from exc

        content = self._extract_content(body)
        if not content or not content.strip():
            logger.warning(
                "AI request failed provider=%s operation=generate_structured request_id=%s status=empty_response duration_ms=%d",
                self.provider_name,
                request_id,
                duration_ms,
            )
            raise ProviderResponseError("Ollama returned an empty response.")

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            logger.warning(
                "AI request failed provider=%s operation=generate_structured request_id=%s status=invalid_content_json duration_ms=%d",
                self.provider_name,
                request_id,
                duration_ms,
            )
            raise ProviderResponseError("Ollama response content is not valid JSON.") from exc

        try:
            result = response_model.model_validate(parsed)
        except ValidationError as exc:
            logger.warning(
                "AI request failed provider=%s operation=generate_structured request_id=%s status=schema_validation duration_ms=%d",
                self.provider_name,
                request_id,
                duration_ms,
            )
            raise ProviderResponseError("Ollama response did not match the required schema.") from exc

        model_version = self._extract_model_version(body)
        logger.info(
            "AI request succeeded provider=%s operation=generate_structured request_id=%s duration_ms=%d",
            self.provider_name,
            request_id,
            duration_ms,
        )
        return AIGenerationResult(
            output=result,
            request_id=request_id,
            duration_ms=duration_ms,
            schema_version=schema_version,
            model_version=model_version,
        )

    @staticmethod
    def _extract_content(body: Any) -> str | None:
        """Extracts assistant message content from an Ollama chat response."""

        if not isinstance(body, dict):
            raise ProviderResponseError("Ollama response format is invalid.")

        message = body.get("message")
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                return content
            if content is None:
                return None
            raise ProviderResponseError("Ollama response content has an unsupported format.")

        # Fallback for generate-style responses, if server returns one.
        response = body.get("response")
        if isinstance(response, str):
            return response
        if response is None and "message" not in body:
            raise ProviderResponseError("Ollama response did not include generated content.")
        if "message" in body:
            raise ProviderResponseError("Ollama response did not include generated content.")
        raise ProviderResponseError("Ollama response format is invalid.")
