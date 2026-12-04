"""Compiler and immutable execution plan tests."""

import dataclasses
from types import MappingProxyType

import pytest
from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import AutomationError
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import (
    CompiledPlan,
    LiteralInput,
    NodeOutputReference,
    WorkflowCompilationError,
    WorkflowCompiler,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowError,
    WorkflowNode,
)


class ExtractInput(BaseModel):
    document_id: str = Field(...)


class ExtractOutput(BaseModel):
    document_id: str = Field(...)
    text: str = Field(...)


class AnalyzeInput(BaseModel):
    document_id: str = Field(...)
    text: str = Field(...)


class AnalyzeOutput(BaseModel):
    findings: list[str] = Field(...)
    risk_score: int = Field(...)


class PayloadInput(BaseModel):
    items: list[str] = Field(...)
    metadata: dict[str, int] = Field(...)
    tags: list[str] = Field(...)


class PayloadOutput(BaseModel):
    ok: bool = Field(...)


def _extract_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    raise RuntimeError("task handlers must never be invoked by the compiler")


def _analyze_handler(context: ExecutionContext, inp: AnalyzeInput) -> AnalyzeOutput:
    raise RuntimeError("task handlers must never be invoked by the compiler")


def _payload_handler(context: ExecutionContext, inp: PayloadInput) -> PayloadOutput:
    raise RuntimeError("task handlers must never be invoked by the compiler")


def _make_registry() -> TaskRegistry:
    registry = TaskRegistry()
    for task_type, version, inp, out, handler in [
        ("extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler),
        ("analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler),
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


def _definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf-42",
        name="Workflow",
        version="2.1.0",
        description="A workflow",
        nodes=[
            WorkflowNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping={"document_id": LiteralInput(value="doc-1")},
            ),
            WorkflowNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping={
                    "document_id": NodeOutputReference(node_id="extract", output_field="document_id"),
                    "text": NodeOutputReference(node_id="extract", output_field="text"),
                },
            ),
        ],
        edges=[WorkflowEdge(source_node_id="extract", target_node_id="analyze")],
    )


def test_valid_workflow_compiles():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(_definition())
    assert isinstance(plan, CompiledPlan)
    assert plan.workflow_id == "wf-42"
    assert plan.version == "2.1.0"
    assert [n.node_id for n in plan.nodes] == ["extract", "analyze"]
    assert plan.nodes[0].task_type == "extract"
    assert plan.nodes[0].task_version == "1.0.0"
    assert plan.nodes[1].task_type == "analyze"
    assert plan.nodes[1].task_version == "1.0.0"
    assert plan.nodes[1].dependencies == ("extract",)


def test_compiled_plan_is_deeply_immutable():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(_definition())
    # Top-level frozen
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.workflow_id = "changed"
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.nodes = ()
    # Node frozen
    node = plan.nodes[0]
    with pytest.raises(dataclasses.FrozenInstanceError):
        node.node_id = "changed"
    # MappingProxyType rejects item assignment
    with pytest.raises(TypeError):
        node.input_mapping["document_id"] = LiteralInput(value="x")  # type: ignore[index]
    # Dependencies tuple is immutable
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.nodes[1].dependencies = ()  # type: ignore[misc]


def test_compilation_is_deterministic():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    plan_a = compiler.compile(_definition())
    plan_b = compiler.compile(_definition())
    assert plan_a == plan_b


def test_compilation_deterministic_regardless_of_input_ordering():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    wf_a = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(node_id="analyze", task_type="analyze", task_version="1.0.0", input_mapping={
                "document_id": NodeOutputReference(node_id="extract", output_field="document_id"),
                "text": NodeOutputReference(node_id="extract", output_field="text"),
            }),
            WorkflowNode(node_id="extract", task_type="extract", task_version="1.0.0", input_mapping={"document_id": LiteralInput(value="d")}),
        ],
        edges=[WorkflowEdge(source_node_id="extract", target_node_id="analyze")],
    )
    wf_b = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(node_id="extract", task_type="extract", task_version="1.0.0", input_mapping={"document_id": LiteralInput(value="d")}),
            WorkflowNode(node_id="analyze", task_type="analyze", task_version="1.0.0", input_mapping={
                "document_id": NodeOutputReference(node_id="extract", output_field="document_id"),
                "text": NodeOutputReference(node_id="extract", output_field="text"),
            }),
        ],
        edges=[WorkflowEdge(source_node_id="extract", target_node_id="analyze")],
    )
    assert compiler.compile(wf_a) == compiler.compile(wf_b)


