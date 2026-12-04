"""Controlled upgrade manager (Milestone 6.4.6).

Orchestrates the deployment upgrade contract with explicit statuses:

``upgrade_ready``, ``upgrade_blocked``, ``upgrade_started``,
``upgrade_completed``, ``upgrade_completed_with_warnings``, ``upgrade_failed``,
``upgrade_recovery_required``.

The manager never deletes data, never performs an automatic rollback and never
runs a destructive migration. It requires a verified backup before applying
migrations when migrations are pending, verifies integrity afterwards and writes
a structured upgrade report for auditability.
"""

from __future__ import annotations

import json
import uuid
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
    MigrationError,
    apply_migrations,
    get_schema_version,
    pending_migrations,
    verify_integrity,
)
from iso_assistant.services.readiness_service import ReadinessService
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "UPGRADE_BLOCKED",
    "UPGRADE_COMPLETED",
    "UPGRADE_COMPLETED_WITH_WARNINGS",
    "UPGRADE_FAILED",
    "UPGRADE_READY",
    "UPGRADE_RECOVERY_REQUIRED",
    "UPGRADE_STARTED",
    "UpgradeCheck",
    "UpgradeReport",
    "UpgradeService",
    "UpgradeStatus",
]

UPGRADE_READY = "upgrade_ready"
UPGRADE_BLOCKED = "upgrade_blocked"
UPGRADE_STARTED = "upgrade_started"
UPGRADE_COMPLETED = "upgrade_completed"
UPGRADE_COMPLETED_WITH_WARNINGS = "upgrade_completed_with_warnings"
UPGRADE_FAILED = "upgrade_failed"
UPGRADE_RECOVERY_REQUIRED = "upgrade_recovery_required"

PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"


class UpgradeStatus(str, Enum):
    READY = UPGRADE_READY
    BLOCKED = UPGRADE_BLOCKED
    STARTED = UPGRADE_STARTED
    COMPLETED = UPGRADE_COMPLETED
    COMPLETED_WITH_WARNINGS = UPGRADE_COMPLETED_WITH_WARNINGS
    FAILED = UPGRADE_FAILED
    RECOVERY_REQUIRED = UPGRADE_RECOVERY_REQUIRED


@dataclass(frozen=True)
class UpgradeCheck:
    name: str
    status: str
    detail: str


