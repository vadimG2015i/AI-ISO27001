"""Workflow definition model validation tests."""

from types import MappingProxyType

import pytest
from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import (
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)
from iso_assistant.automation.workflow.models import (
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
    InputEntry,
    LiteralInput,
    NodeOutputReference,
)


class ExtractInput(BaseModel):
    document_id: str = Field(...)


class ExtractOutput(BaseModel):
    document_id: str = Field(...)
    text: str = Field(...)


def _handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    return ExtractOutput(document_id=inp.document_id, text="extracted")


def _register_extract(registry: TaskRegistry) -> None:
    meta = TaskMetadata(
        task_type="extract",
        version="1.0.0",
        name="Extract",
        description="Extracts document text",
        input_schema=ExtractInput,
        output_schema=ExtractOutput,
        required_permissions=[],
        handler=_handler,
    )
    registry.register(meta)


def _definition(**overrides):
    base = {
        "workflow_id": "wf-1",
        "name": "Workflow",
        "version": "1.0.0",
        "description": "A test workflow",
        "nodes": [],
        "edges": [],
    }
    base.update(overrides)
    return WorkflowDefinition(**base)


# --- Frozen / deep immutability ---

def test_frozen_models_reject_field_assignment():
    li = LiteralInput(value=42)
    with pytest.raises(ValueError):
        li.value = 99


def test_frozen_definition_rejects_field_assignment():
    wf = _definition()
    with pytest.raises(ValueError):
        wf.workflow_id = "changed"


def test_nodes_tuple_is_immutable():
    wf = _definition(
        nodes=[
            WorkflowNode(
                node_id="n1",
                task_type="extract",
                task_version="1.0.0",
                input_mapping={"document_id": LiteralInput(value="doc")},
            )
        ]
    )
    with pytest.raises(ValueError):
        wf.nodes = []  # type: ignore[assignment]


def test_input_mapping_is_immutable():
    wf = _definition(
        nodes=[
            WorkflowNode(
                node_id="n1",
                task_type="extract",
                task_version="1.0.0",
                input_mapping={"document_id": LiteralInput(value="doc")},
            )
        ]
    )
    with pytest.raises(TypeError):
        wf.nodes[0].input_mapping["document_id"] = LiteralInput(value="other")  # type: ignore[index]


def test_literal_value_list_is_deep_frozen():
    li = LiteralInput(value=[1, 2, 3])
    with pytest.raises(AttributeError):
        li.value.append(4)  # type: ignore[attr-defined]


def test_literal_value_dict_is_deep_frozen():
    li = LiteralInput(value={"a": 1})
    with pytest.raises(TypeError):
        li.value["b"] = 2  # type: ignore[index]


# --- String validation ---

def test_valid_workflow_definition():
    wf = _definition(
        nodes=[
            WorkflowNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping={"document_id": LiteralInput(value="doc-1")},
            )
        ],
        edges=[],
    )
    assert wf.workflow_id == "wf-1"
    assert wf.version == "1.0.0"
    assert len(wf.nodes) == 1


def test_empty_workflow_id_rejected():
    with pytest.raises(PydanticValidationError):
        _definition(workflow_id="")


def test_whitespace_only_name_rejected():
    with pytest.raises(PydanticValidationError):
        _definition(name="   ")


def test_whitespace_only_description_rejected():
    with pytest.raises(PydanticValidationError):
        _definition(description="  \t  ")


def test_invalid_workflow_version_rejected():
    with pytest.raises(PydanticValidationError):
        _definition(version="not-semver")
    with pytest.raises(PydanticValidationError):
        _definition(version="1.2")
    with pytest.raises(PydanticValidationError):
        _definition(version="v1.0.0")


def test_blank_node_id_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(node_id="   ", task_type="extract", task_version="1.0.0")


def test_blank_task_type_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(node_id="n", task_type="", task_version="1.0.0")


def test_blank_task_version_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(node_id="n", task_type="extract", task_version="")


def test_blank_edge_source_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowEdge(source_node_id="   ", target_node_id="b")


def test_blank_edge_target_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowEdge(source_node_id="a", target_node_id="  ")