def test_invalid_workflow_cannot_compile():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[WorkflowNode(node_id="n", task_type="missing", task_version="1.0.0")],
        edges=[],
    )
    with pytest.raises(WorkflowCompilationError):
        compiler.compile(wf)


def test_compilation_never_invokes_task_handlers():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(_definition())
    assert len(plan.nodes) == 2


def test_compiled_plan_contains_no_handler_objects():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(_definition())
    for node in plan.nodes:
        assert not hasattr(node, "handler")
        assert not callable(node)
    assert not callable(plan)


def test_compilation_error_is_workflow_error():
    assert issubclass(WorkflowCompilationError, WorkflowError)
    assert issubclass(WorkflowCompilationError, AutomationError)


def test_registry_isolation():
    registry_a = _make_registry()
    registry_b = TaskRegistry()
    compiler_a = WorkflowCompiler(registry_a)
    compiler_b = WorkflowCompiler(registry_b)
    wf = _definition()
    plan_a = compiler_a.compile(wf)
    assert len(plan_a.nodes) == 2
    with pytest.raises(WorkflowCompilationError):
        compiler_b.compile(wf)


# --- Source independence: changes to source after compile must not affect plan ---

def test_changing_source_workflow_after_compile_does_not_affect_plan():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    wf = _definition()
    plan = compiler.compile(wf)

    # Mutate the source definition's workflow_id
    # (frozen models prevent this, but test the intent via a new definition)
    wf2 = WorkflowDefinition(
        workflow_id="changed",
        name="Workflow",
        version="2.1.0",
        description="A workflow",
        nodes=wf.nodes,
        edges=wf.edges,
    )
    plan2 = compiler.compile(wf2)
    assert plan.workflow_id == "wf-42"
    assert plan2.workflow_id == "changed"
    assert plan != plan2


def test_changing_source_literal_value_after_compile_does_not_affect_plan():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    literal = LiteralInput(value="doc-1")
    wf = WorkflowDefinition(
        workflow_id="wf-42",
        name="Workflow",
        version="2.1.0",
        description="A workflow",
        nodes=[
            WorkflowNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping={"document_id": literal},
            ),
            WorkflowNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping={
                    "document_id": NodeOutputReference(node_id="extract", output_field="document_id"),
                    "text": NodeOutputReference(node_id="extract", output_field="text"),
                },
            ),
        ],
        edges=[WorkflowEdge(source_node_id="extract", target_node_id="analyze")],
    )
    plan = compiler.compile(wf)

    # The LiteralInput is frozen, so its value cannot be mutated.
    # Verify the plan holds its own copy independent of the source.
    plan_value = plan.nodes[0].input_mapping["document_id"].value
    assert plan_value == "doc-1"
    # The plan's LiteralInput is a distinct object from the source's
    assert plan.nodes[0].input_mapping["document_id"] is not literal


def test_changing_source_mapping_after_compile_does_not_affect_plan():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    wf = _definition()
    plan = compiler.compile(wf)

    # The plan's mapping is independent: it contains its own entries.
    assert plan.nodes[0].input_mapping is not wf.nodes[0].input_mapping
    assert plan.nodes[0].input_mapping["document_id"] is not wf.nodes[0].input_mapping["document_id"]


# --- Deep immutability of plan internals ---

def test_plan_mapping_entry_cannot_be_replaced():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(_definition())
    mapping = plan.nodes[0].input_mapping
    with pytest.raises(TypeError):
        mapping["document_id"] = LiteralInput(value="changed")  # type: ignore[index]


