"""Integration test for the three-node ISO 27001 document analysis workflow.

Node 1: iso27001.document_text_preparation (normalizes text)
Node 2: iso27001.document_text_chunking (splits text into ordered chunks)
Node 3: iso27001.document_analysis (analyzes chunks for findings)

Verifies the full execution path via NodeOutputReference data flow,
including DocumentChunkBatch passed from chunking to analysis.

Uses the real handlers, TaskRegistry, compiler, and sequential executor.
A stub DocumentAnalyzer is registered; no other mocks or bypasses.
"""

import uuid
from typing import ClassVar

import pytest

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.execution import SequentialWorkflowExecutor
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeRunStatus,
    WorkflowRunStatus,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DOCUMENT_ANALYSIS_METADATA,
    DocumentFinding,
    FindingType,
    register_analyzer,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
)
from iso_assistant.automation.tasks.iso27001.document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationOutput,
)
from iso_assistant.automation.workflow import (
    LiteralInput,
    NodeOutputReference,
    WorkflowCompilationError,
    WorkflowCompiler,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Stub analyzer
# ---------------------------------------------------------------------------

class _StubAnalyzer:
    """Analyzer that returns a CONTROL_DESCRIPTION finding for each chunk containing 'access'.

    Stores every chunk list it receives so tests can verify that the exact
    DocumentChunk objects flow through NodeOutputReference.
    """

    received_chunks: ClassVar[list[list[DocumentChunk]]] = []

    def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentFinding]:
        self.received_chunks.append(list(chunks))
        findings: list[DocumentFinding] = []
        for chunk in chunks:
            text = chunk.text.lower()
            if "access" in text:
                idx = text.index("access")
                actual_quote = chunk.text[idx : idx + len("access")]
                findings.append(
                    DocumentFinding(
                        finding_id=f"finding-{chunk.chunk_index}",
                        finding_type=FindingType.CONTROL_DESCRIPTION,
                        statement="Access control requirement detected",
                        source_filename="policy.pdf",
                        source_chunk_index=chunk.chunk_index,
                        source_start_offset=chunk.start_offset + idx,
                        source_end_offset=chunk.start_offset + idx + len("access"),
                        source_quote=actual_quote,
                        confidence=0.9,
                    )
                )
        return findings


# ---------------------------------------------------------------------------
# Helper: build and execute the three-node prepare -> chunk -> analyze workflow
# ---------------------------------------------------------------------------