def test_blank_node_output_reference_fields_rejected():
    with pytest.raises(PydanticValidationError):
        NodeOutputReference(node_id="   ", output_field="field")
    with pytest.raises(PydanticValidationError):
        NodeOutputReference(node_id="node", output_field="  ")


def test_blank_input_mapping_keys_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(
            node_id="n",
            task_type="extract",
            task_version="1.0.0",
            input_mapping={"   ": LiteralInput(value=1)},
        )


# --- Duplicate / graph constraints ---

def test_duplicate_node_ids_rejected():
    with pytest.raises(PydanticValidationError):
        _definition(
            nodes=[
                WorkflowNode(node_id="a", task_type="extract", task_version="1.0.0"),
                WorkflowNode(node_id="a", task_type="extract", task_version="1.0.0"),
            ]
        )


def test_unknown_fields_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowDefinition(
            workflow_id="wf-1",
            name="Workflow",
            version="1.0.0",
            description="A test workflow",
            nodes=[],
            edges=[],
            unknown_field=123,
        )


def test_duplicate_edges_rejected():
    edge = WorkflowEdge(source_node_id="a", target_node_id="b")
    with pytest.raises(PydanticValidationError):
        _definition(
            nodes=[
                WorkflowNode(node_id="a", task_type="extract", task_version="1.0.0"),
                WorkflowNode(node_id="b", task_type="extract", task_version="1.0.0"),
            ],
            edges=[edge, edge],
        )


def test_self_edge_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowEdge(source_node_id="a", target_node_id="a")


# --- Input mapping model ---

def test_invalid_input_mapping_model_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(
            node_id="n",
            task_type="extract",
            task_version="1.0.0",
            input_mapping={"document_id": {"kind": "bogus", "value": 1}},
        )


def test_input_mapping_missing_discriminator_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(
            node_id="n",
            task_type="extract",
            task_version="1.0.0",
            input_mapping={"document_id": {"value": 1}},
        )


def test_node_output_reference_missing_field_rejected():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(
            node_id="n",
            task_type="extract",
            task_version="1.0.0",
            input_mapping={"document_id": NodeOutputReference(node_id="up", output_field="")},
        )


# --- LiteralInput JSON-compatible value contract ---

def test_literal_input_accepts_none():
    li = LiteralInput(value=None)
    assert li.value is None


def test_literal_input_accepts_bool():
    li = LiteralInput(value=True)
    assert li.value is True


def test_literal_input_accepts_int():
    li = LiteralInput(value=42)
    assert li.value == 42


def test_literal_input_accepts_finite_float():
    li = LiteralInput(value=3.14)
    assert li.value == 3.14


def test_literal_input_accepts_str():
    li = LiteralInput(value="hello")
    assert li.value == "hello"


def test_literal_input_accepts_list():
    li = LiteralInput(value=[1, 2, 3])
    assert li.value == (1, 2, 3)
    assert isinstance(li.value, tuple)


def test_literal_input_accepts_nested_dict():
    li = LiteralInput(value={"a": 1, "b": [2, 3], "c": None})
    assert isinstance(li.value, MappingProxyType)
    assert li.value["a"] == 1
    assert li.value["b"] == (2, 3)
    assert li.value["c"] is None


def test_literal_input_source_list_independence():
    original = [1, 2, 3]
    li = LiteralInput(value=original)
    original.append(4)
    assert li.value == (1, 2, 3)


def test_literal_input_source_dict_independence():
    original = {"a": 1}
    li = LiteralInput(value=original)
    original["b"] = 2
    assert li.value == MappingProxyType({"a": 1})


def test_literal_input_mapping_proxy_type_independent_copy():
    original = {"a": 1}
    mpt = MappingProxyType(original)
    li = LiteralInput(value=mpt)
    original["b"] = 2
    assert li.value == MappingProxyType({"a": 1})
    assert li.value is not mpt


def test_literal_input_nested_list_inside_mapping_frozen():
    li = LiteralInput(value={"items": [1, 2, 3]})
    assert isinstance(li.value["items"], tuple)
    with pytest.raises(AttributeError):
        li.value["items"].append(4)  # type: ignore[attr-defined]


def test_literal_input_rejects_tuple():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=(1, 2, 3))


def test_literal_input_rejects_set():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value={1, 2, 3})


