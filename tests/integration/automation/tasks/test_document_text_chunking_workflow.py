"""Integration test for the two-node ISO 27001 document workflow.

Node 1: iso27001.document_text_preparation (normalizes text)
Node 2: iso27001.document_text_chunking (splits text into ordered chunks)

Verifies the full execution path:
  WorkflowDefinition -> WorkflowCompiler -> CompiledPlan ->
  SequentialWorkflowExecutor -> ExecutionResult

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
from iso_assistant.automation.tasks.iso27001.document_chunk import DocumentChunk
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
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
# Helper: build and execute a two-node prepare → chunk workflow
# ---------------------------------------------------------------------------

def _execute_prepare_chunk_workflow(
    pdf_bytes: bytes,
    filename: str = "access_control.pdf",
    chunk_size: int = 100,
    chunk_overlap: int = 10,
) -> tuple[ExecutionResult, TaskRegistry, WorkflowDefinition, CompiledPlan]:
    """Register both handlers, compile, and execute a two-node workflow."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-doc-prepare-chunk",
        name="Document Preparation + Chunking",
        version="1.0.0",
        description="Normalizes text then chunks it.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value=filename),
                    "raw_text": LiteralInput(value=""),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=chunk_size),
                    "chunk_overlap": LiteralInput(value=chunk_overlap),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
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

def test_prepare_chunk_workflow_succeeds():
    _make_pdf_bytes(
        content="Quarterly access reviews are mandatory. " * 20
    )
    # We pass raw_text directly as a literal since extraction is a separate task.
    # For this integration test we override the prepare node's raw_text input.
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    raw_text = "Quarterly access reviews are mandatory. " * 20
    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-success",
        name="Prepare + Chunk Success",
        version="1.0.0",
        description="Normalizes text then chunks it.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="access_control.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # Both nodes succeeded
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("chunk").status == NodeRunStatus.SUCCEEDED

    # Both outputs present
    assert "prepare" in result.node_outputs
    assert "chunk" in result.node_outputs

    prepare_output = result.node_outputs["prepare"]
    assert isinstance(prepare_output, DocumentTextPreparationOutput)

    chunk_output = result.node_outputs["chunk"]
    assert isinstance(chunk_output, DocumentTextChunkingOutput)
    assert chunk_output.filename == "access_control.pdf"
    assert chunk_output.chunk_count == len(chunk_output.chunk_batch.chunks)
    assert chunk_output.original_character_count == len(
        prepare_output.prepared_text
    )
    assert chunk_output.is_empty == prepare_output.is_empty

    # Every chunk references valid source substring
    for chunk in chunk_output.chunk_batch.chunks:
        assert isinstance(chunk, DocumentChunk)
        assert chunk.start_offset < chunk.end_offset
        assert chunk.character_count == len(chunk.text)
        assert (
            prepare_output.prepared_text[chunk.start_offset:chunk.end_offset]
            == chunk.text
        )

    # Last chunk ends at source text length
    if chunk_output.chunk_batch.chunks:
        assert chunk_output.chunk_batch.chunks[-1].end_offset == len(
            prepare_output.prepared_text
        )


def test_prepare_chunk_workflow_prepared_text_via_node_output_reference():
    """prepared_text must come from prepare node via NodeOutputReference."""
    raw_text = "Access control policy text with multiple sentences here. " * 10
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-ref",
        name="Prepare + Chunk Reference Test",
        version="1.0.0",
        description="Verifies NodeOutputReference for prepared_text.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=50),
                    "chunk_overlap": LiteralInput(value=5),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.SUCCEEDED

    prepare_output = result.node_outputs["prepare"]
    chunk_output = result.node_outputs["chunk"]

    # Chunking output should reflect the prepared text from prepare node
    assert chunk_output.original_character_count == len(
        prepare_output.prepared_text
    )
    # Verify chunks are substrings of the prepared text
    for chunk in chunk_output.chunk_batch.chunks:
        assert (
            prepare_output.prepared_text[chunk.start_offset:chunk.end_offset]
            == chunk.text
        )


def test_prepare_chunk_workflow_configurable_chunk_params():
    """chunk_size and chunk_overlap are passed as LiteralInput."""
    raw_text = "Word " * 200  # 1000 chars
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-config",
        name="Prepare + Chunk Config Test",
        version="1.0.0",
        description="Verifies configurable chunk_size and chunk_overlap.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="config.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=200),
                    "chunk_overlap": LiteralInput(value=20),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.SUCCEEDED
    chunk_output = result.node_outputs["chunk"]
    assert chunk_output.chunk_count > 1

    # With overlap=20, adjacent chunks should overlap
    for i in range(len(chunk_output.chunk_batch.chunks) - 1):
        prev = chunk_output.chunk_batch.chunks[i]
        nxt = chunk_output.chunk_batch.chunks[i + 1]
        assert nxt.start_offset < prev.end_offset


