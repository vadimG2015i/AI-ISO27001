"""Assessment Report Export Service Layer (TASK 6.2.6).

Renders a *stored* :class:`AssessmentReportSnapshot` into PDF/DOCX/XLSX, stores
the artifact safely and records an audit entry. It never re-reads current
findings, calls an LLM or recomputes report content.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import AssessmentReport, AssessmentReportExport
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.reports.contracts import AssessmentReportSnapshot
from iso_assistant.reports.export_contracts import (
    ExportArtifactView,
    ExportDownload,
    ExportFormat,
    ExportFormatUnavailableError,
    ExportIntegrityError,
    ExportNotFoundError,
    ExportStorageError,
    format_extension,
    format_mime,
)
from iso_assistant.reports.export_renderers import render_docx, render_pdf, render_xlsx
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.services.assessment_report_service import (
    AssessmentReportService,
    ReportSnapshotBuilder,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

_RENDERERS = {
    ExportFormat.PDF: render_pdf,
    ExportFormat.DOCX: render_docx,
    ExportFormat.XLSX: render_xlsx,
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class AssessmentReportExportService:
    """Create, list and download report export artifacts."""

    # ------------------------------------------------------------------
    # Integrity
    # ------------------------------------------------------------------

    @staticmethod
    def _load_validated(
        db: Session, project_id: str, report_id: str
    ) -> tuple[AssessmentReport, AssessmentReportSnapshot]:
        row = (
            db.query(AssessmentReport)
            .filter(
                AssessmentReport.id == report_id,
                AssessmentReport.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None:
            raise ExportNotFoundError(
                f"Report '{report_id}' was not found in project '{project_id}'."
            )
        snapshot = AssessmentReportService._parse_snapshot(row)
        recomputed = ReportSnapshotBuilder.fingerprint(snapshot)
        if recomputed != snapshot.content_fingerprint:
            raise ExportIntegrityError(
                "Snapshot fingerprint does not match its content; export refused."
            )
        if row.content_fingerprint != snapshot.content_fingerprint:
            raise ExportIntegrityError(
                "Stored fingerprint does not match the snapshot; export refused."
            )
        return row, snapshot

    # ------------------------------------------------------------------
    # Storage
    # ------------------------------------------------------------------

    @staticmethod
    def _export_dir() -> Path:
        directory = Path(settings.export_dir).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @staticmethod
    def _storage_path(export_id: str, fmt: ExportFormat) -> Path:
        directory = AssessmentReportExportService._export_dir()
        filename = f"{export_id}{format_extension(fmt)}"
        path = (directory / filename).resolve()
        if not path.is_relative_to(directory):
            raise ExportStorageError("Resolved export path escapes the export directory.")
        return path

    @staticmethod
    def _resolve_download_path(raw_path: str) -> Path:
        """Resolve a stored export path and prove it stays inside the export root."""

        directory = AssessmentReportExportService._export_dir()
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = directory / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise ExportStorageError("Export artifact path is invalid.") from exc
        if resolved == directory or not resolved.is_relative_to(directory):
            raise ExportStorageError(
                "Export artifact path escapes the export directory."
            )
        return resolved

    @staticmethod
    def _write_atomic(path: Path, data: bytes) -> str:
        temp = path.with_suffix(path.suffix + ".part")
        try:
            with open(temp, "xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
        except FileExistsError as exc:
            raise ExportStorageError("Export artifact already exists.") from exc
        except OSError as exc:
            temp.unlink(missing_ok=True)
            raise ExportStorageError("Failed to write export artifact.") from exc
        return _sha256(data)

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------

    @staticmethod
    def export_report(
        db: Session,
        user_context: UserContext,
        project_id: str,
        report_id: str,
        fmt: ExportFormat,
    ) -> ExportArtifactView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_permission(Permission.RUN_ANALYSIS)
        trusted.require_project_access(project_id)

        if not isinstance(fmt, ExportFormat):
            raise ExportFormatUnavailableError(f"Unsupported export format: {fmt!r}")

        written_path: Path | None = None
        try:
            row, snapshot = AssessmentReportExportService._load_validated(
                db, project_id, report_id
            )
            renderer = _RENDERERS.get(fmt)
            if renderer is None:
                raise ExportFormatUnavailableError(
                    f"Renderer for {fmt.value} is unavailable."
                )
            data = renderer(snapshot, row.id)
            export_id = str(uuid.uuid4())
            path = AssessmentReportExportService._storage_path(export_id, fmt)
            written_path = path
            digest = AssessmentReportExportService._write_atomic(path, data)

            artifact = AssessmentReportExport(
                id=export_id,
                project_id=project_id,
                report_id=report_id,
                report_version=row.version,
                format=fmt.value,
                filename=path.name,
                storage_path=str(path),
                size_bytes=len(data),
                mime_type=format_mime(fmt),
                sha256=digest,
                snapshot_fingerprint=snapshot.content_fingerprint,
                created_by=trusted.user_id,
            )
            db.add(artifact)
            db.flush()
            AuditLogger.log_action(
                db,
                project_id,
                AuditAction.ASSESSMENT_REPORT_EXPORTED,
                "AssessmentReportExport",
                export_id,
                trusted.user_id,
                new_state={
                    "report_id": report_id,
                    "report_version": row.version,
                    "format": fmt.value,
                    "sha256": digest,
                    "snapshot_fingerprint": snapshot.content_fingerprint,
                },
            )
            db.flush()
            return AssessmentReportExportService._to_view(artifact)
        except Exception as exc:
            if written_path is not None:
                try:
                    written_path.unlink(missing_ok=True)
                except OSError:
                    logger.exception(
                        "Failed to remove orphaned export artifact %s", written_path
                    )
            AssessmentReportExportService._audit_failure(
                db, project_id, report_id, fmt, trusted.user_id, exc
            )
            raise

    @staticmethod
    def re_export(
        db: Session,
        user_context: UserContext,
        project_id: str,
        export_id: str,
    ) -> ExportArtifactView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_permission(Permission.RUN_ANALYSIS)
        trusted.require_project_access(project_id)
        artifact = AssessmentReportExportService._get_export_scoped(
            db, project_id, export_id
        )
        row = (
            db.query(AssessmentReport)
            .filter(
                AssessmentReport.id == artifact.report_id,
                AssessmentReport.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None or row.version != artifact.report_version:
            raise ExportIntegrityError(
                "The source report version is no longer available; export refused."
            )
        return AssessmentReportExportService.export_report(
            db, trusted, project_id, artifact.report_id, ExportFormat(artifact.format)
        )

    @staticmethod
    def list_exports(
        db: Session,
        user_context: UserContext,
        project_id: str,
        report_id: str,
    ) -> list[ExportArtifactView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        AssessmentReportExportService._load_validated(db, project_id, report_id)
        rows = (
            db.query(AssessmentReportExport)
            .filter(
                AssessmentReportExport.project_id == project_id,
                AssessmentReportExport.report_id == report_id,
            )
            .order_by(AssessmentReportExport.created_at.desc())
            .all()
        )
        return [AssessmentReportExportService._to_view(r) for r in rows]

    @staticmethod
    def get_export(
        db: Session,
        user_context: UserContext,
        project_id: str,
        export_id: str,
    ) -> ExportArtifactView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        artifact = AssessmentReportExportService._get_export_scoped(
            db, project_id, export_id
        )
        return AssessmentReportExportService._to_view(artifact)

    @staticmethod
    def get_export_download(
        db: Session,
        user_context: UserContext,
        project_id: str,
        export_id: str,
    ) -> ExportDownload:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        artifact = AssessmentReportExportService._get_export_scoped(
            db, project_id, export_id
        )
        path = AssessmentReportExportService._resolve_download_path(
            str(artifact.storage_path)
        )
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ExportStorageError("Export artifact is not readable.") from exc
        if _sha256(data) != artifact.sha256:
            raise ExportIntegrityError(
                "Export artifact checksum mismatch; download refused."
            )
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSESSMENT_REPORT_EXPORT_DOWNLOADED,
            "AssessmentReportExport",
            export_id,
            trusted.user_id,
            new_state={
                "report_id": artifact.report_id,
                "report_version": artifact.report_version,
                "format": artifact.format,
                "sha256": artifact.sha256,
                "snapshot_fingerprint": artifact.snapshot_fingerprint,
            },
        )
        db.flush()
        return ExportDownload(
            filename=artifact.filename,
            mime_type=artifact.mime_type,
            size_bytes=artifact.size_bytes,
            sha256=artifact.sha256,
            data=data,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_export_scoped(
        db: Session, project_id: str, export_id: str
    ) -> AssessmentReportExport:
        artifact = (
            db.query(AssessmentReportExport)
            .filter(
                AssessmentReportExport.id == export_id,
                AssessmentReportExport.project_id == project_id,
            )
            .one_or_none()
        )
        if artifact is None:
            raise ExportNotFoundError(
                f"Export '{export_id}' was not found in project '{project_id}'."
            )
        return artifact

    @staticmethod
    def _to_view(artifact: AssessmentReportExport) -> ExportArtifactView:
        return ExportArtifactView(
            export_id=artifact.id,
            report_id=artifact.report_id,
            project_id=artifact.project_id,
            report_version=artifact.report_version,
            format=artifact.format,
            filename=artifact.filename,
            size_bytes=artifact.size_bytes,
            mime_type=artifact.mime_type,
            sha256=artifact.sha256,
            snapshot_fingerprint=artifact.snapshot_fingerprint,
            created_by=artifact.created_by,
            created_at=artifact.created_at,
        )

    @staticmethod
    def _audit_failure(
        db: Session,
        project_id: str,
        report_id: str,
        fmt: ExportFormat,
        user_id: str,
        exc: Exception,
    ) -> None:
        try:
            AuditLogger.log_action(
                db,
                project_id,
                AuditAction.ASSESSMENT_REPORT_EXPORT_FAILED,
                "AssessmentReport",
                report_id,
                user_id,
                new_state={
                    "format": getattr(fmt, "value", str(fmt)),
                    "error_type": type(exc).__name__,
                },
            )
            db.flush()
        except Exception:
            logger.exception("Failed to write export failure audit row.")


__all__ = ["AssessmentReportExportService"]