def test_literal_input_rejects_frozenset():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=frozenset([1, 2, 3]))


def test_literal_input_rejects_bytearray():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=bytearray(b"hello"))


def test_literal_input_rejects_bytes():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=b"hello")


def test_literal_input_rejects_custom_object():
    class Custom:
        pass
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=Custom())


def test_literal_input_rejects_non_str_dict_keys():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value={1: "one"})


def test_literal_input_rejects_whitespace_dict_key():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value={"   ": "value"})


def test_literal_input_rejects_nan():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=float("nan"))


def test_literal_input_rejects_infinity():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=float("inf"))


def test_literal_input_rejects_negative_infinity():
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=float("-inf"))


def test_literal_input_rejects_cyclic_structure():
    cyclic: list = []
    cyclic.append(cyclic)
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=cyclic)


def test_literal_input_rejects_cyclic_dict():
    d: dict = {}
    d["self"] = d
    with pytest.raises(PydanticValidationError):
        LiteralInput(value=d)


def test_literal_input_idempotent_freeze():
    # Freezing an already-frozen value via the internal _deep_freeze is
    # idempotent: calling it on a frozen value returns an equal frozen value.
    from iso_assistant.automation.workflow.models import _deep_freeze
    li = LiteralInput(value=[1, 2, 3])
    frozen_again = _deep_freeze(li.value)
    assert frozen_again == li.value
    assert isinstance(frozen_again, tuple)


# --- Serialization tests ---

def test_literal_input_serialization_nested():
    li = LiteralInput(value={"a": [1, 2, 3], "b": "hello", "c": None, "d": {"e": 4.5}})
    dumped = li.model_dump()
    assert dumped == {"kind": "literal", "value": {"a": [1, 2, 3], "b": "hello", "c": None, "d": {"e": 4.5}}}
    assert isinstance(dumped["value"], dict)
    assert isinstance(dumped["value"]["a"], list)

    json_str = li.model_dump_json()
    assert json_str == '{"kind":"literal","value":{"a":[1,2,3],"b":"hello","c":null,"d":{"e":4.5}}}'

    # Round-trip: serialized value can be re-parsed
    import json
    reparsed = json.loads(json_str)
    assert reparsed == dumped


def test_workflow_node_serialization():
    node = WorkflowNode(
        node_id="extract",
        task_type="extract",
        task_version="1.0.0",
        input_mapping={
            "document_id": LiteralInput(value="doc-1"),
            "text": NodeOutputReference(node_id="up", output_field="text"),
        },
    )
    dumped = node.model_dump()
    assert dumped == {
        "node_id": "extract",
        "task_type": "extract",
        "task_version": "1.0.0",
        "input_mapping": {
            "document_id": {"kind": "literal", "value": "doc-1"},
            "text": {"kind": "node_output", "node_id": "up", "output_field": "text"},
        },
    }
    assert isinstance(dumped["input_mapping"], dict)

    json_str = node.model_dump_json()
    assert '"input_mapping"' in json_str
    assert '"document_id"' in json_str
    assert '"node_output"' in json_str


def test_workflow_definition_serialization():
    node = WorkflowNode(
        node_id="extract",
        task_type="extract",
        task_version="1.0.0",
        input_mapping={"document_id": LiteralInput(value="doc-1")},
    )
    wf = WorkflowDefinition(
        workflow_id="wf-1",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=(node,),
        edges=(WorkflowEdge(source_node_id="up", target_node_id="extract"),),
    )
    dumped = wf.model_dump()
    assert dumped == {
        "workflow_id": "wf-1",
        "name": "Workflow",
        "version": "1.0.0",
        "description": "d",
        "nodes": (dumped["nodes"][0],),
        "edges": ({"source_node_id": "up", "target_node_id": "extract"},),
        "external_inputs": None,
    }
    # nodes is a tuple in model_dump; edges is a tuple too
    assert isinstance(dumped["nodes"], tuple)
    assert isinstance(dumped["edges"], tuple)

    json_str = wf.model_dump_json()
    assert '"workflow_id":"wf-1"' in json_str
    assert '"nodes":[' in json_str
    assert '"edges":[' in json_str


# --- Explicit nested input_mapping serialization tests ---

