"""Bootstrap integration tests for Automation Core.

These tests verify that the helper functions in ``src/iso_assistant/automation/bootstrap.py``
correctly create a ``TaskRegistry`` populated with the ISO 27001 tasks, share a single
registry across validator, compiler and executor, and can run a minimal workflow.
"""

import base64
import io
import uuid

import pytest
from reportlab.pdfgen import canvas

from iso_assistant.automation.bootstrap import (
    create_default_registry,
    create_runtime,
    run_workflow,
)
from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.workflow.errors import UnknownTaskTypeError
from iso_assistant.automation.workflow.models import (
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
    NodeOutputReference,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)


def test_default_registry_contains_all_tasks():
    registry = create_default_registry()
    # The registry should have the ISO‑27001 task metadata entries, including
    # the Stage 5.3 scheduled Backup task.
    expected_keys = {
        "iso27001.backup_create",
        "iso27001.document_analysis",
        "iso27001.document_extraction",
        "iso27001.document_text_chunking",
        "iso27001.document_text_preparation",
    }
    # Registry keys are (task_type, version) tuples; extract task_type part.
    actual_keys = {k[0] for k in registry.list_metadata()}
    assert expected_keys == actual_keys


def test_registries_are_independent():
    reg1 = create_default_registry()
    reg2 = create_default_registry()
    # Registries should be separate instances with identical content.
    assert reg1 is not reg2
    assert reg1.list_metadata() == reg2.list_metadata()


def test_create_runtime_shares_registry():
    validator, compiler, executor = create_runtime()
    # All three should reference the same TaskRegistry instance (by identity).
    assert validator._registry is compiler._registry is executor._registry


def _valid_pdf_bytes() -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 750, "Synthetic bootstrap policy evidence.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_run_minimal_workflow_success():
    # Build a simple workflow: document_extraction -> document_text_preparation
    # Minimal workflow using the real ISO‑27001 tasks and external inputs.
    external_decl = ExternalInputDeclaration(
        fields=(
            ExternalInputField(name="filename", field_type=str),
            ExternalInputField(name="content_b64", field_type=str),
        )
    )
    definition = WorkflowDefinition(
        workflow_id="test_wf",
        name="Test Workflow",
        version="1.0.0",
        description="Minimal test workflow",
        nodes=[
            WorkflowNode(
                node_id="extract",
                task_type="iso27001.document_extraction",
                task_version="1.0.0",
                input_mapping={
                    "filename": ExternalInputReference(input_key="filename", input_field="filename"),
                    "content_b64": ExternalInputReference(input_key="content_b64", input_field="content_b64"),
                },
            ),
            WorkflowNode(
                node_id="prepare",
                task_type="iso27001.document_text_preparation",
                task_version="1.0.0",
                input_mapping={
                    "filename": NodeOutputReference(node_id="extract", output_field="filename"),
                    "raw_text": NodeOutputReference(node_id="extract", output_field="raw_text"),
                },
            ),
        ],
        edges=(WorkflowEdge(source_node_id="extract", target_node_id="prepare"),),
        external_inputs=external_decl,
    )
    context = ExecutionContext(run_id=uuid.uuid4(), task_run_id=uuid.uuid4(), project_id=uuid.uuid4(), actor_user_id=uuid.uuid4())
    external_inputs = {
        "filename": {"filename": "test.pdf"},
        "content_b64": {"content_b64": base64.b64encode(_valid_pdf_bytes()).decode("utf-8")},
    }
    result = run_workflow(definition, context, external_inputs)
    # Expect no error and presence of both node outputs.
    assert result.error is None
    assert "extract" in result.node_outputs
    assert "prepare" in result.node_outputs


def test_invalid_workflow_raises():
    definition = WorkflowDefinition(
        workflow_id="bad_wf",
        name="Bad Workflow",
        version="1.0.0",
        description="Invalid task type test",
        nodes=[
            WorkflowNode(
                node_id="bad",
                task_type="nonexistent_task",
                task_version="1.0.0",
                input_mapping={},
            ),
        ],
        edges=(),
        external_inputs=None,
    )
    context = ExecutionContext(run_id=uuid.uuid4(), task_run_id=uuid.uuid4(), project_id=uuid.uuid4(), actor_user_id=uuid.uuid4())
    with pytest.raises(UnknownTaskTypeError):
        run_workflow(definition, context)
