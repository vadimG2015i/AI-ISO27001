"""Input resolver tests."""

from types import MappingProxyType

import pytest
from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.execution import (
    InputModelValidationError,
    InputResolver,
    InvalidNodeOutputError,
    MissingExternalInputError,
    MissingExternalInputFieldError,
    MissingNodeOutputError,
    MissingOutputFieldError,
)
from iso_assistant.automation.workflow import CompiledNode
from iso_assistant.automation.workflow.models import (
    ExternalInputReference,
    LiteralInput,
    NodeOutputReference,
)


class ExtractInput(BaseModel):
    document_id: str = Field(...)
    count: int = Field(...)
    enabled: bool = Field(...)
    score: float = Field(...)
    notes: str | None = Field(None)


class ExtractOutput(BaseModel):
    document_id: str
    text: str


class AnalyzeInput(BaseModel):
    document_id: str
    text: str
    threshold: int = Field(10)
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, int] = Field(default_factory=dict)


def _make_node(
    node_id: str, input_mapping: dict[str, object] | None = None
) -> CompiledNode:
    return CompiledNode(
        node_id=node_id,
        task_type="extract",
        task_version="1.0.0",
        input_mapping=MappingProxyType(input_mapping or {}),
        dependencies=(),
    )


def _make_metadata(
    task_type: str = "extract",
    version: str = "1.0.0",
    input_schema: type[BaseModel] = ExtractInput,
    output_schema: type[BaseModel] = ExtractOutput,
) -> TaskMetadata:
    def _handler(
        context: ExecutionContext, input_model: BaseModel
    ) -> BaseModel:
        raise RuntimeError("handler must not be invoked by the resolver")

    return TaskMetadata(
        task_type=task_type,
        version=version,
        name=task_type,
        description=f"{task_type} {version}",
        input_schema=input_schema,
        output_schema=output_schema,
        required_permissions=[],
        handler=_handler,
    )


# ------------------------------------------------------------------
# Literal resolution
# ------------------------------------------------------------------

def test_resolve_string_literal():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=1),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=1.0),
        },
    )
    metadata = _make_metadata()
    result = resolver.resolve(node, metadata, {})
    assert isinstance(result, ExtractInput)
    assert result.document_id == "doc-1"


def test_resolve_integer_literal():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"count": LiteralInput(value=42)},
    )
    metadata = _make_metadata(input_schema=ExtractInput)
    # count is required; provide all required fields
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=42),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=3.14),
        },
    )
    result = resolver.resolve(node, metadata, {})
    assert result.count == 42


def test_resolve_boolean_literal():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=1),
            "enabled": LiteralInput(value=False),
            "score": LiteralInput(value=0.0),
        },
    )
    metadata = _make_metadata()
    result = resolver.resolve(node, metadata, {})
    assert result.enabled is False


def test_resolve_float_literal():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=1),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=2.5),
        },
    )
    metadata = _make_metadata()
    result = resolver.resolve(node, metadata, {})
    assert result.score == 2.5


def test_resolve_none_literal():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=1),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=1.0),
            "notes": LiteralInput(value=None),
        },
    )
    metadata = _make_metadata()
    result = resolver.resolve(node, metadata, {})
    assert result.notes is None


def test_resolve_nested_list_literal():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"tags": LiteralInput(value=["a", "b", "c"])},
    )
    metadata = _make_metadata(input_schema=AnalyzeInput)
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "text": LiteralInput(value="text"),
            "tags": LiteralInput(value=["a", "b", "c"]),
        },
    )
    result = resolver.resolve(node, metadata, {})
    assert result.tags == ["a", "b", "c"]


def test_resolve_nested_mapping_literal():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"metadata": LiteralInput(value={"count": 3})},
    )
    metadata = _make_metadata(input_schema=AnalyzeInput)
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "text": LiteralInput(value="text"),
            "metadata": LiteralInput(value={"count": 3}),
        },
    )
    result = resolver.resolve(node, metadata, {})
    assert result.metadata == {"count": 3}


def test_frozen_mappingproxy_thawed_to_dict():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"metadata": LiteralInput(value=MappingProxyType({"k": 1}))},
    )
    metadata = _make_metadata(input_schema=AnalyzeInput)
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "text": LiteralInput(value="text"),
            "metadata": LiteralInput(value=MappingProxyType({"k": 1})),
        },
    )
    result = resolver.resolve(node, metadata, {})
    assert result.metadata == {"k": 1}


