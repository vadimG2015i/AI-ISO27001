"""Unit tests for the composition-root default analyzer factory (TASK 6.2.1)."""

import pytest

from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
from iso_assistant.analysis.errors import SemanticAnalysisConfigurationError
from iso_assistant.config import settings
from iso_assistant.runtime.composition import create_default_analyzer


def test_mock_provider_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "mock")
    with pytest.raises(SemanticAnalysisConfigurationError, match="real LLM provider"):
        create_default_analyzer()


def test_unsupported_provider_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    with pytest.raises(SemanticAnalysisConfigurationError, match="Unsupported"):
        create_default_analyzer()


def test_ollama_provider_builds_analyzer(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "ollama_base_url", "http://localhost:11434")
    monkeypatch.setattr(settings, "llm_model", "llama3")
    analyzer = create_default_analyzer()
    assert isinstance(analyzer, SemanticDocumentAnalyzer)


def test_ollama_requires_base_url(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "ollama_base_url", None)
    monkeypatch.setattr(settings, "llm_model", "llama3")
    with pytest.raises(SemanticAnalysisConfigurationError, match="OLLAMA_BASE_URL"):
        create_default_analyzer()


def test_ollama_requires_model(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "ollama_base_url", "http://localhost:11434")
    monkeypatch.setattr(settings, "llm_model", "   ")
    with pytest.raises(SemanticAnalysisConfigurationError, match="OLLAMA_MODEL"):
        create_default_analyzer()


def test_invalid_provider_value_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "not-a-provider")
    with pytest.raises(SemanticAnalysisConfigurationError, match="Unsupported"):
        create_default_analyzer()
