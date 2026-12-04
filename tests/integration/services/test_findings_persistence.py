"""Integration tests: SemanticAnalysisResult -> Findings/Evidence persistence.

Exercises the real AutomationService path with a deterministic LLMClient-backed
semantic analyzer and a real generated DOCX. No network access.
"""

import base64
import io
import json
import uuid

from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    Evidence,
    EvidenceSourceLocation,
    Finding,
    Project,
    SemanticAnalysisRun,
)
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.runtime.composition import (
    build_workflow_catalogue,
    create_iso27001_runtime,
)
from iso_assistant.services.automation_center_service import AutomationCenterService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.findings_service import FindingsService

WORKFLOW_ID = "iso27001.document_processing"
_OPEN = "<<<DOCUMENT_TEXT\n"
_CLOSE = "\nDOCUMENT_TEXT>>>"


def _make_docx_b64() -> str:
    from docx import Document

    doc = Document()
    doc.add_paragraph("ISO 27001 Information Security Management System policy.")
    doc.add_paragraph("Access control is enforced for all information assets.")
    buf = io.BytesIO()
    doc.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


class _ScriptedClient:
    provider_name = "fake"

    def __init__(self):
        self.calls = 0

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls += 1
        text = request.prompt
        start = text.index(_OPEN) + len(_OPEN)
        end = text.index(_CLOSE)
        chunk_text = text[start:end]
        quote = chunk_text[:6]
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


def _project(db, pid):
    db.add(Project(id=pid, name="P", organization_name="O", scope_description="s"))
    db.flush()


def _center():
    client = _ScriptedClient()
    engine = SemanticAnalysisEngine(client, DEFAULT_ISO27001_PROFILE, model="fake")
    runtime = create_iso27001_runtime(SemanticDocumentAnalyzer(engine))
    return AutomationCenterService(runtime=runtime, catalogue=build_workflow_catalogue())


def test_analysis_persists_findings_and_evidence(in_memory_db, _make_user_context):
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()

    center = _center()
    result = center.execute_workflow(
        in_memory_db,
        ctx,
        pid,
        WORKFLOW_ID,
        external_inputs={"filename": "policy.docx", "content_b64": _make_docx_b64()},
    )
    assert result.is_success, result.error
    assert result.observer_errors == ()

    findings = in_memory_db.query(Finding).filter(Finding.project_id == pid).all()
    assert findings, "expected persisted findings"
    assert all(f.status == FindingStatus.NEW.value for f in findings)
    evidence = in_memory_db.query(Evidence).filter(Evidence.project_id == pid).all()
    assert evidence
    # Evidence offsets are absolute and quotes are non-empty.
    for ev in evidence:
        assert ev.end_offset > ev.start_offset
        assert ev.source_quote


def test_findings_visible_through_service(in_memory_db, _make_user_context):
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()

    _center().execute_workflow(
        in_memory_db,
        ctx,
        pid,
        WORKFLOW_ID,
        external_inputs={"filename": "policy.docx", "content_b64": _make_docx_b64()},
    )
    views = FindingsService.list_findings(in_memory_db, ctx, pid)
    assert views
    assert views[0].evidence