def test_original_frozen_value_unchanged():
    resolver = InputResolver()
    original = MappingProxyType({"k": 1})
    literal = LiteralInput(value=original)
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "text": LiteralInput(value="text"),
            "metadata": literal,
        },
    )
    metadata = _make_metadata(input_schema=AnalyzeInput)
    resolver.resolve(node, metadata, {})
    # Original must be unchanged (validator creates a new MappingProxyType,
    # so identity differs but value equality holds)
    assert literal.value == original
    assert isinstance(literal.value, MappingProxyType)
    # Compiled node mapping must be unchanged
    assert node.input_mapping["metadata"].value == original


# ------------------------------------------------------------------
# Node output references
# ------------------------------------------------------------------

def test_resolve_node_output_reference():
    resolver = InputResolver()
    extract_output = ExtractOutput(document_id="doc-1", text="hello world")
    node = _make_node(
        "analyze",
        {
            "document_id": NodeOutputReference(
                node_id="extract", output_field="document_id"
            ),
            "text": NodeOutputReference(
                node_id="extract", output_field="text"
            ),
        },
    )
    metadata = _make_metadata(
        task_type="analyze", input_schema=AnalyzeInput
    )
    node_outputs = {"extract": extract_output}
    result = resolver.resolve(node, metadata, node_outputs)
    assert isinstance(result, AnalyzeInput)
    assert result.document_id == "doc-1"
    assert result.text == "hello world"


def test_resolve_node_output_from_multiple_upstream_nodes():
    resolver = InputResolver()
    extract_output = ExtractOutput(document_id="doc-1", text="hello")
    analyze_output = AnalyzeInput(
        document_id="doc-1", text="hello", count=5, enabled=True, score=1.0
    )
    node = _make_node(
        "report",
        {
            "document_id": NodeOutputReference(
                node_id="extract", output_field="document_id"
            ),
            "text": NodeOutputReference(
                node_id="analyze", output_field="text"
            ),
        },
    )
    metadata = _make_metadata(
        task_type="report", input_schema=AnalyzeInput
    )
    node_outputs = {
        "extract": extract_output,
        "analyze": analyze_output,
    }
    result = resolver.resolve(node, metadata, node_outputs)
    assert result.document_id == "doc-1"
    assert result.text == "hello"


def test_missing_node_output_raises():
    resolver = InputResolver()
    node = _make_node(
        "analyze",
        {
            "document_id": NodeOutputReference(
                node_id="missing", output_field="document_id"
            ),
        },
    )
    metadata = _make_metadata(
        task_type="analyze", input_schema=AnalyzeInput
    )
    with pytest.raises(MissingNodeOutputError) as exc:
        resolver.resolve(node, metadata, {})
    assert exc.value.node_id == "analyze"
    assert exc.value.source_node_id == "missing"
    assert "missing" in str(exc)


def test_missing_output_field_raises():
    resolver = InputResolver()
    extract_output = ExtractOutput(document_id="doc-1", text="hello")
    node = _make_node(
        "analyze",
        {
            "document_id": NodeOutputReference(
                node_id="extract", output_field="nonexistent"
            ),
        },
    )
    metadata = _make_metadata(
        task_type="analyze", input_schema=AnalyzeInput
    )
    with pytest.raises(MissingOutputFieldError) as exc:
        resolver.resolve(node, metadata, {"extract": extract_output})
    assert exc.value.node_id == "analyze"
    assert exc.value.source_node_id == "extract"
    assert exc.value.output_field == "nonexistent"


def test_invalid_node_output_raises():
    resolver = InputResolver()
    node = _make_node(
        "analyze",
        {
            "document_id": NodeOutputReference(
                node_id="extract", output_field="document_id"
            ),
        },
    )
    metadata = _make_metadata(
        task_type="analyze", input_schema=AnalyzeInput
    )
    with pytest.raises(InvalidNodeOutputError) as exc:
        resolver.resolve(node, metadata, {"extract": "not a model"})
    assert exc.value.node_id == "analyze"
    assert exc.value.source_node_id == "extract"
    assert exc.value.output_type == "str"


# ------------------------------------------------------------------
# Input model validation
# ------------------------------------------------------------------

def test_resolve_returns_expected_input_model():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=7),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=1.5),
        },
    )
    metadata = _make_metadata()
    result = resolver.resolve(node, metadata, {})
    assert isinstance(result, ExtractInput)
    assert result.document_id == "doc-1"
    assert result.count == 7
    assert result.enabled is True
    assert result.score == 1.5


def test_missing_required_input_field_raises():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"count": LiteralInput(value=1)},
    )
    metadata = _make_metadata(input_schema=ExtractInput)
    with pytest.raises(InputModelValidationError) as exc:
        resolver.resolve(node, metadata, {})
    assert exc.value.node_id == "n"
    assert exc.value.cause is not None


