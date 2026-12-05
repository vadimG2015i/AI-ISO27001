# TASK 6.4.2 Stage 1 — Full Changed Source and Test Contents

This appendix contains the complete contents of every source and test file created or modified by Stage 1.

## A. `src/iso_assistant/config.py`

```python
"""Application configuration module.

Defines strongly-typed configuration settings using Pydantic Settings,
supporting loading from environment variables, .env files, and runtime overrides.
"""

from pathlib import Path

from pydantic import AliasChoices, Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class DatabaseConfigurationError(RuntimeError):
    """Raised when database configuration cannot initialize the SQLAlchemy engine."""


class Settings(BaseSettings):
    """Global application settings and security thresholds."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # General
    app_name: str = Field(
        default="AI ISO 27001 Compliance Assistant",
        description="Application display name",
    )
    debug: bool = Field(
        default=False, description="Enable debug mode and verbose logging"
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    log_format: str = Field(
        default="text", description="Operational logging format (text or json)"
    )

    # Storage & Persistence (SQLite initial database)
    database_url: str = Field(
        default=f"sqlite:///{BASE_DIR}/data/app.db",
        min_length=1,
        description="SQLAlchemy database connection URI (SQLite default)",
    )
    upload_dir: Path = Field(
        default=BASE_DIR / "data" / "uploads",
        description="Local directory for temporary or persistent storage of uploaded files",
    )
    export_dir: Path = Field(
        default=BASE_DIR / "data" / "exports",
        description="Local directory for generated assessment report export artifacts",
    )
    standards_dir: Path = Field(
        default=BASE_DIR / "data" / "standards",
        description="Directory containing non-copyrighted structural standard references",
    )

    # File Upload Security Settings
    max_file_size_bytes: int = Field(
        default=25 * 1024 * 1024,  # 25 MB
        gt=0,
        description="Maximum allowed upload file size in bytes",
    )
    allowed_extensions: tuple[str, ...] = Field(
        default=(".pdf", ".docx", ".xlsx"),
        description="Permitted document file extensions",
    )
    allowed_mime_types: tuple[str, ...] = Field(
        default=(
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        description="Permitted MIME types verified against file headers",
    )

    # AI / LLM Configuration (Optional & Configurable)
    llm_provider: str = Field(
        default="mock",
        validation_alias=AliasChoices("AI_PROVIDER", "LLM_PROVIDER", "llm_provider"),
        description=(
            "Active AI provider backend. Supported: 'mock' (explicit test/local mode) and 'ollama'. "
            "Unsupported providers fail closed."
        ),
    )
    llm_model: str = Field(
        default="mock-audit-v1",
        validation_alias=AliasChoices("OLLAMA_MODEL", "LLM_MODEL", "llm_model"),
        description="Model identifier to invoke for the configured provider",
    )
    llm_temperature: float = Field(
        default=0.1,
        ge=0.0,
        description="Sampling temperature for deterministic audit output",
    )
    llm_request_timeout: int = Field(
        default=60,
        gt=0,
        description="Legacy LLM request timeout (seconds); retained for compatibility",
    )

    # Local Authentication & Session Policy
    auth_password_min_length: int = Field(
        default=12,
        ge=8,
        description="Minimum accepted password length for local accounts",
    )
    auth_password_max_length: int = Field(
        default=128,
        ge=1,
        description="Maximum accepted password length; bounds input processing cost",
    )
    auth_max_failed_logins: int = Field(
        default=5,
        ge=1,
        description="Consecutive failed local logins before the account is locked",
    )
    auth_lockout_minutes: int = Field(
        default=15,
        ge=1,
        description="Duration of the local login lockout window",
    )
    auth_session_ttl_minutes: int = Field(
        default=720,
        ge=1,
        description="Lifetime of a newly issued server-side auth session",
    )
    auth_argon2_time_cost: int = Field(
        default=3, ge=1, description="Argon2id time cost"
    )
    auth_argon2_memory_cost_kib: int = Field(
        default=64 * 1024,
        ge=8,
        description="Argon2id memory cost in KiB",
    )
    auth_argon2_parallelism: int = Field(
        default=2, ge=1, description="Argon2id parallelism lanes"
    )
    auth_argon2_hash_len: int = Field(
        default=32, ge=16, description="Argon2id output length in bytes"
    )
    auth_argon2_salt_len: int = Field(
        default=16, ge=8, description="Argon2id salt length in bytes"
    )

    # Provider Credentials / Endpoints (Optional unless required by selected provider)
    openai_api_key: str | None = Field(
        default=None, description="OpenAI API Key (unsupported provider in this build)"
    )
    gemini_api_key: str | None = Field(
        default=None,
        description="Google Gemini API Key (unsupported provider in this build)",
    )
    anthropic_api_key: str | None = Field(
        default=None,
        description="Anthropic API Key (unsupported provider in this build)",
    )
    ollama_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
        description="Ollama server base URL, e.g. http://192.168.1.100:11434",
    )
    ollama_connect_timeout: float = Field(
        default=10.0,
        gt=0,
        validation_alias=AliasChoices(
            "OLLAMA_CONNECT_TIMEOUT", "ollama_connect_timeout"
        ),
        description="Ollama HTTP connect timeout in seconds",
    )
    ollama_read_timeout: float = Field(
        default=180.0,
        gt=0,
        validation_alias=AliasChoices("OLLAMA_READ_TIMEOUT", "ollama_read_timeout"),
        description="Ollama HTTP read/write timeout in seconds",
    )
    azure_openai_endpoint: str | None = Field(
        default=None,
        description="Azure OpenAI Endpoint (unsupported provider in this build)",
    )
    azure_openai_api_key: str | None = Field(
        default=None,
        description="Azure OpenAI Key (unsupported provider in this build)",
    )

    @field_validator("auth_password_max_length")
    @classmethod
    def _validate_password_length_order(cls, value: int, info: ValidationInfo) -> int:
        min_length = info.data.get("auth_password_min_length")
        if min_length is not None and value < min_length:
            raise ValueError(
                "AUTH_PASSWORD_MAX_LENGTH must be greater than or equal to "
                "AUTH_PASSWORD_MIN_LENGTH."
            )
        return value


settings = Settings()
```

