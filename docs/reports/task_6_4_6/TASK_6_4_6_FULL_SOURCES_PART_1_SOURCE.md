# Source appendix: TASK_6_4_6_FULL_SOURCES_PART_1_SOURCE.md


## `src/iso_assistant/db/migrations.py`

````markdown
"""Minimal, versioned, SQLite-safe schema migration mechanism (Milestone 6.4.6).

The project deliberately does not depend on Alembic. This module provides the
smallest reliable mechanism that satisfies the deployment/upgrade contract:

* a ``schema_migrations`` table records every applied migration exactly once;
* migrations are ordered, explicit and idempotent (a completed migration is never
  re-applied);
* each migration runs in its own transaction together with its bookkeeping row,
  so a failure leaves no half-applied migration and no silent drift;
* a database whose recorded version is newer than the code (``downgrade``) is
  rejected with an explicit, actionable error;
* integrity is verified with SQLite ``PRAGMA integrity_check`` and
  ``foreign_key_check`` after migration.

The module never drops tables or columns and never performs destructive data
transformations. Additive, backward-compatible changes belong in the model
metadata; this mechanism versions them.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "MIGRATIONS",
    "SCHEMA_VERSION",
    "IncompatibleSchemaError",
    "Migration",
    "MigrationError",
    "MigrationResult",
    "apply_migrations",
    "ensure_migrations_table",
    "get_applied_migrations",
    "get_schema_version",
    "pending_migrations",
    "verify_integrity",
]

# Bump this constant (and append a Migration) whenever the model changes in a
# way that requires an explicit, versioned migration step.
SCHEMA_VERSION = 1

_MIGRATIONS_TABLE = "schema_migrations"


class MigrationError(RuntimeError):
    """Raised when a migration cannot be applied; the schema is left unchanged."""


class IncompatibleSchemaError(MigrationError):
    """Raised when the database schema is newer than the running code."""


@dataclass(frozen=True)
class Migration:
    """One ordered, named migration step.

    ``func`` receives the active :class:`Connection`; it must not commit or
    close it. The caller wraps ``func`` and the bookkeeping insert in one
    transaction.
    """

    version: int
    name: str
    func: Callable[[Connection], None]


@dataclass(frozen=True)
class MigrationResult:
    """Explicit, structured outcome of a migration run."""

    from_version: int
    to_version: int
    applied: tuple[int, ...]
    skipped: tuple[int, ...]
    pending: tuple[int, ...]
    dry_run: bool
    integrity: dict[str, Any] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        return bool(self.applied)


def _baseline(_conn: Connection) -> None:
    """Version 1 baseline: tables are created from model metadata.

    Kept as an explicit no-op so a fresh database and a pre-versioning database
    both converge on the same recorded version without touching data.
    """

    return


MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="baseline", func=_baseline),
)


def _checksum(migration: Migration) -> str:
    payload = f"{migration.version}:{migration.name}".encode()
    return hashlib.sha256(payload).hexdigest()


def ensure_migrations_table(engine: Engine) -> None:
    """Create the bookkeeping table if it does not exist (idempotent)."""

    with engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE TABLE IF NOT EXISTS {_MIGRATIONS_TABLE} ("
                "version INTEGER PRIMARY KEY, "
                "name TEXT NOT NULL, "
                "applied_at TEXT NOT NULL, "
                "checksum TEXT NOT NULL)"
            )
        )


def get_applied_migrations(engine: Engine) -> dict[int, str]:
    """Return ``{version: applied_at}`` for all recorded migrations."""

    ensure_migrations_table(engine)
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT version, applied_at FROM {_MIGRATIONS_TABLE}")
        ).fetchall()
    return {int(row[0]): str(row[1]) for row in rows}


def get_schema_version(engine: Engine) -> int:
    """Return the highest applied migration version (0 when none)."""

    applied = get_applied_migrations(engine)
    return max(applied) if applied else 0


def pending_migrations(
    engine: Engine, *, target: int | None = None
) -> tuple[Migration, ...]:
    """Return migrations not yet applied, in ascending version order."""

    target = SCHEMA_VERSION if target is None else target
    applied = set(get_applied_migrations(engine))
    return tuple(
        sorted(
            (m for m in MIGRATIONS if m.version not in applied and m.version <= target),
            key=lambda m: m.version,
        )
    )


def verify_integrity(engine: Engine) -> dict[str, Any]:
    """Run read-only SQLite integrity checks.

    Returns a dict with ``integrity_check``, ``foreign_key_check`` and ``ok``.
    Non-SQLite engines are reported as skipped (not failed).
    """

    result: dict[str, Any] = {
        "dialect": engine.dialect.name,
        "integrity_check": [],
        "foreign_key_check": [],
        "ok": True,
    }
    if engine.dialect.name != "sqlite":
        result["integrity_check"] = ["skipped_non_sqlite"]
        result["foreign_key_check"] = ["skipped_non_sqlite"]
        return result
    with engine.connect() as conn:
        result["integrity_check"] = [
            str(row[0]) for row in conn.execute(text("PRAGMA integrity_check")).fetchall()
        ]
        result["foreign_key_check"] = [
            str(tuple(row)) for row in conn.execute(text("PRAGMA foreign_key_check")).fetchall()
        ]
    result["ok"] = result["integrity_check"] in (["ok"], []) and not result["foreign_key_check"]
    return result


def _sorted_migrations(migrations: Sequence[Migration]) -> tuple[Migration, ...]:
    ordered = tuple(sorted(migrations, key=lambda m: m.version))
    versions = [m.version for m in ordered]
    if len(versions) != len(set(versions)):
        raise MigrationError("Duplicate migration versions are not allowed.")
    return ordered


def apply_migrations(
    engine: Engine,
    *,
    target: int | None = None,
    migrations: Sequence[Migration] | None = None,
    dry_run: bool = False,
) -> MigrationResult:
    """Apply all pending migrations up to ``target`` (default ``SCHEMA_VERSION``).

    The operation is idempotent: already-applied versions are skipped. Each
    migration and its bookkeeping row share one transaction. A failure rolls the
    step back and raises :class:`MigrationError` with the explicit result.
    """

    target = SCHEMA_VERSION if target is None else target
    ordered = _sorted_migrations(MIGRATIONS if migrations is None else migrations)

    ensure_migrations_table(engine)
    applied_map = get_applied_migrations(engine)
    current = max(applied_map) if applied_map else 0

    if current > target:
        raise IncompatibleSchemaError(
            f"Database schema version {current} is newer than the supported "
            f"version {target}. Downgrade is not supported; restore a matching "
            "Backup Set or upgrade the application."
        )

    pending = tuple(m for m in ordered if m.version not in applied_map and m.version <= target)
    skipped = tuple(m.version for m in ordered if m.version in applied_map)

    if dry_run or not pending:
        return MigrationResult(
            from_version=current,
            to_version=current,
            applied=(),
            skipped=skipped,
            pending=tuple(m.version for m in pending),
            dry_run=dry_run,
            integrity=verify_integrity(engine),
        )

    applied: list[int] = []
    now = datetime.now(UTC).isoformat()
    for migration in pending:
        try:
            with engine.begin() as conn:
                migration.func(conn)
                conn.execute(
                    text(
                        f"INSERT INTO {_MIGRATIONS_TABLE} "
                        "(version, name, applied_at, checksum) "
                        "VALUES (:version, :name, :applied_at, :checksum)"
                    ),
                    {
                        "version": migration.version,
                        "name": migration.name,
                        "applied_at": now,
                        "checksum": _checksum(migration),
                    },
                )
        except Exception as exc:
            logger.error(
                "Migration %s (%s) failed: %s",
                migration.version,
                migration.name,
                type(exc).__name__,
            )
            raise MigrationError(
                f"Migration {migration.version} ({migration.name}) failed: "
                f"{type(exc).__name__}. The database was not partially changed."
            ) from exc
        applied.append(migration.version)
        logger.info("Applied migration %s (%s)", migration.version, migration.name)

    return MigrationResult(
        from_version=current,
        to_version=max([current, *applied]) if applied else current,
        applied=tuple(applied),
        skipped=skipped,
        pending=(),
        dry_run=False,
        integrity=verify_integrity(engine),
    )
````


## `src/iso_assistant/db/connection.py`

````markdown
﻿"""Database engine setup, session management, and lifecycle handling for SQLite."""

import shutil
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from iso_assistant.config import DatabaseConfigurationError, settings
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)


# Enforce foreign key constraints and WAL journal mode on SQLite connections
@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Enables SQLite foreign key support, WAL mode, and a busy timeout for concurrency."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


# Ensure data directory exists
try:
    db_path = settings.database_url.replace("sqlite:///", "")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},  # Required for Streamlit thread safety
        echo=settings.debug,
    )
except Exception as exc:
    raise DatabaseConfigurationError(
        "Database configuration error. Check DATABASE_URL and local directory permissions."
    ) from exc

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


class DatabaseSchemaError(RuntimeError):
    """Raised when existing database schema is incompatible with current models."""


def _add_missing_columns(eng: Engine, table_name: str, columns: dict[str, str]) -> list[str]:
    """Adds missing SQLite columns for additive, non-destructive schema evolution."""

    inspector = inspect(eng)
    if not inspector.has_table(table_name):
        return []

    existing = {c["name"] for c in inspector.get_columns(table_name)}
    added: list[str] = []
    for column_name, column_def in columns.items():
        if column_name in existing:
            continue
        with eng.begin() as conn:
            conn.execute(text(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {column_def}'))
        added.append(column_name)
    return added


def _ensure_additive_schema_compatibility(eng: Engine) -> None:
    """Applies safe additive column migrations for existing SQLite databases.

    Only nullable/default-safe columns are added. Existing data is preserved and
    historical provenance is not invented (new AI provenance columns remain NULL).
    """

    # Phase 5.3/5.3B: AI provider provenance for GapAssessment (additive, nullable/default-safe).
    gap_assessment_columns = {
        "ai_provider": "VARCHAR(32)",
        "ai_is_mock": "BOOLEAN",
        "ai_generated_at": "DATETIME",
        "ai_generation_status": "VARCHAR(32)",
        "ai_request_id": "VARCHAR(64)",
        "ai_duration_ms": "INTEGER",
        "ai_schema_version": "VARCHAR(64)",
        "ai_model_version": "VARCHAR(128)",
    }
    added = _add_missing_columns(eng, "gap_assessments", gap_assessment_columns)
    if added:
        logger.info(
            "Applied additive database migration for gap_assessments; added columns=%s",
            sorted(added),
        )

    # TASK 6.1.14: workflow recovery/activity columns (additive, nullable/default-safe).
    workflow_run_columns = {
        "owner_id": "VARCHAR(36)",
        "heartbeat_at": "DATETIME",
        "lease_expires_at": "DATETIME",
        "recovery_state": "VARCHAR(32) DEFAULT 'none'",
        "recovery_attempted_at": "DATETIME",
    }
    added = _add_missing_columns(eng, "workflow_runs", workflow_run_columns)
    if added:
        logger.info(
            "Applied additive database migration for workflow_runs; added columns=%s",
            sorted(added),
        )

    # Ensure AI risk draft run audit/provenance table exists without recreating other tables.
    try:
        from iso_assistant.db.models import AIRiskDraftRun

        AIRiskDraftRun.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        # Table creation is best-effort additive compatibility; strict model checks follow.
        logger.exception("Failed to ensure ai_risk_draft_runs table during additive migration.")

    # TASK 6.2.1: semantic analysis run persistence table (additive, checkfirst).
    try:
        from iso_assistant.db.models import SemanticAnalysisRun

        SemanticAnalysisRun.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        logger.exception(
            "Failed to ensure semantic_analysis_runs table during additive migration."
        )

    # TASK 6.2.2: findings & evidence tables (additive, checkfirst).
    try:
        from iso_assistant.db.models import Evidence, Finding

        Finding.__table__.create(bind=eng, checkfirst=True)
        Evidence.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        logger.exception(
            "Failed to ensure findings/evidence tables during additive migration."
        )

    # TASK 6.2.4: evidence source provenance (additive, checkfirst).
    try:
        from iso_assistant.db.models import EvidenceSourceLocation

        EvidenceSourceLocation.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        logger.exception(
            "Failed to ensure evidence_source_locations table during additive migration."
        )

    # TASK 6.2.5: assessment report snapshots (additive, checkfirst).
    try:
        from iso_assistant.db.models import AssessmentReport

        AssessmentReport.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        logger.exception(
            "Failed to ensure assessment_reports table during additive migration."
        )

    # TASK 6.2.6: assessment report export artifacts (additive, checkfirst).
    try:
        from iso_assistant.db.models import AssessmentReportExport

        AssessmentReportExport.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        logger.exception(
            "Failed to ensure assessment_report_exports table during additive migration."
        )

    # TASK 6.3.1: risk assessment & treatment (additive, checkfirst).
    try:
        from iso_assistant.db.models import Risk, RiskReview, RiskTreatment

        Risk.__table__.create(bind=eng, checkfirst=True)
        RiskTreatment.__table__.create(bind=eng, checkfirst=True)
        RiskReview.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        logger.exception("Failed to ensure risk tables during additive migration.")

    # TASK 6.3.2: treatment monitoring, reviews, notifications, escalations.
    try:
        from iso_assistant.db.models import (
            RiskEscalation,
            RiskNotification,
            RiskReviewRecord,
            RiskTreatmentAction,
        )

        RiskTreatmentAction.__table__.create(bind=eng, checkfirst=True)
        RiskReviewRecord.__table__.create(bind=eng, checkfirst=True)
        RiskNotification.__table__.create(bind=eng, checkfirst=True)
        RiskEscalation.__table__.create(bind=eng, checkfirst=True)
    except Exception:
        logger.exception("Failed to ensure risk monitoring tables during additive migration.")


def get_audit_logs_fk_ondelete(eng: Engine) -> str | None:
    """Returns ON DELETE action for audit_logs.project_id FK on SQLite, if present.

    Read-only inspection. Returns normalized action (e.g. RESTRICT/CASCADE/NO ACTION)
    or None when table/FK is unavailable.
    """
    try:
        inspector = inspect(eng)
        if not inspector.has_table("audit_logs"):
            return None
        if eng.dialect.name == "sqlite":
            with eng.connect() as conn:
                rows = conn.execute(text("PRAGMA foreign_key_list('audit_logs')")).fetchall()
            # PRAGMA foreign_key_list columns: id, seq, table, from, to, on_update, on_delete, match
            for row in rows:
                from_col = row[3]
                to_table = row[2]
                if str(from_col) == "project_id" and str(to_table) == "projects":
                    on_delete = row[6]
                    return str(on_delete).upper() if on_delete is not None else None
            return None
        for fk in inspector.get_foreign_keys("audit_logs"):
            constrained = fk.get("constrained_columns") or []
            if "project_id" in constrained and fk.get("referred_table") == "projects":
                opts = fk.get("options") or {}
                on_delete = opts.get("ondelete")
                return str(on_delete).upper() if on_delete else None
    except Exception:  # noqa: BLE001 - diagnostics/inspection must be read-only and resilient
        return None
    return None


def get_database_diagnostics(eng: Engine | None = None) -> dict[str, Any]:
    """Collects read-only SQLite database integrity and schema diagnostics.

    Does not modify data or schema.
    """
    eng = eng or engine
    report: dict[str, Any] = {
        "dialect": eng.dialect.name,
        "database_url": str(eng.url).replace(eng.url.password or "", "***") if eng.url.password else str(eng.url),
        "integrity_check": [],
        "foreign_key_check": [],
        "foreign_keys_enabled": None,
        "journal_mode": None,
        "busy_timeout_ms": None,
        "tables": [],
        "audit_logs_project_fk_ondelete": None,
        "issues": [],
    }
    try:
        inspector = inspect(eng)
        report["tables"] = sorted(inspector.get_table_names())
    except Exception as exc:  # noqa: BLE001 - diagnostics must not raise on partial inspection failures
        report["issues"].append(f"table_inspection_failed:{type(exc).__name__}")

    try:
        with eng.connect() as conn:
            if eng.dialect.name == "sqlite":
                report["foreign_keys_enabled"] = conn.execute(text("PRAGMA foreign_keys")).scalar()
                report["journal_mode"] = conn.execute(text("PRAGMA journal_mode")).scalar()
                report["busy_timeout_ms"] = conn.execute(text("PRAGMA busy_timeout")).scalar()
                report["integrity_check"] = [str(r[0]) for r in conn.execute(text("PRAGMA integrity_check")).fetchall()]
                report["foreign_key_check"] = [str(tuple(r)) for r in conn.execute(text("PRAGMA foreign_key_check")).fetchall()]
            else:
                report["integrity_check"] = ["skipped_non_sqlite"]
                report["foreign_key_check"] = ["skipped_non_sqlite"]
    except Exception as exc:  # noqa: BLE001 - diagnostics must not raise on partial inspection failures
        report["issues"].append(f"pragma_check_failed:{type(exc).__name__}")

    report["audit_logs_project_fk_ondelete"] = get_audit_logs_fk_ondelete(eng)
    if report["audit_logs_project_fk_ondelete"] and str(report["audit_logs_project_fk_ondelete"]).upper() == "CASCADE":
        report["issues"].append(
            "audit_logs.project_id uses ON DELETE CASCADE; audit history durability is not guaranteed by schema"
        )
    if report["integrity_check"] and report["integrity_check"] not in (["ok"], ["skipped_non_sqlite"]):
        report["issues"].append("sqlite_integrity_check_failed")
    if report["foreign_key_check"] and report["foreign_key_check"] != ["skipped_non_sqlite"]:
        report["issues"].append("sqlite_foreign_key_check_violations")
    return report


def _resolve_sqlite_db_path(eng: Engine | None = None) -> Path | None:
    eng = eng or engine
    if eng.dialect.name != "sqlite":
        return None
    db = eng.url.database
    if not db or db == ":memory:":
        return None
    return Path(db).expanduser()


def backup_sqlite_database(destination: str | Path, eng: Engine | None = None, *, overwrite: bool = False) -> Path:
    """Creates a safe SQLite backup copy using sqlite3 backup API.

    Read-only with respect to source data. For file-backed SQLite databases this
    uses the online backup API which is WAL-aware. Destination must not be the
    source path. In-memory databases are not supported.
    """
    eng = eng or engine
    src_path = _resolve_sqlite_db_path(eng)
    if src_path is None:
        raise ValueError("SQLite file backup is only supported for file-backed sqlite databases.")
    src_resolved = src_path.resolve()
    dest_path = Path(destination).expanduser().resolve()
    if dest_path == src_resolved:
        raise ValueError("Backup destination must differ from source database path.")
    if dest_path.exists() and not overwrite:
        raise FileExistsError(f"Backup destination already exists: {dest_path}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    # Prefer sqlite3 online backup API for consistency (WAL-aware).
    src_conn = sqlite3.connect(f"file:{src_resolved}?mode=ro", uri=True, timeout=30)
    try:
        dst_conn = sqlite3.connect(str(dest_path), timeout=30)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()
    return dest_path


def restore_sqlite_database_backup(backup_path: str | Path, destination: str | Path, *, overwrite: bool = False) -> Path:
    """Restores a SQLite backup copy to a destination path.

    This is a file copy helper for controlled recovery workflows. It does not run
    against a live production database unless the operator explicitly targets it.
    Callers should stop application processes before restoring over an active DB.
    """
    src = Path(backup_path).expanduser().resolve()
    dest = Path(destination).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Backup file not found: {src}")
    if src == dest:
        raise ValueError("Backup and restore paths must differ.")
    if dest.exists() and not overwrite:
        raise FileExistsError(f"Restore destination already exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # WAL/SHM sidecars from destination may be stale after restore.
    for sidecar in (Path(str(dest) + "-wal"), Path(str(dest) + "-shm")):
        if sidecar.exists():
            sidecar.unlink()
    shutil.copy2(src, dest)
    return dest



def _check_schema_compatibility(eng: Engine) -> None:
    """Verifies that an existing database matches the current model definitions.

    For known additive migrations (e.g. new nullable AI provenance columns), missing
    columns are added in-place without data loss. If an unsupported/outdated schema
    is detected (e.g. missing required Document columns), raises DatabaseSchemaError
    instructing the operator to perform a managed migration/recreate flow.
    """

    # Apply safe additive migrations before strict compatibility checks.
    _ensure_additive_schema_compatibility(eng)

    from iso_assistant.db.models import Document, GapAssessment

    inspector = inspect(eng)

    # Strict check for documents table (Phase 1 contract).
    if inspector.has_table(Document.__tablename__):
        existing_cols = {c["name"] for c in inspector.get_columns(Document.__tablename__)}
        model_cols = {c.name for c in Document.__table__.columns}
        missing_cols = model_cols - existing_cols
        if missing_cols:
            error_msg = (
                f"Database schema compatibility error: Table '{Document.__tablename__}' "
                f"is missing expected column(s): {sorted(missing_cols)}. "
                f"Automatic migrations are disabled for this stage. "
                f"Please recreate your local SQLite database manually "
                f"(e.g. back up the configured SQLite database file and recreate it)."
            )
            logger.error(error_msg)
            raise DatabaseSchemaError(error_msg)

    # GapAssessment must now match model after additive migration.
    if inspector.has_table(GapAssessment.__tablename__):
        existing_cols = {c["name"] for c in inspector.get_columns(GapAssessment.__tablename__)}
        model_cols = {c.name for c in GapAssessment.__table__.columns}
        missing_cols = model_cols - existing_cols
        if missing_cols:
            error_msg = (
                f"Database schema compatibility error: Table '{GapAssessment.__tablename__}' "
                f"is missing expected column(s): {sorted(missing_cols)}. "
                "Additive migration could not be applied safely."
            )
            logger.error(error_msg)
            raise DatabaseSchemaError(error_msg)

    # Audit durability diagnostics (read-only): legacy DBs may retain unsafe
    # ON DELETE CASCADE for audit_logs.project_id. No destructive auto-repair.
    audit_fk = get_audit_logs_fk_ondelete(eng)
    if audit_fk and str(audit_fk).upper() == "CASCADE":
        logger.warning(
            "Database audit durability risk: audit_logs.project_id foreign key uses ON DELETE CASCADE. "
            "Audit history may be lost on project deletion in legacy schemas. "
            "Run database diagnostics and perform a managed, non-destructive migration/backup."
        )


def init_db() -> None:
    """Initializes SQLite schema by creating all registered declarative tables.

    Safe for repeated invocations on databases with matching/current schema.
    Raises DatabaseSchemaError if an existing database has an outdated schema.
    """

    # Import all models to ensure registration on metadata
    from iso_assistant.db import models  # noqa: F401
    from iso_assistant.db.migrations import apply_migrations

    Base.metadata.create_all(bind=engine)
    # Record/apply versioned migrations (idempotent; never re-applies a
    # completed step and blocks a newer-than-code schema).
    apply_migrations(engine)
    _check_schema_compatibility(engine)


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Provides a transactional database session scope."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

````


## `src/iso_assistant/services/readiness_service.py`

````markdown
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
````


## `src/iso_assistant/services/upgrade_service.py`

````markdown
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

    def _engine_obj(self) -> Engine:
        if self._engine is not None:
            return self._engine
        from iso_assistant.db.connection import engine as global_engine

        return global_engine

    def _settings_obj(self) -> Any:
        return self._settings if self._settings is not None else settings

    # -- preflight ----------------------------------------------------------

    def preflight(self, *, backup_verified: bool) -> UpgradeReport:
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
            if not backup_verified:
                checks.append(
                    UpgradeCheck(
                        "backup",
                        FAIL,
                        "Migrations are pending but no verified backup was supplied.",
                    )
                )
            else:
                checks.append(
                    UpgradeCheck("backup", PASS, "A verified backup was supplied.")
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

    def run(self, *, backup_verified: bool, dry_run: bool = False) -> UpgradeReport:
        pre = self.preflight(backup_verified=backup_verified)
        if pre.status == UPGRADE_BLOCKED:
            return self._record(pre)
        if dry_run:
            report = UpgradeReport(
                status=UPGRADE_READY,
                from_version=pre.from_version,
                to_version=pre.to_version,
                checks=pre.checks,
                warnings=pre.warnings,
                finished_at=_now(),
            )
            return self._record(report)

        engine = self._engine_obj()
        started = UpgradeReport(
            status=UPGRADE_STARTED,
            from_version=pre.from_version,
            to_version=pre.to_version,
            checks=pre.checks,
            warnings=pre.warnings,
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
            )
            return self._record(failed)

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
            )
            return self._record(recovery)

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
        )
        return self._record(completed)

    def _record(self, report: UpgradeReport) -> UpgradeReport:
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
            )
        except OSError:
            return report
````


## `src/iso_assistant/cli.py`

````markdown
"""Command-line administration for the local ISO 27001 assistant.