def test_prepare_chunk_workflow_empty_prepared_text():
    """Empty prepared text produces successful workflow with zero chunks."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-empty",
        name="Prepare + Chunk Empty Test",
        version="1.0.0",
        description="Empty text produces zero chunks.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="empty.pdf"),
                    "raw_text": LiteralInput(value=""),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success

    prepare_output = result.node_outputs["prepare"]
    assert prepare_output.is_empty is True
    assert prepare_output.prepared_text == ""

    chunk_output = result.node_outputs["chunk"]
    assert chunk_output.chunk_batch.chunks == []
    assert chunk_output.chunk_count == 0
    assert chunk_output.is_empty is True


# ---------------------------------------------------------------------------
# Integration tests - error scenarios
# ---------------------------------------------------------------------------

def test_prepare_failure_skips_chunking():
    """Preparation failure → chunking node not executed, workflow FAILED."""
    # Use invalid raw_text type? Actually prepare handler doesn't fail on text content.
    # Instead, register a failing prepare handler.
    def failing_prepare_handler(
        context: ExecutionContext,
        input_model: DocumentTextPreparationInput,
    ) -> DocumentTextPreparationOutput:
        raise RuntimeError("prepare handler failure")

    registry = TaskRegistry()

    failing_prepare_meta = TaskMetadata(
        task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
        version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
        name="Failing Document Text Preparation",
        description="Fails on purpose.",
        input_schema=DocumentTextPreparationInput,
        output_schema=DocumentTextPreparationOutput,
        required_permissions=[],
        retry_policy=None,
        handler=failing_prepare_handler,
    )
    registry.register(failing_prepare_meta)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-fail",
        name="Prepare Failure Test",
        version="1.0.0",
        description="Prepare fails, chunk skipped.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=failing_prepare_meta.task_type,
                task_version=failing_prepare_meta.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value="some text"),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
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

    # Chunk node was not executed
    assert result.state.node_state("chunk").status == NodeRunStatus.PENDING
    assert "chunk" not in result.node_outputs


def test_chunk_failure_prepare_succeeded():
    """Chunking failure → workflow FAILED, prepare stays SUCCEEDED."""

    def failing_chunk_handler(
        context: ExecutionContext,
        input_model: DocumentTextChunkingInput,
    ) -> DocumentTextChunkingOutput:
        raise RuntimeError("chunk handler failure")

    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)

    failing_chunk_meta = TaskMetadata(
        task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
        version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
        name="Failing Document Text Chunking",
        description="Fails on purpose.",
        input_schema=DocumentTextChunkingInput,
        output_schema=DocumentTextChunkingOutput,
        required_permissions=[],
        retry_policy=None,
        handler=failing_chunk_handler,
    )
    registry.register(failing_chunk_meta)

    raw_text = "Some text to prepare and then fail chunking. " * 10
    definition = WorkflowDefinition(
        workflow_id="wf-chunk-fail",
        name="Chunk Failure Test",
        version="1.0.0",
        description="Chunk fails, prepare stays succeeded.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=failing_chunk_meta.task_type,
                task_version=failing_chunk_meta.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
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
    assert result.error.node_id == "chunk"

    # Prepare succeeded
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert "prepare" in result.node_outputs
    # Chunk failed
    assert result.state.node_state("chunk").status == NodeRunStatus.FAILED
    assert "chunk" not in result.node_outputs


# ---------------------------------------------------------------------------
# Integration tests - compiler validation
# ---------------------------------------------------------------------------

def test_compiler_rejects_unknown_output_field():
    """Referencing a non-existent output field on prepare is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-chunk-bad-field",
        name="Chunk Bad Output Field Test",
        version="1.0.0",
        description="References a non-existent output field.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value="some text"),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="nonexistent_field"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    with pytest.raises(WorkflowCompilationError):
        compiler.compile(definition)


def test_compiler_rejects_non_ancestor_reference():
    """Referencing a node that is not an ancestor is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-chunk-non-ancestor",
        name="Chunk Non-Ancestor Reference Test",
        version="1.0.0",
        description="References a node that is not an ancestor.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value="some text"),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="nonexistent_node", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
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
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    with pytest.raises(UnknownTaskError):
        registry.get("nonexistent.task", "1.0.0")
