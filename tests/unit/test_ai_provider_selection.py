"""Tests for fail-closed AI provider selection and AI client provenance."""

import pytest

from iso_assistant.ai.client import AIClient, MockLLMProvider
from iso_assistant.ai.errors import AIConfigurationError, UnsupportedProviderError
from iso_assistant.ai.ollama_provider import OllamaProvider
from iso_assistant.ai.schemas import AIGapAssessmentOutput
from iso_assistant.config import settings


class DummyProvider:
    provider_name = "dummy"
    model_name = "dummy-model"
    is_mock = False

    def is_available(self):
        return True

    def generate_structured(self, prompt, system_instruction, response_model, temperature=0.1):
        return response_model.model_validate({"status": "ok"}) if hasattr(response_model, "model_validate") else response_model()


@pytest.fixture(autouse=True)
def restore_ai_settings():
    snapshot = {
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "ollama_base_url": settings.ollama_base_url,
        "ollama_connect_timeout": settings.ollama_connect_timeout,
        "ollama_read_timeout": settings.ollama_read_timeout,
    }
    try:
        yield
    finally:
        for key, value in snapshot.items():
            setattr(settings, key, value)


class TestProviderSelection:
    @pytest.mark.parametrize("provider_name", ["mock", "MOCK", " mock "])
    def test_mock_selected_explicitly(self, provider_name):
        settings.llm_provider = provider_name
        settings.llm_model = "mock-audit-v1"
        client = AIClient()
        assert isinstance(client.provider, MockLLMProvider)
        assert client.provider_name == "mock"
        assert client.is_mock is True

    def test_ollama_selected_with_valid_config(self):
        settings.llm_provider = "ollama"
        settings.llm_model = "qwen3"
        settings.ollama_base_url = "http://192.168.1.100:11434"
        client = AIClient()
        assert isinstance(client.provider, OllamaProvider)
        assert client.provider_name == "ollama"
        assert client.model_name == "qwen3"
        assert client.is_mock is False

    @pytest.mark.parametrize("provider_name", ["openai", "gemini", "anthropic", "azure", "unknown-provider"])
    def test_unsupported_or_unknown_providers_fail_closed(self, provider_name):
        settings.llm_provider = provider_name
        with pytest.raises(UnsupportedProviderError):
            AIClient()

    def test_empty_provider_rejected(self):
        settings.llm_provider = "   "
        with pytest.raises(AIConfigurationError):
            AIClient()

    def test_ollama_missing_url_or_model_fails_closed(self):
        settings.llm_provider = "ollama"
        settings.llm_model = "qwen3"
        settings.ollama_base_url = None
        with pytest.raises(AIConfigurationError, match="OLLAMA_BASE_URL"):
            AIClient()

        settings.llm_provider = "ollama"
        settings.llm_model = ""
        settings.ollama_base_url = "http://192.168.1.100:11434"
        with pytest.raises(AIConfigurationError, match="OLLAMA_MODEL"):
            AIClient()

    def test_no_silent_fallback_when_ollama_unavailable(self, monkeypatch):
        settings.llm_provider = "ollama"
        settings.llm_model = "qwen3"
        settings.ollama_base_url = "http://192.168.1.100:11434"

        def fail_init(self, *args, **kwargs):
            from iso_assistant.ai.errors import ProviderUnavailableError

            raise ProviderUnavailableError("Ollama server is unavailable.")

        monkeypatch.setattr("iso_assistant.ai.ollama_provider.OllamaProvider.__init__", fail_init)
        with pytest.raises(Exception) as exc_info:
            AIClient()
        assert not isinstance(getattr(exc_info, "value", None), MockLLMProvider)

    def test_provenance_uses_provider_identity(self):
        settings.llm_provider = "mock"
        settings.llm_model = "mock-audit-v1"
        client = AIClient()
        provenance = client.provenance()
        assert provenance["ai_provider"] == "mock"
        assert provenance["ai_model_name"] == "mock-audit-v1"
        assert provenance["ai_is_mock"] is True
        assert provenance["ai_generated_at"] is not None

    def test_mock_provider_returns_gap_schema(self):
        settings.llm_provider = "mock"
        client = AIClient()
        out = client.generate_structured("p", "s", AIGapAssessmentOutput)
        assert out.compliance_status == "Partially Compliant"
