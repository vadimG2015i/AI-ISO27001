"""Focused tests for the application configuration contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from iso_assistant.ai.client import AIClient
from iso_assistant.ai.errors import AIConfigurationError, UnsupportedProviderError
from iso_assistant.ai.ollama_provider import OllamaProvider
from iso_assistant.analysis.errors import SemanticAnalysisConfigurationError
from iso_assistant.config import BASE_DIR, Settings, settings
from iso_assistant.runtime.composition import create_default_analyzer

_CONFIG_ENV_VARS = (
    "APP_NAME",
    "DEBUG",
    "LOG_LEVEL",
    "LOG_FORMAT",
    "DATABASE_URL",
    "UPLOAD_DIR",
    "EXPORT_DIR",
    "STANDARDS_DIR",
    "STANDARDS_FILE",
    "MAX_FILE_SIZE_BYTES",
    "ALLOWED_EXTENSIONS",
    "ALLOWED_MIME_TYPES",
    "AI_PROVIDER",
    "LLM_PROVIDER",
    "OLLAMA_MODEL",
    "LLM_MODEL",
    "OLLAMA_BASE_URL",
    "OLLAMA_CONNECT_TIMEOUT",
    "OLLAMA_READ_TIMEOUT",
    "LLM_TEMPERATURE",
    "LLM_REQUEST_TIMEOUT",
    "AUTH_PASSWORD_MIN_LENGTH",
    "AUTH_PASSWORD_MAX_LENGTH",
    "AUTH_MAX_FAILED_LOGINS",
    "AUTH_LOCKOUT_MINUTES",
    "AUTH_SESSION_TTL_MINUTES",
    "AUTH_ARGON2_TIME_COST",
    "AUTH_ARGON2_MEMORY_COST_KIB",
    "AUTH_ARGON2_PARALLELISM",
    "AUTH_ARGON2_HASH_LEN",
    "AUTH_ARGON2_SALT_LEN",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "ANTHROPIC_API_KEY",
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
)


@pytest.fixture()
def clean_config_env(monkeypatch):
    for name in _CONFIG_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    yield


def test_default_settings_are_anchored_to_base_dir(clean_config_env):
    current = Settings(_env_file=None)

    assert current.app_name == "AI ISO 27001 Compliance Assistant"
    assert current.debug is False
    assert current.log_level == "INFO"
    assert current.log_format == "text"
    assert (
        Path(current.database_url.removeprefix("sqlite:///"))
        == BASE_DIR / "data" / "app.db"
    )
    assert current.upload_dir == BASE_DIR / "data" / "uploads"
    assert current.export_dir == BASE_DIR / "data" / "exports"
    assert current.standards_dir == BASE_DIR / "data" / "standards"
    assert current.max_file_size_bytes == 25 * 1024 * 1024
    assert current.allowed_extensions == (".pdf", ".docx", ".xlsx")
    assert current.allowed_mime_types == (
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    assert current.llm_provider == "mock"
    assert current.llm_model == "mock-audit-v1"
    assert current.llm_temperature == 0.1
    assert current.llm_request_timeout == 60
    assert current.ollama_base_url is None
    assert current.ollama_connect_timeout == 10.0
    assert current.ollama_read_timeout == 180.0
    assert current.auth_password_min_length == 12
    assert current.auth_password_max_length == 128
    assert current.auth_max_failed_logins == 5
    assert current.auth_lockout_minutes == 15
    assert current.auth_session_ttl_minutes == 720
    assert current.auth_argon2_time_cost == 3
    assert current.auth_argon2_memory_cost_kib == 65536
    assert current.auth_argon2_parallelism == 2
    assert current.auth_argon2_hash_len == 32
    assert current.auth_argon2_salt_len == 16
    assert current.openai_api_key is None
    assert current.gemini_api_key is None
    assert current.anthropic_api_key is None
    assert current.azure_openai_endpoint is None
    assert current.azure_openai_api_key is None


def test_environment_values_load_with_json_lists(clean_config_env, monkeypatch):
    monkeypatch.setenv("APP_NAME", "Config Test")
    monkeypatch.setenv("DEBUG", "True")
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    monkeypatch.setenv("LOG_FORMAT", "json")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///env.db")
    monkeypatch.setenv("UPLOAD_DIR", "env/uploads")
    monkeypatch.setenv("EXPORT_DIR", "env/exports")
    monkeypatch.setenv("STANDARDS_DIR", "env/standards")
    monkeypatch.setenv("MAX_FILE_SIZE_BYTES", "1048576")
    monkeypatch.setenv("ALLOWED_EXTENSIONS", '[".pdf", ".docx"]')
    monkeypatch.setenv(
        "ALLOWED_MIME_TYPES",
        '["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"]',
    )
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.local:11434")
    monkeypatch.setenv("OLLAMA_CONNECT_TIMEOUT", "5")
    monkeypatch.setenv("OLLAMA_READ_TIMEOUT", "120")
    monkeypatch.setenv("AUTH_SESSION_TTL_MINUTES", "60")

    current = Settings(_env_file=None)

    assert current.app_name == "Config Test"
    assert current.debug is True
    assert current.log_level == "WARNING"
    assert current.log_format == "json"
    assert current.database_url == "sqlite:///env.db"
    assert current.upload_dir == Path("env/uploads")
    assert current.export_dir == Path("env/exports")
    assert current.standards_dir == Path("env/standards")
    assert current.max_file_size_bytes == 1048576
    assert current.allowed_extensions == (".pdf", ".docx")
    assert current.allowed_mime_types == (
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert current.llm_provider == "ollama"
    assert current.llm_model == "qwen3"
    assert current.ollama_base_url == "http://ollama.local:11434"
    assert current.ollama_connect_timeout == 5.0
    assert current.ollama_read_timeout == 120.0
    assert current.auth_session_ttl_minutes == 60


def test_primary_provider_and_model_aliases_take_precedence(
    clean_config_env, monkeypatch
):
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "primary-model")
    monkeypatch.setenv("LLM_MODEL", "alias-model")

    current = Settings(_env_file=None)

    assert current.llm_provider == "mock"
    assert current.llm_model == "primary-model"


def test_dotenv_file_loads_and_environment_overrides_it(
    clean_config_env, monkeypatch, tmp_path
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=From Env File\n"
        "AI_PROVIDER=ollama\n"
        "OLLAMA_MODEL=file-model\n"
        "OLLAMA_BASE_URL=http://file-host:11434\n"
        "UPLOAD_DIR=file/uploads\n"
        "EXPORT_DIR=file/exports\n"
        "STANDARDS_DIR=file/standards",
        encoding="utf-8",
    )

    from_file = Settings(_env_file=env_file)
    assert from_file.app_name == "From Env File"
    assert from_file.llm_provider == "ollama"
    assert from_file.llm_model == "file-model"
    assert from_file.upload_dir == Path("file/uploads")

    monkeypatch.setenv("APP_NAME", "Environment Override")
    overridden = Settings(_env_file=env_file)
    assert overridden.app_name == "Environment Override"
    assert overridden.llm_model == "file-model"


def test_relative_paths_remain_relative_and_standards_file_is_ignored(
    clean_config_env, monkeypatch
):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///relative.db")
    monkeypatch.setenv("UPLOAD_DIR", "relative/uploads")
    monkeypatch.setenv("EXPORT_DIR", "relative/exports")
    monkeypatch.setenv("STANDARDS_DIR", "relative/standards")
    monkeypatch.setenv("STANDARDS_FILE", "ignored/standards.json")

    current = Settings(_env_file=None)

    assert current.database_url == "sqlite:///relative.db"
    assert current.upload_dir == Path("relative/uploads")
    assert current.export_dir == Path("relative/exports")
    assert current.standards_dir == Path("relative/standards")
    assert not hasattr(current, "standards_file")


@pytest.mark.parametrize("provider_name", ["openai", "gemini", "anthropic", "azure"])
def test_unsupported_provider_fails_closed_without_leaking_secret(
    monkeypatch, provider_name
):
    secret = "sk-config-test-secret"
    monkeypatch.setattr(settings, "llm_provider", provider_name)
    monkeypatch.setattr(settings, "openai_api_key", secret)

    with pytest.raises(UnsupportedProviderError) as exc_info:
        AIClient()

    message = str(exc_info.value)
    assert "Supported providers: mock, ollama" in message
    assert secret not in message


def test_ollama_configuration_is_validated_without_leaking_secret(monkeypatch):
    secret = "sk-config-test-secret"
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "ollama_base_url", "http://localhost:11434")
    monkeypatch.setattr(settings, "llm_model", "qwen3")
    monkeypatch.setattr(settings, "openai_api_key", secret)

    client = AIClient()
    assert isinstance(client.provider, OllamaProvider)
    assert client.model_name == "qwen3"

    monkeypatch.setattr(settings, "llm_model", "")
    with pytest.raises(AIConfigurationError, match="OLLAMA_MODEL") as exc_info:
        AIClient()
    assert secret not in str(exc_info.value)

    monkeypatch.setattr(settings, "llm_model", "qwen3")
    monkeypatch.setattr(settings, "ollama_base_url", None)
    with pytest.raises(AIConfigurationError, match="OLLAMA_BASE_URL") as exc_info:
        AIClient()
    assert secret not in str(exc_info.value)


def test_semantic_analysis_rejects_mock_and_requires_ollama_model(monkeypatch):
    secret = "sk-config-test-secret"
    monkeypatch.setattr(settings, "llm_provider", "mock")
    monkeypatch.setattr(settings, "openai_api_key", secret)

    with pytest.raises(
        SemanticAnalysisConfigurationError, match="real LLM provider"
    ) as exc_info:
        create_default_analyzer()
    assert secret not in str(exc_info.value)

    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "ollama_base_url", "http://localhost:11434")
    monkeypatch.setattr(settings, "llm_model", "")
    with pytest.raises(
        SemanticAnalysisConfigurationError, match="OLLAMA_MODEL"
    ) as exc_info:
        create_default_analyzer()
    assert secret not in str(exc_info.value)