def test_observer_error_does_not_lose_findings(in_memory_db, _make_user_context):
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()

    class _FailFinish:
        def on_workflow_start(self, state):
            pass

        def on_node_start(self, node_state, ctx):
            pass

        def on_node_success(self, node_state, output, ctx):
            pass

        def on_node_failure(self, node_state, error, ctx, stage="execution"):
            pass

        def on_workflow_finish(self, result):
            raise RuntimeError("observer finish boom")

    from iso_assistant.automation.bootstrap import create_default_registry
    from iso_assistant.automation.execution import (
        InputResolver,
        SequentialWorkflowExecutor,
    )
    from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
    from iso_assistant.runtime.composition import ISO27001Runtime

    registry = create_default_registry()
    runtime = ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry, observer=_FailFinish()),
    )
    # Register the analyzer globally for the default registry handlers.
    from iso_assistant.automation.tasks.iso27001.document_analysis import (
        register_analyzer,
    )

    client = _ScriptedClient()
    engine = SemanticAnalysisEngine(client, DEFAULT_ISO27001_PROFILE, model="fake")
    register_analyzer(SemanticDocumentAnalyzer(engine))
    try:
        center = AutomationCenterService(runtime=runtime, catalogue=build_workflow_catalogue())
        result = center.execute_workflow(
            in_memory_db,
            ctx,
            pid,
            WORKFLOW_ID,
            external_inputs={"filename": "policy.docx", "content_b64": _make_docx_b64()},
        )
    finally:
        register_analyzer(None)

    assert result.is_success
    assert any(e.event_name == "on_workflow_finish" for e in result.observer_errors)
    # Findings were still persisted despite the observer failure.
    assert in_memory_db.query(Finding).filter(Finding.project_id == pid).count() >= 1


def test_findings_failure_does_not_remove_workflow(
    in_memory_db, _make_user_context, monkeypatch
):
    """Risk #2: a findings-persistence error must not damage the workflow run."""

    from iso_assistant.db.models import WorkflowRun

    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()

    def boom(*args, **kwargs):
        raise RuntimeError("synthetic findings persistence failure")

    monkeypatch.setattr(
        FindingsService, "persist_records", staticmethod(boom)
    )
    result = _center().execute_workflow(
        in_memory_db,
        ctx,
        pid,
        WORKFLOW_ID,
        external_inputs={"filename": "policy.docx", "content_b64": _make_docx_b64()},
    )
    assert result.is_success
    assert any(e.event_name == "findings_persistence" for e in result.observer_errors)
    # The workflow run committed by the observer is intact.
    assert in_memory_db.query(WorkflowRun).filter(WorkflowRun.project_id == pid).count() == 1


def test_persisted_document_handoff_links_analysis_findings_and_evidence(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    """A document ID alone is enough; the service loads persisted content."""

    from iso_assistant.config import settings

    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    content = base64.b64decode(_make_docx_b64())
    document = DocumentService.ingest_document(
        in_memory_db,
        pid,
        "policy.docx",
        content,
        user_context=ctx,
    )
    in_memory_db.commit()

    result = _center().execute_workflow(
        in_memory_db,
        ctx,
        pid,
        WORKFLOW_ID,
        document_id=document.id,
    )
    assert result.is_success, result.error
    assert result.observer_errors == ()

    analysis = (
        in_memory_db.query(SemanticAnalysisRun)
        .filter(
            SemanticAnalysisRun.project_id == pid,
            SemanticAnalysisRun.document_id == document.id,
        )
        .one()
    )
    assert analysis.workflow_run_id == str(result.state.run_id)

    finding = (
        in_memory_db.query(Finding)
        .filter(
            Finding.project_id == pid,
            Finding.document_id == document.id,
            Finding.analysis_id == analysis.analysis_id,
        )
        .one()
    )
    assert finding.workflow_run_id == analysis.workflow_run_id

    evidence = in_memory_db.query(Evidence).filter(Evidence.finding_id == finding.id).all()
    assert evidence
    assert all(e.document_id == document.id for e in evidence)

    locations = (
        in_memory_db.query(EvidenceSourceLocation)
        .filter(EvidenceSourceLocation.evidence_id.in_([e.id for e in evidence]))
        .all()
    )
    assert locations
    assert all(loc.document_id == document.id for loc in locations)

    detail = _center().get_run(
        in_memory_db, ctx, pid, str(result.state.run_id)
    )
    assert detail.document_id == document.id
    assert detail.document_filename == document.filename

    views = FindingsService.list_findings(in_memory_db, ctx, pid)
    assert views
    assert views[0].document_id == document.id
    assert views[0].document_filename == document.filename
    assert views[0].workflow_run_id == analysis.workflow_run_id