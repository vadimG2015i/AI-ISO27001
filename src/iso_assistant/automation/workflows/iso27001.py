"""First real ISO 27001 workflow: extract -> prepare -> chunk -> semantic analysis.

The workflow operates on a real uploaded compliance document supplied through
declared external inputs (``filename`` and base64-encoded ``content_b64``):

1. ``extract``  — :func:`iso_assistant.automation.tasks.iso27001.document_extraction.extract_document_handler`
2. ``prepare``  — :func:`iso_assistant.automation.tasks.iso27001.document_text_preparation.prepare_document_text`
3. ``chunk``    — :func:`iso_assistant.automation.tasks.iso27001.document_text_chunking.chunk_document_text`
4. ``analyze``  — :func:`iso_assistant.automation.tasks.iso27001.document_analysis.analyze_document_handler`

The semantic analysis stage requires a plug-in ``DocumentAnalyzer`` to be
registered via ``register_analyzer()``. The composition root wires a real
LLM-backed analyzer (see :mod:`iso_assistant.runtime.composition`). When no
analyzer is registered the analysis node fails closed rather than fabricating a
successful empty analysis.
"""

from __future__ import annotations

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

__all__ = ["ISO_DOCUMENT_PROCESSING_WORKFLOW", "default_workflow_catalogue"]

_ISO_DOCUMENT_PROCESSING_WORKFLOW_ID = "iso27001.document_processing"


ISO_DOCUMENT_PROCESSING_WORKFLOW = WorkflowDefinition(
    workflow_id=_ISO_DOCUMENT_PROCESSING_WORKFLOW_ID,
    name="ISO Document Processing",
    version="2.0.0",
    description=(
        "Extract text from an uploaded ISO 27001 compliance document "
        "(PDF/DOCX/XLSX), normalize it, split it into ordered overlapping "
        "chunks with source offsets, then run semantic analysis over the chunks "
        "to produce structured, source-traceable findings. Semantic analysis "
        "requires a registered DocumentAnalyzer."
    ),
    nodes=(
        WorkflowNode(
            node_id="extract",
            task_type="iso27001.document_extraction",
            task_version="1.0.0",
            input_mapping={
                "filename": ExternalInputReference(
                    input_key="filename", input_field="filename"
                ),
                "content_b64": ExternalInputReference(
                    input_key="content_b64", input_field="content_b64"
                ),
            },
        ),
        WorkflowNode(
            node_id="prepare",
            task_type="iso27001.document_text_preparation",
            task_version="1.0.0",
            input_mapping={
                "filename": NodeOutputReference(
                    node_id="extract", output_field="filename"
                ),
                "raw_text": NodeOutputReference(
                    node_id="extract", output_field="raw_text"
                ),
                "segments": NodeOutputReference(
                    node_id="extract", output_field="segments"
                ),
            },
        ),
        WorkflowNode(
            node_id="chunk",
            task_type="iso27001.document_text_chunking",
            task_version="1.0.0",
            input_mapping={
                "filename": NodeOutputReference(
                    node_id="prepare", output_field="filename"
                ),
                "prepared_text": NodeOutputReference(
                    node_id="prepare", output_field="prepared_text"
                ),
                "segments": NodeOutputReference(
                    node_id="prepare", output_field="segments"
                ),
                "chunk_size": LiteralInput(value=2000),
                "chunk_overlap": LiteralInput(value=200),
            },
        ),
        WorkflowNode(
            node_id="analyze",
            task_type="iso27001.document_analysis",
            task_version="1.0.0",
            input_mapping={
                "filename": NodeOutputReference(
                    node_id="prepare", output_field="filename"
                ),
                "chunk_batch": NodeOutputReference(
                    node_id="chunk", output_field="chunk_batch"
                ),
                "segments": NodeOutputReference(
                    node_id="chunk", output_field="segments"
                ),
            },
        ),
    ),
    edges=(
        WorkflowEdge(source_node_id="extract", target_node_id="prepare"),
        WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
        WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
    ),
    external_inputs=ExternalInputDeclaration(
        fields=(
            ExternalInputField(name="filename", field_type=str),
            ExternalInputField(name="content_b64", field_type=str),
        )
    ),
)


def default_workflow_catalogue() -> dict[str, WorkflowDefinition]:
    """Return the default registered workflow catalogue (composition root input).

    Only real, registered definitions are returned. A workflow whose tasks are
    not registered in the runtime is filtered out by the service layer at
    discovery time, so it is never advertised as runnable.
    """
    return {_ISO_DOCUMENT_PROCESSING_WORKFLOW_ID: ISO_DOCUMENT_PROCESSING_WORKFLOW}