"""End-to-end tests for the first real ISO workflow (TASK 6.1.13).

Exercises the full public path:
AutomationCenterService -> AutomationService -> Automation Core -> history,
using the real ISO document processing workflow and a real generated DOCX.
"""

import base64
import io
import uuid

import pytest
from pydantic import BaseModel

from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
from iso_assistant.automation.workflow.errors import WorkflowError
from iso_assistant.automation.workflow.models import (
    LiteralInput,
    WorkflowDefinition,
    WorkflowNode,
)
from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project
from iso_assistant.runtime.composition import (
    ISO27001Runtime,
    build_workflow_catalogue,
    create_iso27001_runtime,
)
from iso_assistant.services.automation_center_service import AutomationCenterService

WORKFLOW_ID = "iso27001.document_processing"


class _DeterministicAnalyzer:
    """Deterministic DocumentAnalyzer used to exercise the analysis node offline.

    Returns one CONTROL_DESCRIPTION finding per chunk containing "access". This
    is a test double for the workflow wiring only; it is never presented as real
    AI analysis.
    """

    def analyze_chunks(self, chunks):  # type: ignore[no-untyped-def]
        from iso_assistant.analysis.context import get_current_filename
        from iso_assistant.automation.tasks.iso27001.document_analysis import (
            DocumentFinding,
            FindingType,
        )

        filename = get_current_filename() or "policy.docx"
        findings = []
        for chunk in chunks:
            text = chunk.text.lower()
            if "access" in text:
                idx = text.index("access")
                findings.append(
                    DocumentFinding(
                        finding_id=f"finding-{chunk.chunk_index}",
                        finding_type=FindingType.CONTROL_DESCRIPTION,
                        statement="Access control statement detected",
                        source_filename=filename,
                        source_chunk_index=chunk.chunk_index,
                        source_start_offset=chunk.start_offset + idx,
                        source_end_offset=chunk.start_offset + idx + len("access"),
                        source_quote=chunk.text[idx : idx + len("access")],
                        confidence=0.9,
                    )
                )
        return findings


def _make_docx_b64() -> str:
    from docx import Document

    doc = Document()
    doc.add_paragraph("ISO 27001 Information Security Management System policy.")
    doc.add_paragraph("Access control is enforced for all information assets.")
    doc.add_paragraph("Risk assessments are reviewed annually by the ISMS team.")
    buf = io.BytesIO()
    doc.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def _make_project(db, project_id: str) -> None:
    db.add(Project(id=project_id, name=f"P-{project_id}", organization_name="Org", scope_description="s"))
    db.flush()


def _default_runtime_with_observer(observer=None) -> ISO27001Runtime:
    from iso_assistant.automation.bootstrap import create_default_registry
    from iso_assistant.automation.tasks.iso27001.document_analysis import (
        register_analyzer,
    )

    register_analyzer(_DeterministicAnalyzer())
    registry = create_default_registry()
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry, observer=observer),
    )


def _runtime_with_analyzer() -> ISO27001Runtime:
    return create_iso27001_runtime(_DeterministicAnalyzer())


def _center(runtime=None, catalogue=None) -> AutomationCenterService:
    return AutomationCenterService(
        runtime=runtime or _runtime_with_analyzer(), catalogue=catalogue
    )


# ------------------------------------------------------------------
# Catalogue contains the real workflow
# ------------------------------------------------------------------


def test_catalogue_contains_real_workflow(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_id)

    center = _center(catalogue=build_workflow_catalogue())
    entries = center.list_available_workflows(user_context)
    ids = {e.workflow_id for e in entries}
    assert WORKFLOW_ID in ids
    entry = next(e for e in entries if e.workflow_id == WORKFLOW_ID)
    assert entry.version == "2.0.0"
    assert entry.name


def test_ui_orchestration_uses_same_catalogue_and_service_path():
    # The composition root catalogue is the single source of truth consumed by
    # the UI orchestration service (no UI-local catalogue).
    catalogue = build_workflow_catalogue()
    assert WORKFLOW_ID in catalogue
    center = AutomationCenterService(catalogue=catalogue)
    definition = center.get_workflow_definition(WORKFLOW_ID)
    assert definition is not None
    assert definition.workflow_id == WORKFLOW_ID


# ------------------------------------------------------------------
# End-to-end successful execution on a real document
# ------------------------------------------------------------------