Only local-filesystem operator commands are exposed here. Passwords and session
tokens are never accepted as command-line arguments or environment variables.
Passwords are read with ``getpass`` so terminal echo is disabled.

Administrative commands authenticate through ``AuthenticationService`` to obtain a
trusted, DB-derived ``UserContext``. Temporary administrative sessions are
revoked after the command completes; the ``change-password`` command preserves
its verified session because the service revokes all other sessions.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant import backup_cli
from iso_assistant.config import DatabaseConfigurationError

try:
    from iso_assistant.db.connection import (
        DatabaseSchemaError,
        SessionLocal,
        engine,
        init_db,
    )
except DatabaseConfigurationError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    raise SystemExit(1) from exc

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.security.authentication import (
    AuthenticationError,
    AuthenticationService,
    InvalidSessionError,
)
from iso_assistant.security.bootstrap import (
    BootstrapError,
    BootstrapService,
    validate_password_confirmation,
)
from iso_assistant.security.password_hasher import PasswordPolicyError
from iso_assistant.security.user_management import (
    UserManagementAuthorizationError,
    UserManagementConflictError,
    UserManagementError,
    UserManagementInputError,
    UserManagementNotFoundError,
    UserManagementService,
)


class CLIError(Exception):
    """Safe CLI-facing failure with an exit code."""


