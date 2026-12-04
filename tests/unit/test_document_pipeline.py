"""Automated test suite for secure document ingestion pipeline.

Verifies:
1. Valid synthetic PDF extraction (pdfplumber/pypdf).
2. Valid synthetic DOCX extraction (python-docx).
3. Valid synthetic XLSX extraction (openpyxl).
4. Unsupported file extension rejection.
5. Incorrect file signature / magic byte mismatch detection.
6. Empty file (0 bytes) rejection.
7. Oversized file rejection.
8. Malformed or corrupted document handling.
9. Duplicate document detection via SHA-256 hash.
10. End-to-end database persistence and audit log creation.
11. Extraction failure error handling.
12. Path traversal attack prevention and safe storage.

Note: Strictly synthetic non-sensitive documents are generated dynamically.
"""

import builtins
import io
import json
from pathlib import Path

import docx
import openpyxl
import pytest
from reportlab.pdfgen import canvas
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import AuditLog, Document, Project
from iso_assistant.domain_config import UserContext
from iso_assistant.extractors.base import DocumentExtractionError, ExtractedDocument
from iso_assistant.extractors.docx_extractor import DocxExtractor
from iso_assistant.extractors.factory import ExtractorFactory
from iso_assistant.extractors.pdf_extractor import PdfExtractor
from iso_assistant.extractors.xlsx_extractor import XlsxExtractor
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.security.file_validator import (
    DocumentValidationError,
    DuplicateDocumentError,
    FileValidator,
)
from iso_assistant.services.document_service import DocumentService
from tests.conftest import make_user_context


def _analyst_context(db: Session, project_id: str) -> UserContext:
    """Returns an analyst context scoped to ``project_id`` with a valid session."""
    return make_user_context(db, "analyst_uploader", UserRole.ANALYST, project_id)

# ---------------------------------------------------------------------------
# Helper Fixtures to Generate Valid Synthetic Documents in Memory
# ---------------------------------------------------------------------------