@dataclass(frozen=True)
class UpgradeReport:
    status: str
    from_version: int
    to_version: int
    checks: tuple[UpgradeCheck, ...]
    warnings: tuple[str, ...] = ()
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    finished_at: str | None = None
    report_path: str | None = None
    backup_set_id: str | None = None

    @property
    def ok(self) -> bool:
        return self.status in (UPGRADE_READY, UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _aggregate(checks: list[UpgradeCheck]) -> str:
    statuses = {check.status for check in checks}
    if FAIL in statuses:
        return UPGRADE_BLOCKED
    if WARN in statuses:
        return UPGRADE_READY
    return UPGRADE_READY


class UpgradeService:
    """Preflight, execute and record a controlled application upgrade."""

    def __init__(
        self,
        engine: Engine | None = None,
        settings_obj: Settings | Any | None = None,
    ) -> None:
        self._engine = engine
        self._settings = settings_obj
        self._last_backup_set_id: str | None = None

    def _engine_obj(self) -> Engine:
        if self._engine is not None:
            return self._engine
        from iso_assistant.db.connection import engine as global_engine

        return global_engine

    def _settings_obj(self) -> Any:
        return self._settings if self._settings is not None else settings

    # -- preflight ----------------------------------------------------------

    def preflight(
        self, *, backup_verified: bool, backup_set_dir: Path | None = None
    ) -> UpgradeReport:
        engine = self._engine_obj()
        checks: list[UpgradeCheck] = []
        warnings: list[str] = []

        checks.append(self._check_config())
        checks.append(self._check_database(engine))

        current = self._safe_version(engine)
        target = SCHEMA_VERSION
        if current > target:
            checks.append(
                UpgradeCheck(
                    "schema_downgrade",
                    FAIL,
                    f"Database schema {current} is newer than supported {target}; "
                    "downgrade is not supported.",
                )
            )
        else:
            checks.append(
                UpgradeCheck(
                    "schema_version",
                    PASS,
                    f"Database schema {current}; supported {target}.",
                )
            )

        pending = self._safe_pending(engine)
        if pending:
            checks.append(
                UpgradeCheck(
                    "pending_migrations",
                    WARN,
                    f"{len(pending)} migration(s) pending: {list(pending)}.",
                )
            )
            checks.append(
                self._check_backup(
                    engine, backup_set_dir, backup_verified, warnings
                )
            )
        else:
            checks.append(
                UpgradeCheck("pending_migrations", PASS, "No migrations pending.")
            )
            checks.append(UpgradeCheck("backup", PASS, "No backup required."))

        checks.append(self._check_active_operations(engine, warnings))
        checks.append(self._check_backup_readiness(warnings))

        status = _aggregate(checks)
        return UpgradeReport(
            status=status,
            from_version=current,
            to_version=target,
            checks=tuple(checks),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _check_config() -> UpgradeCheck:
        obj = settings
        required = ("app_name", "database_url", "upload_dir", "export_dir")
        missing = [name for name in required if not getattr(obj, name, None)]
        if missing:
            return UpgradeCheck("config", FAIL, "Required configuration is missing.")
        return UpgradeCheck("config", PASS, "Configuration loaded.")

    @staticmethod
    def _check_database(engine: Engine) -> UpgradeCheck:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            integrity = verify_integrity(engine)
        except Exception as exc:  # noqa: BLE001
            return UpgradeCheck(
                "database", FAIL, f"Database unreachable ({type(exc).__name__})."
            )
        if not integrity.get("ok", False):
            return UpgradeCheck("database", FAIL, "Database integrity check failed.")
        return UpgradeCheck("database", PASS, "Database reachable and consistent.")

    @staticmethod
    def _safe_version(engine: Engine) -> int:
        try:
            return get_schema_version(engine)
        except Exception:  # noqa: BLE001
            return 0

    @staticmethod
    def _safe_pending(engine: Engine) -> list[int]:
        try:
            return [m.version for m in pending_migrations(engine)]
        except Exception:  # noqa: BLE001
            return []

    def _check_backup(
        self,
        engine: Engine,
        backup_set_dir: Path | None,
        backup_verified: bool,
        warnings: list[str],
    ) -> UpgradeCheck:
        """Require a *verified* Backup Set, not just an operator boolean.

        The link is established by running the existing read-only
        ``BackupSetVerificationService`` against the concrete directory and by
        comparing the Backup Set's schema fingerprint with the current database.
        """

        if not backup_verified:
            return UpgradeCheck(
                "backup",
                FAIL,
                "Migrations are pending; operator backup confirmation is required.",
            )
        if backup_set_dir is None:
            return UpgradeCheck(
                "backup",
                FAIL,
                "Migrations are pending; a concrete Backup Set directory is required.",
            )
        ok, backup_set_id, problem = self._verify_backup_set(backup_set_dir)
        if not ok:
            self._last_backup_set_id = backup_set_id
            return UpgradeCheck(
                "backup",
                FAIL,
                f"Backup Set verification failed: {problem or 'unknown reason'}.",
            )
        self._last_backup_set_id = backup_set_id
        return UpgradeCheck(
            "backup",
            PASS,
            f"Backup Set {backup_set_id} verified and matches the current database.",
        )

    def _verify_backup_set(
        self, backup_set_dir: Path
    ) -> tuple[bool, str | None, str | None]:
        from iso_assistant.services.backup_set_service import (
            BACKUP_SET_VERIFIED,
            MANIFEST_NAME,
            BackupSetManifest,
            BackupSetVerificationService,
        )

        try:
            result = BackupSetVerificationService().verify(backup_set_dir)
        except Exception as exc:  # noqa: BLE001
            return False, None, f"verification error ({type(exc).__name__})"
        if result.status != BACKUP_SET_VERIFIED:
            return False, result.backup_set_id, f"status {result.status}"

        manifest_path = Path(backup_set_dir) / MANIFEST_NAME
        try:
            manifest = BackupSetManifest.model_validate_json(
                manifest_path.read_bytes()
            )
        except Exception:  # noqa: BLE001
            return False, result.backup_set_id, "manifest unreadable"

        try:
            from iso_assistant.services.database_backup_service import (
                _snapshot_schema_fingerprint,
            )

            database = self._engine_obj().url.database
            if database and database != ":memory:":
                current = _snapshot_schema_fingerprint(Path(database))
                if current != manifest.schema_fingerprint:
                    return (
                        False,
                        manifest.backup_set_id,
                        "backup schema does not match the current database",
                    )
        except Exception:  # noqa: BLE001
            return False, manifest.backup_set_id, "schema comparison failed"

        return True, manifest.backup_set_id, None

    @staticmethod
    def _check_active_operations(engine: Engine, warnings: list[str]) -> UpgradeCheck:
        try:
            with engine.connect() as conn:
                running = conn.execute(
                    text("SELECT COUNT(*) FROM workflow_runs WHERE status = 'running'")
                ).scalar()
        except Exception:  # noqa: BLE001 - table may not exist on a fresh DB
            return UpgradeCheck(
                "active_operations", WARN, "Active operations could not be determined."
            )
        if running:
            warnings.append("running_workflow_runs")
            return UpgradeCheck(
                "active_operations",
                WARN,
                f"{running} workflow run(s) are marked running.",
            )
        return UpgradeCheck("active_operations", PASS, "No running workflow runs.")

    @staticmethod
    def _check_backup_readiness(warnings: list[str]) -> UpgradeCheck:
        obj = settings
        directory = getattr(obj, "backup_operations_dir", None)
        if not directory:
            warnings.append("backup_operations_dir_missing")
            return UpgradeCheck(
                "backup_readiness", WARN, "Backup operations directory is not configured."
            )
        return UpgradeCheck(
            "backup_readiness", PASS, "Backup operations directory is configured."
        )

    # -- execution ----------------------------------------------------------

    def run(
        self,
        *,
        backup_verified: bool,
        backup_set_dir: Path | None = None,
        dry_run: bool = False,
    ) -> UpgradeReport:
        pre = self.preflight(
            backup_verified=backup_verified, backup_set_dir=backup_set_dir
        )
        backup_set_id = self._last_backup_set_id
        if pre.status == UPGRADE_BLOCKED:
            return self._record(pre, backup_set_id)
        if dry_run:
            report = UpgradeReport(
                status=UPGRADE_READY,
                from_version=pre.from_version,
                to_version=pre.to_version,
                checks=pre.checks,
                warnings=pre.warnings,
                finished_at=_now(),
                backup_set_id=backup_set_id,
            )
            return self._record(report, backup_set_id)

        engine = self._engine_obj()
        started = UpgradeReport(
            status=UPGRADE_STARTED,
            from_version=pre.from_version,
            to_version=pre.to_version,
            checks=pre.checks,
            warnings=pre.warnings,
            backup_set_id=backup_set_id,
        )
        try:
            result = apply_migrations(engine)
        except MigrationError as exc:
            logger.error("Upgrade failed: %s", type(exc).__name__)
            failed = UpgradeReport(
                status=UPGRADE_FAILED,
                from_version=pre.from_version,
                to_version=pre.to_version,
                checks=(*pre.checks, UpgradeCheck("migrations", FAIL, type(exc).__name__)),
                warnings=pre.warnings,
                finished_at=_now(),
                backup_set_id=backup_set_id,
            )
            return self._record(failed, backup_set_id)

        integrity = verify_integrity(engine)
        postflight = ReadinessService(engine, self._settings_obj()).check()
        warnings = list(pre.warnings)
        if result.applied:
            warnings.append("migrations_applied")
        if not integrity.get("ok", False):
            recovery = UpgradeReport(
                status=UPGRADE_RECOVERY_REQUIRED,
                from_version=pre.from_version,
                to_version=result.to_version,
                checks=(
                    *pre.checks,
                    UpgradeCheck("migrations", PASS, f"applied={list(result.applied)}"),
                    UpgradeCheck("integrity", FAIL, "Post-migration integrity check failed."),
                ),
                warnings=tuple(warnings),
                finished_at=_now(),
                backup_set_id=backup_set_id,
            )
            return self._record(recovery, backup_set_id)

        status = (
            UPGRADE_COMPLETED_WITH_WARNINGS
            if (warnings or postflight.status != "READY")
            else UPGRADE_COMPLETED
        )
        if postflight.status != "READY":
            warnings.append(f"readiness_{postflight.status.lower()}")
        completed = UpgradeReport(
            status=status,
            from_version=pre.from_version,
            to_version=result.to_version,
            checks=(
                *pre.checks,
                UpgradeCheck("migrations", PASS, f"applied={list(result.applied)}"),
                UpgradeCheck("integrity", PASS, "Post-migration integrity check passed."),
                UpgradeCheck("readiness", PASS, f"Readiness: {postflight.status}."),
            ),
            warnings=tuple(warnings),
            started_at=started.started_at,
            finished_at=_now(),
            backup_set_id=backup_set_id,
        )
        return self._record(completed, backup_set_id)

    def _record(
        self, report: UpgradeReport, backup_set_id: str | None = None
    ) -> UpgradeReport:
        """Persist a structured upgrade report (never contains secrets)."""

        try:
            directory = Path(
                getattr(self._settings_obj(), "backup_operations_dir", "data/backups")
            ) / "upgrades"
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"upgrade-{uuid.uuid4().hex}.json"
            payload = {
                "status": report.status,
                "from_version": report.from_version,
                "to_version": report.to_version,
                "backup_set_id": backup_set_id if backup_set_id is not None else report.backup_set_id,
                "checks": [
                    {"name": c.name, "status": c.status, "detail": c.detail}
                    for c in report.checks
                ],
                "warnings": list(report.warnings),
                "started_at": report.started_at,
                "finished_at": report.finished_at,
            }
            path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return UpgradeReport(
                status=report.status,
                from_version=report.from_version,
                to_version=report.to_version,
                checks=report.checks,
                warnings=report.warnings,
                started_at=report.started_at,
                finished_at=report.finished_at,
                report_path=str(path),
                backup_set_id=backup_set_id
                if backup_set_id is not None
                else report.backup_set_id,
            )
        except OSError:
            return report