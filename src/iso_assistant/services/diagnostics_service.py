"""Read-only operational diagnostics for the local ISO 27001 assistant.

The service collects a small, stable set of administrator-facing checks. It
never initializes the database, runs migrations, executes workflows, performs
recovery writes, or sends prompts to an AI provider. Network access is limited
to an explicitly requested Ollama availability probe.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from iso_assistant.config import Settings
from iso_assistant.db.connection import get_database_diagnostics
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.domain_config import UserContext
from iso_assistant.services.workflow_recovery_service import (
    RECOVERY_ACTIVE,
    RECOVERY_INTERRUPTED,
    RECOVERY_UNKNOWN,
    WorkflowRecoveryService,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

PASS = "PASS"
WARNING = "WARNING"
FAIL = "FAIL"

_CHECK_CONFIG_SETTINGS = "config.settings"
_CHECK_CONFIG_AI_PROVIDER = "config.ai_provider"
_CHECK_DATABASE = "database.connection"
_CHECK_WORKFLOW = "workflow.runs"
_CHECK_AI_CONNECTIVITY = "ai.connectivity"

_REQUIRED_SETTINGS = (
    "app_name",
    "database_url",
    "upload_dir",
    "export_dir",
    "standards_dir",
)

_DATABASE_FAIL_MARKERS = {
    "table_inspection_failed",
    "pragma_check_failed",
    "sqlite_integrity_check_failed",
    "sqlite_foreign_key_check_violations",
}

_SAFE_DATABASE_ISSUES = {
    "table_inspection_failed": "table_inspection_failed",
    "pragma_check_failed": "pragma_check_failed",
    "sqlite_integrity_check_failed": "sqlite_integrity_check_failed",
    "sqlite_foreign_key_check_violations": "sqlite_foreign_key_check_violations",
    "audit_logs_project_fk_ondelete_cascade": "audit_logs_project_fk_ondelete_cascade",
}


def _safe_database_issues(values: Any) -> list[str]:
    """Convert arbitrary diagnostic issue text into stable safe codes."""

    safe: list[str] = []
    for value in values or []:
        text = str(value)
        if text.startswith("table_inspection_failed"):
            code = "table_inspection_failed"
        elif text.startswith("pragma_check_failed"):
            code = "pragma_check_failed"
        elif text in _SAFE_DATABASE_ISSUES:
            code = _SAFE_DATABASE_ISSUES[text]
        elif "audit_logs.project_id uses ON DELETE CASCADE" in text:
            code = "audit_logs_project_fk_ondelete_cascade"
        else:
            code = "database_issue_unrecognized"
        if code not in safe:
            safe.append(code)
    return safe


def _safe_integrity_check(values: Any) -> list[str]:
    """Keep only fixed integrity outcomes; never echo provider/SQLite text."""

    items = [str(value) for value in values or []]
    if not items:
        return []
    if all(item in {"ok", "skipped_non_sqlite"} for item in items):
        return items
    return ["integrity_check_failed"]


class DiagnosticCheckResult(BaseModel):
    """Structured result for one read-only diagnostic check."""

    model_config = ConfigDict(frozen=True)

    check_id: str
    status: str
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int | None = None


class DiagnosticReport(BaseModel):
    """Aggregated diagnostic report."""

    model_config = ConfigDict(frozen=True)

    checks: tuple[DiagnosticCheckResult, ...]
    overall_status: str
    generated_at: datetime


def _aggregate_status(checks: tuple[DiagnosticCheckResult, ...]) -> str:
    if any(check.status == FAIL for check in checks):
        return FAIL
    if any(check.status == WARNING for check in checks):
        return WARNING
    return PASS


def _safe_error_type(exc: Exception) -> str:
    return type(exc).__name__


class OperationalDiagnosticsService:
    """Collect read-only application diagnostics without changing state."""

    def __init__(
        self,
        *,
        settings_obj: Settings | Any | None = None,
        engine: Engine | None = None,
        session: Session | None = None,
        user_context: UserContext | None = None,
        project_id: str | None = None,
        ai_adapter_factory: Callable[[Any], Any] | None = None,
    ) -> None:
        self._settings_obj = settings_obj
        self._engine = engine
        self._session = session
        self._user_context = user_context
        self._project_id = project_id
        self._ai_adapter_factory = ai_adapter_factory or self._default_ai_adapter

    def collect(self, *, check_ai_connectivity: bool = False) -> DiagnosticReport:
        """Run all local checks and return an aggregated report."""

        checks: list[DiagnosticCheckResult] = [
            self._run_check(_CHECK_CONFIG_SETTINGS, self._check_config_settings),
            self._run_check(_CHECK_CONFIG_AI_PROVIDER, self._check_ai_provider),
            self._run_check(_CHECK_DATABASE, self._check_database),
            self._run_check(_CHECK_WORKFLOW, self._check_workflows),
        ]
        if check_ai_connectivity:
            checks.append(
                self._run_check(_CHECK_AI_CONNECTIVITY, self._check_ai_connectivity)
            )
        return DiagnosticReport(
            checks=tuple(checks),
            overall_status=_aggregate_status(tuple(checks)),
            generated_at=datetime.now(UTC),
        )

    def _run_check(
        self, check_id: str, operation: Callable[[], DiagnosticCheckResult]
    ) -> DiagnosticCheckResult:
        start = time.perf_counter()
        try:
            result = operation()
        except Exception as exc:  # noqa: BLE001 - diagnostics must not raise
            logger.warning(
                "Diagnostic check failed check_id=%s error_type=%s",
                check_id,
                _safe_error_type(exc),
            )
            result = DiagnosticCheckResult(
                check_id=check_id,
                status=FAIL,
                summary="Check could not be completed.",
                details={"error_type": _safe_error_type(exc)},
            )
        duration_ms = int((time.perf_counter() - start) * 1000)
        return result.model_copy(update={"duration_ms": duration_ms})

    def _settings(self) -> Any:
        if self._settings_obj is not None:
            return self._settings_obj
        from iso_assistant.config import settings

        return settings

    def _check_config_settings(self) -> DiagnosticCheckResult:
        settings_obj = self._settings()
        missing = [
            name for name in _REQUIRED_SETTINGS if not getattr(settings_obj, name, None)
        ]
        if missing:
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_SETTINGS,
                status=FAIL,
                summary="Required application settings are missing.",
                details={"missing_required": missing},
            )
        return DiagnosticCheckResult(
            check_id=_CHECK_CONFIG_SETTINGS,
            status=PASS,
            summary="Application configuration loaded successfully.",
            details={"required_settings_count": len(_REQUIRED_SETTINGS)},
        )

    def _check_ai_provider(self) -> DiagnosticCheckResult:
        settings_obj = self._settings()
        provider = str(getattr(settings_obj, "llm_provider", "") or "").strip().lower()
        if not provider:
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_AI_PROVIDER,
                status=FAIL,
                summary="AI provider is not configured.",
                details={"provider": None},
            )

        if provider == "mock":
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_AI_PROVIDER,
                status=WARNING,
                summary="Mock AI provider is configured for development or testing.",
                details={"provider": provider, "mode": "mock"},
            )

        if provider == "ollama":
            base_url = getattr(settings_obj, "ollama_base_url", None)
            model = getattr(settings_obj, "llm_model", None)
            missing = []
            if not base_url:
                missing.append("ollama_base_url")
            if not model or not str(model).strip():
                missing.append("llm_model")
            if missing:
                return DiagnosticCheckResult(
                    check_id=_CHECK_CONFIG_AI_PROVIDER,
                    status=FAIL,
                    summary="Ollama AI provider configuration is incomplete.",
                    details={"provider": provider, "missing": missing},
                )
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_AI_PROVIDER,
                status=PASS,
                summary="Ollama AI provider configuration is complete.",
                details={"provider": provider, "model_configured": True},
            )

        return DiagnosticCheckResult(
            check_id=_CHECK_CONFIG_AI_PROVIDER,
            status=FAIL,
            summary="AI provider is not supported by the runtime integration.",
            details={"provider": provider, "supported": False},
        )

    def _check_database(self) -> DiagnosticCheckResult:
        engine = self._engine
        if engine is None and self._session is not None:
            engine = self._session.get_bind()
        if engine is None:
            return DiagnosticCheckResult(
                check_id=_CHECK_DATABASE,
                status=WARNING,
                summary="Database diagnostics are unavailable without a database engine.",
                details={"available": False},
            )

        report = get_database_diagnostics(engine)
        issues = _safe_database_issues(report.get("issues", []))
        integrity = _safe_integrity_check(report.get("integrity_check", []))
        foreign_key_checks = report.get("foreign_key_check", [])
        details: dict[str, Any] = {
            "dialect": report.get("dialect"),
            "integrity_check": integrity,
            "foreign_key_check_count": len(foreign_key_checks),
            "tables_count": len(report.get("tables", [])),
            "issues": issues,
        }
        if any(
            marker in issue for issue in issues for marker in _DATABASE_FAIL_MARKERS
        ):
            return DiagnosticCheckResult(
                check_id=_CHECK_DATABASE,
                status=FAIL,
                summary="Database integrity or compatibility check failed.",
                details=details,
            )
        if issues:
            return DiagnosticCheckResult(
                check_id=_CHECK_DATABASE,
                status=WARNING,
                summary="Database diagnostics reported non-fatal issues.",
                details=details,
            )
        return DiagnosticCheckResult(
            check_id=_CHECK_DATABASE,
            status=PASS,
            summary="Database connection and read-only integrity checks passed.",
            details=details,
        )

    def _check_workflows(self) -> DiagnosticCheckResult:
        if self._session is None or self._user_context is None or not self._project_id:
            return DiagnosticCheckResult(
                check_id=_CHECK_WORKFLOW,
                status=WARNING,
                summary=(
                    "Workflow diagnostics require an authenticated project context; "
                    "no workflow records were accessed."
                ),
                details={"available": False},
            )

        unfinished = WorkflowRecoveryService.find_unfinished_runs(
            self._session, self._user_context, self._project_id
        )
        status_counts = WorkflowRunRepository.count_status_counts(
            self._session, self._project_id
        )
        recovery_counts = {
            RECOVERY_ACTIVE: 0,
            RECOVERY_INTERRUPTED: 0,
            RECOVERY_UNKNOWN: 0,
        }
        for item in unfinished:
            if item.recovery_state in recovery_counts:
                recovery_counts[item.recovery_state] += 1

        attention = (
            recovery_counts[RECOVERY_INTERRUPTED]
            + recovery_counts[RECOVERY_UNKNOWN]
            + status_counts["failed"]
        )
        details: dict[str, Any] = {
            "available": True,
            "total_runs": sum(status_counts.values()),
            "status_counts": status_counts,
            "recovery_counts": recovery_counts,
            "attention_required": attention,
        }
        if attention:
            return DiagnosticCheckResult(
                check_id=_CHECK_WORKFLOW,
                status=WARNING,
                summary="Workflow runs require administrative attention.",
                details=details,
            )
        return DiagnosticCheckResult(
            check_id=_CHECK_WORKFLOW,
            status=PASS,
            summary="Workflow runs have no unfinished or attention-required states.",
            details=details,
        )

    def _check_ai_connectivity(self) -> DiagnosticCheckResult:
        settings_obj = self._settings()
        provider = str(getattr(settings_obj, "llm_provider", "") or "").strip().lower()
        if provider == "mock":
            return DiagnosticCheckResult(
                check_id=_CHECK_AI_CONNECTIVITY,
                status=WARNING,
                summary="Mock AI provider has no network connectivity to check.",
                details={"provider": provider, "checked": False},
            )
        if provider != "ollama":
            return DiagnosticCheckResult(
                check_id=_CHECK_AI_CONNECTIVITY,
                status=FAIL,
                summary="AI connectivity is not supported for the configured provider.",
                details={"provider": provider, "supported": False},
            )

        base_url = getattr(settings_obj, "ollama_base_url", None)
        model = getattr(settings_obj, "llm_model", None)
        if not base_url or not model or not str(model).strip():
            return DiagnosticCheckResult(
                check_id=_CHECK_AI_CONNECTIVITY,
                status=FAIL,
                summary="Ollama connectivity cannot be checked with incomplete configuration.",
                details={"provider": provider, "configuration_complete": False},
            )

        adapter = self._ai_adapter_factory(settings_obj)
        available = bool(adapter.is_available())
        return DiagnosticCheckResult(
            check_id=_CHECK_AI_CONNECTIVITY,
            status=PASS if available else FAIL,
            summary=(
                "Ollama connectivity check succeeded."
                if available
                else "Ollama connectivity check failed."
            ),
            details={"provider": provider, "available": available, "checked": True},
        )

    @staticmethod
    def _default_ai_adapter(settings_obj: Any) -> Any:
        from iso_assistant.llm.ollama_adapter import OllamaAdapter

        return OllamaAdapter(
            base_url=settings_obj.ollama_base_url,
            model=settings_obj.llm_model,
            connect_timeout=settings_obj.ollama_connect_timeout,
            read_timeout=settings_obj.ollama_read_timeout,
        )


__all__ = [
    "FAIL",
    "PASS",
    "WARNING",
    "DiagnosticCheckResult",
    "DiagnosticReport",
    "OperationalDiagnosticsService",
]
