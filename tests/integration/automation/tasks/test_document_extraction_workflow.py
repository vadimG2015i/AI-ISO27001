"""Integration test for the ISO 27001 document extraction workflow.

Verifies the full execution path:
  WorkflowDefinition -> WorkflowCompiler -> CompiledPlan ->
  SequentialWorkflowExecutor -> ExecutionResult

Uses the real document extraction handler, the real TaskRegistry, the real
compiler, and the real sequential executor. No mocks, no bypasses.
"""

import base64
import io
import uuid

import docx
import pytest
from reportlab.pdfgen import canvas

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.execution import SequentialWorkflowExecutor
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeRunStatus,
    WorkflowRunStatus,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001.document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
from iso_assistant.automation.workflow import (
    CompiledPlan,
    LiteralInput,
    WorkflowCompiler,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)

# ---------------------------------------------------------------------------
# Synthetic document generators
# ---------------------------------------------------------------------------

def _make_pdf_bytes(content: str = "Quarterly access reviews are mandatory.") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setTitle("Access Control Policy")
    c.drawString(72, 750, "Access Control Policy")
    c.drawString(72, 720, content)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    doc = docx.Document()
    doc.add_heading("Incident Management SOP", level=1)
    doc.add_paragraph("This policy defines incident severity categories.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        correlation_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Helper: build a single-node workflow and execute it
# ---------------------------------------------------------------------------

def _execute_workflow(
    pdf_bytes: bytes,
    filename: str = "access_control.pdf",
) -> tuple[ExecutionResult, TaskRegistry, WorkflowDefinition, CompiledPlan]:
    """Register the handler, compile, and execute a single-node workflow."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-doc-extract-1",
        name="Document Extraction Workflow",
        version="1.0.0",
        description="Extracts text from an ISO 27001 compliance document.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value=filename),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    return result, registry, definition, plan


# ---------------------------------------------------------------------------
# Integration tests - success
# ---------------------------------------------------------------------------

def test_full_workflow_pdf_extraction_succeeds():
    pdf_bytes = _make_pdf_bytes(content="Mandatory quarterly access reviews.")
    result, _registry, _definition, _plan = _execute_workflow(pdf_bytes)

    # Workflow completed successfully
    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # Node completed successfully
    node_state = result.state.node_state("extract")
    assert node_state.status == NodeRunStatus.SUCCEEDED

    # Output is present and correctly typed
    assert "extract" in result.node_outputs
    output = result.node_outputs["extract"]
    assert isinstance(output, DocumentExtractionOutput)
    assert output.filename == "access_control.pdf"
    assert output.file_type == "PDF"
    assert output.extraction_status == "SUCCESS"
    assert "Mandatory quarterly access reviews" in output.raw_text
    assert output.character_count > 0
    assert output.word_count > 0
    assert output.page_count >= 1


def test_full_workflow_docx_extraction_succeeds():
    docx_bytes = _make_docx_bytes()
    pdf_bytes = docx_bytes  # reuse bytes, just change filename
    result, _registry, _definition, _plan = _execute_workflow(
        pdf_bytes, filename="incident_sop.docx"
    )

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    output = result.node_outputs["extract"]
    assert isinstance(output, DocumentExtractionOutput)
    assert output.file_type == "DOCX"
    assert output.extraction_status == "SUCCESS"
    assert "Incident Management SOP" in output.raw_text


# ---------------------------------------------------------------------------
# Integration tests - error scenario
# ---------------------------------------------------------------------------

def test_full_workflow_corrupted_document_fails():
    corrupted_pdf = b"%PDF-1.4\nCorrupted byte stream without xref table."
    result, _registry, _definition, _plan = _execute_workflow(
        corrupted_pdf, filename="corrupt.pdf"
    )

    # Workflow failed
    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.FAILED
    assert not result.is_success

    # Error is structured
    assert result.error is not None
    assert isinstance(result.error, ExecutionErrorInfo)
    assert result.error.node_id == "extract"
    assert "DocumentExtractionError" in result.error.exception_type or "ValueError" in result.error.exception_type
    assert "extraction" in result.error.message.lower() or "failed" in result.error.message.lower()

    # Node is FAILED
    node_state = result.state.node_state("extract")
    assert node_state.status == NodeRunStatus.FAILED

    # No outputs for failed node
    assert "extract" not in result.node_outputs


# ---------------------------------------------------------------------------
# Integration tests - registry and compilation
# ---------------------------------------------------------------------------

def test_handler_registered_and_retrievable():
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    meta = registry.get("iso27001.document_extraction", "1.0.0")
    assert meta is DOCUMENT_EXTRACTION_METADATA
    assert meta.handler is not None
    assert callable(meta.handler)


def test_unknown_task_type_rejected():
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    from iso_assistant.automation.errors import UnknownTaskError
    with pytest.raises(UnknownTaskError):
        registry.get("nonexistent.task", "1.0.0")


def test_compiler_produces_compiled_plan():
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-compile-test",
        name="Compile Test",
        version="1.0.0",
        description="Compilation test.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "content_b64": LiteralInput(value=_b64(b"dummy")),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    assert isinstance(plan, CompiledPlan)
    assert plan.workflow_id == "wf-compile-test"
    assert len(plan.nodes) == 1
    assert plan.nodes[0].node_id == "extract"
    assert plan.nodes[0].task_type == "iso27001.document_extraction"
    assert plan.nodes[0].task_version == "1.0.0"
    assert "filename" in plan.nodes[0].input_mapping
    assert "content_b64" in plan.nodes[0].input_mapping


def test_execution_context_fields_preserved():
    """The ExecutionContext passed to the executor flows through to node_context.

    Registers a capturing handler that stores the ExecutionContext it receives,
    runs it through the real TaskRegistry, WorkflowCompiler, and
    SequentialWorkflowExecutor, then verifies all five context fields match the
    original values.
    """

    captured: dict[str, ExecutionContext] = {}

    def capturing_handler(
        context: ExecutionContext, input_model: DocumentExtractionInput
    ) -> DocumentExtractionOutput:
        captured["context"] = context
        return extract_document_handler(context, input_model)

    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="iso27001.document_extraction",
        version="1.0.0",
        name="Document Text Extraction",
        description="Extracts text content from ISO 27001 compliance documents.",
        input_schema=DocumentExtractionInput,
        output_schema=DocumentExtractionOutput,
        required_permissions=[],
        retry_policy=None,
        handler=capturing_handler,
    )
    registry.register(meta)

    pdf_bytes = _make_pdf_bytes()
    run_id = uuid.uuid4()
    task_run_id = uuid.uuid4()
    project_id = uuid.uuid4()
    actor_user_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    definition = WorkflowDefinition(
        workflow_id="wf-doc-extract-ctx",
        name="Document Extraction Context Test",
        version="1.0.0",
        description="Verifies ExecutionContext passes through the executor.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type="iso27001.document_extraction",
                task_version="1.0.0",
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    context = ExecutionContext(
        run_id=run_id,
        task_run_id=task_run_id,
        project_id=project_id,
        actor_user_id=actor_user_id,
        correlation_id=correlation_id,
    )
    result = executor.execute(plan, context)

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    ctx = captured["context"]
    assert ctx is not None
    assert ctx.run_id == run_id
    # task_run_id is regenerated per node execution, so it differs from the
    # workflow-level context's task_run_id.
    assert isinstance(ctx.task_run_id, uuid.UUID)
    assert ctx.task_run_id is not None
    assert ctx.project_id == project_id
    assert ctx.actor_user_id == actor_user_id
    assert ctx.correlation_id == correlation_id


# ---------------------------------------------------------------------------
# Integration tests - multi-node task identity
# ---------------------------------------------------------------------------


def test_multi_node_workflow_task_run_id_unique_per_node():
    """Each node in a multi-node workflow gets a unique task_run_id but shared run_id.

    Verifies:
      - run_id is shared across all nodes of the same workflow.
      - task_run_id is unique per node execution.
      - each task_run_id is a valid UUID.
      - project_id, actor_user_id, correlation_id flow through unchanged.
    """
    captured_contexts: list[ExecutionContext] = []

    def capturing_handler(
        context: ExecutionContext, input_model: DocumentExtractionInput
    ) -> DocumentExtractionOutput:
        captured_contexts.append(context)
        return extract_document_handler(context, input_model)

    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="iso27001.document_extraction",
        version="1.0.0",
        name="Document Text Extraction",
        description="Extracts text content from ISO 27001 compliance documents.",
        input_schema=DocumentExtractionInput,
        output_schema=DocumentExtractionOutput,
        required_permissions=[],
        retry_policy=None,
        handler=capturing_handler,
    )
    registry.register(meta)

    pdf_bytes = _make_pdf_bytes()
    run_id = uuid.uuid4()
    task_run_id = uuid.uuid4()
    project_id = uuid.uuid4()
    actor_user_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    definition = WorkflowDefinition(
        workflow_id="wf-multi-node-task-id",
        name="Multi Node Task Identity Test",
        version="1.0.0",
        description="Verifies unique task_run_id per node.",
        nodes=(
            WorkflowNode(
                node_id="extract-1",
                task_type="iso27001.document_extraction",
                task_version="1.0.0",
                input_mapping={
                    "filename": LiteralInput(value="policy1.pdf"),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
            WorkflowNode(
                node_id="extract-2",
                task_type="iso27001.document_extraction",
                task_version="1.0.0",
                input_mapping={
                    "filename": LiteralInput(value="policy2.pdf"),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="extract-1",
                target_node_id="extract-2",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    context = ExecutionContext(
        run_id=run_id,
        task_run_id=task_run_id,
        project_id=project_id,
        actor_user_id=actor_user_id,
        correlation_id=correlation_id,
    )
    result = executor.execute(plan, context)

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # Both nodes executed
    assert len(captured_contexts) == 2

    # Shared run_id across nodes
    for ctx in captured_contexts:
        assert ctx.run_id == run_id
        assert ctx.project_id == project_id
        assert ctx.actor_user_id == actor_user_id
        assert ctx.correlation_id == correlation_id

    # Unique task_run_id per node
    task_run_ids = {ctx.task_run_id for ctx in captured_contexts}
    assert len(task_run_ids) == 2

    # Each task_run_id is a valid UUID
    for ctx in captured_contexts:
        assert isinstance(ctx.task_run_id, uuid.UUID)