def create_synthetic_pdf(
    title: str = "ISO 27001 Access Control Policy",
    content: str = "Mandatory quarterly access reviews must be conducted by asset owners.",
) -> bytes:
    """Generates valid synthetic PDF binary with text content."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setTitle(title)
    c.drawString(72, 750, title)
    c.drawString(72, 720, content)
    c.drawString(72, 690, "Clause 6.1.2 Information Security Risk Assessment")
    c.showPage()
    c.save()
    return buf.getvalue()


def create_synthetic_docx(
    title: str = "Information Security Incident Management",
) -> bytes:
    """Generates valid synthetic Word OpenXML binary with headings and tables."""
    doc = docx.Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph("This policy defines incident severity categories and escalation paths.")

    # Add a table
    table = doc.add_table(rows=3, cols=2)
    table.rows[0].cells[0].text = "Severity"
    table.rows[0].cells[1].text = "Response SLA"
    table.rows[1].cells[0].text = "P1 - Critical"
    table.rows[1].cells[1].text = "1 Hour"
    table.rows[2].cells[0].text = "P2 - High"
    table.rows[2].cells[1].text = "4 Hours"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def create_synthetic_xlsx(
    sheet_name: str = "Asset Inventory",
) -> bytes:
    """Generates valid synthetic Excel OpenXML binary with worksheets and rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(["Asset ID", "Asset Name", "Classification", "Owner"])
    ws.append(["AST-001", "Customer Database", "Confidential", "VP of Engineering"])
    ws.append(["AST-002", "Production Kubernetes Cluster", "Restricted", "DevOps Lead"])

    # Add second sheet
    ws2 = wb.create_sheet(title="Risk Scope")
    ws2.append(["Scope Item", "Status"])
    ws2.append(["Cloud Infrastructure", "Included"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

def test_valid_synthetic_pdf_extraction():
    """Verify text and page count extraction from synthetic PDF."""
    pdf_bytes = create_synthetic_pdf(title="Access Control Spec", content="Test policy line A.5.15")
    extractor = PdfExtractor()
    extracted = extractor.extract(pdf_bytes, "access_control.pdf")

    assert extracted.file_type == "PDF"
    assert extracted.extraction_status == "SUCCESS"
    assert extracted.page_count >= 1
    assert "Access Control Spec" in extracted.raw_text
    assert "A.5.15" in extracted.raw_text
    assert extracted.character_count > 0


def test_valid_synthetic_docx_extraction():
    """Verify paragraphs, headings, and table extraction from synthetic DOCX."""
    docx_bytes = create_synthetic_docx(title="Incident Management SOP")
    extractor = DocxExtractor()
    extracted = extractor.extract(docx_bytes, "incident_sop.docx")

    assert extracted.file_type == "DOCX"
    assert extracted.extraction_status == "SUCCESS"
    assert "# Incident Management SOP" in extracted.raw_text
    assert "P1 - Critical" in extracted.raw_text
    assert len(extracted.tables) == 1
    assert extracted.tables[0][1][0] == "P1 - Critical"


def test_valid_synthetic_xlsx_extraction():
    """Verify multi-sheet extraction, worksheet boundaries, and table matrices from synthetic XLSX."""
    xlsx_bytes = create_synthetic_xlsx(sheet_name="Asset Register")
    extractor = XlsxExtractor()
    extracted = extractor.extract(xlsx_bytes, "assets.xlsx")

    assert extracted.file_type == "XLSX"
    assert extracted.extraction_status == "SUCCESS"
    assert extracted.sheet_count == 2
    assert "--- Worksheet: Asset Register ---" in extracted.raw_text
    assert "--- Worksheet: Risk Scope ---" in extracted.raw_text
    assert "Customer Database" in extracted.raw_text
    assert len(extracted.tables) == 2


def test_unsupported_file_extension():
    """Verify rejection of disallowed file extensions (e.g. .exe, .sh, .py)."""
    script_bytes = b"#!/bin/bash\necho 'hello'"
    res = FileValidator.validate_file("exploit.sh", script_bytes)
    assert not res.is_valid
    assert "disallowed file extension" in res.error_message.lower()


def test_incorrect_file_signature():
    """Verify that a file renamed to .pdf with non-PDF binary header is rejected."""
    fake_pdf = b"NOT_A_PDF_HEADER_THIS_IS_PLAIN_TEXT"
    res = FileValidator.validate_file("fake_policy.pdf", fake_pdf)
    assert not res.is_valid
    assert "header mismatch" in res.error_message.lower()


def test_empty_file_rejected():
    """Verify that empty 0-byte file upload is rejected."""
    res = FileValidator.validate_file("empty_file.docx", b"")
    assert not res.is_valid
    assert "empty" in res.error_message.lower()


def test_oversized_file_rejected(monkeypatch):
    """Verify that files exceeding the configured maximum size are rejected."""
    # Temporarily set max size to 100 bytes for test
    monkeypatch.setattr(settings, "max_file_size_bytes", 100)
    oversized = b"%PDF-1.4\n" + b"X" * 200
    res = FileValidator.validate_file("large.pdf", oversized)
    assert not res.is_valid
    assert "exceeds maximum allowed upload size" in res.error_message.lower()


def test_malformed_document_graceful_handling():
    """Verify that corrupted document structure is handled gracefully without crashing."""
    corrupted_pdf = b"%PDF-1.4\nCorrupted byte stream with missing xref and trailer tokens."
    extractor = PdfExtractor()
    with pytest.raises(DocumentExtractionError):
        extractor.extract(corrupted_pdf, "corrupt.pdf")


def test_path_traversal_sanitization():
    """Verify that dangerous directory navigation sequences are neutralized."""
    malicious_name = "../../../../../windows/system32/cmd.pdf"
    sanitized = FileValidator.sanitize_filename(malicious_name)
    assert ".." not in sanitized
    assert "/" not in sanitized
    assert "\\" not in sanitized
    assert sanitized.endswith(".pdf")


def test_successful_database_persistence(
    in_memory_db: Session, sample_project: Project, tmp_path: Path
):
    """Verify end-to-end ingestion, secure storage, and SQLite database persistence."""
    pdf_bytes = create_synthetic_pdf(
        title="Physical Perimeter Security Policy",
        content="All data center entry points require dual-factor biometric access.",
    )

    doc = DocumentService.ingest_document(
        db=in_memory_db,
        project_id=sample_project.id,
        filename="perimeter_policy.pdf",
        content=pdf_bytes,
        upload_dir=tmp_path,
        user_context=_analyst_context(in_memory_db, sample_project.id),
    )

    assert doc.id is not None
    assert doc.project_id == sample_project.id
    assert doc.filename == "perimeter_policy.pdf"
    assert doc.file_type == "PDF"
    assert doc.file_extension == ".pdf"
    assert doc.extraction_status == "SUCCESS"
    assert doc.file_size_bytes == len(pdf_bytes)
    assert "dual-factor biometric access" in doc.raw_text
    assert doc.stored_path is not None
    assert Path(doc.stored_path).exists()
    assert Path(doc.stored_path).read_bytes() == pdf_bytes

    # Retrieve from DB via query
    retrieved = in_memory_db.query(Document).filter_by(id=doc.id).first()
    assert retrieved is not None
    assert retrieved.file_hash == doc.file_hash


def test_duplicate_document_detection(
    in_memory_db: Session, sample_project: Project, tmp_path: Path
):
    """Verify that duplicate file ingestion for the same project raises DuplicateDocumentError."""
    docx_bytes = create_synthetic_docx(title="Duplicate Test Policy")

    # First ingestion succeeds
    DocumentService.ingest_document(
        db=in_memory_db,
        project_id=sample_project.id,
        filename="policy_v1.docx",
        content=docx_bytes,
        upload_dir=tmp_path,
        user_context=_analyst_context(in_memory_db, sample_project.id),
    )

    # Second ingestion with same content (even with different name) raises DuplicateDocumentError
    with pytest.raises(DuplicateDocumentError, match="already exists"):
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="policy_v1_copy.docx",
            content=docx_bytes,
            upload_dir=tmp_path,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )


def test_extraction_failure_recording(
    in_memory_db: Session, sample_project: Project, tmp_path: Path
):
    """Verify extraction failures do not leave a file, document, or upload audit."""
    corrupted_pdf = b"%PDF-1.4\nCorrupted content without xref table."

    with pytest.raises(DocumentExtractionError):
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="corrupted_report.pdf",
            content=corrupted_pdf,
            upload_dir=tmp_path,
            raise_on_extraction_error=False,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )

    corrupted_pdf_2 = b"%PDF-1.4\nAnother corrupted payload"
    with pytest.raises(DocumentExtractionError):
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="corrupted_fail.pdf",
            content=corrupted_pdf_2,
            upload_dir=tmp_path,
            raise_on_extraction_error=True,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )
    assert in_memory_db.query(Document).count() == 0
    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
        .count()
        == 0
    )
    assert list(tmp_path.iterdir()) == []