def test_input_mapping_literal_entry_serializes_as_dict():
    """Literal entry serializes to {'kind': 'literal', 'value': ...}."""
    node = WorkflowNode(
        node_id="extract",
        task_type="extract",
        task_version="1.0.0",
        input_mapping={"document_id": LiteralInput(value="doc-1")},
    )
    dumped = node.model_dump()
    entry = dumped["input_mapping"]["document_id"]
    assert entry == {"kind": "literal", "value": "doc-1"}
    assert isinstance(entry, dict)
    assert not hasattr(entry, "model_dump")  # not a Pydantic model instance


def test_input_mapping_node_output_entry_serializes_as_dict():
    """Node output entry serializes to {'kind': 'node_output', ...}."""
    node = WorkflowNode(
        node_id="analyze",
        task_type="analyze",
        task_version="1.0.0",
        input_mapping={"text": NodeOutputReference(node_id="extract", output_field="text")},
    )
    dumped = node.model_dump()
    entry = dumped["input_mapping"]["text"]
    assert entry == {"kind": "node_output", "node_id": "extract", "output_field": "text"}
    assert isinstance(entry, dict)
    assert not hasattr(entry, "model_dump")  # not a Pydantic model instance


def test_input_mapping_no_pydantic_model_instances():
    """No Pydantic model instances remain in serialized input_mapping."""
    node = WorkflowNode(
        node_id="analyze",
        task_type="analyze",
        task_version="1.0.0",
        input_mapping={
            "document_id": LiteralInput(value="doc-1"),
            "text": NodeOutputReference(node_id="extract", output_field="text"),
        },
    )
    dumped = node.model_dump()
    for key, value in dumped["input_mapping"].items():
        assert isinstance(value, dict), f"{key} is {type(value)}, expected dict"
        assert "kind" in value, f"{key} missing 'kind' key"


def test_input_mapping_serialization_python_mode():
    """model_dump() (python mode) produces plain dicts for nested entries."""
    node = WorkflowNode(
        node_id="extract",
        task_type="extract",
        task_version="1.0.0",
        input_mapping={"document_id": LiteralInput(value="doc-1")},
    )
    dumped = node.model_dump(mode="python")
    assert dumped["input_mapping"]["document_id"] == {"kind": "literal", "value": "doc-1"}


def test_input_mapping_serialization_json_mode():
    """model_dump_json() (json mode) produces valid JSON for nested entries."""
    node = WorkflowNode(
        node_id="extract",
        task_type="extract",
        task_version="1.0.0",
        input_mapping={"document_id": LiteralInput(value="doc-1")},
    )
    json_str = node.model_dump_json()
    assert '"document_id":{"kind":"literal","value":"doc-1"}' in json_str


def test_serialization_does_not_mutate_frozen_model():
    """Serialization does not mutate the original frozen model."""
    li = LiteralInput(value="doc-1")
    ref = NodeOutputReference(node_id="extract", output_field="text")
    node = WorkflowNode(
        node_id="analyze",
        task_type="analyze",
        task_version="1.0.0",
        input_mapping={"document_id": li, "text": ref},
    )
    # Capture original state
    original_mapping = dict(node.input_mapping)
    original_li_value = li.value
    original_ref_node_id = ref.node_id

    # Serialize
    _ = node.model_dump()
    _ = node.model_dump_json()

    # Verify original model unchanged
    assert node.input_mapping == original_mapping
    assert li.value == original_li_value
    assert ref.node_id == original_ref_node_id
    # Frozen model still frozen
    with pytest.raises((ValueError, TypeError)):
        li.value = "changed"  # type: ignore[misc]


# --- ExternalInputField ---

def test_external_input_field_valid():
    field = ExternalInputField(name="document_metadata", field_type=str)
    assert field.name == "document_metadata"
    assert field.field_type is str


def test_external_input_field_blank_name_rejected():
    with pytest.raises(PydanticValidationError):
        ExternalInputField(name="   ", field_type=str)


def test_external_input_field_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        ExternalInputField(name="x", field_type=str, extra=1)  # type: ignore[call-arg]


def test_external_input_field_frozen():
    field = ExternalInputField(name="x", field_type=str)
    with pytest.raises(ValueError):
        field.name = "y"  # type: ignore[misc]