class CLIInputError(CLIError):
    """Raised for invalid or incomplete operator input."""


class CLIAuthorizationError(CLIError):
    """Raised when interactive authentication or authorization fails."""


def _print_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)


def _prompt_required(label: str) -> str:
    value = input(label).strip()
    if not value:
        raise CLIInputError(f"{label.rstrip(': ')} is required.")
    return value


def _prompt_optional(label: str) -> str | None:
    value = input(label).strip()
    return value or None


def _prompt_password(label: str) -> str:
    value = getpass.getpass(label)
    if not value:
        raise CLIInputError(f"{label.rstrip(': ')} is required.")
    return value


def _prompt_password_with_confirmation(label: str = "Password: ") -> str:
    password = _prompt_password(label)
    confirmation = _prompt_password("Confirm password: ")
    try:
        validate_password_confirmation(password, confirmation)
    except BootstrapError as exc:
        raise CLIInputError(str(exc)) from exc
    return password


def _prompt_yes_no(label: str) -> bool:
    answer = input(f"{label} [y/N]: ").strip().lower()
    return answer in {"y", "yes"}


def _prompt_credentials() -> tuple[str, str, str]:
    """Prompts for bootstrap username and password twice, without echoing the password."""

    username = input("Administrator username: ")
    password = getpass.getpass("Administrator password: ")
    confirmation = getpass.getpass("Confirm password: ")
    return username, password, confirmation


