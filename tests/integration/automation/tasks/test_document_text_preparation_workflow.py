"""Integration test for the two-node ISO 27001 document workflow.

Verifies the full execution path:
  WorkflowDefinition -> WorkflowCompiler -> CompiledPlan ->
  SequentialWorkflowExecutor -> ExecutionResult

Node 1: iso27001.document_extraction (extracts raw_text from PDF/DOCX/XLSX)
Node 2: iso27001.document_text_preparation (normalizes raw_text via NodeOutputReference)

Uses the real handlers, TaskRegistry, compiler, and sequential executor.
No mocks, no bypasses.
"""

import base64
import io
import uuid

import docx
import pytest
from reportlab.pdfgen import canvas

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import UnknownTaskError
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
    DocumentExtractionOutput,
)
from iso_assistant.automation.tasks.iso27001.document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationInput,
    DocumentTextPreparationOutput,
)
from iso_assistant.automation.workflow import (
    CompiledPlan,
    LiteralInput,
    NodeOutputReference,
    WorkflowCompilationError,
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
    )


# ---------------------------------------------------------------------------
# Helper: build and execute a two-node workflow
# ---------------------------------------------------------------------------

def _execute_two_node_workflow(
    pdf_bytes: bytes,
    filename: str = "access_control.pdf",
) -> tuple[ExecutionResult, TaskRegistry, WorkflowDefinition, CompiledPlan]:
    """Register both handlers, compile, and execute a two-node workflow."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-doc-extract-prepare",
        name="Document Extraction + Preparation",
        version="1.0.0",
        description="Extracts text then normalizes it.",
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
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value=filename),
                    "raw_text": NodeOutputReference(
                        node_id="extract", output_field="raw_text"
                    ),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="extract",
                target_node_id="prepare",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    return result, registry, definition, plan


# ---------------------------------------------------------------------------
# Integration tests - success
# ---------------------------------------------------------------------------

def test_two_node_workflow_succeeds():
    pdf_bytes = _make_pdf_bytes(content="Mandatory quarterly access reviews.")
    result, _registry, _definition, _plan = _execute_two_node_workflow(pdf_bytes)

    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # Both nodes succeeded
    assert result.state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED

    # Both outputs present
    assert "extract" in result.node_outputs
    assert "prepare" in result.node_outputs

    extract_output = result.node_outputs["extract"]
    assert isinstance(extract_output, DocumentExtractionOutput)
    assert extract_output.extraction_status == "SUCCESS"
    assert "Mandatory quarterly access reviews" in extract_output.raw_text

    prepare_output = result.node_outputs["prepare"]
    assert isinstance(prepare_output, DocumentTextPreparationOutput)
    assert prepare_output.filename == "access_control.pdf"
    assert prepare_output.prepared_text == extract_output.raw_text
    assert prepare_output.original_character_count == len(extract_output.raw_text)
    assert prepare_output.prepared_character_count == len(prepare_output.prepared_text)
    assert prepare_output.word_count > 0
    assert prepare_output.is_empty is False


def test_two_node_workflow_raw_text_via_node_output_reference():
    """raw_text must come from node_1's output, not a literal."""
    pdf_bytes = _make_pdf_bytes(content="Access control policy text.")
    result, _registry, _definition, _plan = _execute_two_node_workflow(pdf_bytes)

    assert result.status == WorkflowRunStatus.SUCCEEDED

    prepare_output = result.node_outputs["prepare"]
    extract_output = result.node_outputs["extract"]

    # The prepared text must match the extracted raw_text exactly
    assert prepare_output.prepared_text == extract_output.raw_text
    assert "Access control policy text" in prepare_output.prepared_text


def test_two_node_workflow_docx():
    docx_bytes = _make_docx_bytes()
    result, _registry, _definition, _plan = _execute_two_node_workflow(
        docx_bytes, filename="incident_sop.docx"
    )

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success

    prepare_output = result.node_outputs["prepare"]
    assert isinstance(prepare_output, DocumentTextPreparationOutput)
    assert "Incident Management SOP" in prepare_output.prepared_text


