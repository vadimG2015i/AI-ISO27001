"""Integration test for the full ISO 27001 document processing workflow.

The test builds a real `WorkflowDefinition` using the four registered tasks:
- document_extraction
- document_text_preparation
- document_text_chunking
- document_analysis

It supplies the document via an `ExternalInputReference` in the format required by
`DocumentExtractionInput` (filename + base64‑encoded content).
The workflow is executed through the public `run_workflow` helper.
All intermediate results are validated against their Pydantic output schemas.
"""

import base64
import io
import uuid
from pathlib import Path

from reportlab.pdfgen import canvas

from iso_assistant.automation.bootstrap import run_workflow
from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentAnalysisOutput,
    register_analyzer,
)

# Import concrete output models for type checking
from iso_assistant.automation.tasks.iso27001.document_extraction import (
    DocumentExtractionOutput,
)
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DocumentTextChunkingOutput,
)
from iso_assistant.automation.tasks.iso27001.document_text_preparation import (
    DocumentTextPreparationOutput,
)
from iso_assistant.automation.workflow.models import (
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
    LiteralInput,
    NodeOutputReference,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)

# Helper to load the synthetic document and encode it
SAMPLE_PATH = Path(__file__).parent / "sample_iso_doc.txt"

def load_document_bytes() -> bytes:
    text = SAMPLE_PATH.read_text(encoding="utf-8")
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    y = 750
    for line in text.splitlines() or ["Synthetic ISO 27001 policy evidence."]:
        pdf.drawString(72, y, line)
        y -= 14
        if y < 72:
            pdf.showPage()
            y = 750
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()

def build_workflow_definition() -> WorkflowDefinition:
    # External input declaration – two fields required by the extraction task
    external_decl = ExternalInputDeclaration(
        fields=(
            ExternalInputField(name="filename", field_type=str),
            ExternalInputField(name="content_b64", field_type=str),
        )
    )

    # Node 1 – extraction (uses external inputs)
    node_extract = WorkflowNode(
        node_id="extract",
        task_type="iso27001.document_extraction",
        task_version="1.0.0",
        input_mapping={
            "filename": ExternalInputReference(input_key="filename", input_field="filename"),
            "content_b64": ExternalInputReference(input_key="content_b64", input_field="content_b64"),
        },
    )

    # Node 2 – text preparation (uses outputs of extraction)
    node_prepare = WorkflowNode(
        node_id="prepare",
        task_type="iso27001.document_text_preparation",
        task_version="1.0.0",
        input_mapping={
            "filename": NodeOutputReference(node_id="extract", output_field="filename"),
            "raw_text": NodeOutputReference(node_id="extract", output_field="raw_text"),
        },
    )

    # Node 3 – chunking (uses prepared text)
    node_chunk = WorkflowNode(
        node_id="chunk",
        task_type="iso27001.document_text_chunking",
        task_version="1.0.0",
        input_mapping={
            "filename": NodeOutputReference(node_id="prepare", output_field="filename"),
            "prepared_text": NodeOutputReference(node_id="prepare", output_field="prepared_text"),
            # Use default chunk_size / overlap – no explicit literals needed
        },
    )

    # Node 4 – analysis (needs the batch of chunks)
    node_analyze = WorkflowNode(
        node_id="analyze",
        task_type="iso27001.document_analysis",
        task_version="1.0.0",
        input_mapping={
            "filename": NodeOutputReference(node_id="extract", output_field="filename"),
            "chunk_batch": NodeOutputReference(node_id="chunk", output_field="chunk_batch"),
        },
    )

    edges = (
        WorkflowEdge(source_node_id="extract", target_node_id="prepare"),
        WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
        WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
    )

    return WorkflowDefinition(
        workflow_id="iso27001_demo",
        name="ISO27001 Example Workflow",
        version="1.0.0",
        description="End‑to‑end processing of a synthetic ISO 27001 document",
        nodes=(node_extract, node_prepare, node_chunk, node_analyze),
        edges=edges,
        external_inputs=external_decl,
    )