# --- ExternalInputDeclaration ---

def test_external_input_declaration_valid():
    decl = ExternalInputDeclaration(fields=(
        ExternalInputField(name="document_metadata", field_type=str),
        ExternalInputField(name="config", field_type=int),
    ))
    assert len(decl.fields) == 2
    assert decl.fields[0].name == "document_metadata"


def test_external_input_declaration_duplicate_field_names_rejected():
    with pytest.raises(PydanticValidationError):
        ExternalInputDeclaration(fields=(
            ExternalInputField(name="x", field_type=str),
            ExternalInputField(name="x", field_type=int),
        ))


def test_external_input_declaration_empty_default():
    decl = ExternalInputDeclaration()
    assert decl.fields == ()


def test_external_input_declaration_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        ExternalInputDeclaration(fields=(), unknown=1)  # type: ignore[call-arg]


def test_external_input_declaration_frozen():
    decl = ExternalInputDeclaration(fields=(
        ExternalInputField(name="x", field_type=str),
    ))
    with pytest.raises(ValueError):
        decl.fields = ()  # type: ignore[misc]


# --- ExternalInputReference ---

def test_external_input_reference_valid():
    ref = ExternalInputReference(input_key="document_metadata", input_field="filename")
    assert ref.kind == "external_input"
    assert ref.input_key == "document_metadata"
    assert ref.input_field == "filename"


def test_external_input_reference_blank_fields_rejected():
    with pytest.raises(PydanticValidationError):
        ExternalInputReference(input_key="   ", input_field="filename")
    with pytest.raises(PydanticValidationError):
        ExternalInputReference(input_key="document_metadata", input_field="  ")


def test_external_input_reference_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        ExternalInputReference(
            input_key="x", input_field="y", extra=1  # type: ignore[call-arg]
        )


def test_external_input_reference_frozen():
    ref = ExternalInputReference(input_key="x", input_field="y")
    with pytest.raises(ValueError):
        ref.input_key = "changed"  # type: ignore[misc]


# --- InputEntry union with ExternalInputReference ---

def test_input_entry_accepts_external_input_reference():
    ref = ExternalInputReference(input_key="meta", input_field="filename")
    entry: InputEntry = ref
    assert entry.kind == "external_input"
    assert entry.input_key == "meta"


def test_input_entry_discriminates_external_input_reference():
    node = WorkflowNode(
        node_id="n",
        task_type="extract",
        task_version="1.0.0",
        input_mapping={
            "document_id": ExternalInputReference(
                input_key="document_metadata", input_field="filename"
            )
        },
    )
    entry = node.input_mapping["document_id"]
    assert isinstance(entry, ExternalInputReference)
    assert entry.kind == "external_input"


def test_input_entry_rejects_unknown_kind():
    with pytest.raises(PydanticValidationError):
        WorkflowNode(
            node_id="n",
            task_type="extract",
            task_version="1.0.0",
            input_mapping={"document_id": {"kind": "bogus", "input_key": "x", "input_field": "y"}},
        )


# --- WorkflowDefinition.external_inputs ---

def test_workflow_definition_external_inputs_optional():
    wf = WorkflowDefinition(
        workflow_id="wf-1",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[],
        edges=[],
    )
    assert wf.external_inputs is None


def test_workflow_definition_external_inputs_set():
    decl = ExternalInputDeclaration(fields=(
        ExternalInputField(name="document_metadata", field_type=str),
    ))
    wf = WorkflowDefinition(
        workflow_id="wf-1",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[],
        edges=[],
        external_inputs=decl,
    )
    assert wf.external_inputs is decl
    assert wf.external_inputs.fields[0].name == "document_metadata"


def test_workflow_definition_external_inputs_serialization():
    decl = ExternalInputDeclaration(fields=(
        ExternalInputField(name="document_metadata", field_type=str),
    ))
    wf = WorkflowDefinition(
        workflow_id="wf-1",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[],
        edges=[],
        external_inputs=decl,
    )
    dumped = wf.model_dump()
    assert "external_inputs" in dumped
    assert dumped["external_inputs"]["fields"][0]["name"] == "document_metadata"
    assert dumped["external_inputs"]["fields"][0]["field_type"] is str