def _patch_extractor_result(
    monkeypatch,
    extraction_status: str,
    *,
    raw_text: str = "",
    error_message: str | None = None,
) -> None:
    class StubExtractor:
        def extract(self, content: bytes, filename: str) -> ExtractedDocument:
            return ExtractedDocument(
                filename=filename,
                raw_text=raw_text,
                file_type="PDF",
                extraction_status=extraction_status,
                error_message=error_message,
            )

    monkeypatch.setattr(
        ExtractorFactory,
        "get_extractor",
        classmethod(lambda cls, _filename: StubExtractor()),
    )


@pytest.mark.parametrize("raise_on_extraction_error", [True, False])
def test_failed_extraction_status_is_never_persisted(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
    monkeypatch,
    raise_on_extraction_error: bool,
):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    canary = "EXTRACTOR_ERROR_CANARY_TASK10"
    _patch_extractor_result(
        monkeypatch,
        "FAILED",
        raw_text=canary,
        error_message=canary,
    )

    with pytest.raises(DocumentExtractionError) as error:
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="failed-extraction.pdf",
            content=create_synthetic_pdf(),
            upload_dir=upload_dir,
            raise_on_extraction_error=raise_on_extraction_error,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )

    assert str(error.value) == "Document extraction failed."
    assert canary not in str(error.value)
    assert canary not in str(error.value.__cause__)
    assert in_memory_db.query(Document).count() == 0
    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
        .count()
        == 0
    )
    assert list(upload_dir.iterdir()) == []


