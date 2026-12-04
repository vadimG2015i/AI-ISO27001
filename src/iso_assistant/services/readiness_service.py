"""Startup readiness and health checks (Milestone 6.4.6).

Read-only by design: it never runs migrations, never repairs data and never
mutates the database. It reports one of four explicit statuses:

* ``READY`` — all checks passed;
* ``READY_WITH_WARNINGS`` — usable, but something needs attention;
* ``NOT_READY`` — a required dependency is missing or the schema is incompatible;
* ``FAILED`` — a check could not be completed.

Diagnostics never include secrets, DSNs, prompts or document content.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from iso_assistant.config import Settings, settings
from iso_assistant.db.migrations import (
    SCHEMA_VERSION,
    get_schema_version,
    verify_integrity,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "FAILED",
    "NOT_READY",
    "READY",
    "READY_WITH_WARNINGS",
    "ReadinessCheck",
    "ReadinessReport",
    "ReadinessService",
    "ReadinessStatus",
]

READY = "READY"
READY_WITH_WARNINGS = "READY_WITH_WARNINGS"
NOT_READY = "NOT_READY"
FAILED = "FAILED"

_REQUIRED_SETTINGS = (
    "app_name",
    "database_url",
    "upload_dir",
    "export_dir",
    "standards_dir",
)


class ReadinessStatus(str, Enum):
    READY = READY
    READY_WITH_WARNINGS = READY_WITH_WARNINGS
    NOT_READY = NOT_READY
    FAILED = FAILED


@dataclass(frozen=True)
class ReadinessCheck:
    name: str
    status: str
    detail: str


@dataclass(frozen=True)
class ReadinessReport:
    status: str
    checks: tuple[ReadinessCheck, ...]
    checked_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @property
    def ok(self) -> bool:
        return self.status in (READY, READY_WITH_WARNINGS)


def _aggregate(checks: list[ReadinessCheck]) -> str:
    statuses = {check.status for check in checks}
    if FAILED in statuses:
        return FAILED
    if NOT_READY in statuses:
        return NOT_READY
    if READY_WITH_WARNINGS in statuses:
        return READY_WITH_WARNINGS
    return READY


class ReadinessService:
    """Collects read-only readiness checks for the configured environment."""

    def __init__(
        self,
        engine: Engine | None = None,
        settings_obj: Settings | Any | None = None,
    ) -> None:
        self._engine = engine
        self._settings = settings_obj

    def _settings_obj(self) -> Any:
        return self._settings if self._settings is not None else settings

    def _engine_obj(self) -> Engine | None:
        if self._engine is not None:
            return self._engine
        try:
            from iso_assistant.db.connection import engine as global_engine

            return global_engine
        except Exception:  # noqa: BLE001 - readiness must not raise
            return None

    def check(self) -> ReadinessReport:
        checks: list[ReadinessCheck] = [
            self._check_config(),
            self._check_database(),
            self._check_schema(),
            self._check_storage(),
            self._check_components(),
            self._check_bootstrap(),
        ]
        return ReadinessReport(status=_aggregate(checks), checks=tuple(checks))

    # -- individual checks --------------------------------------------------

    def _check_config(self) -> ReadinessCheck:
        obj = self._settings_obj()
        missing = [
            name for name in _REQUIRED_SETTINGS if not getattr(obj, name, None)
        ]
        if missing:
            return ReadinessCheck(
                "config", NOT_READY, "Required configuration is missing."
            )
        return ReadinessCheck("config", READY, "Configuration loaded.")

    def _check_database(self) -> ReadinessCheck:
        engine = self._engine_obj()
        if engine is None:
            return ReadinessCheck("database", NOT_READY, "Database engine unavailable.")
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            integrity = verify_integrity(engine)
        except Exception as exc:  # noqa: BLE001
            return ReadinessCheck(
                "database", FAILED, f"Database check failed ({type(exc).__name__})."
            )
        if not integrity.get("ok", False):
            return ReadinessCheck(
                "database", NOT_READY, "Database integrity check failed."
            )
        return ReadinessCheck("database", READY, "Database reachable and consistent.")

    def _check_schema(self) -> ReadinessCheck:
        engine = self._engine_obj()
        if engine is None:
            return ReadinessCheck("schema", NOT_READY, "Database engine unavailable.")
        try:
            current = get_schema_version(engine)
        except Exception as exc:  # noqa: BLE001
            return ReadinessCheck(
                "schema", FAILED, f"Schema version check failed ({type(exc).__name__})."
            )
        if current > SCHEMA_VERSION:
            return ReadinessCheck(
                "schema",
                NOT_READY,
                f"Schema version {current} is newer than supported {SCHEMA_VERSION}; "
                "downgrade is not supported.",
            )
        if current < SCHEMA_VERSION:
            return ReadinessCheck(
                "schema",
                READY_WITH_WARNINGS,
                f"Schema version {current} is behind supported {SCHEMA_VERSION}; "
                "run the upgrade procedure.",
            )
        return ReadinessCheck("schema", READY, f"Schema version {current} is current.")

    def _check_storage(self) -> ReadinessCheck:
        obj = self._settings_obj()
        problems: list[str] = []
        for name in ("upload_dir", "export_dir"):
            raw = getattr(obj, name, None)
            if not raw:
                problems.append(f"{name} is not configured")
                continue
            path = Path(os.path.abspath(str(raw))).expanduser()
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError:
                problems.append(f"{name} cannot be created")
                continue
            probe = path / ".readiness_probe"
            try:
                probe.write_text("ok", encoding="utf-8")
                probe.unlink(missing_ok=True)
            except OSError:
                problems.append(f"{name} is not writable")
        if problems:
            return ReadinessCheck("storage", NOT_READY, "; ".join(problems))
        return ReadinessCheck("storage", READY, "Storage roots exist and are writable.")

    def _check_components(self) -> ReadinessCheck:
        try:
            import iso_assistant.automation.bootstrap
            import iso_assistant.llm.openai_adapter
            import iso_assistant.services.automation_service  # noqa: F401
        except Exception as exc:  # noqa: BLE001
            return ReadinessCheck(
                "components", FAILED, f"Component import failed ({type(exc).__name__})."
            )
        return ReadinessCheck("components", READY, "Core components import successfully.")

    def _check_bootstrap(self) -> ReadinessCheck:
        engine = self._engine_obj()
        if engine is None:
            return ReadinessCheck("bootstrap", NOT_READY, "Database engine unavailable.")
        from sqlalchemy.exc import OperationalError

        try:
            with engine.connect() as conn:
                exists = conn.execute(
                    text(
                        "SELECT 1 FROM local_users "
                        "WHERE is_active = 1 AND global_role = 'ADMINISTRATOR' LIMIT 1"
                    )
                ).first()
        except OperationalError:
            return ReadinessCheck(
                "bootstrap",
                READY_WITH_WARNINGS,
                "Database is not initialized yet; run initialization/migration.",
            )
        except Exception as exc:  # noqa: BLE001
            return ReadinessCheck(
                "bootstrap", FAILED, f"Bootstrap check failed ({type(exc).__name__})."
            )
        if exists is None:
            return ReadinessCheck(
                "bootstrap",
                READY_WITH_WARNINGS,
                "No active administrator; complete bootstrap before production use.",
            )
        return ReadinessCheck("bootstrap", READY, "An active administrator exists.")