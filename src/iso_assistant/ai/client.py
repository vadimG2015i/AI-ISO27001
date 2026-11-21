"""Unified AI Client factory supporting configurable and fail-closed LLM backends."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import TypeVar

from pydantic import BaseModel

from iso_assistant.ai.errors import AIConfigurationError, UnsupportedProviderError
from iso_assistant.ai.provider_base import AbstractLLMProvider, AIGenerationResult
from iso_assistant.ai.schemas import (
    AIGapAssessmentOutput,
    AIRiskAssessmentOutput,
    AIRiskItemOutput,
    AISoAJustificationOutput,
    get_ai_schema_version,
)
from iso_assistant.config import settings

T = TypeVar("T", bound=BaseModel)

SUPPORTED_PROVIDERS = {"mock", "ollama"}
KNOWN_UNSUPPORTED_PROVIDERS = {"openai", "gemini", "anthropic", "azure"}


class MockLLMProvider(AbstractLLMProvider):
    """Offline deterministic mock provider used only when explicitly selected.

    This provider must never be used as a fallback for unavailable or
    unsupported real providers.
    """

    provider_name = "mock"
    is_mock = True

    @property
    def model_name(self) -> str:
        """Returns the configured mock model identifier."""

        return settings.llm_model or "mock-audit-v1"

    def is_available(self) -> bool:
        return True

    def generate_structured(
        self,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
        temperature: float = 0.1,
    ) -> T:
        """Returns deterministic mock evaluation models for explicit mock mode/tests."""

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
        """Returns deterministic output with safe local provenance metadata."""

        start = time.perf_counter()
        request_id = str(uuid.uuid4())
        schema_version = get_ai_schema_version(response_model)

        if response_model == AIGapAssessmentOutput:
            output = response_model(  # type: ignore[assignment]
                compliance_status="Partially Compliant",
                compliance_score=0.5,
                evidence_quote="Sample policy excerpt indicates periodic access reviews occur annually.",
                evidence_references=[],
                identified_gaps="Access reviews lack documented sign-off from asset owners.",
                missing_information="",
                remediation_plan="Implement quarterly documented access reviews with formal owner attestation.",
                confidence_score=0.85,
                reasoning="Mock analysis determined partial compliance based on policy documentation.",
                limitations="Generated in explicit mock mode; not a real AI assessment.",
            )
        elif response_model == AIRiskAssessmentOutput:
            output = response_model(  # type: ignore[assignment]
                identified_risks=[
                    AIRiskItemOutput(
                        risk_title="Unauthorized access via unmanaged external accounts",
                        asset_or_process="Corporate Cloud Identity System",
                        threat="Former employees retaining privileged access",
                        vulnerability="Absence of automated offboarding and deprovisioning",
                        impacted_cia="Confidentiality & Integrity",
                        inherent_likelihood=4,
                        inherent_impact=4,
                        treatment_strategy="Mitigate",
                        mapped_controls=["A.5.15", "A.8.2"],
                        treatment_details="Enforce automated SCIM provisioning and weekly inactive account sweeps.",
                        residual_likelihood=2,
                        residual_impact=2,
                    )
                ]
            )
        elif response_model == AISoAJustificationOutput:
            output = response_model(  # type: ignore[assignment]
                control_id="A.8.2",
                is_applicable=True,
                justification="Mandatory control to protect sensitive company and customer data in cloud systems.",
                suggested_implementation_status="In Progress",
            )
        else:
            try:
                output = response_model()  # type: ignore[call-arg,assignment]
            except Exception as exc:
                raise AIConfigurationError(
                    "Mock provider does not support the requested response schema."
                ) from exc

        duration_ms = int((time.perf_counter() - start) * 1000)
        return AIGenerationResult(
            output=output,
            request_id=request_id,
            duration_ms=duration_ms,
            schema_version=schema_version,
            model_version=None,  # mock provider has no real model version
        )


class AIClient:
    """Entry point for all AI assessment interactions."""

    def __init__(self, provider: AbstractLLMProvider | None = None):
        self.provider: AbstractLLMProvider = provider or self._resolve_provider()

    @staticmethod
    def _normalize_provider_name(provider_name: str | None) -> str:
        if provider_name is None:
            return "mock"
        normalized = provider_name.strip().lower()
        if not normalized:
            raise AIConfigurationError("AI provider configuration must not be empty.")
        return normalized

    @classmethod
    def _resolve_provider(cls) -> AbstractLLMProvider:
        """Resolves the configured LLM backend without silent fallback."""

        provider_name = cls._normalize_provider_name(settings.llm_provider)

        if provider_name == "mock":
            return MockLLMProvider()

        if provider_name == "ollama":
            from iso_assistant.ai.ollama_provider import OllamaProvider

            if not settings.ollama_base_url:
                raise AIConfigurationError(
                    "OLLAMA_BASE_URL is required when AI provider is 'ollama'."
                )
            if not settings.llm_model or not settings.llm_model.strip():
                raise AIConfigurationError(
                    "OLLAMA_MODEL is required when AI provider is 'ollama'."
                )
            return OllamaProvider(
                base_url=settings.ollama_base_url,
                model=settings.llm_model,
                connect_timeout=settings.ollama_connect_timeout,
                read_timeout=settings.ollama_read_timeout,
            )

        if provider_name in KNOWN_UNSUPPORTED_PROVIDERS:
            raise UnsupportedProviderError(
                f"AI provider '{provider_name}' is not supported in this build. "
                "Supported providers: mock, ollama."
            )

        raise UnsupportedProviderError(
            f"Unknown AI provider '{provider_name}'. Supported providers: mock, ollama."
        )

    @property
    def provider_name(self) -> str:
        """Returns the active provider name."""

        return getattr(self.provider, "provider_name", self.provider.__class__.__name__.lower())

    @property
    def model_name(self) -> str:
        """Returns the configured/active model identifier for provenance."""

        return getattr(self.provider, "model_name", settings.llm_model)

    @property
    def is_mock(self) -> bool:
        """Returns True only for the explicit mock provider."""

        return bool(getattr(self.provider, "is_mock", self.provider_name == "mock"))

    def provenance(self) -> dict[str, object]:
        """Returns safe base generation provenance metadata (no request-specific fields)."""

        return {
            "ai_provider": self.provider_name,
            "ai_model_name": self.model_name,
            "ai_is_mock": self.is_mock,
            "ai_generated_at": datetime.now(UTC),
        }

    def generate_structured(
        self,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
    ) -> T:
        """Delegates prompt execution to the configured provider backend."""

        return self.provider.generate_structured(
            prompt=prompt,
            system_instruction=system_instruction,
            response_model=response_model,
            temperature=settings.llm_temperature,
        )

    def generate_structured_result(
        self,
        prompt: str,
        system_instruction: str,
        response_model: type[T],
    ) -> AIGenerationResult[T]:
        """Delegates prompt execution and returns output with request-level provenance."""

        if hasattr(self.provider, "generate_structured_result"):
            return self.provider.generate_structured_result(
                prompt=prompt,
                system_instruction=system_instruction,
                response_model=response_model,
                temperature=settings.llm_temperature,
            )

        # Backward-compatible fallback for custom providers implementing only generate_structured.
        start = time.perf_counter()
        request_id = str(uuid.uuid4())
        output = self.provider.generate_structured(
            prompt=prompt,
            system_instruction=system_instruction,
            response_model=response_model,
            temperature=settings.llm_temperature,
        )
        duration_ms = int((time.perf_counter() - start) * 1000)
        return AIGenerationResult(
            output=output,
            request_id=request_id,
            duration_ms=duration_ms,
            schema_version=get_ai_schema_version(response_model),
            model_version=None,
        )