def test_unknown_extraction_status_fails_closed(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
    monkeypatch,
):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    _patch_extractor_result(
        monkeypatch,
        "UNKNOWN_STATUS_CANARY_TASK10",
        raw_text="untrusted extractor content",
    )

    with pytest.raises(DocumentExtractionError) as error:
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="unknown-status.pdf",
            content=create_synthetic_pdf(),
            upload_dir=upload_dir,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )

    assert str(error.value) == "Document extraction failed."
    assert "UNKNOWN_STATUS_CANARY_TASK10" not in str(error.value.__cause__)
    assert in_memory_db.query(Document).count() == 0
    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
        .count()
        == 0
    )
    assert list(upload_dir.iterdir()) == []


def test_extractor_exception_is_redacted_and_preserved_as_cause(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
    monkeypatch,
):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    extractor_error = DocumentExtractionError(
        f"EXTRACTOR_SECRET_CANARY_TASK10 {tmp_path / 'private-document.pdf'}"
    )

    class ThrowingExtractor:
        def extract(self, content: bytes, filename: str) -> ExtractedDocument:
            raise extractor_error

    monkeypatch.setattr(
        ExtractorFactory,
        "get_extractor",
        classmethod(lambda cls, _filename: ThrowingExtractor()),
    )

    with pytest.raises(DocumentExtractionError) as error:
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="extractor-exception.pdf",
            content=create_synthetic_pdf(),
            upload_dir=upload_dir,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )

    assert str(error.value) == "Document extraction failed."
    assert error.value.__cause__ is extractor_error
    assert "EXTRACTOR_SECRET_CANARY_TASK10" not in str(error.value)
    assert str(tmp_path) not in str(error.value)
    assert in_memory_db.query(Document).count() == 0
    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
        .count()
        == 0
    )
    assert list(upload_dir.iterdir()) == []


def test_empty_extraction_status_is_persisted_as_empty(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
    monkeypatch,
):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    _patch_extractor_result(monkeypatch, "EMPTY")

    document = DocumentService.ingest_document(
        db=in_memory_db,
        project_id=sample_project.id,
        filename="empty-extraction.pdf",
        content=create_synthetic_pdf(),
        upload_dir=upload_dir,
        user_context=_analyst_context(in_memory_db, sample_project.id),
    )

    assert document.extraction_status == "EMPTY"
    assert document.raw_text == ""
    assert document.processing_error is None
    assert Path(document.stored_path).is_file()
    assert in_memory_db.query(Document).filter(Document.id == document.id).count() == 1
    audit = (
        in_memory_db.query(AuditLog)
        .filter(
            AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value,
            AuditLog.entity_id == document.id,
        )
        .one()
    )
    assert audit.project_id == sample_project.id
    assert audit.performed_by == "analyst_uploader"


def test_database_failure_message_is_redacted_and_rolls_back(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
    monkeypatch,
    caplog,
):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    unrelated_file = upload_dir / "unrelated.txt"
    unrelated_file.write_text("not owned by this upload", encoding="utf-8")
    canary = "DB_SECRET_CANARY_TASK10"
    sql_statement = (
        f"INSERT INTO documents (stored_path) VALUES ('{tmp_path / 'private.pdf'}')"
    )
    db_error = OperationalError(
        sql_statement,
        {"token": canary, "private_path": str(tmp_path / "private.pdf")},
        RuntimeError(canary),
    )

    def fail_commit():
        raise db_error

    monkeypatch.setattr(in_memory_db, "commit", fail_commit)
    with pytest.raises(DocumentValidationError) as error:
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="database-failure.pdf",
            content=create_synthetic_pdf(),
            upload_dir=upload_dir,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )

    assert str(error.value) == "Failed to persist document."
    assert canary not in str(error.value)
    assert "INSERT INTO" not in str(error.value)
    assert str(tmp_path) not in str(error.value)
    assert error.value.__cause__ is db_error
    assert canary not in caplog.text
    assert "OperationalError" in caplog.text
    assert in_memory_db.query(Document).count() == 0
    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
        .count()
        == 0
    )
    assert unrelated_file.read_text(encoding="utf-8") == "not owned by this upload"
    assert list(upload_dir.iterdir()) == [unrelated_file]


