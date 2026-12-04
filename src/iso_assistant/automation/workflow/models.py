"""Workflow definition data contracts for the Universal Automation Engine.

Defines Pydantic models used to describe workflows as directed acyclic graphs
(DAGs) of registered tasks, together with the explicit, typed input-mapping
references used to wire node inputs to literals or upstream outputs.

All models are frozen and their collections are deeply immutable so that a
validated workflow definition cannot be accidentally mutated after creation.
LiteralInput.value is restricted to JSON-compatible values and deeply frozen.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


def _validate_literal_value(value: Any, seen: set[int] | None = None) -> Any:
    """Validate JSON-compatible literal value and return a deep-frozen copy.

    Accepted types: None, bool, int, finite float, str, list of accepted
    values, Mapping with str keys and accepted values.

    Rejected: custom objects, Pydantic models, dataclass instances, tuple,
    set/frozenset, bytes/bytearray, non-str mapping keys, NaN/Infinity floats,
    cyclic structures.
    """
    if seen is None:
        seen = set()

    # Cycle detection using object identity.
    obj_id = id(value)
    if obj_id in seen:
        raise ValueError("cyclic structure detected in literal value")

    # Scalars: None, bool, int, str
    if value is None or isinstance(value, (bool, int, str)):
        return value

    # Float must be finite.
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(
                "float value must be finite (NaN and Infinity are not allowed)"
            )
        return value

    # List -> tuple (deep frozen copy).
    if isinstance(value, list):
        seen.add(obj_id)
        try:
            return tuple(_validate_literal_value(item, seen) for item in value)
        finally:
            seen.discard(obj_id)

    # Mapping (incl. MappingProxyType) -> new independent MappingProxyType.
    if isinstance(value, Mapping):
        for key in value:
            if not isinstance(key, str) or key.strip() == "":
                raise ValueError(
                    "literal mapping keys must be non-empty, non-whitespace strings"
                )
        seen.add(obj_id)
        try:
            frozen_items: dict[str, Any] = {}
            for key, val in value.items():
                frozen_items[key] = _validate_literal_value(val, seen)
            return MappingProxyType(frozen_items)
        finally:
            seen.discard(obj_id)

    # Everything else is rejected: tuple, set, frozenset, bytes, bytearray,
    # custom objects, Pydantic models, dataclass instances.
    raise ValueError(f"unsupported literal value type: {type(value).__name__}")


def _deep_freeze(value: Any) -> Any:
    """Recursively convert mutable containers to immutable equivalents.

    Handles dict and Mapping (-> MappingProxyType), list (-> tuple).
    Idempotent on already-frozen values. Does not validate types - that is
    the responsibility of _validate_literal_value.
    """
    if isinstance(value, Mapping):
        return MappingProxyType({k: _deep_freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_deep_freeze(v) for v in value)
    return value


def _serialize_frozen(value: Any) -> Any:
    """Recursively convert frozen containers to JSON-compatible types.

    tuple -> list, MappingProxyType -> dict. Scalars are returned unchanged.
    Used by field serializers so model_dump() and model_dump_json() work.
    """
    if isinstance(value, MappingProxyType):
        return {k: _serialize_frozen(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_serialize_frozen(v) for v in value]
    return value


def _not_blank(v: str) -> str:
    if v.strip() == "":
        raise ValueError("must not be blank or whitespace only")
    return v


def _validate_mapping_keys(mapping: Mapping[str, Any]) -> None:
    for key in mapping:
        if not isinstance(key, str) or key.strip() == "":
            raise ValueError(
                "input_mapping keys must be non-empty, non-whitespace strings"
            )


class LiteralInput(BaseModel):
    """A literal value supplied to a task input field.

    ``value`` is restricted to JSON-compatible types and deeply frozen so
    that no mutable reference can escape the model.
    """

    kind: Literal["literal"] = "literal"
    value: Any

    model_config = ConfigDict(
        extra="forbid", arbitrary_types_allowed=True, frozen=True
    )

    @field_validator("value", mode="after")
    @classmethod
    def _validate_and_freeze_value(cls, v: Any) -> Any:
        return _validate_literal_value(v)

    @field_serializer("value", mode="plain")
    @staticmethod
    def _serialize_value(value: Any) -> Any:
        return _serialize_frozen(value)


class NodeOutputReference(BaseModel):
    """A reference to a top-level output field of an upstream node."""

    kind: Literal["node_output"] = "node_output"
    node_id: str = Field(
        min_length=1, description="Identifier of the source node"
    )
    output_field: str = Field(
        min_length=1, description="Top-level output field name"
    )

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("node_id", "output_field")
    @classmethod
    def _not_blank_ref(cls, v: str) -> str:
        return _not_blank(v)


class ExternalInputField(BaseModel):
    """Declaration of a single field in the external input schema.

    Describes structure and types only. Never contains actual invocation
    values or document content.
    """

    name: str = Field(min_length=1, description="External input field name")
    field_type: type = Field(..., description="Python type of the field")

    model_config = ConfigDict(
        extra="forbid", frozen=True, arbitrary_types_allowed=True
    )

    @field_validator("name")
    @classmethod
    def _not_blank_field_name(cls, v: str) -> str:
        return _not_blank(v)


class ExternalInputDeclaration(BaseModel):
    """Declaration of the external input schema for a workflow.

    Describes which external input keys and fields are available for
    reference by workflow nodes. Contains structure and types only,
    never invocation values.
    """

    fields: tuple[ExternalInputField, ...] = Field(
        default_factory=tuple,
        description="Declared external input fields",
    )

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("fields", mode="after")
    @classmethod
    def _unique_field_names(
        cls, fields: tuple[ExternalInputField, ...]
    ) -> tuple[ExternalInputField, ...]:
        seen: set[str] = set()
        for field in fields:
            if field.name in seen:
                raise ValueError(
                    f"duplicate external input field name: {field.name!r}"
                )
            seen.add(field.name)
        return fields


class ExternalInputReference(BaseModel):
    """A reference to a field in the external invocation input.

    Identifies an external input key and a field within that input.
    Contains no payload values—only a declarative reference that is
    resolved at execution time from externally supplied data.
    """

    kind: Literal["external_input"] = "external_input"
    input_key: str = Field(
        min_length=1, description="External input key"
    )
    input_field: str = Field(
        min_length=1, description="Field within the external input"
    )

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("input_key", "input_field")
    @classmethod
    def _not_blank_external_ref(cls, v: str) -> str:
        return _not_blank(v)


InputEntry = Annotated[
    LiteralInput | NodeOutputReference | ExternalInputReference,
    Field(discriminator="kind"),
]


class WorkflowEdge(BaseModel):
    """A dependency edge: ``source_node_id -> target_node_id``.

    Edges define dependencies, not execution instructions.
    """

    source_node_id: str = Field(
        min_length=1, description="Identifier of the upstream (source) node"
    )
    target_node_id: str = Field(
        min_length=1, description="Identifier of the downstream (target) node"
    )

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("source_node_id", "target_node_id")
    @classmethod
    def _not_blank_edge(cls, v: str) -> str:
        return _not_blank(v)

    @field_validator("target_node_id")
    @classmethod
    def _no_self_edge(cls, v: str, info) -> str:
        source = info.data.get("source_node_id") if info.data else None
        if source is not None and v == source:
            raise ValueError("self-dependency is prohibited")
        return v


class WorkflowNode(BaseModel):
    """A workflow node referencing exactly one registered task type and version."""

    node_id: str = Field(
        min_length=1, description="Unique node identifier within the workflow"
    )
    task_type: str = Field(min_length=1, description="Registered task type")
    task_version: str = Field(min_length=1, description="Exact task version")
    input_mapping: Mapping[str, InputEntry] = Field(
        default_factory=dict,
        description="Mapping of target input fields to data references",
    )

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("node_id", "task_type", "task_version")
    @classmethod
    def _not_blank_node(cls, v: str) -> str:
        return _not_blank(v)

    @field_validator("input_mapping", mode="after")
    @classmethod
    def _freeze_mapping(
        cls, v: Mapping[str, InputEntry]
    ) -> MappingProxyType[str, InputEntry]:
        _validate_mapping_keys(v)
        return MappingProxyType(dict(v))

    @field_serializer("input_mapping", mode="plain")
    @staticmethod
    def _serialize_input_mapping(
        mapping: MappingProxyType[str, InputEntry],
    ) -> dict[str, Any]:
        return {k: v.model_dump() for k, v in mapping.items()}


class WorkflowDefinition(BaseModel):
    """A workflow definition: a DAG of registered tasks."""

    workflow_id: str = Field(
        min_length=1, description="Non-empty stable workflow identifier"
    )
    name: str = Field(min_length=1, description="Non-empty workflow name")
    version: str = Field(..., description="Semantic version in X.Y.Z format")
    description: str = Field(min_length=1, description="Non-empty description")
    nodes: tuple[WorkflowNode, ...] = Field(default_factory=tuple)
    edges: tuple[WorkflowEdge, ...] = Field(default_factory=tuple)
    external_inputs: ExternalInputDeclaration | None = Field(
        default=None,
        description="Optional declaration of external input fields available to nodes",
    )

    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("workflow_id", "name", "description")
    @classmethod
    def _not_blank_wf(cls, v: str) -> str:
        return _not_blank(v)

    @field_validator("version")
    @classmethod
    def _version_must_be_semver(cls, v: str) -> str:
        if not SEMVER_PATTERN.match(v):
            raise ValueError("version must follow semantic versioning X.Y.Z")
        return v

    @field_validator("nodes", mode="after")
    @classmethod
    def _unique_and_freeze_nodes(
        cls, nodes: tuple[WorkflowNode, ...]
    ) -> tuple[WorkflowNode, ...]:
        seen: set[str] = set()
        for node in nodes:
            if node.node_id in seen:
                raise ValueError(f"duplicate node identifier: {node.node_id!r}")
            seen.add(node.node_id)
        return nodes

    @field_validator("edges", mode="after")
    @classmethod
    def _unique_and_freeze_edges(
        cls, edges: tuple[WorkflowEdge, ...]
    ) -> tuple[WorkflowEdge, ...]:
        seen: set[tuple[str, str]] = set()
        for edge in edges:
            key = (edge.source_node_id, edge.target_node_id)
            if key in seen:
                raise ValueError(f"duplicate edge: {key!r}")
            seen.add(key)
        return edges
