from __future__ import annotations

import base64
import io
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
from iso_assistant.analysis.context import get_current_document_id
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.constants import MembershipStatus, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    Evidence,
    EvidenceSourceLocation,
    Finding,
    Project,
    ProjectMembership,
    SemanticAnalysisRun,
    WorkflowRun,
)
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.runtime.composition import (
    build_workflow_catalogue,
    create_iso27001_runtime,
)
from iso_assistant.services.automation_center_service import (
    AutomationCenterService,
    DocumentContextError,
)
from iso_assistant.services.document_service import DocumentService
from tests.conftest import make_user_context

WORKFLOW_ID = "iso27001.document_processing"
_OPEN = "<<<DOCUMENT_TEXT\n"
_CLOSE = "\nDOCUMENT_TEXT>>>"
_QUOTE = "Access control is enforced."


def _docx_bytes(text: str = _QUOTE) -> bytes:
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_heading("Information Security Policy", level=1)
    doc.add_paragraph("Scope: all information assets.")
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _docx_b64(text: str = _QUOTE) -> str:
    return base64.b64encode(_docx_bytes(text)).decode()


def _project(db, pid: str, name: str = "P") -> None:
    db.add(Project(id=pid, name=name, organization_name="O", scope_description="s"))
    db.flush()


class _ScriptedClient:
    provider_name = "fake"

    def __init__(self, barrier: threading.Barrier | None = None) -> None:
        self.barrier = barrier
        self.context_ids: list[str | None] = []
        self._entered: set[int] = set()
        self._lock = threading.Lock()

    def complete(self, request: LLMRequest) -> LLMResponse:
        text = request.prompt
        start = text.index(_OPEN) + len(_OPEN)
        end = text.index(_CLOSE)
        chunk_text = text[start:end]
        quote = chunk_text[:6]
        with self._lock:
            self.context_ids.append(get_current_document_id())
            first_call = threading.get_ident() not in self._entered
            if first_call:
                self._entered.add(threading.get_ident())
        if self.barrier is not None and first_call:
            self.barrier.wait(timeout=10)
        payload = json.dumps(
            {
                "summary": "s",
                "themes": ["access"],
                "findings": [
                    {
                        "category": "POTENTIAL_GAP",
                        "statement": "Potential gap in access control.",
                        "local_start_offset": 0,
                        "local_end_offset": len(quote),
                        "source_quote": quote,
                        "justification": "Opening of the chunk.",
                        "requirement_refs": ["A.5.15"],
                        "confidence": 0.7,
                    }
                ],
                "warnings": [],
            }
        )
        return LLMResponse(text=payload, model="fake", provider="fake")


def _center(client: _ScriptedClient) -> AutomationCenterService:
    engine = SemanticAnalysisEngine(client, DEFAULT_ISO27001_PROFILE, model="fake")
    runtime = create_iso27001_runtime(SemanticDocumentAnalyzer(engine))
    return AutomationCenterService(
        runtime=runtime, catalogue=build_workflow_catalogue()
    )


