"""Database engine setup, session management, and lifecycle handling for SQLite."""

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