## B. `src/iso_assistant/utils/logger.py`

```python
"""Centralized operational logging configuration for the ISO 27001 Assistant.

Operational logging is intentionally separate from the database-backed audit
trail. This module owns handler and formatter configuration only; it does not
write audit records and does not add correlation, retention, or remote shipping.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
from datetime import UTC, datetime
from typing import Any

from iso_assistant.config import settings

_OWNED_HANDLER_ATTR = "_iso_assistant_logging_handler"
_CONFIG_LOCK = threading.Lock()
_LAST_SIGNATURE: tuple[Any, ...] | None = None

_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
_FORMATS = {"text", "json"}
_TEXT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class TextFormatter(logging.Formatter):
    """Format one text record without appending exception details."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = self.formatTime(record, self.datefmt)
        return (
            f"{timestamp} | {record.levelname:<7} | "
            f"{record.name}:{record.funcName}:{record.lineno} - {record.getMessage()}"
        )


class JsonFormatter(logging.Formatter):
    """Format one log record as a single JSON object without exception bodies."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "message": record.getMessage(),
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _resolve_level() -> tuple[int, str | None]:
    if settings.debug:
        return logging.DEBUG, None
    raw = (settings.log_level or "").strip().upper()
    if raw in _LEVELS:
        return _LEVELS[raw], None
    return logging.INFO, raw or "<empty>"


def _resolve_format() -> tuple[str, str | None]:
    raw = (getattr(settings, "log_format", "text") or "text").strip().lower()
    if raw in _FORMATS:
        return raw, None
    return "text", raw or "<empty>"


def _configuration_signature() -> tuple[Any, ...]:
    level, invalid_level = _resolve_level()
    log_format, invalid_format = _resolve_format()
    return level, log_format, invalid_level, invalid_format


def _is_owned(handler: logging.Handler) -> bool:
    return bool(getattr(handler, _OWNED_HANDLER_ATTR, False))


def _remove_owned_handlers(root: logging.Logger) -> list[logging.Handler]:
    owned = [handler for handler in root.handlers if _is_owned(handler)]
    for handler in owned:
        root.removeHandler(handler)
        handler.close()
    return owned


def configure_logging(*, force: bool = False) -> logging.Logger:
    """Configure the root logger once and return it.

    Repeated calls are idempotent. A configuration change replaces only handlers
    owned by this module, leaving unrelated handlers such as pytest's capture
    handler intact.
    """

    global _LAST_SIGNATURE

    with _CONFIG_LOCK:
        signature = _configuration_signature()
        level, invalid_level = signature[0], signature[2]
        log_format, invalid_format = signature[1], signature[3]
        root = logging.getLogger()

        if (
            not force
            and signature == _LAST_SIGNATURE
            and any(_is_owned(handler) for handler in root.handlers)
        ):
            return root

        _remove_owned_handlers(root)

        handler: logging.Handler = logging.StreamHandler(sys.stdout)
        setattr(handler, _OWNED_HANDLER_ATTR, True)
        if log_format == "json":
            handler.setFormatter(JsonFormatter())
        else:
            handler.setFormatter(TextFormatter(datefmt=_TEXT_DATE_FORMAT))
        root.addHandler(handler)
        root.setLevel(level)
        _LAST_SIGNATURE = signature

        if invalid_level is not None:
            logging.getLogger(__name__).warning(
                "Invalid LOG_LEVEL %r; falling back to INFO.", invalid_level
            )
        if invalid_format is not None:
            logging.getLogger(__name__).warning(
                "Invalid LOG_FORMAT %r; falling back to text.", invalid_format
            )

        return root


def get_logger(name: str) -> logging.Logger:
    """Return a named logger that writes through the central root handler."""

    configure_logging()
    logger = logging.getLogger(name)
    logger.setLevel(logging.NOTSET)
    logger.propagate = True
    return logger


__all__ = ["JsonFormatter", "TextFormatter", "configure_logging", "get_logger"]
```

