"""End-to-end correlation tests for workflow execution and LLM calls."""

from __future__ import annotations

import json
import logging
import uuid

import httpx
import pytest
from pydantic import BaseModel

from iso_assistant.ai.ollama_provider import OllamaProvider
from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
from iso_assistant.automation.workflow.models import (
    LiteralInput,
    WorkflowDefinition,
    WorkflowNode,
)
from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.services.automation_service import AutomationService
from iso_assistant.utils.correlation import get_correlation_id, use_correlation_id


class EchoInput(BaseModel):
    value: str = ""


class EchoOutput(BaseModel):
    value: str


class SampleSchema(BaseModel):
    status: str


captured_context: list[tuple[object, str | None]] = []
handler_error: Exception | None = None


@pytest.fixture(autouse=True)
def _reset_handler_state():
    global handler_error
    handler_error = None
    _reset()
    yield
    handler_error = None
    _reset()


def _reset() -> None:
    captured_context.clear()


def _handler(context, input_model: EchoInput) -> EchoOutput:
    captured_context.append((context.correlation_id, get_correlation_id()))
    if handler_error is not None:
        raise handler_error
    return EchoOutput(value=input_model.value)


def _metadata() -> TaskMetadata:
    return TaskMetadata(
        task_type="test.correlation",
        version="1.0.0",
        name="test.correlation",
        description="correlation test task",
        input_schema=EchoInput,
        output_schema=EchoOutput,
        required_permissions=[],
        handler=_handler,
    )


def _runtime() -> ISO27001Runtime:
    registry = TaskRegistry()
    registry.register(_metadata())
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
    )


def _definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf-correlation",
        name="Correlation Workflow",
        version="1.0.0",
        description="correlation test",
        nodes=(
            WorkflowNode(
                node_id="echo",
                task_type="test.correlation",
                task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="hello")},
            ),
        ),
    )


def _project(db, project_id: str) -> None:
    db.add(
        Project(
            id=project_id,
            name="Correlation Project",
            organization_name="Org",
            scope_description="scope",
        )
    )
    db.flush()


def test_workflow_uses_one_correlation_id_and_restores_context(
    in_memory_db, _make_user_context, caplog
):
    caplog.set_level(logging.INFO)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    correlation_id = uuid.uuid4()

    result = AutomationService(runtime=_runtime()).execute_workflow(
        in_memory_db,
        _definition(),
        project_id,
        user_context,
        correlation_id=correlation_id,
    )

    assert result.is_success
    assert captured_context == [(correlation_id, str(correlation_id))]
    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert run.correlation_id == str(correlation_id)
    assert get_correlation_id() is None
    assert any(
        getattr(record, "correlation_id", None) == str(correlation_id)
        for record in caplog.records
    )
    assert "Workflow execution started" in caplog.text
    assert "Workflow node succeeded" in caplog.text
    assert "Workflow execution finished" in caplog.text


def test_workflow_generates_correlation_id_when_absent(
    in_memory_db, _make_user_context
):
    global handler_error
    handler_error = None
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    result = AutomationService(runtime=_runtime()).execute_workflow(
        in_memory_db,
        _definition(),
        project_id,
        user_context,
    )

    assert result.is_success
    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert run.correlation_id
    assert captured_context[0][0] == uuid.UUID(run.correlation_id)
    assert captured_context[0][1] == run.correlation_id
    assert get_correlation_id() is None


def test_failed_workflow_restores_context_and_does_not_log_secret(
    in_memory_db, _make_user_context, caplog
):
    global handler_error
    canary = "SYNTHETIC_WORKFLOW_SECRET_DO_NOT_LOG"
    handler_error = RuntimeError(canary)
    caplog.set_level(logging.INFO)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    correlation_id = uuid.uuid4()

    result = AutomationService(runtime=_runtime()).execute_workflow(
        in_memory_db,
        _definition(),
        project_id,
        user_context,
        correlation_id=correlation_id,
    )

    assert not result.is_success
    assert captured_context == [(correlation_id, str(correlation_id))]
    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert run.correlation_id == str(correlation_id)
    assert get_correlation_id() is None
    assert canary not in caplog.text
    assert any(
        getattr(record, "correlation_id", None) == str(correlation_id)
        for record in caplog.records
    )


def test_ai_request_id_is_separate_from_correlation_id(monkeypatch, caplog):
    caplog.set_level(logging.INFO)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"status": "ok"}),
                }
            },
        )

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        OllamaProvider,
        "_client",
        lambda self: httpx.Client(
            base_url=self.base_url,
            timeout=self._timeout,
            transport=transport,
            trust_env=False,
        ),
    )
    provider = OllamaProvider(
        base_url="http://192.168.1.100:11434",
        model="qwen3",
        connect_timeout=10,
        read_timeout=180,
    )

    with use_correlation_id("corr-ai-123"):
        response = provider.generate_structured_result(
            prompt="Evaluate evidence",
            system_instruction="System instruction",
            response_model=SampleSchema,
            temperature=0.1,
        )

    assert response.request_id
    assert response.request_id != "corr-ai-123"
    assert get_correlation_id() is None
    assert any(
        getattr(record, "correlation_id", None) == "corr-ai-123"
        for record in caplog.records
    )
    assert response.request_id in caplog.text
