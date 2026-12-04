from __future__ import annotations

import hashlib
import importlib.util
import io
import sys
import zipfile
from pathlib import Path

import docx
import openpyxl
import pytest
from sqlalchemy import event

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
HARNESS_DIR = ROOT / "docs" / "reports" / "evidence_05_6b_e2e_stabilization"
for p in (str(ROOT), str(SRC), str(HARNESS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

_harness_spec = importlib.util.spec_from_file_location(
    "e2e08_harness",
    ROOT / "docs" / "reports" / "evidence_05_6b_e2e_stabilization" / "harness.py",
)
if _harness_spec is None or _harness_spec.loader is None:
    raise RuntimeError("Unable to load E2E harness")
e2e_harness = importlib.util.module_from_spec(_harness_spec)
sys.modules["e2e08_harness"] = e2e_harness
_harness_spec.loader.exec_module(e2e_harness)

_spec = importlib.util.spec_from_file_location(
    "ev_ui", ROOT / "tests" / "integration" / "test_task_05_6b_evidence_ui.py"
)
if _spec is None or _spec.loader is None:
    raise RuntimeError("Unable to load evidence UI test module")
_ev = importlib.util.module_from_spec(_spec)
sys.modules["ev_ui"] = _ev
_spec.loader.exec_module(_ev)

from iso_assistant.config import settings
from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AuditLog,
    Document,
    LocalUser,
    Project,
    ProjectMembership,
)
from iso_assistant.security.password_hasher import PasswordHasher

PDF_FIXTURE = (
    ROOT
    / "docs"
    / "reports"
    / "evidence_05_6b_e2e_stabilization"
    / "fixtures"
    / "e2e08_valid.pdf"
)


def _make_user_project(SessionLocal):
    db = SessionLocal()
    try:
        password = "ValidPdf_12345!"
        user = LocalUser(
            username="e2e08_pdf_user",
            display_name="E2E08 PDF User",
            password_hash=PasswordHasher().hash_password(password),
            global_role=UserRole.ADMINISTRATOR,
            is_active=True,
            must_change_password=False,
        )
        db.add(user)
        db.flush()
        project = Project(name="E2E08 PDF Project", organization_name="Org", scope_description="scope")
        db.add(project)
        db.flush()
        db.add(ProjectMembership(user_id=user.id, project_id=project.id, status="ACTIVE"))
        db.commit()
        return "e2e08_pdf_user", password, project.id, project.name, user.id
    finally:
        db.close()


def _docx_bytes() -> bytes:
    document = docx.Document()
    document.add_heading("Evidence procedure", level=1)
    document.add_paragraph("Synthetic DOCX evidence for the UI upload test.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _xlsx_bytes() -> bytes:
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    worksheet.title = "Evidence"
    worksheet.append(["Control", "Evidence"])
    worksheet.append(["A.5.15", "Synthetic XLSX evidence"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _broken_openxml_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("not-an-openxml-document.txt", "synthetic corrupt package")
    return buffer.getvalue()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _add_other_project(SessionLocal, admin_id: str) -> str:
    db = SessionLocal()
    try:
        project = Project(
            name="Other Evidence Project",
            organization_name="Other Org",
            scope_description="Isolation test",
        )
        db.add(project)
        db.flush()
        db.add(
            ProjectMembership(
                user_id=admin_id,
                project_id=project.id,
                status="ACTIVE",
            )
        )
        db.commit()
        return project.id
    finally:
        db.close()


def _start_evidence_ui():
    app = _ev._run_app()
    _ev._assert_no_exception(app)
    _ev._login(app, "admin", "NewAdmin_123!")
    _ev._assert_no_exception(app)
    assert _ev._select_project(app, "Evidence Project")
    _ev._navigate_to_evidence(app)
    _ev._assert_no_exception(app)
    return app


def _upload_from_ui(app, filename: str, content: bytes):
    mime_by_extension = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".exe": "application/octet-stream",
    }
    extension = Path(filename.replace("\\", "/")).suffix.lower()
    mime = mime_by_extension.get(extension, "application/octet-stream")
    _ev._upload_file(app, filename, content, mime)
    _ev._assert_no_exception(app)
    return app


def _snapshot(SessionLocal, upload_dir: Path) -> tuple[dict, dict]:
    db = SessionLocal()
    try:
        documents = [
            {
                "id": document.id,
                "project_id": document.project_id,
                "filename": document.filename,
                "file_hash": document.file_hash,
                "stored_path": document.stored_path,
            }
            for document in db.query(Document).order_by(Document.id).all()
        ]
        audits = [
            {
                "id": audit.id,
                "project_id": audit.project_id,
                "action": audit.action,
                "entity_type": audit.entity_type,
                "entity_id": audit.entity_id,
                "performed_by": audit.performed_by,
            }
            for audit in db.query(AuditLog).order_by(AuditLog.id).all()
        ]
        files = {
            str(path.relative_to(upload_dir)): (path.stat().st_size, _file_sha256(path))
            for path in sorted(upload_dir.rglob("*"))
            if path.is_file()
        }
        return {"documents": documents, "audit_logs": audits}, files
    finally:
        db.close()


def _assert_safe_failure(app, filename: str):
    _ev._assert_no_exception(app)
    text = _ev._all_text(app)
    lowered = text.lower()
    assert filename not in text or "already exists" in lowered or "could not be uploaded" in lowered
    expected_errors = (
        "could not be uploaded",
        "already exists",
        "invalid or exceeds",
        "select a file",
        "empty",
        "disallowed",
        "mismatch",
        "malformed",
        "maximum allowed",
    )
    assert any(message in lowered for message in expected_errors)
    assert "document uploaded and processed" not in lowered
    for sensitive in (
        "traceback",
        "stored_path",
        "database_url",
        "password_hash",
        "private_db_failure_marker",
    ):
        assert sensitive not in lowered
    assert str(settings.upload_dir.resolve()).lower() not in lowered


def _upload_baseline(app, SessionLocal) -> None:
    content = PDF_FIXTURE.read_bytes()
    _upload_from_ui(app, "baseline.pdf", content)
    assert "baseline.pdf" in _ev._all_text(app)
    db = SessionLocal()
    try:
        assert db.query(Document).filter(Document.filename == "baseline.pdf").count() == 1
    finally:
        db.close()


def _assert_rejection_unchanged(
    app,
    SessionLocal,
    upload_dir: Path,
    filename: str,
    before_db: dict,
    before_files: dict,
):
    _assert_safe_failure(app, filename)
    after_db, after_files = _snapshot(SessionLocal, upload_dir)
    assert after_db == before_db
    assert after_files == before_files
    assert "baseline.pdf" in _ev._all_text(app)


def _start_isolated_case(tmp_path, monkeypatch):
    engine, SessionLocal, _, admin_id = _ev._setup_admin_and_project(tmp_path, monkeypatch)
    upload_dir = tmp_path / "uploads"
    other_project_id = _add_other_project(SessionLocal, admin_id)
    return engine, SessionLocal, upload_dir, other_project_id


def _get_admin_id(SessionLocal) -> str:
    db = SessionLocal()
    try:
        return db.query(LocalUser).filter(LocalUser.username == "admin").one().id
    finally:
        db.close()


def test_e2e_08_01_stage1_evidence_page(tmp_path, monkeypatch):
    _engine, SessionLocal, init_db = _ev._make_temp_db(tmp_path)
    try:
        init_db()
        upload_dir = tmp_path / "uploads"
        _ev._patch_env(monkeypatch, SessionLocal, init_db, upload_dir)
        username, password, _project_id, project_name, admin_id = _make_user_project(
            SessionLocal
        )
        other_project_id = _add_other_project(SessionLocal, admin_id)
        app = _ev._run_app()
        _ev._login(app, username, password)
        _ev._assert_no_exception(app)
        assert "Evidence management" not in _ev._all_text(app)
        assert _ev._select_project(app, project_name)
        _ev._navigate_to_evidence(app)
        _ev._assert_no_exception(app)
        assert "Evidence management" in _ev._all_text(app)

        fixture_path = PDF_FIXTURE
        assert fixture_path.exists()
        content = fixture_path.read_bytes()
        app.file_uploader[0].upload("e2e08_valid.pdf", content)
        app.button(key="FormSubmitter:evidence_upload_form-Upload document").click().run()
        _ev._assert_no_exception(app)
        assert "e2e08_valid.pdf" in _ev._all_text(app)

        db = SessionLocal()
        try:
            docs = db.query(Document).filter(
                Document.project_id == _project_id,
                Document.filename == "e2e08_valid.pdf",
            ).all()
            assert len(docs) == 1
            doc = docs[0]
            assert doc.filename == "e2e08_valid.pdf"
            assert Path(doc.stored_path).resolve().is_relative_to(upload_dir.resolve())
            stored = Path(doc.stored_path)
            assert stored.exists()
            fixture_hash = _file_sha256(fixture_path)
            stored_hash = _file_sha256(stored)
            assert stored_hash == fixture_hash
            assert stored_hash == doc.file_hash

            audits = db.query(AuditLog).filter(
                AuditLog.project_id == _project_id,
                AuditLog.entity_type == "Document",
                AuditLog.entity_id == doc.id,
            ).all()
            assert len(audits) == 1
            audit = audits[0]
            assert audit.action == "DOCUMENT_UPLOAD"
            assert audit.project_id == _project_id
            assert audit.entity_type == "Document"
            assert audit.entity_id == doc.id
            assert audit.performed_by == admin_id
            assert db.query(Document).filter(Document.project_id == other_project_id).count() == 0
        finally:
            db.close()
    finally:
        _engine.dispose()


@pytest.mark.parametrize(
    ("filename", "content", "expected_type"),
    [
        ("valid.docx", _docx_bytes(), "DOCX"),
        ("valid.xlsx", _xlsx_bytes(), "XLSX"),
    ],
    ids=["E2E-08-02", "E2E-08-03"],
)
def test_e2e_08_valid_openxml_uploads(filename, content, expected_type, tmp_path, monkeypatch):
    engine, SessionLocal, upload_dir, other_project_id = _start_isolated_case(
        tmp_path, monkeypatch
    )
    try:
        app = _start_evidence_ui()
        _upload_from_ui(app, filename, content)
        assert filename in _ev._all_text(app)
        db = SessionLocal()
        try:
            document = db.query(Document).filter(Document.filename == filename).one()
            assert document.project_id == _get_project_id(SessionLocal)
            assert document.file_type == expected_type
            path = Path(document.stored_path)
            assert path.exists()
            assert path.resolve().is_relative_to(upload_dir.resolve())
            assert _file_sha256(path) == document.file_hash
            audit = db.query(AuditLog).filter(AuditLog.entity_id == document.id).one()
            assert audit.action == "DOCUMENT_UPLOAD"
            assert audit.project_id == document.project_id
            assert audit.entity_type == "Document"
            assert audit.entity_id == document.id
            assert audit.performed_by == _get_admin_id(SessionLocal)
            assert db.query(Document).filter(Document.project_id == other_project_id).count() == 0
        finally:
            db.close()
    finally:
        engine.dispose()


def _get_project_id(SessionLocal) -> str:
    db = SessionLocal()
    try:
        return db.query(Project).filter(Project.name == "Evidence Project").one().id
    finally:
        db.close()


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("empty.pdf", b""),
        ("unsupported.exe", b"not a supported document"),
        ("signature-mismatch.pdf", b"not a PDF document"),
        (
            "corrupt.pdf",
            b"%PDF-1.4\nCorrupted byte stream with missing xref and trailer tokens.",
        ),
        ("corrupt.docx", _broken_openxml_bytes()),
        ("corrupt.xlsx", _broken_openxml_bytes()),
    ],
    ids=[
        "E2E-08-04",
        "E2E-08-05",
        "E2E-08-06",
        "E2E-08-07",
        "E2E-08-08",
        "E2E-08-09",
    ],
)
def test_e2e_08_invalid_upload_rejected(filename, content, tmp_path, monkeypatch):
    engine, SessionLocal, upload_dir, _ = _start_isolated_case(tmp_path, monkeypatch)
    try:
        app = _start_evidence_ui()
        _upload_baseline(app, SessionLocal)
        before_db, before_files = _snapshot(SessionLocal, upload_dir)
        _upload_from_ui(app, filename, content)
        _assert_rejection_unchanged(
            app, SessionLocal, upload_dir, filename, before_db, before_files
        )
    finally:
        engine.dispose()


def test_e2e_08_10_duplicate_upload_is_rejected_without_new_artifacts(
    tmp_path, monkeypatch
):
    engine, SessionLocal, upload_dir, _ = _start_isolated_case(tmp_path, monkeypatch)
    try:
        app = _start_evidence_ui()
        _upload_baseline(app, SessionLocal)
        before_db, before_files = _snapshot(SessionLocal, upload_dir)
        _upload_from_ui(app, "duplicate.pdf", PDF_FIXTURE.read_bytes())
        text = _ev._all_text(app).lower()
        assert "already exists" in text
        after_db, after_files = _snapshot(SessionLocal, upload_dir)
        assert after_db == before_db
        assert after_files == before_files
        assert "baseline.pdf" in _ev._all_text(app)
    finally:
        engine.dispose()


def test_e2e_08_11_oversized_upload_is_rejected(tmp_path, monkeypatch):
    engine, SessionLocal, upload_dir, _ = _start_isolated_case(tmp_path, monkeypatch)
    try:
        app = _start_evidence_ui()
        _upload_baseline(app, SessionLocal)
        before_db, before_files = _snapshot(SessionLocal, upload_dir)
        limit = len(PDF_FIXTURE.read_bytes()) + 64
        monkeypatch.setattr(settings, "max_file_size_bytes", limit)
        content = b"%PDF-1.4\n" + b"x" * (limit + 1)

        ingest_calls = []

        def unexpected_ingest(*args, **kwargs):
            ingest_calls.append((args, kwargs))
            raise AssertionError("Oversized upload must be rejected before ingestion.")

        monkeypatch.setattr(_ev.ui_evidence, "ingest_document", unexpected_ingest)
        _upload_from_ui(app, "oversized.pdf", content)
        assert not ingest_calls
        _assert_rejection_unchanged(
            app, SessionLocal, upload_dir, "oversized.pdf", before_db, before_files
        )
    finally:
        engine.dispose()


def test_e2e_08_12_path_traversal_filename_is_safely_normalized(
    tmp_path, monkeypatch
):
    engine, SessionLocal, upload_dir, other_project_id = _start_isolated_case(
        tmp_path, monkeypatch
    )
    try:
        app = _start_evidence_ui()
        filename = r"..\..\outside.pdf"
        _upload_from_ui(app, filename, PDF_FIXTURE.read_bytes())
        assert "outside.pdf" in _ev._all_text(app)
        db = SessionLocal()
        try:
            document = db.query(Document).filter(Document.project_id == _get_project_id(SessionLocal)).one()
            assert document.filename == "outside.pdf"
            stored_path = Path(document.stored_path).resolve()
            assert stored_path.is_relative_to(upload_dir.resolve())
            assert stored_path.exists()
            assert db.query(Document).filter(Document.project_id == other_project_id).count() == 0
            audit = db.query(AuditLog).filter(AuditLog.entity_id == document.id).one()
            assert audit.action == "DOCUMENT_UPLOAD"
            assert audit.project_id == document.project_id
            assert audit.entity_type == "Document"
            assert audit.entity_id == document.id
            assert audit.performed_by == _get_admin_id(SessionLocal)
        finally:
            db.close()
    finally:
        engine.dispose()


def test_e2e_08_13_audit_failure_rolls_back_ui_upload_completely(
    tmp_path, monkeypatch, caplog
):
    engine, SessionLocal, upload_dir, _ = _start_isolated_case(tmp_path, monkeypatch)
    try:
        app = _start_evidence_ui()
        _upload_baseline(app, SessionLocal)
        before_db, before_files = _snapshot(SessionLocal, upload_dir)

        def fail_audit_insert(connection, cursor, statement, parameters, context, executemany):
            del connection, cursor, parameters, context, executemany
            if "insert into audit_logs" in statement.lower():
                raise RuntimeError("PRIVATE_DB_FAILURE_MARKER")

        event.listen(engine, "before_cursor_execute", fail_audit_insert)
        try:
            content_marker = "DOCUMENT_CONTENT_SECRET_MARKER"
            _upload_from_ui(
                app,
                "audit-failure.pdf",
                e2e_harness.pdf_bytes(
                    title=content_marker, text="Unique audit failure fixture."
                ),
            )
        finally:
            event.remove(engine, "before_cursor_execute", fail_audit_insert)
        assert "PRIVATE_DB_FAILURE_MARKER" not in caplog.text
        assert content_marker not in caplog.text

        _assert_rejection_unchanged(
            app,
            SessionLocal,
            upload_dir,
            "audit-failure.pdf",
            before_db,
            before_files,
        )
    finally:
        engine.dispose()