def test_plan_literal_value_list_cannot_be_mutated():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="n",
                task_type="payload",
                task_version="1.0.0",
                input_mapping={
                    "items": LiteralInput(value=["a", "b", "c"]),
                    "metadata": LiteralInput(value={"count": 3}),
                    "tags": LiteralInput(value=[]),
                },
            )
        ],
        edges=[],
    )
    plan = compiler.compile(wf)
    mapping = plan.nodes[0].input_mapping
    value = mapping["items"].value
    # value is a tuple (deep-frozen list)
    assert isinstance(value, tuple)
    with pytest.raises(AttributeError):
        value.append("d")  # type: ignore[attr-defined]


def test_plan_literal_value_dict_cannot_be_mutated():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="n",
                task_type="payload",
                task_version="1.0.0",
                input_mapping={
                    "items": LiteralInput(value=["a", "b"]),
                    "metadata": LiteralInput(value={"count": 2}),
                    "tags": LiteralInput(value=[]),
                },
            )
        ],
        edges=[],
    )
    plan = compiler.compile(wf)
    mapping = plan.nodes[0].input_mapping
    value = mapping["metadata"].value
    # value is a MappingProxyType (deep-frozen dict)
    assert isinstance(value, MappingProxyType)
    with pytest.raises(TypeError):
        value["extra"] = 1  # type: ignore[index]


# --- Compiler source independence: mutable source objects after compile ---

def test_compiled_plan_does_not_share_mutable_literal_references():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    source_dict = {"key": 1}
    li = LiteralInput(value=source_dict)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="n",
                task_type="payload",
                task_version="1.0.0",
                input_mapping={
                    "items": LiteralInput(value=["x"]),
                    "metadata": li,
                    "tags": LiteralInput(value=[]),
                },
            )
        ],
        edges=[],
    )
    plan = compiler.compile(wf)
    # The plan's LiteralInput is a distinct object from the source
    assert plan.nodes[0].input_mapping["metadata"] is not li
    # The plan's value is a distinct MappingProxyType
    assert plan.nodes[0].input_mapping["metadata"].value is not source_dict
    assert isinstance(plan.nodes[0].input_mapping["metadata"].value, MappingProxyType)


def test_changing_source_dict_after_compile_does_not_affect_plan():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    source_dict = {"key": 1}
    li = LiteralInput(value=source_dict)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="n",
                task_type="payload",
                task_version="1.0.0",
                input_mapping={
                    "items": LiteralInput(value=["x"]),
                    "metadata": li,
                    "tags": LiteralInput(value=[]),
                },
            )
        ],
        edges=[],
    )
    plan = compiler.compile(wf)
    # Mutate the source dict after compile
    source_dict["key"] = 2
    source_dict["new"] = 3
    # The plan should not reflect the mutation
    plan_value = plan.nodes[0].input_mapping["metadata"].value
    assert plan_value == MappingProxyType({"key": 1})
    assert "new" not in plan_value


def test_changing_source_nested_list_after_compile_does_not_affect_plan():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    source_list = ["a", "b"]
    li = LiteralInput(value=source_list)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="n",
                task_type="payload",
                task_version="1.0.0",
                input_mapping={
                    "items": li,
                    "metadata": LiteralInput(value={"count": 1}),
                    "tags": LiteralInput(value=[]),
                },
            )
        ],
        edges=[],
    )
    plan = compiler.compile(wf)
    # Mutate the source list after compile
    source_list.append("c")
    # The plan should not reflect the mutation
    plan_value = plan.nodes[0].input_mapping["items"].value
    assert plan_value == ("a", "b")
    assert len(plan_value) == 2


def test_node_output_reference_copied_independently():
    registry = _make_registry()
    compiler = WorkflowCompiler(registry)
    ref = NodeOutputReference(node_id="extract", output_field="document_id")
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping={"document_id": LiteralInput(value="doc")},
            ),
            WorkflowNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping={
                    "document_id": ref,
                    "text": LiteralInput(value="t"),
                },
            ),
        ],
        edges=[WorkflowEdge(source_node_id="extract", target_node_id="analyze")],
    )
    plan = compiler.compile(wf)
    # The plan's NodeOutputReference is a distinct object
    assert plan.nodes[1].input_mapping["document_id"] is not ref
    # But it carries the same values
    assert plan.nodes[1].input_mapping["document_id"].node_id == "extract"
    assert plan.nodes[1].input_mapping["document_id"].output_field == "document_id"
