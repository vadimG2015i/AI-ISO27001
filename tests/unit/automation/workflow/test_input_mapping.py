"""Input mapping validation tests."""

import pytest
from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import (
    IncompatibleWorkflowSchemaError,
    InvalidInputMappingError,
    InvalidOutputReferenceError,
    LiteralInput,
    NodeOutputReference,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowError,
    WorkflowNode,
    WorkflowValidator,
)


class ExtractInput(BaseModel):
    document_id: str = Field(...)


class ExtractOutput(BaseModel):
    document_id: str = Field(...)
    text: str = Field(...)


class AnalyzeInput(BaseModel):
    document_id: str = Field(...)
    text: str = Field(...)
    risk_score: int = Field(default=0)


class AnalyzeOutput(BaseModel):
    findings: list[str] = Field(...)
    risk_score: int = Field(...)


class AddInput(BaseModel):
    a: int = Field(...)
    b: int = Field(...)


class AddOutput(BaseModel):
    result: int = Field(...)


class PayloadInput(BaseModel):
    items: list[str] = Field(...)
    metadata: dict[str, int] = Field(...)
    tags: list[str] = Field(...)


class PayloadOutput(BaseModel):
    ok: bool = Field(...)


def _extract_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    return ExtractOutput(document_id=inp.document_id, text="text")


def _analyze_handler(context: ExecutionContext, inp: AnalyzeInput) -> AnalyzeOutput:
    return AnalyzeOutput(findings=[], risk_score=0)


def _add_handler(context: ExecutionContext, inp: AddInput) -> AddOutput:
    return AddOutput(result=inp.a + inp.b)


def _payload_handler(context: ExecutionContext, inp: PayloadInput) -> PayloadOutput:
    return PayloadOutput(ok=True)


def _make_registry() -> TaskRegistry:
    registry = TaskRegistry()
    for task_type, version, inp, out, handler in [
        ("extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler),
        ("analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler),
        ("add", "1.0.0", AddInput, AddOutput, _add_handler),
        ("payload", "1.0.0", PayloadInput, PayloadOutput, _payload_handler),
    ]:
        registry.register(
            TaskMetadata(
                task_type=task_type,
                version=version,
                name=task_type,
                description=f"{task_type} {version}",
                input_schema=inp,
                output_schema=out,
                required_permissions=[],
                handler=handler,
            )
        )
    return registry


def _validator(registry: TaskRegistry) -> WorkflowValidator:
    return WorkflowValidator(registry)


def _node(node_id: str, task_type: str, version: str = "1.0.0", mapping=None) -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type=task_type,
        task_version=version,
        input_mapping=mapping or {},
    )


def _edge(source: str, target: str) -> WorkflowEdge:
    return WorkflowEdge(source_node_id=source, target_node_id=target)


def test_valid_literal_mapping():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("add", "add", mapping={"a": LiteralInput(value=5), "b": LiteralInput(value=7)})
        ],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("add",)


def test_invalid_literal_type():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_node("add", "add", mapping={"a": LiteralInput(value="not-an-int"), "b": LiteralInput(value=7)})],
        edges=[],
    )
    with pytest.raises(IncompatibleWorkflowSchemaError):
        validator.validate(wf)


def test_valid_upstream_output_reference():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("extract", "extract", mapping={"document_id": LiteralInput(value="doc")}),
            _node(
                "analyze",
                "analyze",
                mapping={
                    "document_id": NodeOutputReference(node_id="extract", output_field="document_id"),
                    "text": LiteralInput(value="t"),
                },
            ),
        ],
        edges=[_edge("extract", "analyze")],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("extract", "analyze")


def test_unknown_source_node_in_mapping():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node(
                "analyze",
                "analyze",
                mapping={
                    "document_id": NodeOutputReference(node_id="ghost", output_field="document_id"),
                    "text": LiteralInput(value="t"),
                },
            )
        ],
        edges=[],
    )
    with pytest.raises(InvalidOutputReferenceError):
        validator.validate(wf)