def _execute_prepare_chunk_analyze_workflow(
    raw_text: str,
    filename: str = "policy.pdf",
    chunk_size: int = 50,
    chunk_overlap: int = 5,
) -> tuple[ExecutionResult, TaskRegistry, WorkflowDefinition]:
    """Register all three handlers, register stub analyzer, compile, execute."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)

    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-prepare-chunk-analyze",
            name="Document Preparation + Chunking + Analysis",
            version="1.0.0",
            description="Normalizes text, chunks it, then analyzes chunks.",
            nodes=(
                WorkflowNode(
                    node_id="prepare",
                    task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                    task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                    input_mapping={
                        "filename": LiteralInput(value=filename),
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
                        "chunk_size": LiteralInput(value=chunk_size),
                        "chunk_overlap": LiteralInput(value=chunk_overlap),
                    },
                ),
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="prepare", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="chunk_batch"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
            ),
        )

        compiler = WorkflowCompiler(registry)
        plan = compiler.compile(definition)

        executor = SequentialWorkflowExecutor(registry)
        result = executor.execute(plan, _context())

        return result, registry, definition
    finally:
        register_analyzer(None)


# ---------------------------------------------------------------------------
# Integration tests - success
# ---------------------------------------------------------------------------

def test_prepare_chunk_analyze_workflow_succeeds():
    """Full three-node workflow succeeds with findings via NodeOutputReference."""
    raw_text = (
        "Access control is a fundamental requirement of ISO 27001. "
        "Organizations must implement access control policies. "
        "User access rights must be reviewed quarterly."
    )

    result, _registry, _definition = _execute_prepare_chunk_analyze_workflow(
        raw_text=raw_text
    )

    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # All three nodes succeeded
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("chunk").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("analyze").status == NodeRunStatus.SUCCEEDED

    # All outputs present
    assert "prepare" in result.node_outputs
    assert "chunk" in result.node_outputs
    assert "analyze" in result.node_outputs

    prepare_output = result.node_outputs["prepare"]
    assert isinstance(prepare_output, DocumentTextPreparationOutput)

    chunk_output = result.node_outputs["chunk"]
    assert isinstance(chunk_output, DocumentTextChunkingOutput)
    assert chunk_output.filename == "policy.pdf"
    assert chunk_output.chunk_count == len(chunk_output.chunk_batch.chunks)
    assert chunk_output.original_character_count == len(
        prepare_output.prepared_text
    )

    # Verify DocumentChunkBatch was produced by chunking
    assert isinstance(chunk_output.chunk_batch, DocumentChunkBatch)

    analyze_output = result.node_outputs["analyze"]
    assert analyze_output.filename == "policy.pdf"
    assert analyze_output.analyzed_chunk_count == len(
        chunk_output.chunk_batch.chunks
    )
    assert analyze_output.finding_count == len(analyze_output.findings)

    # Every finding references a valid chunk and quote matches
    for finding in analyze_output.findings:
        assert 0 <= finding.source_chunk_index < len(
            chunk_output.chunk_batch.chunks
        )
        chunk = chunk_output.chunk_batch.chunks[finding.source_chunk_index]
        local_start = finding.source_start_offset - chunk.start_offset
        local_end = finding.source_end_offset - chunk.start_offset
        assert chunk.text[local_start:local_end] == finding.source_quote


def test_prepare_chunk_analyze_workflow_chunk_batch_via_node_output_reference():
    """chunk_batch must flow from chunk node to analyze node via NodeOutputReference."""
    raw_text = "Access control policy text with multiple sentences here. " * 5

    # Clear any chunks received by previous tests via the class-level store
    _StubAnalyzer.received_chunks.clear()

    result, _registry, _definition = _execute_prepare_chunk_analyze_workflow(
        raw_text=raw_text
    )

    assert result.status == WorkflowRunStatus.SUCCEEDED

    chunk_output = result.node_outputs["chunk"]
    analyze_output = result.node_outputs["analyze"]

    # Analyzer must have received chunks via NodeOutputReference (not LiteralInput)
    assert len(_StubAnalyzer.received_chunks) >= 1
    received_chunks = _StubAnalyzer.received_chunks[-1]

    # Same count, order, chunk_index, text, start_offset, end_offset
    assert len(received_chunks) == len(chunk_output.chunk_batch.chunks)
    for received, expected in zip(received_chunks, chunk_output.chunk_batch.chunks):
        assert received is expected  # same DocumentChunk object, not a copy
        assert received.chunk_index == expected.chunk_index
        assert received.text == expected.text
        assert received.start_offset == expected.start_offset
        assert received.end_offset == expected.end_offset

    # Analyze received the exact same chunks from the chunk node via batch
    assert analyze_output.analyzed_chunk_count == len(
        chunk_output.chunk_batch.chunks
    )
    assert len(analyze_output.findings) <= len(chunk_output.chunk_batch.chunks)

    # Every finding's chunk exists in the chunk output batch
    chunk_indices = {c.chunk_index for c in chunk_output.chunk_batch.chunks}
    for finding in analyze_output.findings:
        assert finding.source_chunk_index in chunk_indices


def test_prepare_chunk_analyze_workflow_empty_text():
    """Empty raw text produces successful workflow with zero chunks and zero findings."""
    result, _registry, _definition = _execute_prepare_chunk_analyze_workflow(
        raw_text=""
    )

    assert result.status == WorkflowRunStatus.SUCCEEDED

    prepare_output = result.node_outputs["prepare"]
    assert prepare_output.is_empty is True

    chunk_output = result.node_outputs["chunk"]
    assert chunk_output.chunk_batch.chunks == []
    assert chunk_output.chunk_count == 0

    analyze_output = result.node_outputs["analyze"]
    assert analyze_output.analyzed_chunk_count == 0
    assert analyze_output.findings == []
    assert analyze_output.finding_count == 0


# ---------------------------------------------------------------------------
# Integration tests - error scenarios
# ---------------------------------------------------------------------------

def test_prepare_chunk_analyze_workflow_analyzer_not_registered():
    """Analysis fails when no analyzer is registered."""
    raw_text = "Access control text here."

    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)

    # Do NOT register an analyzer

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-analyze-no-analyzer",
        name="Prepare + Chunk + Analyze (no analyzer)",
        version="1.0.0",
        description="Analyzer not registered.",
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
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="prepare", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="chunk_batch"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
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
    assert result.error.node_id == "analyze"

    # Prepare and chunk succeeded, analyze failed
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("chunk").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("analyze").status == NodeRunStatus.FAILED


def test_chunk_failure_skips_analysis():
    """Chunking failure → analysis node not executed, workflow FAILED."""
    raw_text = "Access control text here."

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
    registry.register(DOCUMENT_ANALYSIS_METADATA)
    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-prepare-chunk-fail-analyze",
            name="Prepare + Chunk Fail + Analyze",
            version="1.0.0",
            description="Chunking fails, analysis skipped.",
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
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="prepare", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="chunk_batch"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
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

        # Prepare succeeded, chunk failed, analysis not executed
        assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
        assert result.state.node_state("chunk").status == NodeRunStatus.FAILED
        assert result.state.node_state("analyze").status == NodeRunStatus.PENDING
        assert "analyze" not in result.node_outputs
    finally:
        register_analyzer(None)


# ---------------------------------------------------------------------------
# Integration tests - compiler validation
# ---------------------------------------------------------------------------

def test_compiler_rejects_unknown_analysis_output_field():
    """Referencing a non-existent output field on chunk is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)
    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-analyze-bad-field",
            name="Analyze Bad Output Field Test",
            version="1.0.0",
            description="References a non-existent output field on chunk.",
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
                            node_id="prepare", output_field="filename"
                        ),
                        "prepared_text": NodeOutputReference(
                            node_id="prepare", output_field="prepared_text"
                        ),
                        "chunk_size": LiteralInput(value=100),
                        "chunk_overlap": LiteralInput(value=10),
                    },
                ),
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="prepare", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="nonexistent_field"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
            ),
        )

        compiler = WorkflowCompiler(registry)
        with pytest.raises(WorkflowCompilationError):
            compiler.compile(definition)
    finally:
        register_analyzer(None)


def test_compiler_rejects_non_ancestor_analysis_reference():
    """Referencing a node that is not an ancestor is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)
    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-analyze-non-ancestor",
            name="Analyze Non-Ancestor Reference Test",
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
                            node_id="prepare", output_field="filename"
                        ),
                        "prepared_text": NodeOutputReference(
                            node_id="prepare", output_field="prepared_text"
                        ),
                        "chunk_size": LiteralInput(value=100),
                        "chunk_overlap": LiteralInput(value=10),
                    },
                ),
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="nonexistent_node", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="chunk_batch"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
            ),
        )

        compiler = WorkflowCompiler(registry)
        with pytest.raises(WorkflowCompilationError):
            compiler.compile(definition)
    finally:
        register_analyzer(None)