def test_invalid_literal_type_raises():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"document_id": LiteralInput(value=123)},
    )
    metadata = _make_metadata(input_schema=ExtractInput)
    with pytest.raises(InputModelValidationError) as exc:
        resolver.resolve(node, metadata, {})
    assert exc.value.node_id == "n"
    assert exc.value.cause is not None


def test_pydantic_validation_error_wrapped_with_cause():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"document_id": LiteralInput(value=123)},
    )
    metadata = _make_metadata(input_schema=ExtractInput)
    try:
        resolver.resolve(node, metadata, {})
    except InputModelValidationError as exc:
        assert isinstance(exc.cause, PydanticValidationError)
    else:  # pragma: no cover
        pytest.fail("InputModelValidationError was not raised")


def test_default_values_for_unmapped_optional_fields():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=1),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=1.0),
        },
    )
    metadata = _make_metadata(input_schema=ExtractInput)
    result = resolver.resolve(node, metadata, {})
    # notes is optional with default None
    assert result.notes is None


def test_default_values_for_unmapped_optional_fields_with_defaults():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "text": LiteralInput(value="hello"),
        },
    )
    metadata = _make_metadata(
        task_type="analyze", input_schema=AnalyzeInput
    )
    result = resolver.resolve(node, metadata, {})
    assert result.threshold == 10
    assert result.tags == []
    assert result.metadata == {}


# ------------------------------------------------------------------
# Isolation
# ------------------------------------------------------------------

def test_resolver_does_not_mutate_compiled_node_mapping():
    resolver = InputResolver()
    original_mapping: dict[str, object] = {
        "document_id": LiteralInput(value="doc-1"),
    }
    node = _make_node("n", original_mapping)
    metadata = _make_metadata(input_schema=ExtractInput)
    # Add more required fields inline
    node = CompiledNode(
        node_id="n",
        task_type="extract",
        task_version="1.0.0",
        input_mapping=MappingProxyType(
            {
                "document_id": LiteralInput(value="doc-1"),
                "count": LiteralInput(value=1),
                "enabled": LiteralInput(value=True),
                "score": LiteralInput(value=1.0),
            }
        ),
        dependencies=(),
    )
    resolver.resolve(node, metadata, {})
    assert isinstance(node.input_mapping, MappingProxyType)
    assert node.input_mapping["document_id"].value == "doc-1"


def test_resolver_does_not_mutate_node_outputs():
    resolver = InputResolver()
    extract_output = ExtractOutput(document_id="doc-1", text="hello")
    node = _make_node(
        "analyze",
        {
            "document_id": NodeOutputReference(
                node_id="extract", output_field="document_id"
            ),
            "text": NodeOutputReference(
                node_id="extract", output_field="text"
            ),
        },
    )
    metadata = _make_metadata(
        task_type="analyze", input_schema=AnalyzeInput
    )
    resolver.resolve(node, metadata, {"extract": extract_output})
    assert extract_output.document_id == "doc-1"
    assert extract_output.text == "hello"


def test_repeated_calls_do_not_share_mutable_resolved_data():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {"tags": LiteralInput(value=["a"])},
    )
    metadata = _make_metadata(input_schema=AnalyzeInput)
    node = CompiledNode(
        node_id="n",
        task_type="analyze",
        task_version="1.0.0",
        input_mapping=MappingProxyType(
            {
                "document_id": LiteralInput(value="doc-1"),
                "text": LiteralInput(value="text"),
                "tags": LiteralInput(value=["a"]),
            }
        ),
        dependencies=(),
    )
    result_a = resolver.resolve(node, metadata, {})
    result_b = resolver.resolve(node, metadata, {})
    assert result_a.tags == ["a"]
    assert result_b.tags == ["a"]
    # Mutating one result's list must not affect the other
    result_a.tags.append("b")
    assert result_b.tags == ["a"]


# ------------------------------------------------------------------
# Scope
# ------------------------------------------------------------------

def test_resolver_does_not_invoke_handler():
    resolver = InputResolver()
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=1),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=1.0),
        },
    )
    metadata = _make_metadata()
    resolver.resolve(node, metadata, {})
    # If the handler were invoked, it would raise RuntimeError


def test_resolver_does_not_access_registry():
    resolver = InputResolver()
    # No registry is passed; resolve only uses compiled_node, metadata, outputs
    node = _make_node(
        "n",
        {
            "document_id": LiteralInput(value="doc-1"),
            "count": LiteralInput(value=1),
            "enabled": LiteralInput(value=True),
            "score": LiteralInput(value=1.0),
        },
    )
    metadata = _make_metadata()
    result = resolver.resolve(node, metadata, {})
    assert isinstance(result, ExtractInput)


