"""Export contracts for the Assessment Report Export Engine (TASK 6.2.6).

The export engine renders a *stored* :class:`AssessmentReportSnapshot` into
PDF/DOCX/XLSX. It never re-reads current findings, calls an LLM or recomputes
results. These DTOs describe artifacts and downloads; Pydantic v2 with closed
schemas.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ExportFormat(str, Enum):
    """Supported export formats."""

    PDF = "PDF"
    DOCX = "DOCX"
    XLSX = "XLSX"


_FORMAT_EXTENSION: dict[ExportFormat, str] = {
    ExportFormat.PDF: ".pdf",
    ExportFormat.DOCX: ".docx",
    ExportFormat.XLSX: ".xlsx",
}

_FORMAT_MIME: dict[ExportFormat, str] = {
    ExportFormat.PDF: "application/pdf",
    ExportFormat.DOCX: (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
    ExportFormat.XLSX: (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ),
}


def format_extension(fmt: ExportFormat) -> str:
    return _FORMAT_EXTENSION[fmt]


def format_mime(fmt: ExportFormat) -> str:
    return _FORMAT_MIME[fmt]


class ExportArtifactView(BaseModel):
    """Metadata of a stored export artifact (never a filesystem path)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    export_id: str
    report_id: str
    project_id: str
    report_version: int
    format: str
    filename: str
    size_bytes: int
    mime_type: str
    sha256: str
    snapshot_fingerprint: str
    created_by: str
    created_at: datetime


class ExportDownload(BaseModel):
    """A safe, in-memory download payload for the UI."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    data: bytes = Field(repr=False)


class ExportError(RuntimeError):
    """Base class for export failures (safe messages only)."""


class ExportIntegrityError(ExportError):
    """Raised when the stored snapshot fails integrity validation."""


class ExportNotFoundError(LookupError):
    """Raised when an export or report does not exist in the project."""


class ExportStorageError(ExportError):
    """Raised when an artifact cannot be written or read safely."""


class ExportFormatUnavailableError(ExportError):
    """Raised when the renderer library for a format is unavailable."""


__all__ = [
    "ExportArtifactView",
    "ExportDownload",
    "ExportError",
    "ExportFormat",
    "ExportFormatUnavailableError",
    "ExportIntegrityError",
    "ExportNotFoundError",
    "ExportStorageError",
    "format_extension",
    "format_mime",
]