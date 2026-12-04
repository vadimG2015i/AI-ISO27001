"""TASK 05.6B Evidence Management UI integration tests (Streamlit AppTest).

Uses temporary SQLite DBs and real backend services. No real user DB/data.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import sys
from pathlib import Path

from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
for p in (str(ROOT), str(SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import iso_assistant.db.connection as db_connection
import ui.auth as ui_auth
import ui.evidence as ui_evidence
from iso_assistant.config import settings
from iso_assistant.constants import AuditAction, MembershipStatus, UserRole
from iso_assistant.db.models import (
    AuditLog,
    AuthSession,
    Base,
    ControlEvidenceLink,
    Document,
    LocalUser,
    Project,
    ProjectMembership,
)
from iso_assistant.db.standards_loader import seed_database_standards
from iso_assistant.domain_config import UserContext
from iso_assistant.extractors.base import ExtractedDocument
from iso_assistant.extractors.factory import ExtractorFactory
from iso_assistant.security.authentication import AuthenticationService
from iso_assistant.security.bootstrap import BootstrapService
from iso_assistant.security.file_validator import DocumentValidationError
from iso_assistant.security.password_hasher import PasswordHasher
from iso_assistant.security.user_management import UserManagementService
from iso_assistant.services.document_service import DocumentService


def _pdf_bytes(title="Evidence Policy", text="Access control policy evidence for A.5.15.") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setTitle(title)
    c.drawString(72, 750, title)
    c.drawString(72, 720, text)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_temp_db(tmp_path: Path):
    db_path = tmp_path / "test_05_6b.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _init_db() -> None:
        Base.metadata.create_all(bind=engine)

    return engine, SessionLocal, _init_db


def _patch_env(monkeypatch, SessionLocal, init_db_func, upload_dir: Path):
    monkeypatch.setattr(ui_auth, "SessionLocal", SessionLocal)
    monkeypatch.setattr(ui_auth, "init_db", init_db_func)
    monkeypatch.setattr(ui_evidence, "SessionLocal", SessionLocal, raising=False)
    monkeypatch.setattr(db_connection, "SessionLocal", SessionLocal, raising=False)
    monkeypatch.setattr(db_connection, "engine", SessionLocal.kw["bind"], raising=False)
    monkeypatch.setattr(settings, "upload_dir", upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)


def _run_app():
    return AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30).run()


def _all_text(app) -> str:
    parts = []
    for attr in ("title", "header", "subheader", "caption", "markdown", "info", "warning", "error", "success"):
        for el in getattr(app, attr, []):
            parts.append(str(getattr(el, "value", "")))
    for m in getattr(app, "metric", []):
        parts.append(f"{getattr(m, 'label', '')}={getattr(m, 'value', '')}")
    for df in getattr(app, "dataframe", []):
        try:
            val = df.value
            parts.append(val.to_string() if hasattr(val, "to_string") else str(val))
        except Exception:  # noqa: BLE001, S110 - best-effort text extraction for assertions
            pass
    for ta in getattr(app, "text_area", []):
        parts.append(str(getattr(ta, "value", "")))
    return "\n".join(parts)


def _assert_no_exception(app):
    assert not app.exception, "\n".join(str(e.value) for e in app.exception)


def _login(app, username: str, password: str):
    app.text_input[0].set_value(username)
    app.text_input[1].set_value(password)
    app.button(key="FormSubmitter:login_form-Sign in").click().run()
    return app


def _select_project(app, name_contains: str) -> bool:
    for sb in getattr(app, "selectbox", []):
        for opt in getattr(sb, "options", []) or []:
            if name_contains in str(opt):
                sb.select(str(opt)).run()
                return True
    return False


def _navigate_to_evidence(app):
    for r in getattr(app, "radio", []):
        opts = [str(o) for o in getattr(r, "options", []) or []]
        if "Evidence" in opts:
            try:
                r.select("Evidence").run()
            except AttributeError:
                r.set_value("Evidence").run()
            return app
    return app


def _open_evidence_details(app, filename_contains: str) -> bool:
    for sb in getattr(app, "selectbox", []):
        if "View details" in str(getattr(sb, "label", "")):
            opts = [str(o) for o in getattr(sb, "options", []) or []]
            target = next((o for o in opts if filename_contains in o), None)
            if target:
                sb.select(target).run()
                return True
    return False


def _upload_file(app, filename: str, content: bytes, mime: str = "application/pdf"):
    uploaded = False
    for fu in getattr(app, "file_uploader", []):
        if "Select document" in str(getattr(fu, "label", "")):
            fu.upload(filename, content, mime)
            uploaded = True
            break
    if not uploaded:
        return
    for b in app.button:
        if str(getattr(b, "label", "")) == "Upload document":
            b.click().run()
            return


def _setup_admin_and_project(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    _patch_env(monkeypatch, SessionLocal, init_db_func, upload_dir)
    init_db_func()
    db = SessionLocal()
    try:
        seed_database_standards(db)
        db.commit()
        admin = BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
        token = AuthenticationService(db).authenticate("admin", "ChangeMe_123!")
        ctx = AuthenticationService(db).validate_session(token)
        UserManagementService(db).change_own_password(ctx, "ChangeMe_123!", "NewAdmin_123!", session_token=token)
        AuthenticationService(db).logout(token)
        project = Project(name="Evidence Project", organization_name="Org", scope_description="Scope")
        db.add(project)
        db.commit()
        db.refresh(project)
        admin_id = admin.id
        project_id = project.id
        db.add(ProjectMembership(user_id=admin_id, project_id=project_id, status=MembershipStatus.ACTIVE.value))
        db.commit()
        return engine, SessionLocal, project_id, admin_id
    finally:
        db.close()


def test_evidence_upload_list_details_search_delete_audit(tmp_path, monkeypatch):
    engine, SessionLocal, _project_id, _admin_id = _setup_admin_and_project(tmp_path, monkeypatch)

    app = _run_app()
    _assert_no_exception(app)
    _login(app, "admin", "NewAdmin_123!")
    _assert_no_exception(app)
    assert _select_project(app, "Evidence Project")
    _navigate_to_evidence(app)
    _assert_no_exception(app)
    assert "evidence management" in _all_text(app).lower()

    _upload_file(app, "policy.pdf", _pdf_bytes())
    _assert_no_exception(app)
    assert "status" in _all_text(app).lower() or "uploaded" in _all_text(app).lower()

    app = _run_app()
    _login(app, "admin", "NewAdmin_123!")
    _select_project(app, "Evidence Project")
    _navigate_to_evidence(app)
    _assert_no_exception(app)
    assert "policy.pdf" in _all_text(app)

    for ti in app.text_input:
        if "Search" in str(getattr(ti, "label", "")):
            ti.set_value("policy").run()
            assert "policy.pdf" in _all_text(app)
            ti.set_value("nomatch-zzz").run()
            assert "policy.pdf" not in _all_text(app) or "0 of" in _all_text(app)
            ti.set_value("").run()
            break

    assert _open_evidence_details(app, "policy.pdf")
    details = _all_text(app)
    assert "Document details" in details
    assert "stored_path" not in details.lower()
    assert "database_url" not in details.lower()
    assert "traceback" not in details.lower()

    assert _open_evidence_details(app, "policy.pdf")
    for cb in app.checkbox:
        if "delete this document" in str(getattr(cb, "label", "")).lower():
            cb.check().run()
            break
    for b in app.button:
        if str(getattr(b, "label", "")) == "Delete document":
            b.click().run()
            break
    _assert_no_exception(app)
    post_delete_text = _all_text(app).lower()
    assert "policy.pdf" not in post_delete_text or "no evidence documents" in post_delete_text

    db = SessionLocal()
    try:
        assert db.query(Document).count() == 0
        assert db.query(AuditLog).filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value).count() == 1
        delete_audit = (
            db.query(AuditLog)
            .filter(AuditLog.action == AuditAction.DOCUMENT_DELETE.value)
            .one()
        )
        previous_state = json.loads(delete_audit.previous_state)
        assert previous_state["filename"] == "policy.pdf"
        assert Path(previous_state["stored_path"]).name == previous_state["stored_path"]
        assert not Path(previous_state["stored_path"]).is_absolute()
    finally:
        db.close()
    engine.dispose()

def test_upload_validation_duplicate_isolation_membership(tmp_path, monkeypatch):
    engine, SessionLocal, project_id, admin_id = _setup_admin_and_project(tmp_path, monkeypatch)
    db = SessionLocal()
    try:
        p2 = Project(name="Other Project", organization_name="Org2", scope_description="S2")
        db.add(p2)
        db.commit()
        db.refresh(p2)
        p2_id = p2.id
        db.add(ProjectMembership(user_id=admin_id, project_id=p2_id, status=MembershipStatus.ACTIVE.value))
        analyst = LocalUser(
            username="analyst",
            display_name="Analyst",
            global_role=UserRole.ANALYST.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            must_change_password=False,
            password_hash=PasswordHasher().hash_password("Analyst_12345!"),
        )
        db.add(analyst)
        db.commit()
        db.refresh(analyst)
        db.add(ProjectMembership(user_id=analyst.id, project_id=project_id, status=MembershipStatus.ACTIVE.value))
        import uuid
        from datetime import UTC, datetime, timedelta
        admin_session_id = str(uuid.uuid4())
        db.add(AuthSession(id=admin_session_id, user_id=admin_id, token_hash="x", expires_at=datetime.now(UTC) + timedelta(hours=1)))
        db.commit()
        admin_ctx = UserContext(user_id=admin_id, role=UserRole.ADMINISTRATOR, project_ids=frozenset({project_id, p2_id}), session_id=admin_session_id)
        DocumentService.ingest_document(db, p2_id, "secret.pdf", _pdf_bytes(title="Secret"), user_context=admin_ctx)
        db.commit()
    finally:
        db.close()

    app = _run_app()
    _login(app, "admin", "NewAdmin_123!")
    _select_project(app, "Evidence Project")
    _navigate_to_evidence(app)
    _upload_file(app, "empty.pdf", b"")
    _assert_no_exception(app)
    assert (
        "could not be uploaded" in _all_text(app).lower()
        or "invalid or exceeds" in _all_text(app).lower()
    )

    app = _run_app()
    _login(app, "admin", "NewAdmin_123!")
    _select_project(app, "Evidence Project")
    _navigate_to_evidence(app)
    _upload_file(app, "bad.pdf", b"%PDF-1.4 corrupted")
    _assert_no_exception(app)
    txt = _all_text(app).lower()
    assert "failed" in txt or "could not be uploaded" in txt or "uploaded" in txt
    assert "traceback" not in txt

    good = _pdf_bytes(title="Dup")
    for name in ("dup1.pdf", "dup2.pdf"):
        app = _run_app()
        _login(app, "admin", "NewAdmin_123!")
        _select_project(app, "Evidence Project")
        _navigate_to_evidence(app)
        _upload_file(app, name, good)
        _assert_no_exception(app)
    assert "already exists" in _all_text(app).lower() or "could not be uploaded" in _all_text(app).lower()

    app = _run_app()
    _login(app, "analyst", "Analyst_12345!")
    _assert_no_exception(app)
    assert _select_project(app, "Evidence Project")
    _navigate_to_evidence(app)
    _assert_no_exception(app)
    txt = _all_text(app)
    assert "secret.pdf" not in txt and "Other Project" not in txt

    db = SessionLocal()
    try:
        um = UserManagementService(db)
        admin_token = AuthenticationService(db).authenticate("admin", "NewAdmin_123!")
        admin_ctx = AuthenticationService(db).validate_session(admin_token)
        um.revoke_project_membership(admin_ctx, "analyst", project_id)
        AuthenticationService(db).logout(admin_token)
    finally:
        db.close()
    app.run()
    _assert_no_exception(app)
    assert "no accessible projects" in _all_text(app).lower() or "access" in _all_text(app).lower()
    engine.dispose()


def test_control_mapping_audit_and_no_unlink(tmp_path, monkeypatch):
    engine, SessionLocal, project_id, admin_id = _setup_admin_and_project(tmp_path, monkeypatch)
    db = SessionLocal()
    try:
        import uuid
        from datetime import UTC, datetime, timedelta
        admin_session_id = str(uuid.uuid4())
        db.add(AuthSession(id=admin_session_id, user_id=admin_id, token_hash="x", expires_at=datetime.now(UTC) + timedelta(hours=1)))
        db.commit()
        admin_ctx = UserContext(user_id=admin_id, role=UserRole.ADMINISTRATOR, project_ids=frozenset({project_id}), session_id=admin_session_id)
        doc = DocumentService.ingest_document(db, project_id, "map.pdf", _pdf_bytes(text="access control"), user_context=admin_ctx)
        doc_id = doc.id
    finally:
        db.close()

    app = _run_app()
    _login(app, "admin", "NewAdmin_123!")
    _select_project(app, "Evidence Project")
    _navigate_to_evidence(app)
    assert _open_evidence_details(app, "map.pdf")
    _assert_no_exception(app)

    for b in app.button:
        if str(getattr(b, "label", "")) == "Add mapping":
            b.click().run()
            break
    assert "reason is required" in _all_text(app).lower() or "mapping" in _all_text(app).lower()

    for ti in app.text_input:
        if "Mapping reason" in str(getattr(ti, "label", "")):
            ti.set_value("Evidence supports access control requirement.").run()
            break
    for b in app.button:
        if str(getattr(b, "label", "")) == "Add mapping":
            b.click().run()
            break
    _assert_no_exception(app)
    assert "mapping recorded" in _all_text(app).lower() or "linked iso controls" in _all_text(app).lower()

    db = SessionLocal()
    try:
        assert db.query(ControlEvidenceLink).filter(ControlEvidenceLink.evidence_id == doc_id).count() >= 1
        assert db.query(AuditLog).filter(AuditLog.action == AuditAction.CONTROL_MAPPED.value).count() >= 1
    finally:
        db.close()

    assert "unlinking" in _all_text(app).lower() or "not supported" in _all_text(app).lower() or "cascade" in _all_text(app).lower()
    engine.dispose()


def test_upload_error_hides_internal_message_and_path(tmp_path, monkeypatch):
    engine, SessionLocal, _project_id, _admin_id = _setup_admin_and_project(
        tmp_path, monkeypatch
    )
    try:
        app = _run_app()
        _login(app, "admin", "NewAdmin_123!")
        assert _select_project(app, "Evidence Project")
        _navigate_to_evidence(app)
        _assert_no_exception(app)

        marker = "UPLOAD_SECRET_MARKER"
        private_path = str(tmp_path / "private" / "secret-document.pdf")

        def fail_upload(*_args, **_kwargs):
            raise DocumentValidationError(
                f"{marker} {private_path}; SELECT * FROM audit_logs; token=private"
            )

        monkeypatch.setattr(ui_evidence, "ingest_document", fail_upload)
        _upload_file(app, "safe-name.pdf", _pdf_bytes())
        _assert_no_exception(app)
        text = _all_text(app).lower()
        assert "invalid or exceeds the configured upload limit" in text
        assert marker.lower() not in text
        assert private_path.lower() not in text
        for secret in ("select *", "audit_logs", "token=private", "traceback"):
            assert secret not in text

        db = SessionLocal()
        try:
            assert db.query(Document).count() == 0
            assert (
                db.query(AuditLog)
                .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
                .count()
                == 0
            )
        finally:
            db.close()
        assert list(settings.upload_dir.rglob("*")) == []
    finally:
        engine.dispose()


def test_database_upload_failure_uses_generic_ui_message_and_rolls_back(
    tmp_path, monkeypatch
):
    engine, SessionLocal, _project_id, _admin_id = _setup_admin_and_project(
        tmp_path, monkeypatch
    )
    try:
        app = _run_app()
        _login(app, "admin", "NewAdmin_123!")
        assert _select_project(app, "Evidence Project")
        _navigate_to_evidence(app)
        _assert_no_exception(app)

        canary = "DB_SECRET_CANARY_TASK10"
        private_path = str(tmp_path / "private" / "document.pdf")
        db_error = OperationalError(
            f"INSERT INTO audit_logs (token) VALUES ('{canary}')",
            {"private_path": private_path, "token": canary},
            RuntimeError(canary),
        )
        original_commit = Session.commit

        def fail_document_upload_commit(session):
            if any(
                isinstance(record, AuditLog)
                and record.action == AuditAction.DOCUMENT_UPLOAD.value
                for record in session.new
            ):
                raise db_error
            return original_commit(session)

        monkeypatch.setattr(Session, "commit", fail_document_upload_commit)
        _upload_file(app, "database-failure.pdf", _pdf_bytes())
        _assert_no_exception(app)

        text = _all_text(app).lower()
        assert ui_evidence.GENERIC_UPLOAD_ERROR.lower() in text
        assert "invalid or exceeds the configured upload limit" not in text
        assert canary.lower() not in text
        assert "insert into" not in text
        assert "audit_logs" not in text
        assert private_path.lower() not in text
        assert "operationalerror" not in text
        assert not app.success

        db = SessionLocal()
        try:
            assert db.query(Document).count() == 0
            assert (
                db.query(AuditLog)
                .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
                .count()
                == 0
            )
        finally:
            db.close()
        assert list(settings.upload_dir.rglob("*")) == []
    finally:
        engine.dispose()


def test_failed_extraction_status_does_not_create_success_ui_state(
    tmp_path, monkeypatch
):
    engine, SessionLocal, _project_id, _admin_id = _setup_admin_and_project(
        tmp_path, monkeypatch
    )
    try:
        app = _run_app()
        _login(app, "admin", "NewAdmin_123!")
        assert _select_project(app, "Evidence Project")
        _navigate_to_evidence(app)
        _assert_no_exception(app)

        secret_marker = "EXTRACTION_FAILURE_SECRET_MARKER"

        class FailedExtractor:
            def extract(self, content, filename):
                return ExtractedDocument(
                    filename=filename,
                    raw_text="",
                    file_type="PDF",
                    extraction_status="FAILED",
                    error_message=secret_marker,
                )

        monkeypatch.setattr(
            ExtractorFactory,
            "get_extractor",
            classmethod(lambda cls, _filename: FailedExtractor()),
        )
        _upload_file(app, "failed.pdf", _pdf_bytes())
        _assert_no_exception(app)
        text = _all_text(app).lower()
        assert ui_evidence.GENERIC_UPLOAD_ERROR.lower() in text
        assert secret_marker.lower() not in text
        assert "document uploaded and processed" not in text
        assert not app.success
        assert "evidence_selected_id" not in app.session_state

        db = SessionLocal()
        try:
            assert db.query(Document).count() == 0
            assert (
                db.query(AuditLog)
                .filter(AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value)
                .count()
                == 0
            )
        finally:
            db.close()
        assert list(settings.upload_dir.rglob("*")) == []
    finally:
        engine.dispose()


def test_post_commit_refresh_failure_keeps_upload_and_shows_warning(
    tmp_path, monkeypatch
):
    engine, SessionLocal, _project_id, _admin_id = _setup_admin_and_project(
        tmp_path, monkeypatch
    )
    try:
        app = _run_app()
        _login(app, "admin", "NewAdmin_123!")
        assert _select_project(app, "Evidence Project")
        _navigate_to_evidence(app)
        _assert_no_exception(app)

        original_commit = Session.commit
        original_refresh = Session.refresh
        refresh_marker = "POST_COMMIT_REFRESH_SECRET_MARKER"

        def track_commit(session):
            result = original_commit(session)
            session.info["document_upload_committed"] = True
            return result

        def fail_post_commit_refresh(session, instance, *args, **kwargs):
            if (
                session.info.pop("document_upload_committed", False)
                and isinstance(instance, Document)
            ):
                raise RuntimeError(refresh_marker)
            return original_refresh(session, instance, *args, **kwargs)

        monkeypatch.setattr(Session, "commit", track_commit)
        monkeypatch.setattr(Session, "refresh", fail_post_commit_refresh)

        content = _pdf_bytes()
        _upload_file(app, "post-commit.pdf", content)
        _assert_no_exception(app)
        text = _all_text(app).lower()
        assert ui_evidence.POST_COMMIT_UPLOAD_WARNING.lower() in text
        assert ui_evidence.GENERIC_UPLOAD_ERROR.lower() not in text
        assert "post-commit refresh secret marker" not in text
        assert "post-commit.pdf" in text
        assert not app.success

        db = SessionLocal()
        try:
            document = db.query(Document).filter(Document.filename == "post-commit.pdf").one()
            assert document.project_id == _project_id
            stored_path = Path(document.stored_path)
            assert stored_path.exists()
            assert hashlib.sha256(stored_path.read_bytes()).hexdigest() == document.file_hash
            assert document.file_hash == hashlib.sha256(content).hexdigest()

            audit = (
                db.query(AuditLog)
                .filter(
                    AuditLog.action == AuditAction.DOCUMENT_UPLOAD.value,
                    AuditLog.entity_id == document.id,
                )
                .one()
            )
            assert audit.project_id == document.project_id
        finally:
            db.close()
    finally:
        engine.dispose()


def test_streamlit_upload_limit_matches_validator_limit(tmp_path, monkeypatch):
    engine, _SessionLocal, _project_id, _admin_id = _setup_admin_and_project(
        tmp_path, monkeypatch
    )
    captured_limits = []
    streamlit_file_uploader = ui_evidence.st.file_uploader

    def capture_upload_limit(*args, **kwargs):
        if args and args[0] == "Select document":
            captured_limits.append(kwargs.get("max_upload_size"))
        return streamlit_file_uploader(*args, **kwargs)

    monkeypatch.setattr(ui_evidence.st, "file_uploader", capture_upload_limit)
    try:
        app = _run_app()
        _login(app, "admin", "NewAdmin_123!")
        assert _select_project(app, "Evidence Project")
        _navigate_to_evidence(app)
        _assert_no_exception(app)

        expected_limit = max(
            1, math.ceil(settings.max_file_size_bytes / (1024 * 1024))
        )
        assert captured_limits
        assert all(limit == expected_limit for limit in captured_limits)
        assert settings.max_file_size_bytes <= 50 * 1024 * 1024
    finally:
        engine.dispose()


def test_delete_message_does_not_claim_unconfirmed_file_cleanup(
    tmp_path, monkeypatch, caplog
):
    engine, SessionLocal, project_id, _admin_id = _setup_admin_and_project(
        tmp_path, monkeypatch
    )
    try:
        app = _run_app()
        _login(app, "admin", "NewAdmin_123!")
        assert _select_project(app, "Evidence Project")
        _navigate_to_evidence(app)
        _upload_file(app, "cleanup.pdf", _pdf_bytes())
        _assert_no_exception(app)

        db = SessionLocal()
        try:
            document = db.query(Document).filter(Document.filename == "cleanup.pdf").one()
            stored_path = Path(document.stored_path).resolve()
            document_id = document.id
        finally:
            db.close()
        assert stored_path.exists()

        original_unlink = Path.unlink
        failure_marker = "DELETE_CLEANUP_SECRET_MARKER"

        def fail_stored_file_cleanup(path, *args, **kwargs):
            if path.resolve() == stored_path:
                raise OSError(failure_marker)
            return original_unlink(path, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", fail_stored_file_cleanup)
        monkeypatch.setattr(ui_evidence.st, "rerun", lambda: None)
        assert _open_evidence_details(app, "cleanup.pdf")

        for checkbox in app.checkbox:
            if "delete this document" in checkbox.label.lower():
                checkbox.check().run()
                break
        else:
            raise AssertionError("Delete confirmation checkbox was not rendered.")

        for button in app.button:
            if button.label == "Delete document":
                button.click().run()
                break
        else:
            raise AssertionError("Delete document button was not rendered.")

        _assert_no_exception(app)
        text = _all_text(app).lower()
        assert "best effort" in text
        assert "may not have completed" in text
        assert "file deleted" not in text
        assert failure_marker.lower() not in text
        assert failure_marker not in caplog.text
        assert stored_path.exists()

        db = SessionLocal()
        try:
            assert db.query(Document).filter(Document.id == document_id).count() == 0
            assert (
                db.query(AuditLog)
                .filter(
                    AuditLog.action == AuditAction.DOCUMENT_DELETE.value,
                    AuditLog.entity_id == document_id,
                    AuditLog.project_id == project_id,
                )
                .count()
                == 1
            )
        finally:
            db.close()
    finally:
        engine.dispose()