def test_concurrent_persisted_documents_keep_context_and_integrity(
    tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    db_path = tmp_path / "stage2_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    setup = SessionLocal()
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_a, user_b = str(uuid.uuid4()), str(uuid.uuid4())
    _project(setup, project_a, "A")
    _project(setup, project_b, "B")
    ctx_a = make_user_context(setup, user_a, UserRole.ADMINISTRATOR, project_a)
    ctx_b = make_user_context(setup, user_b, UserRole.ADMINISTRATOR, project_b)
    setup.commit()
    doc_a = DocumentService.ingest_document(
        setup,
        project_a,
        "a.docx",
        _docx_bytes("Access control is enforced for A."),
        user_context=ctx_a,
    )
    doc_b = DocumentService.ingest_document(
        setup,
        project_b,
        "b.docx",
        _docx_bytes("Access control is enforced for B."),
        user_context=ctx_b,
    )
    doc_a_id, doc_b_id = doc_a.id, doc_b.id
    setup.close()

    barrier = threading.Barrier(2)
    client = _ScriptedClient(barrier)
    center = _center(client)
    results: dict[str, object] = {}

    def run(tag, session, ctx, pid, doc_id):
        try:
            results[tag] = center.execute_workflow(
                session,
                ctx,
                pid,
                WORKFLOW_ID,
                external_inputs={
                    "filename": "override.docx",
                    "content_b64": "not-valid",
                },
                document_id=doc_id,
            )
        except Exception as exc:  # noqa: BLE001
            results[tag] = exc
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        future_a = pool.submit(run, "a", SessionLocal(), ctx_a, project_a, doc_a_id)
        future_b = pool.submit(run, "b", SessionLocal(), ctx_b, project_b, doc_b_id)
        future_a.result(timeout=30)
        future_b.result(timeout=30)

    assert not isinstance(results["a"], Exception), results["a"]
    assert not isinstance(results["b"], Exception), results["b"]
    result_a = results["a"]
    result_b = results["b"]
    assert result_a.is_success, result_a.error
    assert result_b.is_success, result_b.error
    assert result_a.observer_errors == ()
    assert result_b.observer_errors == ()
    assert set(client.context_ids) == {doc_a_id, doc_b_id}

    verify = SessionLocal()
    try:
        runs = verify.query(WorkflowRun).all()
        assert len(runs) == 2
        for doc_id, pid, result in (
            (doc_a_id, project_a, result_a),
            (doc_b_id, project_b, result_b),
        ):
            analysis = (
                verify.query(SemanticAnalysisRun)
                .filter(
                    SemanticAnalysisRun.project_id == pid,
                    SemanticAnalysisRun.document_id == doc_id,
                )
                .one()
            )
            assert analysis.workflow_run_id == str(result.state.run_id)
            run = verify.get(WorkflowRun, analysis.workflow_run_id)
            assert run is not None
            assert run.project_id == pid
            finding = (
                verify.query(Finding)
                .filter(
                    Finding.project_id == pid,
                    Finding.document_id == doc_id,
                    Finding.analysis_id == analysis.analysis_id,
                )
                .one()
            )
            assert finding.workflow_run_id == analysis.workflow_run_id
            evidence = (
                verify.query(Evidence).filter(Evidence.finding_id == finding.id).all()
            )
            assert evidence
            assert all(e.document_id == doc_id for e in evidence)
            locations = (
                verify.query(EvidenceSourceLocation)
                .filter(
                    EvidenceSourceLocation.evidence_id.in_([e.id for e in evidence])
                )
                .all()
            )
            assert locations
            assert all(loc.document_id == doc_id for loc in locations)
    finally:
        verify.close()
        engine.dispose()


def test_revoked_membership_blocks_persisted_document_context(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    doc = DocumentService.ingest_document(
        in_memory_db, pid, "policy.docx", _docx_bytes(), user_context=ctx
    )

    membership = (
        in_memory_db.query(ProjectMembership)
        .filter(
            ProjectMembership.user_id == ctx.user_id,
            ProjectMembership.project_id == pid,
        )
        .one()
    )
    membership.status = MembershipStatus.REVOKED.value
    in_memory_db.commit()

    center = AutomationCenterService(catalogue=build_workflow_catalogue())
    with pytest.raises(DocumentContextError):
        center.get_document_context(in_memory_db, ctx, pid, doc.id)
    with pytest.raises(DocumentContextError):
        center.execute_workflow(in_memory_db, ctx, pid, WORKFLOW_ID, document_id=doc.id)

    assert in_memory_db.query(SemanticAnalysisRun).count() == 0
    assert in_memory_db.query(Finding).count() == 0


def test_cross_project_document_context_is_rejected_without_findings(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    pid_a, pid_b = str(uuid.uuid4()), str(uuid.uuid4())
    _project(in_memory_db, pid_a, "A")
    _project(in_memory_db, pid_b, "B")
    ctx_a = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid_a)
    ctx_b = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid_b)
    in_memory_db.commit()
    doc_b = DocumentService.ingest_document(
        in_memory_db, pid_b, "b.docx", _docx_bytes(), user_context=ctx_b
    )

    center = AutomationCenterService(catalogue=build_workflow_catalogue())
    with pytest.raises(DocumentContextError):
        center.get_document_context(in_memory_db, ctx_a, pid_a, doc_b.id)
    with pytest.raises(DocumentContextError):
        center.execute_workflow(
            in_memory_db, ctx_a, pid_a, WORKFLOW_ID, document_id=doc_b.id
        )

    assert in_memory_db.query(SemanticAnalysisRun).count() == 0
    assert in_memory_db.query(Finding).count() == 0


def test_legacy_external_input_workflow_remains_unlinked(
    in_memory_db, _make_user_context
):
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()

    result = _center(_ScriptedClient()).execute_workflow(
        in_memory_db,
        ctx,
        pid,
        WORKFLOW_ID,
        external_inputs={"filename": "legacy.docx", "content_b64": _docx_b64()},
    )
    assert result.is_success, result.error

    analysis = in_memory_db.query(SemanticAnalysisRun).one()
    assert analysis.document_id is None
    finding = in_memory_db.query(Finding).one()
    assert finding.document_id is None
    detail = _center(_ScriptedClient()).get_run(
        in_memory_db, ctx, pid, str(result.state.run_id)
    )
    assert detail.document_id is None
    assert detail.document_filename is None