def _prompt_bootstrap_credentials() -> tuple[str, str, str]:
    """Compatibility alias for bootstrap credential prompting."""

    return _prompt_credentials()


def _prompt_admin_auth() -> tuple[str, str]:
    print("Administrator authentication required.")
    username = _prompt_required("Username: ")
    password = _prompt_password("Password: ")
    return username, password


def _prompt_user_auth() -> tuple[str, str]:
    print("Authentication required.")
    username = _prompt_required("Username: ")
    password = _prompt_password("Password: ")
    return username, password


def _open_session() -> Session:
    init_db()
    return SessionLocal()


def _with_temp_admin_session(
    operation: Callable[[Session, UserContext], int],
) -> int:
    """Authenticates an administrator and revokes the temporary CLI session."""

    username, password = _prompt_admin_auth()
    token: str | None = None
    db = _open_session()
    try:
        auth = AuthenticationService(db)
        try:
            token = auth.authenticate(username, password)
        except AuthenticationError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        try:
            context = auth.validate_session(token)
        except InvalidSessionError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        if context.role != UserRole.ADMINISTRATOR:
            raise CLIAuthorizationError(
                "Administrator role is required for this operation."
            )

        return operation(db, context)
    finally:
        try:
            if token is not None:
                AuthenticationService(db).logout(token)
        except Exception:  # noqa: BLE001
            db.rollback()
        db.close()