## C. `tests/unit/test_config.py`

```python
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
```

## D. `tests/unit/test_logging.py`

```python
"""Focused tests for centralized operational logging configuration."""

from __future__ import annotations

import io
import json
import logging
import sys

import pytest

from iso_assistant.config import settings
from iso_assistant.utils import logger as logger_module
from iso_assistant.utils.logger import configure_logging, get_logger


@pytest.fixture()
def isolated_logging(monkeypatch):
    root = logging.getLogger()
    saved_level = root.level
    saved_propagate = root.propagate
    saved_owned = [
        handler for handler in root.handlers if logger_module._is_owned(handler)
    ]
    for handler in saved_owned:
        root.removeHandler(handler)

    logger_module._LAST_SIGNATURE = None
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "log_level", "INFO")
    monkeypatch.setattr(settings, "log_format", "text")

    yield root

    for handler in [h for h in root.handlers if logger_module._is_owned(h)]:
        root.removeHandler(handler)
        handler.close()
    for handler in saved_owned:
        root.addHandler(handler)
    root.setLevel(saved_level)
    root.propagate = saved_propagate
    logger_module._LAST_SIGNATURE = None


def _owned_handlers(root: logging.Logger) -> list[logging.Handler]:
    return [handler for handler in root.handlers if logger_module._is_owned(handler)]


def test_get_logger_returns_named_logger_without_child_handler(isolated_logging):
    logger = get_logger("iso_assistant.test.logging.named")

    assert logger.name == "iso_assistant.test.logging.named"
    assert logger.handlers == []
    assert logger.propagate is True


def test_repeated_configuration_does_not_duplicate_handlers(isolated_logging):
    configure_logging(force=True)
    first = len(_owned_handlers(isolated_logging))

    configure_logging()
    configure_logging()
    configure_logging(force=True)

    assert len(_owned_handlers(isolated_logging)) == first == 1


def test_repeated_get_logger_does_not_increase_handlers(isolated_logging):
    first = get_logger("iso_assistant.test.logging.repeat")
    first_count = len(first.handlers)

    second = get_logger("iso_assistant.test.logging.repeat")

    assert first is second
    assert len(second.handlers) == first_count == 0
    assert len(_owned_handlers(isolated_logging)) == 1


def test_different_named_loggers_emit_one_record_once(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.one").warning("synthetic-once-message")

    assert stream.getvalue().count("synthetic-once-message") == 1


def test_default_output_is_stdout(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)

    configure_logging(force=True)

    handlers = _owned_handlers(isolated_logging)
    assert len(handlers) == 1
    assert handlers[0].stream is stream
    assert not any(isinstance(handler, logging.FileHandler) for handler in handlers)


@pytest.mark.parametrize(
    ("raw_level", "expected"),
    [
        ("DEBUG", logging.DEBUG),
        ("INFO", logging.INFO),
        ("WARNING", logging.WARNING),
        ("ERROR", logging.ERROR),
        ("CRITICAL", logging.CRITICAL),
        ("warning", logging.WARNING),
    ],
)
def test_supported_levels_are_parsed(
    isolated_logging, monkeypatch, raw_level, expected
):
    monkeypatch.setattr(settings, "log_level", raw_level)

    configure_logging(force=True)

    assert isolated_logging.level == expected


def test_debug_overrides_log_level(isolated_logging, monkeypatch):
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "log_level", "ERROR")

    configure_logging(force=True)

    assert isolated_logging.level == logging.DEBUG


def test_invalid_log_level_falls_back_to_info_with_warning(
    isolated_logging, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "log_level", "NOT_A_LEVEL")

    configure_logging(force=True)

    assert isolated_logging.level == logging.INFO
    assert "Invalid LOG_LEVEL" in caplog.text
    assert "NOT_A_LEVEL" in caplog.text


def test_text_format_contains_expected_diagnostic_fields(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.text").info("synthetic-text-message")

    line = stream.getvalue().strip()
    assert "INFO" in line
    assert "iso_assistant.test.logging.text" in line
    assert "test_text_format_contains_expected_diagnostic_fields" in line
    assert "synthetic-text-message" in line


def test_json_format_is_valid_json_with_expected_fields(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", "json")
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.json").warning("synthetic-json-message")

    line = stream.getvalue().strip()
    payload = json.loads(line)
    assert payload["level"] == "WARNING"
    assert payload["logger"] == "iso_assistant.test.logging.json"
    assert payload["module"] == "test_logging"
    assert payload["function"] == "test_json_format_is_valid_json_with_expected_fields"
    assert payload["message"] == "synthetic-json-message"
    assert payload["timestamp"]
    assert payload["line"] > 0


def test_invalid_log_format_falls_back_to_text_with_warning(
    isolated_logging, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "log_format", "yaml")

    configure_logging(force=True)

    assert "Invalid LOG_FORMAT" in caplog.text
    assert "yaml" in caplog.text
    assert len(_owned_handlers(isolated_logging)) == 1


@pytest.mark.parametrize("log_format", ["text", "json"])
def test_exception_does_not_emit_synthetic_secret(
    isolated_logging, monkeypatch, log_format
):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", log_format)
    configure_logging(force=True)
    canary = "SYNTHETIC_LOGGING_SECRET_DO_NOT_LOG"

    try:
        raise RuntimeError(canary)
    except RuntimeError:
        get_logger("iso_assistant.test.logging.exception").exception(
            "synthetic operation failed"
        )

    output = stream.getvalue()
    assert canary not in output
    assert "Traceback" not in output
    assert "synthetic operation failed" in output
```