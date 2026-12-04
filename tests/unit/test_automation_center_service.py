"""Tests for the Automation Center orchestration service (TASK 6.1.12).

Streamlit is not installed in this environment, so the application-facing
orchestration (the UI-independent boundary) is tested directly. UI rendering is
covered by manual verification steps documented in the task report.
"""

import uuid

import pytest
from pydantic import BaseModel

from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
from iso_assistant.automation.workflow.models import (
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
    LiteralInput,
    WorkflowDefinition,
    WorkflowNode,
)
from iso_assistant.constants import Permission, UserRole
from iso_assistant.db.models import Document, Project
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.services.automation_center_service import (
    AutomationCenterService,
    DocumentContextError,
    WorkflowNotRegisteredError,
)

handler_calls: list = []
context_document_ids: list = []


class EchoInput(BaseModel):
    value: str = ""


class EchoOutput(BaseModel):
    value: str


def _echo_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    return EchoOutput(value=inp.value)


def _document_context_handler(context, inp: EchoInput) -> EchoOutput:
    from iso_assistant.analysis.context import get_current_document_id

    handler_calls.append(context)
    context_document_ids.append(get_current_document_id())
    return EchoOutput(value=inp.value)


class EchoBoom(RuntimeError):
    pass


def _boom_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    raise EchoBoom("boom")


def _reset() -> None:
    handler_calls.clear()
    context_document_ids.clear()


def _metadata(task_type: str, handler, perms=None) -> TaskMetadata:
    return TaskMetadata(
        task_type=task_type,
        version="1.0.0",
        name=task_type,
        description=task_type,
        input_schema=EchoInput,
        output_schema=EchoOutput,
        required_permissions=perms or [],
        handler=handler,
    )


def _runtime(registry: TaskRegistry, observer=None) -> ISO27001Runtime:
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry, observer=observer),
    )


def _echo_runtime(handler=_echo_handler, perms=None, observer=None) -> ISO27001Runtime:
    registry = TaskRegistry()
    registry.register(_metadata("test.echo", handler, perms))
    return _runtime(registry, observer=observer)


def _definition(task_type: str = "test.echo", external: bool = False) -> WorkflowDefinition:
    if external:
        return WorkflowDefinition(
            workflow_id="wf-ext",
            name="External",
            version="1.0.0",
            description="needs external input",
            nodes=(
                WorkflowNode(
                    node_id="echo",
                    task_type=task_type,
                    task_version="1.0.0",
                    input_mapping={
                        "value": ExternalInputReference(input_key="doc", input_field="v")
                    },
                ),
            ),
            external_inputs=ExternalInputDeclaration(
                fields=(ExternalInputField(name="doc", field_type=str),)
            ),
        )
    return WorkflowDefinition(
        workflow_id="wf-echo",
        name="Echo Workflow",
        version="1.0.0",
        description="echo a value",
        nodes=(
            WorkflowNode(
                node_id="echo",
                task_type=task_type,
                task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="hello")},
            ),
        ),
    )


def _document_definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf-doc",
        name="Document Workflow",
        version="1.0.0",
        description="needs a persisted document",
        nodes=(
            WorkflowNode(
                node_id="echo",
                task_type="test.echo",
                task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="hello")},
            ),
        ),
        external_inputs=ExternalInputDeclaration(
            fields=(
                ExternalInputField(name="filename", field_type=str),
                ExternalInputField(name="content_b64", field_type=str),
            )
        ),
    )


def _make_project(db, project_id: str) -> None:
    db.add(Project(id=project_id, name=f"P-{project_id}", organization_name="Org", scope_description="s"))
    db.flush()


def _add_document(
    db,
    project_id: str,
    document_id: str,
    upload_dir,
    *,
    filename: str = "policy.docx",
) -> Document:
    path = upload_dir / f"{document_id}.docx"
    path.write_bytes(b"document-bytes")
    doc = Document(
        id=document_id,
        project_id=project_id,
        filename=filename,
        stored_path=str(path),
        file_type="DOCX",
        file_extension=".docx",
        file_hash=f"hash-{document_id}",
        file_size_bytes=path.stat().st_size,
        extraction_status="SUCCESS",
        raw_text="text",
    )
    db.add(doc)
    db.flush()
    return doc


def _center(runtime, catalogue):
    return AutomationCenterService(runtime=runtime, catalogue=catalogue)


# ------------------------------------------------------------------
# Catalogue & permission-based visibility
# ------------------------------------------------------------------