def _bootstrap_admin(_args: argparse.Namespace) -> int:
    """Runs the interactive first-administrator bootstrap command."""

    try:
        username, password, confirmation = _prompt_credentials()
        validate_password_confirmation(password, confirmation)

        init_db()
        db = SessionLocal()
        try:
            user = BootstrapService(db).bootstrap_admin(username, password)
            created_username = user.username
        finally:
            db.close()

        print(f"Administrator '{created_username}' created.")
        print("The password must be changed on first login.")
        return 0
    except (BootstrapError, PasswordPolicyError, DatabaseSchemaError) as exc:
        _print_error(str(exc))
        return 1
    except SQLAlchemyError:
        _print_error("Bootstrap failed due to a database error.")
        return 1
    except KeyboardInterrupt:
        print("Bootstrap cancelled.", file=sys.stderr)
        return 130


def _create_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        username = _prompt_required("New username: ")
        display_name = _prompt_required("Display name: ")
        email = _prompt_optional("Email (optional): ")
        role = _prompt_required("Global role: ")
        password = _prompt_password_with_confirmation("New user password: ")

        project_ids = list(args.project_id or [])
        user = UserManagementService(db).create_user(
            context,
            username=username,
            display_name=display_name,
            email=email,
            global_role=role,
            password=password,
            project_ids=project_ids,
        )
        print(f"User '{user.username}' created.")
        return 0

    return _with_temp_admin_session(operation)


