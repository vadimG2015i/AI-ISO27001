"""Focused safety tests for configuration loading and validation."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, text

from iso_assistant.ai.client import AIClient
from iso_assistant.ai.errors import AIConfigurationError
from iso_assistant.config import Settings, settings
from iso_assistant.db.connection import DatabaseSchemaError, _check_schema_compatibility

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"

_CONFIG_ENV_VARS = (
    "APP_NAME",
    "DEBUG",
    "LOG_LEVEL",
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


def _run_python(
    tmp_path: Path,
    code: str,
    extra_env: dict[str, str],
    args: list[str] | None = None,
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-c", code, *(args or [])],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("env_name", "field_name", "value"),
    [
        ("DATABASE_URL", "database_url", ""),
        ("MAX_FILE_SIZE_BYTES", "max_file_size_bytes", "0"),
        ("LLM_TEMPERATURE", "llm_temperature", "-0.1"),
        ("LLM_REQUEST_TIMEOUT", "llm_request_timeout", "0"),
        ("AUTH_MAX_FAILED_LOGINS", "auth_max_failed_logins", "0"),
        ("AUTH_LOCKOUT_MINUTES", "auth_lockout_minutes", "0"),
        ("AUTH_SESSION_TTL_MINUTES", "auth_session_ttl_minutes", "0"),
        ("AUTH_ARGON2_TIME_COST", "auth_argon2_time_cost", "0"),
        ("AUTH_ARGON2_MEMORY_COST_KIB", "auth_argon2_memory_cost_kib", "7"),
        ("AUTH_ARGON2_PARALLELISM", "auth_argon2_parallelism", "0"),
        ("AUTH_ARGON2_HASH_LEN", "auth_argon2_hash_len", "15"),
        ("AUTH_ARGON2_SALT_LEN", "auth_argon2_salt_len", "7"),
        ("OLLAMA_CONNECT_TIMEOUT", "ollama_connect_timeout", "0"),
        ("OLLAMA_READ_TIMEOUT", "ollama_read_timeout", "0"),
    ],
)
def test_invalid_numeric_or_empty_values_are_rejected(
    clean_config_env, monkeypatch, env_name, field_name, value
):
    monkeypatch.setenv(env_name, value)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    assert env_name in str(exc_info.value) or field_name in str(exc_info.value)


def test_password_length_order_is_validated_without_secret_values(
    clean_config_env, monkeypatch
):
    secret = "sk-config-test-secret"
    monkeypatch.setenv("AUTH_PASSWORD_MIN_LENGTH", "20")
    monkeypatch.setenv("AUTH_PASSWORD_MAX_LENGTH", "10")
    monkeypatch.setenv("OPENAI_API_KEY", secret)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    message = str(exc_info.value)
    assert "AUTH_PASSWORD_MAX_LENGTH" in message
    assert "AUTH_PASSWORD_MIN_LENGTH" in message
    assert secret not in message


def test_empty_provider_is_rejected_by_provider_construction(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "   ")

    with pytest.raises(AIConfigurationError) as exc_info:
        AIClient()

    assert "AI provider configuration must not be empty" in str(exc_info.value)


def test_invalid_ollama_url_is_rejected_without_leaking_secret(monkeypatch):
    secret = "sk-config-test-secret"
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "llm_model", "qwen3")
    monkeypatch.setattr(settings, "ollama_base_url", "not-a-url")
    monkeypatch.setattr(settings, "openai_api_key", secret)

    with pytest.raises(AIConfigurationError) as exc_info:
        AIClient()

    message = str(exc_info.value)
    assert "OLLAMA_BASE_URL" in message
    assert secret not in message


def test_schema_error_does_not_include_database_url_or_log_secret(monkeypatch, caplog):
    engine = create_engine("sqlite:///:memory:", echo=False)
    with engine.connect() as conn:
        conn.execute(
            text(
                "CREATE TABLE documents ("
                "id TEXT PRIMARY KEY, "
                "project_id TEXT NOT NULL, "
                "filename TEXT NOT NULL, "
                "file_type TEXT NOT NULL, "
                "file_hash TEXT NOT NULL, "
                "file_size_bytes INTEGER NOT NULL, "
                "raw_text TEXT, "
                "extracted_metadata TEXT, "
                "uploaded_at DATETIME)"
            )
        )
        conn.commit()

    canary = "DB_SECRET_CANARY_CONFIG"
    monkeypatch.setattr(
        settings,
        "database_url",
        f"sqlite:///C:/private/{canary}.db",
    )

    with caplog.at_level(logging.ERROR), pytest.raises(DatabaseSchemaError) as exc_info:
        _check_schema_compatibility(engine)

    message = str(exc_info.value)
    assert "Database schema compatibility error" in message
    assert "recreate your local SQLite database manually" in message
    assert canary not in message
    assert canary not in caplog.text


def test_config_import_has_no_filesystem_side_effects(tmp_path):
    result = _run_python(tmp_path, "import iso_assistant.config", {})

    assert result.returncode == 0, result.stderr
    assert list(tmp_path.iterdir()) == []


def test_db_connection_import_creates_configured_parent_directory_only(tmp_path):
    db_path = tmp_path / "nested" / "app.db"
    result = _run_python(
        tmp_path,
        "import iso_assistant.db.connection",
        {"DATABASE_URL": f"sqlite:///{db_path.as_posix()}"},
    )

    assert result.returncode == 0, result.stderr
    assert db_path.parent.is_dir()
    assert not db_path.exists()


def test_invalid_database_url_is_converted_to_safe_configuration_error(tmp_path):
    canary = "sk-stage4-canary-secret"
    code = """
from iso_assistant.config import DatabaseConfigurationError
try:
    import iso_assistant.db.connection
except DatabaseConfigurationError as exc:
    print(type(exc).__name__)
    print(type(exc.__cause__).__name__)
    print("URL_PRESENT", "not-a-valid-url" in str(exc))
    raise SystemExit(0)
raise SystemExit(1)
"""
    result = _run_python(
        tmp_path,
        code,
        {"DATABASE_URL": "not-a-valid-url", "OPENAI_API_KEY": canary},
    )

    assert result.returncode == 0, result.stderr
    assert "DatabaseConfigurationError" in result.stdout
    assert "ArgumentError" in result.stdout
    assert "URL_PRESENT False" in result.stdout
    assert "not-a-valid-url" not in result.stdout + result.stderr
    assert canary not in result.stdout + result.stderr


def test_cli_invalid_database_url_uses_safe_configuration_error(tmp_path):
    canary = "sk-stage4-cli-canary-secret"
    result = _run_python(
        tmp_path,
        "from iso_assistant.cli import main; raise SystemExit(main())",
        {"DATABASE_URL": "not-a-valid-url", "OPENAI_API_KEY": canary},
        ["--help"],
    )

    assert result.returncode == 1
    assert "Database configuration error" in result.stderr
    assert "not-a-valid-url" not in result.stdout + result.stderr
    assert canary not in result.stdout + result.stderr