# ------------------------------------------------------------------
# External input references
# ------------------------------------------------------------------

class DocumentMetadataInput(BaseModel):
    filename: str = Field(...)
    content_length: int = Field(...)


class ChunkInput(BaseModel):
    filename: str = Field(...)
    text: str = Field(...)


def _make_chunk_metadata() -> TaskMetadata:
    def _handler(context: ExecutionContext, inp: BaseModel) -> BaseModel:
        raise RuntimeError("handler must not be invoked by the resolver")

    return TaskMetadata(
        task_type="chunk",
        version="1.0.0",
        name="chunk",
        description="chunk",
        input_schema=ChunkInput,
        output_schema=ChunkInput,
        required_permissions=[],
        handler=_handler,
    )


def test_resolve_external_input_from_pydantic_model():
    resolver = InputResolver()
    metadata = _make_chunk_metadata()
    external = DocumentMetadataInput(filename="doc.txt", content_length=8)
    node = _make_node(
        "chunk",
        {
            "filename": ExternalInputReference(
                input_key="document_metadata", input_field="filename"
            ),
            "text": LiteralInput(value="hello"),
        },
    )
    result = resolver.resolve(node, metadata, {}, {"document_metadata": external})
    assert isinstance(result, ChunkInput)
    assert result.filename == "doc.txt"
    assert result.text == "hello"


def test_resolve_external_input_from_dict():
    resolver = InputResolver()
    metadata = _make_chunk_metadata()
    external = {"filename": "doc.txt", "content_length": 8}
    node = _make_node(
        "chunk",
        {
            "filename": ExternalInputReference(
                input_key="document_metadata", input_field="filename"
            ),
            "text": LiteralInput(value="hello"),
        },
    )
    result = resolver.resolve(
        node, metadata, {}, {"document_metadata": external}
    )
    assert isinstance(result, ChunkInput)
    assert result.filename == "doc.txt"
    assert result.text == "hello"


def test_missing_external_input_key_raises():
    resolver = InputResolver()
    metadata = _make_chunk_metadata()
    node = _make_node(
        "chunk",
        {
            "filename": ExternalInputReference(
                input_key="document_metadata", input_field="filename"
            ),
            "text": LiteralInput(value="hello"),
        },
    )
    with pytest.raises(MissingExternalInputError) as exc:
        resolver.resolve(node, metadata, {}, {})
    assert exc.value.node_id == "chunk"
    assert exc.value.input_key == "document_metadata"
    assert "document_metadata" in str(exc)


def test_none_external_inputs_raises():
    resolver = InputResolver()
    metadata = _make_chunk_metadata()
    node = _make_node(
        "chunk",
        {
            "filename": ExternalInputReference(
                input_key="document_metadata", input_field="filename"
            ),
            "text": LiteralInput(value="hello"),
        },
    )
    with pytest.raises(MissingExternalInputError):
        resolver.resolve(node, metadata, {}, None)


def test_missing_external_input_field_raises():
    resolver = InputResolver()
    metadata = _make_chunk_metadata()
    external = DocumentMetadataInput(filename="doc.txt", content_length=8)
    node = _make_node(
        "chunk",
        {
            "filename": ExternalInputReference(
                input_key="document_metadata", input_field="nonexistent"
            ),
            "text": LiteralInput(value="hello"),
        },
    )
    with pytest.raises(MissingExternalInputFieldError) as exc:
        resolver.resolve(node, metadata, {}, {"document_metadata": external})
    assert exc.value.node_id == "chunk"
    assert exc.value.input_key == "document_metadata"
    assert exc.value.input_field == "nonexistent"


def test_missing_external_input_field_dict_raises():
    resolver = InputResolver()
    metadata = _make_chunk_metadata()
    external = {"filename": "doc.txt"}
    node = _make_node(
        "chunk",
        {
            "filename": ExternalInputReference(
                input_key="document_metadata", input_field="nonexistent"
            ),
            "text": LiteralInput(value="hello"),
        },
    )
    with pytest.raises(MissingExternalInputFieldError):
        resolver.resolve(node, metadata, {}, {"document_metadata": external})


def test_external_input_resolver_does_not_mutate_external_inputs():
    resolver = InputResolver()
    metadata = _make_chunk_metadata()
    external = DocumentMetadataInput(filename="doc.txt", content_length=8)
    node = _make_node(
        "chunk",
        {
            "filename": ExternalInputReference(
                input_key="document_metadata", input_field="filename"
            ),
            "text": LiteralInput(value="hello"),
        },
    )
    resolver.resolve(node, metadata, {}, {"document_metadata": external})
    assert external.filename == "doc.txt"
    assert external.content_length == 8
