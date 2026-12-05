"""Integration tests for immutable snapshot provenance (Task 7.2.2)."""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
)
from iso_assistant.reports.contracts import (
    ReportEvidenceType,
    ReportSourceIntegrity,
)
from iso_assistant.reports.export_contracts import ExportFormat
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import (
    LEGACY_SNAPSHOT_VERSION,
    SNAPSHOT_VERSION,
    AssessmentReportService,
    ReportSnapshotBuilder,
)
from iso_assistant.services.passage_evidence_service import PassageEvidenceService

PROJECT_ID = "66666666-6666-6666-6666-666666666666"
TEXT = "Authentication is required for all remote access."


def _document(db) -> Document:
    document = Document(
        project_id=PROJECT_ID,
        filename="access.txt",
        file_type="TXT",
        file_extension=".txt",
        file_hash=uuid.uuid4().hex,
        file_size_bytes=len(TEXT.encode("utf-8")),
        extraction_status="SUCCESS",
        raw_text=TEXT,
    )
    db.add(document)
    db.flush()
    return document


def _passage(db, document: Document) -> DocumentPassage:
    passage = DocumentPassage(
        project_id=PROJECT_ID,
        document_id=document.id,
        section_key="sec-1",
        passage_key="pass-1",
        text=TEXT,
        order_index=0,
        start_offset=0,
        end_offset=len(TEXT),
        content_hash=hashlib.sha256(TEXT.encode("utf-8")).hexdigest(),
    )
    db.add(passage)
    db.flush()
    return passage


def _control(db) -> ISOControl:
    control = ISOControl(
        id="A.5.15",
        category="Annex A",
        theme="Organizational",
        title="Access control",
        summary="Access control rules.",
        guidance="Review access.",
    )
    db.add(control)
    db.flush()
    return control


@pytest.fixture()
def seeded(in_memory_db, _make_user_context, monkeypatch, tmp_path):
    from iso_assistant.services import assessment_report_export_service as module

    monkeypatch.setattr(module.settings, "export_dir", tmp_path / "exports")
    in_memory_db.add(
        Project(
            id=PROJECT_ID,
            name="Provenance Project",
            organization_name="Org",
            scope_description="s",
        )
    )
    in_memory_db.flush()
    context = _make_user_context("admin-1", UserRole.ADMINISTRATOR, PROJECT_ID)
    document = _document(in_memory_db)
    passage = _passage(in_memory_db, document)
    control = _control(in_memory_db)
    in_memory_db.commit()
    return context, document, passage, control


def _generate(db, context, **kwargs):
    report = AssessmentReportService.generate_report(
        db, context, PROJECT_ID, **kwargs
    )
    db.commit()
    return report


def test_snapshot_embeds_passage_provenance_and_is_immutable(
    in_memory_db, seeded
):
    context, document, passage, control = seeded
    PassageEvidenceService.create_from_passage(
        in_memory_db,
        PROJECT_ID,
        passage.id,
        context,
        control_ids=[control.id],
    )

    report = _generate(in_memory_db, context, document_ids=[document.id])
    snapshot = report.snapshot

    assert snapshot.snapshot_version == SNAPSHOT_VERSION
    assert snapshot.report_id == report.report_id
    assert len(snapshot.evidence_provenance) == 1
    provenance = snapshot.evidence_provenance[0]
    assert provenance.control_id == control.id
    record = provenance.evidence[0]
    assert record.evidence_type == ReportEvidenceType.PASSAGE
    assert record.document_id == document.id
    assert record.passage_key == passage.passage_key
    assert record.content_hash == passage.content_hash
    assert record.source_integrity == ReportSourceIntegrity.CURRENT

    passage.text = "Changed text."
    passage.content_hash = hashlib.sha256(passage.text.encode("utf-8")).hexdigest()
    in_memory_db.flush()

    old = AssessmentReportService.get_report(
        in_memory_db, context, PROJECT_ID, report.report_id
    )
    old_record = old.snapshot.evidence_provenance[0].evidence[0]
    assert old_record.source_integrity == ReportSourceIntegrity.CURRENT
    assert old_record.source_quote == TEXT

    new_report = AssessmentReportService.generate_new_version(
        in_memory_db, context, PROJECT_ID, report.report_id
    )
    in_memory_db.commit()
    new_record = new_report.snapshot.evidence_provenance[0].evidence[0]
    assert new_record.source_integrity == ReportSourceIntegrity.STALE
    assert new_report.snapshot.report_id == new_report.report_id


def test_legacy_snapshot_without_provenance_is_readable_and_exportable(
    in_memory_db, seeded
):
    context, document, passage, control = seeded
    PassageEvidenceService.create_from_passage(
        in_memory_db,
        PROJECT_ID,
        passage.id,
        context,
        control_ids=[control.id],
    )
    report = _generate(in_memory_db, context, document_ids=[document.id])

    row = in_memory_db.query(AssessmentReport).one()
    legacy_data = json.loads(row.snapshot_json)
    for field in ("report_id", "evidence_provenance", "excluded_provenance"):
        legacy_data.pop(field, None)
    legacy_data["snapshot_version"] = LEGACY_SNAPSHOT_VERSION
    from iso_assistant.reports.contracts import AssessmentReportSnapshot

    legacy = AssessmentReportSnapshot.model_validate(legacy_data)
    legacy_fingerprint = ReportSnapshotBuilder.fingerprint(legacy)
    legacy = legacy.model_copy(update={"content_fingerprint": legacy_fingerprint})
    row.snapshot_json = legacy.model_dump_json()
    row.snapshot_version = LEGACY_SNAPSHOT_VERSION
    row.content_fingerprint = legacy_fingerprint
    in_memory_db.commit()

    fetched = AssessmentReportService.get_report(
        in_memory_db, context, PROJECT_ID, report.report_id
    )
    assert fetched.snapshot.snapshot_version == LEGACY_SNAPSHOT_VERSION
    assert fetched.snapshot.report_id is None
    assert fetched.snapshot.evidence_provenance == []

    artifact = AssessmentReportExportService.export_report(
        in_memory_db, context, PROJECT_ID, report.report_id, ExportFormat.PDF
    )
    assert artifact.snapshot_fingerprint == row.content_fingerprint


def test_all_formats_use_same_snapshot_and_reexport_is_stable(
    in_memory_db, seeded
):
    context, document, passage, control = seeded
    PassageEvidenceService.create_from_passage(
        in_memory_db,
        PROJECT_ID,
        passage.id,
        context,
        control_ids=[control.id],
    )
    report = _generate(in_memory_db, context, document_ids=[document.id])

    artifacts = [
        AssessmentReportExportService.export_report(
            in_memory_db, context, PROJECT_ID, report.report_id, fmt
        )
        for fmt in (ExportFormat.PDF, ExportFormat.DOCX, ExportFormat.XLSX)
    ]
    assert {a.format for a in artifacts} == {"PDF", "DOCX", "XLSX"}
    assert len({a.snapshot_fingerprint for a in artifacts}) == 1
    assert all(a.report_version == report.version for a in artifacts)

    passage.text = "Operational evidence changed after export."
    in_memory_db.flush()
    re_exported = AssessmentReportExportService.export_report(
        in_memory_db, context, PROJECT_ID, report.report_id, ExportFormat.PDF
    )
    assert re_exported.snapshot_fingerprint == artifacts[0].snapshot_fingerprint