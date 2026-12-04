"""Integration test: full ISO document processing workflow with semantic analysis.

Runs the real four-node workflow (extract -> prepare -> chunk -> analyze) with a
real generated DOCX and a deterministic LLMClient-backed semantic analyzer. No
network access; the LLM is a scripted deterministic client used only to exercise
the wiring, not as evidence of real model quality.
"""

import base64
import io
import uuid

from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.runtime.composition import (
    ISO27001Runtime,
    build_workflow_catalogue,
    create_iso27001_runtime,
)
from iso_assistant.services.automation_center_service import AutomationCenterService

WORKFLOW_ID = "iso27001.document_processing"
_OPEN = "<<<DOCUMENT_TEXT\n"
_CLOSE = "\nDOCUMENT_TEXT>>>"


def _make_docx_b64() -> str:
    from docx import Document

    doc = Document()
    doc.add_paragraph("ISO 27001 Information Security Management System policy.")
    doc.add_paragraph("Access control is enforced for all information assets.")
    doc.add_paragraph("Risk assessments are reviewed annually by the ISMS team.")
    buf = io.BytesIO()
    doc.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


class _ScriptedClient:
    """Deterministic LLMClient that cites the first six characters of each chunk."""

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
        import json

        payload = json.dumps(
            {
                "summary": "Deterministic chunk summary.",
                "themes": ["access control"],
                "findings": [
                    {
                        "category": "CONFIRMED_INFORMATION",
                        "statement": "Chunk content confirmed.",
                        "local_start_offset": 0,
                        "local_end_offset": len(quote),
                        "source_quote": quote,
                        "justification": "Quote is the opening of the chunk.",
                        "requirement_refs": [],
                        "confidence": 0.7,
                    }
                ],
                "warnings": [],
            }
        )
        return LLMResponse(text=payload, model="fake-model", provider="fake")


def _make_project(db, project_id: str) -> None:
    db.add(Project(id=project_id, name="P", organization_name="Org", scope_description="s"))
    db.flush()


def test_full_workflow_with_semantic_analysis(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    client = _ScriptedClient()
    engine = SemanticAnalysisEngine(client, DEFAULT_ISO27001_PROFILE, model="fake-model")
    runtime = create_iso27001_runtime(SemanticDocumentAnalyzer(engine))
    center = AutomationCenterService(
        runtime=runtime, catalogue=build_workflow_catalogue()
    )

    result = center.execute_workflow(
        in_memory_db,
        user_context,
        project_id,
        WORKFLOW_ID,
        external_inputs={"filename": "policy.docx", "content_b64": _make_docx_b64()},
    )

    assert result.is_success, result.error
    assert set(result.node_outputs) == {"extract", "prepare", "chunk", "analyze"}
    analyze = result.node_outputs["analyze"]
    assert analyze.analyzed_chunk_count > 0
    assert analyze.finding_count == len(analyze.findings)
    assert client.calls > 0

    chunk_out = result.node_outputs["chunk"]
    for finding in analyze.findings:
        chunk = chunk_out.chunk_batch.chunks[finding.source_chunk_index]
        local_start = finding.source_start_offset - chunk.start_offset
        local_end = finding.source_end_offset - chunk.start_offset
        assert chunk.text[local_start:local_end] == finding.source_quote


def test_workflow_analysis_fails_closed_without_analyzer(in_memory_db, _make_user_context):
    """No analyzer registered -> analyze node fails, no false success."""
    from iso_assistant.automation.bootstrap import create_default_registry
    from iso_assistant.automation.tasks.iso27001.document_analysis import (
        register_analyzer,
    )

    register_analyzer(None)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = create_default_registry()
    runtime = ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
    )
    center = AutomationCenterService(
        runtime=runtime, catalogue=build_workflow_catalogue()
    )
    result = center.execute_workflow(
        in_memory_db,
        user_context,
        project_id,
        WORKFLOW_ID,
        external_inputs={"filename": "policy.docx", "content_b64": _make_docx_b64()},
    )
    assert not result.is_success
    assert result.error is not None
    assert result.error.node_id == "analyze"