def test_catalogue_lists_authorized_workflow(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    definition = _definition()
    center = _center(_echo_runtime(), {definition.workflow_id: definition})

    entries = center.list_available_workflows(user_context)
    assert len(entries) == 1
    assert entries[0].workflow_id == "wf-echo"
    assert entries[0].name == "Echo Workflow"
    assert entries[0].version == "1.0.0"


def test_catalogue_permission_visibility(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    definition = _definition()
    # Workflow requires RUN_ANALYSIS.
    runtime = _echo_runtime(perms=[Permission.RUN_ANALYSIS.value])
    center = _center(runtime, {definition.workflow_id: definition})

    # RISK_OWNER lacks RUN_ANALYSIS -> hidden.
    risk_owner = _make_user_context(str(uuid.uuid4()), UserRole.RISK_OWNER, project_id)
    assert center.list_available_workflows(risk_owner) == []

    # ANALYST has RUN_ANALYSIS -> visible.
    analyst = _make_user_context(str(uuid.uuid4()), UserRole.ANALYST, project_id)
    entries = center.list_available_workflows(analyst)
    assert [e.workflow_id for e in entries] == ["wf-echo"]
    assert entries[0].required_permissions == (Permission.RUN_ANALYSIS.value,)


def test_empty_catalogue_shows_no_workflows(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_id)
    center = _center(_echo_runtime(), {})
    assert center.list_available_workflows(user_context) == []


# ------------------------------------------------------------------
# Execution
# ------------------------------------------------------------------


def test_execute_success(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    definition = _definition()
    center = _center(_echo_runtime(), {definition.workflow_id: definition})
    result = center.execute_workflow(in_memory_db, user_context, project_id, "wf-echo")

    assert result.is_success
    assert result.node_outputs["echo"].value == "hello"
    assert len(handler_calls) == 1


def test_execute_failed_workflow(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    definition = _definition()
    center = _center(_echo_runtime(_boom_handler), {definition.workflow_id: definition})
    result = center.execute_workflow(in_memory_db, user_context, project_id, "wf-echo")

    assert not result.is_success
    assert result.error is not None
    assert result.error.exception_type == "EchoBoom"


def test_missing_workflow_registration(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_id)
    center = _center(_echo_runtime(), {})
    with pytest.raises(WorkflowNotRegisteredError):
        center.execute_workflow(in_memory_db, user_context, project_id, "does-not-exist")


def test_unauthorized_user_cannot_execute(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    definition = _definition()
    center = _center(_echo_runtime(), {definition.workflow_id: definition})
    with pytest.raises(UnauthorizedActionError):
        center.execute_workflow(in_memory_db, None, project_id, "wf-echo")
    assert handler_calls == []


# ------------------------------------------------------------------
# External input validation
# ------------------------------------------------------------------


def test_validate_external_inputs():
    definition = _definition(external=True)
    ok, msg = AutomationCenterService.validate_external_inputs(definition, {})
    assert ok is False and "doc" in msg

    ok, msg = AutomationCenterService.validate_external_inputs(definition, {"doc": "x"})
    assert ok is True and msg is None

    ok, msg = AutomationCenterService.validate_external_inputs(definition, {"doc": 123})
    assert ok is False and "doc" in msg


# ------------------------------------------------------------------
# Persisted document context
# ------------------------------------------------------------------


def test_document_context_is_validated_and_propagated(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    _reset()
    monkeypatch.setattr(settings, "upload_dir", tmp_path)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    _add_document(in_memory_db, project_id, "doc-1", tmp_path)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    definition = _document_definition()
    runtime = _echo_runtime(handler=_document_context_handler)
    center = _center(runtime, {definition.workflow_id: definition})

    context = center.get_document_context(
        in_memory_db, user_context, project_id, "doc-1"
    )
    assert context.document_id == "doc-1"
    assert context.filename == "policy.docx"

    result = center.execute_workflow(
        in_memory_db,
        user_context,
        project_id,
        "wf-doc",
        document_id="doc-1",
    )
    assert result.is_success
    assert context_document_ids == ["doc-1"]


def test_document_context_rejects_missing_and_cross_project(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    _reset()
    monkeypatch.setattr(settings, "upload_dir", tmp_path)
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_a)
    _make_project(in_memory_db, project_b)
    _add_document(in_memory_db, project_b, "doc-b", tmp_path)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_a)
    center = _center(_echo_runtime(), {_document_definition().workflow_id: _document_definition()})

    with pytest.raises(DocumentContextError):
        center.get_document_context(
            in_memory_db, user_context, project_a, "missing"
        )
    with pytest.raises(DocumentContextError):
        center.get_document_context(
            in_memory_db, user_context, project_a, "doc-b"
        )


def test_document_context_rejects_workflow_without_document_contract(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    _reset()
    monkeypatch.setattr(settings, "upload_dir", tmp_path)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    _add_document(in_memory_db, project_id, "doc-1", tmp_path)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    definition = _definition()
    center = _center(_echo_runtime(), {definition.workflow_id: definition})

    with pytest.raises(DocumentContextError):
        center.execute_workflow(
            in_memory_db,
            user_context,
            project_id,
            "wf-echo",
            document_id="doc-1",
        )
    assert handler_calls == []


def test_legacy_execution_without_document_still_works(
    in_memory_db, _make_user_context
):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    definition = _definition()
    center = _center(_echo_runtime(), {definition.workflow_id: definition})

    result = center.execute_workflow(
        in_memory_db, user_context, project_id, "wf-echo"
    )
    assert result.is_success
    assert context_document_ids == []


def test_document_context_is_isolated_between_sequential_executions(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    _reset()
    monkeypatch.setattr(settings, "upload_dir", tmp_path)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    _add_document(in_memory_db, project_id, "doc-1", tmp_path)
    _add_document(in_memory_db, project_id, "doc-2", tmp_path)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    definition = _document_definition()
    center = _center(
        _echo_runtime(handler=_document_context_handler),
        {definition.workflow_id: definition},
    )

    first = center.execute_workflow(
        in_memory_db,
        user_context,
        project_id,
        "wf-doc",
        document_id="doc-1",
    )
    second = center.execute_workflow(
        in_memory_db,
        user_context,
        project_id,
        "wf-doc",
        document_id="doc-2",
    )
    assert first.is_success and second.is_success
    assert context_document_ids == ["doc-1", "doc-2"]


# ------------------------------------------------------------------
# History via center service
# ------------------------------------------------------------------


def test_history_list_and_detail(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    definition = _definition()
    center = _center(_echo_runtime(), {definition.workflow_id: definition})
    result = center.execute_workflow(in_memory_db, user_context, project_id, "wf-echo")

    runs = center.list_runs(in_memory_db, user_context, project_id)
    assert len(runs) == 1
    detail = center.get_run(in_memory_db, user_context, project_id, str(result.state.run_id))
    assert detail.run_id == str(result.state.run_id)
    nodes = center.get_node_runs(
        in_memory_db, user_context, project_id, str(result.state.run_id)
    )
    assert len(nodes) == 1 and nodes[0].node_id == "echo"


def test_history_project_isolation(in_memory_db, _make_user_context):
    _reset()
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_a)
    _make_project(in_memory_db, project_b)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_a)

    definition = _definition()
    center = _center(_echo_runtime(), {definition.workflow_id: definition})
    center.execute_workflow(in_memory_db, user_context, project_a, "wf-echo")

    # User is not a member of project B.
    with pytest.raises(UnauthorizedActionError):
        center.list_runs(in_memory_db, user_context, project_b)


def test_history_pagination_and_status_filter(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    ok_center = _center(_echo_runtime(), {"wf-echo": _definition()})
    fail_center = _center(_echo_runtime(_boom_handler), {"wf-echo": _definition()})
    ok_center.execute_workflow(in_memory_db, user_context, project_id, "wf-echo")
    fail_center.execute_workflow(in_memory_db, user_context, project_id, "wf-echo")
    ok_center.execute_workflow(in_memory_db, user_context, project_id, "wf-echo")

    page1 = ok_center.list_runs(in_memory_db, user_context, project_id, limit=2, offset=0)
    page2 = ok_center.list_runs(in_memory_db, user_context, project_id, limit=2, offset=2)
    assert len(page1) == 2 and len(page2) == 1

    failed = ok_center.list_runs(
        in_memory_db, user_context, project_id, status="failed"
    )
    assert len(failed) == 1 and failed[0].status == "failed"


# ------------------------------------------------------------------
# Persistence / observer warnings surfaced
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


def test_observer_warning_surfaced(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    definition = _definition()
    runtime = _echo_runtime(observer=_FailFinishObserver())
    center = _center(runtime, {definition.workflow_id: definition})
    result = center.execute_workflow(in_memory_db, user_context, project_id, "wf-echo")

    # Workflow succeeded; persistence/observer warning is surfaced separately.
    assert result.is_success
    assert any(e.event_name == "on_workflow_finish" for e in result.observer_errors)