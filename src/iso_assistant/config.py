"""Application configuration module.

Defines strongly-typed configuration settings using Pydantic Settings,
supporting loading from environment variables, .env files, and runtime overrides.
"""

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Global application settings and security thresholds."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # General
    app_name: str = Field(default="AI ISO 27001 Compliance Assistant", description="Application display name")
    debug: bool = Field(default=False, description="Enable debug mode and verbose logging")
    log_level: str = Field(default="INFO", description="Logging level (DEBUG, INFO, WARNING, ERROR)")

    # Storage & Persistence (SQLite initial database)
    database_url: str = Field(
        default=f"sqlite:///{BASE_DIR}/data/app.db",
        description="SQLAlchemy database connection URI (SQLite default)",
    )
    upload_dir: Path = Field(
        default=BASE_DIR / "data" / "uploads",
        description="Local directory for temporary or persistent storage of uploaded files",
    )
    standards_dir: Path = Field(
        default=BASE_DIR / "data" / "standards",
        description="Directory containing non-copyrighted structural standard references",
    )

    # File Upload Security Settings
    max_file_size_bytes: int = Field(
        default=25 * 1024 * 1024,  # 25 MB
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
    llm_temperature: float = Field(default=0.1, description="Sampling temperature for deterministic audit output")
    llm_request_timeout: int = Field(default=60, description="Legacy LLM request timeout (seconds); retained for compatibility")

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
    auth_argon2_time_cost: int = Field(default=3, ge=1, description="Argon2id time cost")
    auth_argon2_memory_cost_kib: int = Field(
        default=64 * 1024,
        ge=8,
        description="Argon2id memory cost in KiB",
    )
    auth_argon2_parallelism: int = Field(default=2, ge=1, description="Argon2id parallelism lanes")
    auth_argon2_hash_len: int = Field(default=32, ge=16, description="Argon2id output length in bytes")
    auth_argon2_salt_len: int = Field(default=16, ge=8, description="Argon2id salt length in bytes")

    # Provider Credentials / Endpoints (Optional unless required by selected provider)
    openai_api_key: str | None = Field(default=None, description="OpenAI API Key (unsupported provider in this build)")
    gemini_api_key: str | None = Field(default=None, description="Google Gemini API Key (unsupported provider in this build)")
    anthropic_api_key: str | None = Field(default=None, description="Anthropic API Key (unsupported provider in this build)")
    ollama_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
        description="Ollama server base URL, e.g. http://192.168.1.100:11434",
    )
    ollama_connect_timeout: float = Field(
        default=10.0,
        gt=0,
        validation_alias=AliasChoices("OLLAMA_CONNECT_TIMEOUT", "ollama_connect_timeout"),
        description="Ollama HTTP connect timeout in seconds",
    )
    ollama_read_timeout: float = Field(
        default=180.0,
        gt=0,
        validation_alias=AliasChoices("OLLAMA_READ_TIMEOUT", "ollama_read_timeout"),
        description="Ollama HTTP read/write timeout in seconds",
    )
    azure_openai_endpoint: str | None = Field(default=None, description="Azure OpenAI Endpoint (unsupported provider in this build)")
    azure_openai_api_key: str | None = Field(default=None, description="Azure OpenAI Key (unsupported provider in this build)")


settings = Settings()

