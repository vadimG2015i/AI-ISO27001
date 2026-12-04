"""Abstract base provider interface for configurable LLM backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class AIGenerationResult(Generic[T]):
    """Validated AI output with safe execution provenance."""

    output: T
    request_id: str
    duration_ms: int
    schema_version: str
    model_version: str | None = None
    raw_provider_metadata: dict[str, Any] | None = None


class AbstractLLMProvider(ABC):
    """Abstract contract for LLM backends (OpenAI, Gemini, Anthropic, Ollama, Mock).

    Enforces that all providers remain swappable, optional, and support structured JSON outputs.
    """

    @abstractmethod
    def is_available(self) -> bool:
        """Checks if provider prerequisites (e.g. API keys or local server connectivity) are met."""

    @abstractmethod
    def generate_structured(
        self,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
        temperature: float = 0.1,
    ) -> T:
        """Executes prompt and parses LLM completion into a validated Pydantic model."""

    def generate_structured_result(
        self,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
        temperature: float = 0.1,
    ) -> AIGenerationResult[T]:
        """Executes prompt and returns validated output with safe provenance metadata.

        Default implementation preserves backward compatibility for custom providers.
        Concrete providers should override to supply provider-reported model/version details.
        """
        raise NotImplementedError