def test_end_to_end_success(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    center = _center(catalogue=build_workflow_catalogue())
    content_b64 = _make_docx_b64()

    # Invalid input is rejected before execution.
    ok, msg = center.validate_external_inputs(
        center.get_workflow_definition(WORKFLOW_ID), {"filename": "policy.docx"}
    )
    assert ok is False and "content_b64" in msg

    ok, msg = center.validate_external_inputs(
        center.get_workflow_definition(WORKFLOW_ID),
        {"filename": "policy.docx", "content_b64": content_b64},
    )
    assert ok is True and msg is None

    result = center.execute_workflow(
        in_memory_db,
        user_context,
        project_id,
        WORKFLOW_ID,
        external_inputs={"filename": "policy.docx", "content_b64": content_b64},
    )

    assert result.is_success, result.error
    assert result.observer_errors == ()
    # All four real nodes produced outputs.
    assert set(result.node_outputs) == {"extract", "prepare", "chunk", "analyze"}
    chunk_out = result.node_outputs["chunk"]
    assert chunk_out.chunk_count > 0
    assert chunk_out.chunk_batch.chunks

    # Persisted in history with four node records.
    runs = center.list_runs(in_memory_db, user_context, project_id)
    assert len(runs) == 1
    run_id = runs[0].run_id
    detail = center.get_run(in_memory_db, user_context, project_id, run_id)
    assert detail.status == "succeeded"
    node_ids = {n.node_id for n in detail.nodes}
    assert node_ids == {"extract", "prepare", "chunk", "analyze"}
    assert all(n.output_available for n in detail.nodes)


# ------------------------------------------------------------------
# Invalid external input rejected before run (no handler invoked)
# ------------------------------------------------------------------


def test_invalid_external_input_not_executed(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_id)

    center = _center(catalogue=build_workflow_catalogue())
    definition = center.get_workflow_definition(WORKFLOW_ID)
    ok, _msg = center.validate_external_inputs(definition, {"filename": "x.docx"})
    assert ok is False
    # No run was created because validation failed before execution.
    assert center.list_runs(in_memory_db, user_context, project_id) == []


# ------------------------------------------------------------------
# Missing task handler / incompatible version -> not runnable
# ------------------------------------------------------------------


def test_incompatible_version_not_available(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_id)

    bad = WorkflowDefinition(
        workflow_id="iso27001.bad_version",
        name="Bad Version",
        version="1.0.0",
        description="references a non-existent task version",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type="iso27001.document_extraction",
                task_version="9.9.9",
                input_mapping={},
            ),
        ),
    )
    center = _center(catalogue={bad.workflow_id: bad})
    # Not advertised as available (task version does not resolve).
    assert center.list_available_workflows(user_context) == []
    # Executing it fails validation (unknown version) rather than running.
    with pytest.raises(WorkflowError):
        center.execute_workflow(in_memory_db, user_context, project_id, bad.workflow_id)


# ------------------------------------------------------------------
# Handler error reflected in ExecutionResult (not a false success)
# ------------------------------------------------------------------


class _BoomInput(BaseModel):
    value: str = ""


class _BoomOutput(BaseModel):
    value: str


def _boom_handler(context, inp):
    raise RuntimeError("handler exploded")


def test_handler_error_reflected(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(
        TaskMetadata(
            task_type="test.boom",
            version="1.0.0",
            name="boom",
            description="boom",
            input_schema=_BoomInput,
            output_schema=_BoomOutput,
            required_permissions=[],
            handler=_boom_handler,
        )
    )
    runtime = ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
    )
    definition = WorkflowDefinition(
        workflow_id="wf.boom",
        name="Boom",
        version="1.0.0",
        description="raises",
        nodes=(
            WorkflowNode(
                node_id="boom",
                task_type="test.boom",
                task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="x")},
            ),
        ),
    )
    center = _center(runtime=runtime, catalogue={definition.workflow_id: definition})
    result = center.execute_workflow(in_memory_db, user_context, project_id, "wf.boom")

    assert not result.is_success
    assert result.error is not None
    assert result.error.exception_type == "RuntimeError"
    # Persisted as failed.
    runs = center.list_runs(in_memory_db, user_context, project_id)
    assert runs[0].status == "failed"


# ------------------------------------------------------------------
# History isolation by project
# ------------------------------------------------------------------


def test_history_isolated_by_project(in_memory_db, _make_user_context):
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_a)
    _make_project(in_memory_db, project_b)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_a)

    center = _center(catalogue=build_workflow_catalogue())
    center.execute_workflow(
        in_memory_db,
        user_context,
        project_a,
        WORKFLOW_ID,
        external_inputs={"filename": "p.docx", "content_b64": _make_docx_b64()},
    )

    from iso_assistant.domain_config import UnauthorizedActionError

    with pytest.raises(UnauthorizedActionError):
        center.list_runs(in_memory_db, user_context, project_b)
    assert len(center.list_runs(in_memory_db, user_context, project_a)) == 1


# ------------------------------------------------------------------
# Observer errors do not become false success/failure
# ------------------------------------------------------------------


class _FailFinishObserver:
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


def test_observer_error_not_false_status(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    runtime = _default_runtime_with_observer(_FailFinishObserver())
    center = _center(runtime=runtime, catalogue=build_workflow_catalogue())
    result = center.execute_workflow(
        in_memory_db,
        user_context,
        project_id,
        WORKFLOW_ID,
        external_inputs={"filename": "p.docx", "content_b64": _make_docx_b64()},
    )

    # Workflow genuinely succeeded; observer failure is surfaced separately.
    assert result.is_success
    assert any(e.event_name == "on_workflow_finish" for e in result.observer_errors)
    # Persistence of completion failed, so history honestly shows the run as
    # still "running" (incomplete persistence) rather than a false success.
    runs = center.list_runs(in_memory_db, user_context, project_id)
    assert runs[0].status == "running"
    assert runs[0].is_terminal is False