def test_legacy_document_delete_audit_record_remains_readable(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
):
    legacy_path = str(tmp_path / "legacy-uploads" / "historical.pdf")
    previous_state = {
        "filename": "historical.pdf",
        "stored_path": legacy_path,
    }
    audit = AuditLog(
        project_id=sample_project.id,
        action=AuditAction.DOCUMENT_DELETE.value,
        entity_type="Document",
        entity_id="legacy-document-id",
        performed_by="analyst_uploader",
        previous_state=json.dumps(previous_state),
    )
    in_memory_db.add(audit)
    in_memory_db.commit()

    history = AuditLogger.get_entity_history(
        in_memory_db,
        entity_type="Document",
        entity_id="legacy-document-id",
        project_id=sample_project.id,
        user_context=_analyst_context(in_memory_db, sample_project.id),
    )

    assert len(history) == 1
    assert json.loads(history[0].previous_state) == previous_state


def _inject_partial_write(monkeypatch):
    original_open = builtins.open
    created_paths: list[Path] = []

    class PartialWriter:
        def __init__(self, path, mode, args, kwargs):
            self.stream = original_open(path, mode, *args, **kwargs)

        def __enter__(self):
            self.stream.__enter__()
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return self.stream.__exit__(exc_type, exc_value, traceback)

        def fileno(self):
            return self.stream.fileno()

        def write(self, content):
            self.stream.write(content[: max(1, len(content) // 2)])
            self.stream.flush()
            raise OSError("injected partial write failure")

    def open_with_partial_write(file, mode="r", *args, **kwargs):
        if mode == "xb":
            created_paths.append(Path(file))
            return PartialWriter(file, mode, args, kwargs)
        return original_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", open_with_partial_write)
    return created_paths


def test_partial_file_write_is_cleaned_without_touching_existing_files(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
    monkeypatch,
):
    foreign_file = tmp_path / "preexisting-evidence.bin"
    foreign_file.write_bytes(b"belongs to another operation")
    created_paths = _inject_partial_write(monkeypatch)

    with pytest.raises(DocumentValidationError) as error:
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="partial-write.pdf",
            content=create_synthetic_pdf(),
            upload_dir=tmp_path,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )

    assert len(created_paths) == 1
    assert not created_paths[0].exists()
    assert foreign_file.read_bytes() == b"belongs to another operation"
    assert isinstance(error.value.__cause__, OSError)
    assert str(error.value.__cause__) == "injected partial write failure"
    assert in_memory_db.query(Document).count() == 0
    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == "DOCUMENT_UPLOAD")
        .count()
        == 0
    )
    assert sorted(path.name for path in tmp_path.iterdir()) == [foreign_file.name]


def test_partial_write_cleanup_failure_preserves_original_error_and_foreign_file(
    in_memory_db: Session,
    sample_project: Project,
    tmp_path: Path,
    monkeypatch,
):
    foreign_file = tmp_path / "preexisting-evidence.bin"
    foreign_file.write_bytes(b"belongs to another operation")
    created_paths = _inject_partial_write(monkeypatch)
    original_unlink = Path.unlink
    cleanup_marker = "injected cleanup failure"

    def fail_owned_cleanup(path, *args, **kwargs):
        if created_paths and path.resolve() == created_paths[0].resolve():
            raise OSError(cleanup_marker)
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_owned_cleanup)
    with pytest.raises(DocumentValidationError) as error:
        DocumentService.ingest_document(
            db=in_memory_db,
            project_id=sample_project.id,
            filename="cleanup-failure.pdf",
            content=create_synthetic_pdf(),
            upload_dir=tmp_path,
            user_context=_analyst_context(in_memory_db, sample_project.id),
        )

    assert len(created_paths) == 1
    assert created_paths[0].exists()
    assert created_paths[0].stat().st_size < len(create_synthetic_pdf())
    assert foreign_file.read_bytes() == b"belongs to another operation"
    assert isinstance(error.value.__cause__, OSError)
    assert str(error.value.__cause__) == "injected partial write failure"
    assert cleanup_marker not in str(error.value)
    assert in_memory_db.query(Document).count() == 0
    assert (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == "DOCUMENT_UPLOAD")
        .count()
        == 0
    )

