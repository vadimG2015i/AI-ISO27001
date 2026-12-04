"""Path-containment tests for export downloads (Milestone 6.4.5)."""

from __future__ import annotations

import pytest

from iso_assistant.config import settings
from iso_assistant.reports.export_contracts import ExportStorageError
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)


def test_download_path_inside_root_is_resolved(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")

    resolved = AssessmentReportExportService._resolve_download_path("artifact.pdf")

    assert resolved == (tmp_path / "exports" / "artifact.pdf").resolve()


def test_download_path_escape_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")
    outside = tmp_path / "outside.pdf"

    with pytest.raises(ExportStorageError):
        AssessmentReportExportService._resolve_download_path(str(outside))


def test_download_path_traversal_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")

    with pytest.raises(ExportStorageError):
        AssessmentReportExportService._resolve_download_path("../outside.pdf")