# ---------------------------------------------------------------------------
# Integration tests - error scenarios
# ---------------------------------------------------------------------------

def test_first_node_failure_marks_workflow_failed():
    """Corrupted PDF makes node 1 fail; node 2 is not executed."""
    corrupted_pdf = b"%PDF-1.4\nCorrupted byte stream without xref table."
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-node1-fail",
        name="Node 1 Failure Test",
        version="1.0.0",
        description="Node 1 fails, node 2 should not run.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="corrupt.pdf"),
                    "content_b64": LiteralInput(value=_b64(corrupted_pdf)),
                },
            ),
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="corrupt.pdf"),
                    "raw_text": NodeOutputReference(
                        node_id="extract", output_field="raw_text"
                    ),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="extract",
                target_node_id="prepare",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.FAILED
    assert not result.is_success
    assert result.error is not None
    assert isinstance(result.error, ExecutionErrorInfo)
    assert result.error.node_id == "extract"

    # Node 1 is FAILED
    assert result.state.node_state("extract").status == NodeRunStatus.FAILED
    # Node 2 was never started (no output)
    assert "prepare" not in result.node_outputs


def test_second_node_failure_marks_workflow_failed_first_succeeded():
    """A failing handler for node 2 makes workflow FAILED; node 1 stays SUCCEEDED."""

    def failing_handler(
        context: ExecutionContext,
        input_model: DocumentTextPreparationInput,
    ) -> DocumentTextPreparationOutput:
        raise RuntimeError("preparation handler failure")

    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    failing_meta = TaskMetadata(
        task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
        version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
        name="Failing Document Text Preparation",
        description="Fails on purpose.",
        input_schema=DocumentTextPreparationInput,
        output_schema=DocumentTextPreparationOutput,
        required_permissions=[],
        retry_policy=None,
        handler=failing_handler,
    )
    registry.register(failing_meta)

    pdf_bytes = _make_pdf_bytes(content="Mandatory quarterly access reviews.")
    definition = WorkflowDefinition(
        workflow_id="wf-node2-fail",
        name="Node 2 Failure Test",
        version="1.0.0",
        description="Node 2 fails, node 1 stays succeeded.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
            WorkflowNode(
                node_id="prepare",
                task_type=failing_meta.task_type,
                task_version=failing_meta.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": NodeOutputReference(
                        node_id="extract", output_field="raw_text"
                    ),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="extract",
                target_node_id="prepare",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.FAILED
    assert not result.is_success
    assert result.error is not None
    assert isinstance(result.error, ExecutionErrorInfo)
    assert result.error.node_id == "prepare"

    # Node 1 succeeded
    assert result.state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert "extract" in result.node_outputs
    # Node 2 failed, no output
    assert result.state.node_state("prepare").status == NodeRunStatus.FAILED
    assert "prepare" not in result.node_outputs


# ---------------------------------------------------------------------------
# Integration tests - compiler validation
# ---------------------------------------------------------------------------

def test_compiler_rejects_unknown_output_field():
    """Referencing a non-existent output field on node 1 is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)

    pdf_bytes = _make_pdf_bytes()
    definition = WorkflowDefinition(
        workflow_id="wf-bad-field",
        name="Bad Output Field Test",
        version="1.0.0",
        description="References a non-existent output field.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": NodeOutputReference(
                        node_id="extract", output_field="nonexistent_field"
                    ),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="extract",
                target_node_id="prepare",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    with pytest.raises(WorkflowCompilationError):
        compiler.compile(definition)


def test_compiler_rejects_non_ancestor_reference():
    """Referencing a node that is not an ancestor is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)

    pdf_bytes = _make_pdf_bytes()
    definition = WorkflowDefinition(
        workflow_id="wf-non-ancestor",
        name="Non-Ancestor Reference Test",
        version="1.0.0",
        description="References a node that is not an ancestor.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": NodeOutputReference(
                        node_id="nonexistent_node", output_field="raw_text"
                    ),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    with pytest.raises(WorkflowCompilationError):
        compiler.compile(definition)


def test_unknown_task_type_rejected():
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)

    with pytest.raises(UnknownTaskError):
        registry.get("nonexistent.task", "1.0.0")
