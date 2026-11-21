"""AI orchestration module with explicit, fail-closed provider support."""

from iso_assistant.ai.client import AIClient, MockLLMProvider
from iso_assistant.ai.errors import (
    AIConfigurationError,
    AIProviderError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    UnsupportedProviderError,
)
from iso_assistant.ai.provider_base import AbstractLLMProvider, AIGenerationResult
from iso_assistant.ai.schemas import (
    AIGapAssessmentOutput,
    AIRiskAssessmentOutput,
    AISoAJustificationOutput,
)

__all__ = [
    "AIClient",
    "AIConfigurationError",
    "AIGapAssessmentOutput",
    "AIGenerationResult",
    "AIProviderError",
    "AIRiskAssessmentOutput",
    "AISoAJustificationOutput",
    "AbstractLLMProvider",
    "MockLLMProvider",
    "ProviderResponseError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
    "UnsupportedProviderError",
]
