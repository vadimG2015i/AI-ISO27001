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
    backup_root: Path = Field(
        default=BASE_DIR / "data" / "backups",
        description="Root directory that contains Backup Sets",
    )
    restore_staging_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-staging",
        description="Parent directory for isolated restore staging candidates",
    )
    restore_safety_backup_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-safety",
        description="Parent directory for pre-activation safety Backup Sets",
    )
    restore_recovery_journal: Path = Field(
        default=BASE_DIR / "data" / "restore-journal.jsonl",
        description="External append-only recovery journal path",
    )

    # Backup & Restore Operational Readiness (Stage 5.3)
    # All automation is disabled by default. Enabling scheduling, retention or
    # drills requires explicit administrative configuration; the application
    # never deletes backups or runs drills implicitly.
    backup_operations_dir: Path = Field(
        default=BASE_DIR / "data" / "operations",
        description="Directory for the append-only operations log, scheduler "
        "state, notifications, and inter-process operation locks",
    )
    backup_scheduler_enabled: bool = Field(
        default=False,
        description="Enable the Backup scheduler tick (still requires "
        "BACKUP_SCHEDULER_ADMIN_ENABLED to actually run)",
    )
    backup_scheduler_admin_enabled: bool = Field(
        default=False,
        description="Explicit administrative approval for automatic Backup. "
        "This is an operator assertion, not a technical write/quiescence gate.",
    )
    backup_schedule: str = Field(
        default="daily",
        description="Backup schedule frequency: 'daily' or 'weekly'",
    )
    backup_schedule_time: str = Field(
        default="02:00",
        description="Backup time of day in HH:MM (24h), interpreted in BACKUP_TIMEZONE",
    )
    backup_schedule_weekday: int = Field(
        default=0,
        ge=0,
        le=6,
        description="Weekday for weekly schedule (0=Monday .. 6=Sunday)",
    )
    backup_timezone: str = Field(
        default="UTC",
        description="IANA timezone name used for schedule evaluation",
    )
    backup_retention_enabled: bool = Field(
        default=False,
        description="Enable retention evaluation. When disabled, automatic "
        "deletion is forbidden.",
    )
    backup_retention_min_count: int = Field(
        default=3,
        ge=1,
        description="Minimum number of Backup Sets always retained",
    )
    backup_retention_max_age_days: int | None = Field(
        default=None,
        ge=1,
        description="Optional maximum Backup Set age in days (None disables age limit)",
    )
    backup_retention_max_storage_bytes: int | None = Field(
        default=None,
        ge=1,
        description="Optional maximum total Backup Set storage in bytes (None disables)",
    )
    restore_drill_enabled: bool = Field(
        default=False,
        description="Enable scheduled Restore Drills (manual drills remain available)",
    )
    restore_drill_interval_hours: int = Field(
        default=168,
        ge=1,
        description="Minimum interval between automatic Restore Drills in hours",
    )
    restore_drill_root: Path = Field(
        default=BASE_DIR / "data" / "restore-drills",
        description="Parent directory for isolated Restore Drill artifacts",
    )
    operational_notification_enabled: bool = Field(
        default=True,
        description="Enable internal operational notifications for administrators",
    )
    operational_notification_dedup_seconds: int = Field(
        default=3600,
        ge=0,
        description="Deduplication window in seconds for identical notifications",
    )

    # Data Integrity & Lifecycle Management (Milestone 6.4.4)
    data_integrity_quarantine_dir: Path = Field(
        default=BASE_DIR / "data" / "quarantine",
        description="Destination directory for orphan files moved during "
        "controlled reconciliation. Files are never deleted automatically.",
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

    @field_validator("backup_schedule")
    @classmethod
    def _validate_backup_schedule(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in {"daily", "weekly"}:
            raise ValueError("BACKUP_SCHEDULE must be 'daily' or 'weekly'.")
        return normalized

    @field_validator("backup_schedule_time")
    @classmethod
    def _validate_backup_schedule_time(cls, value: str) -> str:
        text = (value or "").strip()
        parts = text.split(":")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ValueError("BACKUP_SCHEDULE_TIME must be in HH:MM (24h) format.")
        hour, minute = int(parts[0]), int(parts[1])
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("BACKUP_SCHEDULE_TIME must be a valid 24h time.")
        return f"{hour:02d}:{minute:02d}"

    @field_validator("backup_timezone")
    @classmethod
    def _validate_backup_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        name = (value or "").strip()
        if not name:
            raise ValueError("BACKUP_TIMEZONE must be a non-empty IANA timezone name.")
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(
                f"BACKUP_TIMEZONE {value!r} is not a valid IANA timezone."
            ) from None
        return name


settings = Settings()