def test_reference_to_non_ancestor_node():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("extract", "extract", mapping={"document_id": LiteralInput(value="doc")}),
            _node(
                "analyze",
                "analyze",
                mapping={
                    "document_id": NodeOutputReference(node_id="extract", output_field="document_id"),
                    "text": LiteralInput(value="t"),
                },
            ),
        ],
        edges=[],
    )
    with pytest.raises(InvalidOutputReferenceError):
        validator.validate(wf)


def test_unknown_output_field():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("extract", "extract", mapping={"document_id": LiteralInput(value="doc")}),
            _node(
                "analyze",
                "analyze",
                mapping={
                    "document_id": NodeOutputReference(node_id="extract", output_field="nope"),
                    "text": LiteralInput(value="t"),
                },
            ),
        ],
        edges=[_edge("extract", "analyze")],
    )
    with pytest.raises(InvalidOutputReferenceError):
        validator.validate(wf)


def test_unknown_target_input_field():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_node("add", "add", mapping={"bogus": LiteralInput(value=1)})],
        edges=[],
    )
    with pytest.raises(InvalidInputMappingError):
        validator.validate(wf)


def test_missing_required_input_field():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("extract", "extract", mapping={"document_id": LiteralInput(value="doc")}),
            _node(
                "analyze",
                "analyze",
                mapping={"document_id": NodeOutputReference(node_id="extract", output_field="document_id")},
            ),
        ],
        edges=[_edge("extract", "analyze")],
    )
    with pytest.raises(InvalidInputMappingError):
        validator.validate(wf)


def test_incompatible_source_and_target_types():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("extract", "extract", mapping={"document_id": LiteralInput(value="doc")}),
            _node(
                "analyze",
                "analyze",
                mapping={
                    "document_id": LiteralInput(value="doc"),
                    "text": LiteralInput(value="t"),
                    "risk_score": NodeOutputReference(node_id="extract", output_field="text"),
                },
            ),
        ],
        edges=[_edge("extract", "analyze")],
    )
    with pytest.raises(IncompatibleWorkflowSchemaError):
        validator.validate(wf)


def test_mapping_errors_share_workflow_error_base():
    assert issubclass(InvalidInputMappingError, WorkflowError)
    assert issubclass(InvalidOutputReferenceError, WorkflowError)
    assert issubclass(IncompatibleWorkflowSchemaError, WorkflowError)


# --- Validation: list[str], dict[str, int], nested structures ---

def test_validation_accepts_list_str_literal():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("payload", "payload", mapping={
                "items": LiteralInput(value=["a", "b", "c"]),
                "metadata": LiteralInput(value={"count": 3}),
                "tags": LiteralInput(value=["x"]),
            })
        ],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("payload",)


def test_validation_accepts_dict_str_int_literal():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("payload", "payload", mapping={
                "items": LiteralInput(value=["a"]),
                "metadata": LiteralInput(value={"count": 1, "size": 2}),
                "tags": LiteralInput(value=[]),
            })
        ],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("payload",)


def test_validation_nested_list_dict_checked_correctly():
    registry = _make_registry()
    validator = _validator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("payload", "payload", mapping={
                "items": LiteralInput(value=["a", "b"]),
                "metadata": LiteralInput(value={"count": 2}),
                "tags": LiteralInput(value=["tag"]),
            })
        ],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("payload",)


def test_validation_rejects_incompatible_types():
    registry = _make_registry()
    validator = _validator(registry)
    # items expects list[str], but we provide a dict
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("payload", "payload", mapping={
                "items": LiteralInput(value={"not": "a list"}),
                "metadata": LiteralInput(value={"count": 1}),
                "tags": LiteralInput(value=[]),
            })
        ],
        edges=[],
    )
    with pytest.raises(IncompatibleWorkflowSchemaError):
        validator.validate(wf)


def test_validation_strict_validation_preserved():
    registry = _make_registry()
    validator = _validator(registry)
    # metadata expects dict[str, int], but value has non-int
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            _node("payload", "payload", mapping={
                "items": LiteralInput(value=["a"]),
                "metadata": LiteralInput(value={"count": "not-an-int"}),
                "tags": LiteralInput(value=[]),
            })
        ],
        edges=[],
    )
    with pytest.raises(IncompatibleWorkflowSchemaError):
        validator.validate(wf)