class _NoopAnalyzer:
    def analyze_chunks(self, chunks):
        return []


def build_context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


def test_full_iso_workflow_success():
    """Run the complete workflow with a valid document and verify all outputs."""
    definition = build_workflow_definition()
    ctx = build_context()

    # Prepare external inputs – filename + base64 content
    doc_bytes = load_document_bytes()
    external_inputs = {
        "filename": {
            "filename": "sample_iso_doc.pdf",
        },
        "content_b64": {
            "content_b64": base64.b64encode(doc_bytes).decode("utf-8"),
        },
    }

    register_analyzer(_NoopAnalyzer())
    try:
        result = run_workflow(definition, ctx, external_inputs)
    finally:
        register_analyzer(None)

    # No error expected
    assert result.error is None, f"Workflow failed: {result.error}"
    outputs = result.node_outputs
    # All four nodes should have produced outputs
    assert set(outputs.keys()) == {"extract", "prepare", "chunk", "analyze"}

    # Type‑check each output against the declared schema
    assert isinstance(outputs["extract"], DocumentExtractionOutput)
    assert isinstance(outputs["prepare"], DocumentTextPreparationOutput)
    assert isinstance(outputs["chunk"], DocumentTextChunkingOutput)
    assert isinstance(outputs["analyze"], DocumentAnalysisOutput)

    # Basic content assertions
    extract_out = outputs["extract"]
    assert extract_out.raw_text.strip() != ""
    prepare_out = outputs["prepare"]
    assert prepare_out.prepared_text == extract_out.raw_text.replace("\r\n", "\n").strip()
    chunk_out = outputs["chunk"]
    assert chunk_out.chunk_count == len(chunk_out.chunk_batch.chunks)
    assert chunk_out.original_character_count == len(prepare_out.prepared_text)
    analysis_out = outputs["analyze"]
    # Findings may be zero for the synthetic text, but the counts must be consistent
    assert analysis_out.analyzed_chunk_count == chunk_out.chunk_count


def test_full_iso_workflow_invalid_chunk_overlap():
    """Force a validation error in the chunking task by providing an illegal overlap.

    The workflow should abort after the chunking node and report the error.
    """
    # Build a definition identical to the successful one but override the chunk_overlap
    definition = build_workflow_definition()
    # Inject an illegal literal for chunk_overlap (>= chunk_size) into the chunk node mapping
    # Replace the node in the definition tuple (needs recreation because models are frozen)
    from iso_assistant.automation.workflow.models import WorkflowNode
    nodes = list(definition.nodes)
    for i, n in enumerate(nodes):
        if n.node_id == "chunk":
            # add a literal that violates the validator (e.g., chunk_overlap = 2000)
            new_mapping = dict(n.input_mapping)
            new_mapping["chunk_overlap"] = LiteralInput(value=2000)  # chunk_size default = 2000
            nodes[i] = WorkflowNode(
                node_id=n.node_id,
                task_type=n.task_type,
                task_version=n.task_version,
                input_mapping=new_mapping,
            )
            break
    definition = definition.model_copy(update={"nodes": tuple(nodes)})

    ctx = build_context()
    doc_bytes = load_document_bytes()
    external_inputs = {
        "filename": {
            "filename": "sample_iso_doc.pdf",
        },
        "content_b64": {
            "content_b64": base64.b64encode(doc_bytes).decode("utf-8"),
        },
    }

    result = run_workflow(definition, ctx, external_inputs)
    # An error should be reported and earlier nodes should have outputs, later ones not.
    assert result.error is not None
    # Extraction and preparation succeeded
    assert "extract" in result.node_outputs
    assert "prepare" in result.node_outputs
    # Chunk node failed – its output should be absent
    assert "chunk" not in result.node_outputs
    # Analyze node never ran
    assert "analyze" not in result.node_outputs

    # The error message should mention the validation problem
    assert "chunk_overlap" in result.error.message