def _list_users(_args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        users = UserManagementService(db).list_users(context)
        if not users:
            print("No users found.")
            return 0
        print("username\tdisplay_name\tglobal_role\tis_active\tmust_change_password")
        for user in users:
            print(
                f"{user['username']}\t{user['display_name']}\t{user['global_role']}\t"
                f"{str(user['is_active']).lower()}\t{str(user['must_change_password']).lower()}"
            )
        return 0

    return _with_temp_admin_session(operation)


def _show_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        details = UserManagementService(db).get_user(context, args.username)
        for key in (
            "username",
            "display_name",
            "email",
            "global_role",
            "is_active",
            "must_change_password",
            "created_at",
            "updated_at",
            "deactivated_at",
            "last_login_at",
        ):
            print(f"{key}: {details.get(key)}")

        memberships = details.get("memberships", [])
        if not memberships:
            print("memberships: none")
            return 0

        print("memberships:")
        print("project_id\tproject_name\tstatus\tcreated_at\tupdated_at")
        for membership in memberships:
            print(
                f"{membership['project_id']}\t{membership.get('project_name')}\t"
                f"{membership['status']}\t{membership.get('created_at')}\t"
                f"{membership.get('updated_at')}"
            )
        return 0

    return _with_temp_admin_session(operation)


def _deactivate_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        if not _prompt_yes_no(f"Deactivate user '{args.username}'?"):
            raise CLIInputError("Operation cancelled.")
        user = UserManagementService(db).deactivate_user(context, args.username)
        print(f"User '{user.username}' deactivated.")
        return 0

    return _with_temp_admin_session(operation)


def _activate_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        user = UserManagementService(db).activate_user(context, args.username)
        print(f"User '{user.username}' activated.")
        return 0

    return _with_temp_admin_session(operation)


def _change_password(_args: argparse.Namespace) -> int:
    username, login_password = _prompt_user_auth()
    token: str | None = None
    keep_session = False
    db = _open_session()
    try:
        auth = AuthenticationService(db)
        try:
            token = auth.authenticate(username, login_password)
        except AuthenticationError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        try:
            context = auth.validate_session(token)
        except InvalidSessionError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        current_password = _prompt_password("Current password: ")
        new_password = _prompt_password("New password: ")
        confirmation = _prompt_password("Confirm new password: ")
        try:
            validate_password_confirmation(new_password, confirmation)
        except BootstrapError as exc:
            raise CLIInputError(str(exc)) from exc

        UserManagementService(db).change_own_password(
            context,
            current_password,
            new_password,
            session_token=token,
        )
        keep_session = True
        print("Password changed.")
        return 0
    finally:
        try:
            if token is not None and not keep_session:
                AuthenticationService(db).logout(token)
        except Exception:  # noqa: BLE001
            db.rollback()
        db.close()


def _reset_user_password(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        temporary_password = _prompt_password_with_confirmation("Temporary password: ")
        user = UserManagementService(db).admin_reset_password(
            context,
            args.username,
            temporary_password,
        )
        print(f"Password reset for '{user.username}'.")
        return 0

    return _with_temp_admin_session(operation)


def _grant_project(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        membership = UserManagementService(db).grant_project_membership(
            context, args.username, args.project_id
        )
        if membership is None:
            print("Membership already active.")
            return 0
        print(f"Granted project access to '{args.username}'.")
        return 0

    return _with_temp_admin_session(operation)


def _revoke_project(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        membership = UserManagementService(db).revoke_project_membership(
            context, args.username, args.project_id
        )
        if membership is None:
            print("Membership already revoked.")
            return 0
        print(f"Revoked project access from '{args.username}'.")
        return 0

    return _with_temp_admin_session(operation)


def _list_memberships(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        memberships = UserManagementService(db).list_user_memberships(
            context, args.username
        )
        if not memberships:
            print("No memberships found.")
            return 0
        print("project_id\tproject_name\tstatus\tcreated_at\tupdated_at")
        for membership in memberships:
            print(
                f"{membership['project_id']}\t{membership.get('project_name')}\t"
                f"{membership['status']}\t{membership.get('created_at')}\t"
                f"{membership.get('updated_at')}"
            )
        return 0

    return _with_temp_admin_session(operation)


def _diagnostics(args: argparse.Namespace) -> int:
    """Run read-only operational diagnostics without changing application state."""

    from iso_assistant.services.diagnostics_service import (
        FAIL,
        OperationalDiagnosticsService,
    )

    report = OperationalDiagnosticsService(engine=engine).collect(
        check_ai_connectivity=bool(args.check_ai_connectivity)
    )
    print("Operational diagnostics")
    for check in report.checks:
        duration = f" ({check.duration_ms} ms)" if check.duration_ms is not None else ""
        print(f"[{check.status}] {check.check_id}: {check.summary}{duration}")
        for key, value in check.details.items():
            lowered = key.lower()
            if any(
                marker in lowered
                for marker in (
                    "secret",
                    "token",
                    "password",
                    "api_key",
                    "dsn",
                    "prompt",
                    "content",
                )
            ):
                value = "***"
            print(f"  {key}: {value}")
    print(f"Overall: {report.overall_status}")
    return 1 if report.overall_status == FAIL else 0


def _backup_create(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.create_backup(db, context, args)
    )


def _backup_verify(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.verify_backup(db, context, args)
    )


def _restore_stage(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.stage_restore(db, context, args)
    )


def _restore_activate(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.activate_restore(db, context, args)
    )


def _restore_inspect(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.inspect_restore(db, context, args)
    )


def _readiness(_args: argparse.Namespace) -> int:
    """Run read-only startup readiness checks (local administrative context)."""

    from iso_assistant.services.readiness_service import (
        READY,
        READY_WITH_WARNINGS,
        ReadinessService,
    )

    report = ReadinessService(engine=engine).check()
    print("Startup readiness")
    for check in report.checks:
        print(f"[{check.status}] {check.name}: {check.detail}")
    print(f"Overall: {report.status}")
    return 0 if report.status in (READY, READY_WITH_WARNINGS) else 2


def _migrate(args: argparse.Namespace) -> int:
    """Apply (or preview) versioned database migrations."""

    from iso_assistant.db.migrations import (
        IncompatibleSchemaError,
        MigrationError,
        apply_migrations,
    )

    try:
        result = apply_migrations(engine, dry_run=bool(args.dry_run))
    except IncompatibleSchemaError as exc:
        _print_error(str(exc))
        return 2
    except MigrationError as exc:
        _print_error(str(exc))
        return 1

    mode = "dry-run" if result.dry_run else "applied"
    print(
        f"Migrations ({mode}): from={result.from_version} to={result.to_version} "
        f"applied={list(result.applied)} pending={list(result.pending)}"
    )
    if not result.integrity.get("ok", True):
        _print_error("Post-migration integrity check failed.")
        return 1
    return 0


def _upgrade(args: argparse.Namespace) -> int:
    """Run the controlled upgrade procedure (local administrative context)."""

    from iso_assistant.services.upgrade_service import (
        UPGRADE_COMPLETED,
        UPGRADE_COMPLETED_WITH_WARNINGS,
        UPGRADE_READY,
        UpgradeService,
    )

    if args.backup_set:
        candidate = Path(args.backup_set).expanduser()
        if not candidate.is_dir():
            raise CLIInputError(f"Backup set directory not found: {candidate}")

    report = UpgradeService(engine=engine).run(
        backup_verified=bool(args.backup_verified),
        dry_run=bool(args.dry_run),
    )
    print(f"Upgrade status: {report.status}")
    print(f"Schema: {report.from_version} -> {report.to_version}")
    for check in report.checks:
        print(f"[{check.status}] {check.name}: {check.detail}")
    if report.report_path:
        print(f"Report: {report.report_path}")
    if report.status in (UPGRADE_READY, UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS):
        return 0
    return 2


def build_parser() -> argparse.ArgumentParser:
    """Builds the CLI parser with the local administration subcommands."""

    parser = argparse.ArgumentParser(
        prog="iso-assistant",
        description="Local administration commands for the ISO 27001 assistant.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    bootstrap = subparsers.add_parser(
        "bootstrap-admin",
        help="Create the first local administrator interactively.",
    )
    bootstrap.set_defaults(func=_bootstrap_admin)

    create_user = subparsers.add_parser(
        "create-user",
        help="Create a local user interactively as an administrator.",
    )
    create_user.add_argument(
        "--project-id",
        action="append",
        dest="project_id",
        help="Project ID to grant as initial ACTIVE membership (repeatable).",
    )
    create_user.set_defaults(func=_create_user)

    list_users = subparsers.add_parser("list-users", help="List local users.")
    list_users.set_defaults(func=_list_users)

    show_user = subparsers.add_parser(
        "show-user", help="Show safe account and membership information for a user."
    )
    show_user.add_argument("--username", required=True, help="Target username.")
    show_user.set_defaults(func=_show_user)

    deactivate = subparsers.add_parser(
        "deactivate-user", help="Deactivate a local user."
    )
    deactivate.add_argument("--username", required=True, help="Target username.")
    deactivate.set_defaults(func=_deactivate_user)

    activate = subparsers.add_parser("activate-user", help="Activate a local user.")
    activate.add_argument("--username", required=True, help="Target username.")
    activate.set_defaults(func=_activate_user)

    change_password = subparsers.add_parser(
        "change-password", help="Change your own password interactively."
    )
    change_password.set_defaults(func=_change_password)

    reset_password = subparsers.add_parser(
        "reset-user-password",
        help="Set a temporary password for another user as an administrator.",
    )
    reset_password.add_argument("--username", required=True, help="Target username.")
    reset_password.set_defaults(func=_reset_user_password)

    grant_project = subparsers.add_parser(
        "grant-project", help="Grant ACTIVE project membership to a user."
    )
    grant_project.add_argument("--username", required=True, help="Target username.")
    grant_project.add_argument("--project-id", required=True, help="Target project ID.")
    grant_project.set_defaults(func=_grant_project)

    revoke_project = subparsers.add_parser(
        "revoke-project", help="Revoke project membership from a user."
    )
    revoke_project.add_argument("--username", required=True, help="Target username.")
    revoke_project.add_argument(
        "--project-id", required=True, help="Target project ID."
    )
    revoke_project.set_defaults(func=_revoke_project)

    list_memberships = subparsers.add_parser(
        "list-memberships", help="List memberships for a user."
    )
    list_memberships.add_argument("--username", required=True, help="Target username.")
    list_memberships.set_defaults(func=_list_memberships)

    diagnostics = subparsers.add_parser(
        "diagnostics",
        help="Run read-only operational diagnostics.",
    )
    diagnostics.add_argument(
        "--check-ai-connectivity",
        action="store_true",
        help="Explicitly probe the configured Ollama server.",
    )
    diagnostics.set_defaults(func=_diagnostics)

    backup = subparsers.add_parser("backup", help="Create and verify Backup Sets.")
    backup_sub = backup.add_subparsers(dest="backup_command", required=True)

    backup_create = backup_sub.add_parser(
        "create", help="Create a verified Backup Set in an explicit directory."
    )
    backup_create.add_argument(
        "--destination", required=True, help="Backup Set directory."
    )
    backup_create.add_argument("--upload-dir", help="Upload directory override.")
    backup_create.add_argument("--export-dir", help="Export directory override.")
    backup_create.add_argument(
        "--offline-confirmed",
        action="store_true",
        help="Confirm the application is offline/quiescent for the snapshot.",
    )
    backup_create.set_defaults(func=_backup_create)

    backup_verify = backup_sub.add_parser(
        "verify", help="Verify a Backup Set and print a safe summary."
    )
    backup_verify.add_argument(
        "--backup-set", required=True, help="Backup Set directory."
    )
    backup_verify.set_defaults(func=_backup_verify)

    restore = subparsers.add_parser(
        "restore", help="Stage, activate, and inspect restores."
    )
    restore_sub = restore.add_subparsers(dest="restore_command", required=True)

    restore_stage = restore_sub.add_parser(
        "stage", help="Run preflight and stage a restore candidate."
    )
    restore_stage.add_argument("--backup-set", required=True, help="Source Backup Set.")
    restore_stage.add_argument(
        "--database-target", required=True, help="Live database path."
    )
    restore_stage.add_argument(
        "--upload-target", required=True, help="Live upload directory."
    )
    restore_stage.add_argument(
        "--export-target", required=True, help="Live export directory."
    )
    restore_stage.add_argument(
        "--staging-parent", required=True, help="Staging parent directory."
    )
    restore_stage.add_argument(
        "--operator-confirmed",
        action="store_true",
        help="Confirm the operator has reviewed the restore intent.",
    )
    restore_stage.set_defaults(func=_restore_stage)

    restore_activate = restore_sub.add_parser(
        "activate", help="Activate a verified staged restore (destructive)."
    )
    restore_activate.add_argument(
        "--backup-set", required=True, help="Source Backup Set."
    )
    restore_activate.add_argument(
        "--backup-set-id", required=True, help="Backup Set ID."
    )
    restore_activate.add_argument(
        "--staged-restore-path", required=True, help="Staged candidate."
    )
    restore_activate.add_argument(
        "--database-target", required=True, help="Live database path."
    )
    restore_activate.add_argument(
        "--upload-target", required=True, help="Live upload directory."
    )
    restore_activate.add_argument(
        "--export-target", required=True, help="Live export directory."
    )
    restore_activate.add_argument(
        "--staging-parent", required=True, help="Staging parent directory."
    )
    restore_activate.add_argument(
        "--safety-backup-parent", required=True, help="Safety Backup Set parent."
    )
    restore_activate.add_argument(
        "--journal-path", required=True, help="Recovery journal path."
    )
    restore_activate.add_argument(
        "--correlation-id", help="Correlation ID for tracing."
    )
    restore_activate.add_argument(
        "--maintenance-confirmed",
        action="store_true",
        help="Confirm maintenance/offline quiescence.",
    )
    restore_activate.add_argument(
        "--confirmation",
        required=True,
        help="Typed confirmation, exactly: RESTORE <backup-set-id>.",
    )
    restore_activate.set_defaults(func=_restore_activate)

    restore_inspect = restore_sub.add_parser(
        "inspect", help="Read-only analysis of a recovery journal."
    )
    restore_inspect.add_argument(
        "--journal-path", required=True, help="Recovery journal path."
    )
    restore_inspect.add_argument("--operation-id", required=True, help="Operation ID.")
    restore_inspect.add_argument(
        "--backup-set-id", required=True, help="Backup Set ID."
    )
    restore_inspect.add_argument(
        "--staging-parent", required=True, help="Staging parent directory."
    )
    restore_inspect.add_argument(
        "--safety-backup-parent", required=True, help="Safety Backup Set parent."
    )
    restore_inspect.set_defaults(func=_restore_inspect)

    readiness = subparsers.add_parser(
        "readiness",
        help="Run read-only startup readiness checks.",
    )
    readiness.set_defaults(func=_readiness)

    migrate = subparsers.add_parser(
        "migrate",
        help="Apply or preview versioned database migrations.",
    )
    migrate.add_argument(
        "--dry-run",
        action="store_true",
        help="Report pending migrations without applying them.",
    )
    migrate.set_defaults(func=_migrate)

    upgrade = subparsers.add_parser(
        "upgrade",
        help="Run the controlled upgrade procedure.",
    )
    upgrade.add_argument(
        "--backup-set",
        help="Verified Backup Set directory (validated to exist).",
    )
    upgrade.add_argument(
        "--backup-verified",
        action="store_true",
        help="Confirm a verified backup exists (required when migrations are pending).",
    )
    upgrade.add_argument(
        "--dry-run",
        action="store_true",
        help="Run preflight only; do not apply migrations.",
    )
    upgrade.set_defaults(func=_upgrade)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("Operation cancelled.", file=sys.stderr)
        return 130
    except CLIInputError as exc:
        _print_error(str(exc))
        return 1
    except CLIAuthorizationError as exc:
        _print_error(str(exc))
        return 1
    except backup_cli.BackupCLIError as exc:
        _print_error(str(exc))
        return exc.exit_code
    except PasswordPolicyError as exc:
        _print_error(str(exc))
        return 1
    except UserManagementAuthorizationError as exc:
        _print_error(str(exc))
        return 1
    except (
        UserManagementConflictError,
        UserManagementInputError,
        UserManagementNotFoundError,
        UserManagementError,
    ) as exc:
        _print_error(str(exc))
        return 1
    except DatabaseSchemaError as exc:
        _print_error(str(exc))
        return 1
    except SQLAlchemyError:
        _print_error("Operation failed due to a database error.")
        return 1
    except Exception:  # noqa: BLE001
        _print_error("Operation failed.")
        return 1

````
