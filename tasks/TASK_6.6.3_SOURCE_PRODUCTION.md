# TASK 6.6.3 — Source Production for External Input Injection

This document provides the complete source code for all production files
modified as part of TASK 6.6.3 (Core Engine External Input Injection).

No source code was deleted. Existing `LiteralInput`, `NodeOutputReference`,
and `InputEntry` (union of LiteralInput | NodeOutputReference) were preserved;
`ExternalInputReference` was added as a third union member.

All files below reflect the exact current state of the working copy.

---

## 1. `src/iso_assistant/automation/workflow/models.py`

```python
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
```

---

## 2. `src/iso_assistant/automation/workflow/__init__.py`

```python
"""Workflow definition, DAG validation, and compilation layer."""

from .compiler import CompiledNode, CompiledPlan, WorkflowCompiler
from .errors import (
    DuplicateWorkflowNodeError,
    IncompatibleWorkflowSchemaError,
    InvalidInputMappingError,
    InvalidOutputReferenceError,
    InvalidWorkflowDefinitionError,
    InvalidWorkflowEdgeError,
    UnknownTaskTypeError,
    UnknownTaskVersionError,
    UnknownWorkflowNodeError,
    WorkflowCompilationError,
    WorkflowCycleError,
    WorkflowError,
)
from .models import (
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
    InputEntry,
    LiteralInput,
    NodeOutputReference,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)
from .validation import ValidationResult, WorkflowValidator

__all__ = [
    "CompiledNode",
    "CompiledPlan",
    "DuplicateWorkflowNodeError",
    "ExternalInputDeclaration",
    "ExternalInputField",
    "ExternalInputReference",
    "IncompatibleWorkflowSchemaError",
    "InputEntry",
    "InvalidInputMappingError",
    "InvalidOutputReferenceError",
    "InvalidWorkflowDefinitionError",
    "InvalidWorkflowEdgeError",
    "LiteralInput",
    "NodeOutputReference",
    "UnknownTaskTypeError",
    "UnknownTaskVersionError",
    "UnknownWorkflowNodeError",
    "ValidationResult",
    "WorkflowCompilationError",
    "WorkflowCompiler",
    "WorkflowCycleError",
    "WorkflowDefinition",
    "WorkflowEdge",
    "WorkflowError",
    "WorkflowNode",
    "WorkflowValidator",
]
```

---

## 3. `src/iso_assistant/automation/workflow/validation.py`

```python
"""Workflow graph validation and deterministic topological ordering."""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, get_type_hints

from pydantic import TypeAdapter
from pydantic import ValidationError as PydanticValidationError

from ..errors import UnknownTaskError, UnknownVersionError
from ..registry import TaskRegistry
from .errors import (
    IncompatibleWorkflowSchemaError,
    InvalidInputMappingError,
    InvalidOutputReferenceError,
    UnknownTaskTypeError,
    UnknownTaskVersionError,
    UnknownWorkflowNodeError,
    WorkflowCycleError,
)
from .models import (
    ExternalInputReference,
    LiteralInput,
    NodeOutputReference,
    WorkflowDefinition,
)


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of a successful workflow validation."""

    definition: WorkflowDefinition
    execution_order: tuple[str, ...]


class WorkflowValidator:
    """Validates a :class:`WorkflowDefinition` and produces a deterministic order."""

    def __init__(self, registry: TaskRegistry) -> None:
        self._registry = registry

    # ------------------------------------------------------------------
    def validate(self, definition: WorkflowDefinition) -> ValidationResult:
        node_ids = self._validate_tasks(definition)
        adjacency, in_degree = self._validate_edges(definition, node_ids)
        order = self._topological_order(definition, node_ids, adjacency, in_degree)
        self._validate_mappings(definition, order, adjacency)
        return ValidationResult(definition=definition, execution_order=order)

    def _validate_tasks(self, definition: WorkflowDefinition) -> set[str]:
        node_ids: set[str] = set()
        for node in definition.nodes:
            node_ids.add(node.node_id)
            try:
                self._registry.get(node.task_type, node.task_version)
            except UnknownTaskError as exc:
                raise UnknownTaskTypeError(
                    f"Node '{node.node_id}': task type '{node.task_type}' is not registered."
                ) from exc
            except UnknownVersionError as exc:
                raise UnknownTaskVersionError(
                    f"Node '{node.node_id}': version '{node.task_version}' for task type '{node.task_type}' is not registered."
                ) from exc
        return node_ids

    def _validate_edges(
        self, definition: WorkflowDefinition, node_ids: set[str]
    ) -> tuple[dict[str, list[str]], dict[str, int]]:
        adjacency: dict[str, list[str]] = {nid: [] for nid in node_ids}
        in_degree: dict[str, int] = {nid: 0 for nid in node_ids}
        for edge in definition.edges:
            if edge.source_node_id not in node_ids:
                raise UnknownWorkflowNodeError(
                    f"Edge references unknown source node '{edge.source_node_id}'."
                )
            if edge.target_node_id not in node_ids:
                raise UnknownWorkflowNodeError(
                    f"Edge references unknown target node '{edge.target_node_id}'."
                )
            adjacency[edge.source_node_id].append(edge.target_node_id)
            in_degree[edge.target_node_id] += 1
        return adjacency, in_degree

    def _topological_order(
        self,
        definition: WorkflowDefinition,
        node_ids: set[str],
        adjacency: dict[str, list[str]],
        in_degree: dict[str, int],
    ) -> tuple[str, ...]:
        """Kahn's algorithm with lexicographic tie-breaking by node_id.

        A min-heap guarantees that whenever several nodes are eligible, the
        lexicographically smallest ``node_id`` is emitted first, making the
        order deterministic regardless of the original node/edge ordering.
        """
        available = [nid for nid in node_ids if in_degree[nid] == 0]
        heapq.heapify(available)
        order: list[str] = []
        local_in_degree = dict(in_degree)
        while available:
            current = heapq.heappop(available)
            order.append(current)
            for target in adjacency[current]:
                local_in_degree[target] -= 1
                if local_in_degree[target] == 0:
                    heapq.heappush(available, target)
        if len(order) != len(node_ids):
            blocked = sorted(node_ids - set(order))
            raise WorkflowCycleError(
                "Workflow contains a directed cycle; cyclic or blocked nodes: "
                + ", ".join(blocked)
            )
        return tuple(order)

    def _resolve_type_hints(
        self, schema: Any, node_id: str, context: str
    ) -> dict[str, Any]:
        """Resolve type hints for a schema, raising a clear error on forward refs.

        Only ``NameError`` (unresolved forward reference) is caught and converted
        into a workflow validation error. Unexpected errors propagate so they are
        never silently masked as a successful compatibility check.
        """
        try:
            return get_type_hints(schema)
        except NameError as exc:
            raise InvalidInputMappingError(
                f"Node '{node_id}': cannot resolve type annotations in {context}: "
                f"unresolved forward reference."
            ) from exc

    def _validate_mappings(
        self,
        definition: WorkflowDefinition,
        order: tuple[str, ...],
        adjacency: dict[str, list[str]],
    ) -> None:
        nodes = {node.node_id: node for node in definition.nodes}

        # descendants[start] = set of nodes reachable from start via directed edges.
        descendants: dict[str, set[str]] = {}
        for start in nodes:
            seen: set[str] = set()
            stack = list(adjacency[start])
            while stack:
                current = stack.pop()
                if current in seen:
                    continue
                seen.add(current)
                stack.extend(adjacency[current])
            descendants[start] = seen

        for node_id in order:
            node = nodes[node_id]
            meta = self._registry.get(node.task_type, node.task_version)
            input_schema = meta.input_schema

            input_hints = self._resolve_type_hints(
                input_schema, node_id, "input schema"
            )
            input_fields = input_schema.model_fields

            # Missing required input fields must not be silently filled with None.
            for field_name, field_info in input_fields.items():
                if field_info.is_required() and field_name not in node.input_mapping:
                    raise InvalidInputMappingError(
                        f"Node '{node_id}': required input field '{field_name}' is not mapped."
                    )

            for target_field, entry in node.input_mapping.items():
                if target_field not in input_fields:
                    raise InvalidInputMappingError(
                        f"Node '{node_id}': unknown target input field '{target_field}'."
                    )
                target_type = input_hints.get(
                    target_field, input_fields[target_field].annotation
                )

                if isinstance(entry, LiteralInput):
                    if not _literal_compatible(entry.value, target_type):
                        raise IncompatibleWorkflowSchemaError(
                            f"Node '{node_id}': literal value is incompatible with input field '{target_field}'."
                        )
                elif isinstance(entry, NodeOutputReference):
                    source_node_id = entry.node_id
                    if source_node_id not in nodes:
                        raise InvalidOutputReferenceError(
                            f"Node '{node_id}': references unknown node '{source_node_id}'."
                        )
                    if node_id not in descendants.get(source_node_id, set()):
                        raise InvalidOutputReferenceError(
                            f"Node '{node_id}': node '{source_node_id}' is not an ancestor."
                        )
                    source_meta = self._registry.get(
                        nodes[source_node_id].task_type,
                        nodes[source_node_id].task_version,
                    )
                    source_output_fields = source_meta.output_schema.model_fields
                    source_hints = self._resolve_type_hints(
                        source_meta.output_schema,
                        node_id,
                        f"output schema of task '{nodes[source_node_id].task_type}' "
                        f"v{nodes[source_node_id].task_version}",
                    )
                    if entry.output_field not in source_output_fields:
                        raise InvalidOutputReferenceError(
                            f"Node '{node_id}': unknown output field '{entry.output_field}' on node '{source_node_id}'."
                        )
                    source_type = source_hints.get(
                        entry.output_field,
                        source_output_fields[entry.output_field].annotation,
                    )
                    if not _types_compatible(source_type, target_type):
                        raise IncompatibleWorkflowSchemaError(
                            f"Node '{node_id}': output field '{entry.output_field}' of node '{source_node_id}' "
                            f"is incompatible with input field '{target_field}'."
                        )
                elif isinstance(entry, ExternalInputReference):
                    external = definition.external_inputs
                    if external is None:
                        raise InvalidInputMappingError(
                            f"Node '{node_id}': external input reference to '{entry.input_key}' requires "
                            f"an external_inputs declaration on the workflow definition."
                        )
                    field_names = {f.name for f in external.fields}
                    if entry.input_key not in field_names:
                        raise InvalidInputMappingError(
                            f"Node '{node_id}': unknown external input key '{entry.input_key}'. Declared keys: "
                            f"{sorted(field_names)}."
                        )
                    declared = next(
                        f for f in external.fields if f.name == entry.input_key
                    )
                    field_type = declared.field_type
                    declared_field_type: Any = field_type
                    if hasattr(field_type, "model_fields"):
                        if entry.input_field not in field_type.model_fields:
                            raise InvalidInputMappingError(
                                f"Node '{node_id}': external input field '{entry.input_field}' not found "
                                f"on declared type for key '{entry.input_key}'."
                            )
                        declared_field_type = field_type.model_fields[
                            entry.input_field
                        ].annotation
                    target_type = input_hints.get(
                        target_field, input_fields[target_field].annotation
                    )
                    if not _types_compatible(declared_field_type, target_type):
                        raise IncompatibleWorkflowSchemaError(
                            f"Node '{node_id}': external input field '{entry.input_field}' of key '{entry.input_key}' "
                            f"is incompatible with input field '{target_field}'."
                        )


def _thaw(value: Any) -> Any:
    """Convert frozen containers back to mutable equivalents for type validation.

    Restores:
      - frozen list (tuple) -> list
      - frozen mapping (MappingProxyType) -> independent dict
      - scalars -> unchanged type

    The stored value remains deeply immutable; this is only used to present a
    JSON-compatible mutable representation to :func:`TypeAdapter.validate_python`.
    """
    if isinstance(value, MappingProxyType):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


def _literal_compatible(value: Any, field_type: Any) -> bool:
    """Validate a literal value against a target input field type (strict).

    Only expected Pydantic/type errors are caught; programming errors propagate.
    Frozen containers are thawed before validation so that immutable tuples and
    mapping proxies remain compatible with list and dict field types.
    """
    try:
        thawed = _thaw(value)
        TypeAdapter(field_type).validate_python(thawed, strict=True)
        return True
    except (PydanticValidationError, TypeError, ValueError):
        return False


def _types_compatible(source_type: Any, target_type: Any) -> bool:
    """Conservative static compatibility between an output and an input type.

    Returns True only when the target type is ``typing.Any``, when the source
    and target types are identical, or when the source type is a subclass of
    the target type (including Pydantic ``BaseModel`` subclasses). Everything
    else is conservatively treated as incompatible. Field *existence* is always
    verified; full type compatibility is not claimed.
    """
    if target_type is Any:
        return True
    if source_type is target_type:
        return True
    if isinstance(source_type, type) and isinstance(target_type, type):
        try:
            if issubclass(source_type, target_type):
                return True
        except TypeError:
            pass
    return False
```

---

## 4. `src/iso_assistant/automation/workflow/compiler.py`

```python
"""Workflow compiler producing immutable execution plans."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from ..registry import TaskRegistry
from .errors import WorkflowCompilationError, WorkflowError
from .models import (
    ExternalInputDeclaration,
    ExternalInputReference,
    InputEntry,
    LiteralInput,
    NodeOutputReference,
    WorkflowDefinition,
)
from .validation import WorkflowValidator, _thaw


@dataclass(frozen=True)
class CompiledNode:
    """An immutable, compiled description of a single workflow node."""

    node_id: str
    task_type: str
    task_version: str
    input_mapping: MappingProxyType[str, InputEntry]
    dependencies: tuple[str, ...]


@dataclass(frozen=True)
class CompiledPlan:
    """An immutable execution plan: a description of what could be executed later.

    Contains no handler objects and no execution state. It is fully independent
    of the source :class:`WorkflowDefinition` — every mapping entry is copied
    and deeply frozen so that later mutation of the source workflow cannot
    affect the compiled plan.
    """

    workflow_id: str
    version: str
    nodes: tuple[CompiledNode, ...]
    external_inputs: ExternalInputDeclaration | None = None


class WorkflowCompiler:
    """Compiles a validated :class:`WorkflowDefinition` into an immutable plan.

    The compiler never invokes task handlers and performs no I/O.
    """

    def __init__(self, registry: TaskRegistry) -> None:
        self._registry = registry
        self._validator = WorkflowValidator(registry)

    def compile(self, definition: WorkflowDefinition) -> CompiledPlan:
        try:
            result = self._validator.validate(definition)
        except WorkflowError as exc:
            raise WorkflowCompilationError(
                f"Failed to compile workflow '{getattr(definition, 'workflow_id', '<unknown>')}': {exc}"
            ) from exc

        nodes_by_id: dict[str, Any] = {node.node_id: node for node in definition.nodes}
        upstream: dict[str, list[str]] = {
            node.node_id: [] for node in definition.nodes
        }
        for edge in definition.edges:
            upstream[edge.target_node_id].append(edge.source_node_id)

        compiled_nodes = []
        for node_id in result.execution_order:
            node = nodes_by_id[node_id]
            meta = self._registry.get(node.task_type, node.task_version)
            compiled_nodes.append(
                CompiledNode(
                    node_id=node.node_id,
                    task_type=meta.task_type,
                    task_version=meta.version,
                    input_mapping=self._freeze_input_mapping(node.input_mapping),
                    dependencies=tuple(sorted(upstream[node_id])),
                )
            )

        return CompiledPlan(
            workflow_id=definition.workflow_id,
            version=definition.version,
            nodes=tuple(compiled_nodes),
            external_inputs=definition.external_inputs,
        )

    @staticmethod
    def _freeze_input_mapping(
        input_mapping: Mapping[str, InputEntry],
    ) -> MappingProxyType[str, InputEntry]:
        """Create a deeply frozen, independent copy of a node's input mapping.

        Each mapping entry is copied so the compiled plan does not share
        mutable references with the source workflow definition. For
        ``LiteralInput`` entries the value is thawed to a JSON-compatible
        mutable representation, re-validated through the ``LiteralInput``
        constructor (which re-freezes it), and stored as a new independent
        object. ``NodeOutputReference`` entries are reconstructed from their
        immutable string fields.
        """
        frozen: dict[str, InputEntry] = {}
        for key, entry in input_mapping.items():
            if isinstance(entry, LiteralInput):
                # Thaw → validate → freeze: independent copy of the literal value.
                thawed = _thaw(entry.value)
                frozen[key] = LiteralInput(value=thawed)
            elif isinstance(entry, NodeOutputReference):
                frozen[key] = NodeOutputReference(
                    node_id=entry.node_id, output_field=entry.output_field
                )
            else:  # ExternalInputReference
                frozen[key] = ExternalInputReference(
                    input_key=entry.input_key, input_field=entry.input_field
                )
        return MappingProxyType(frozen)
```

---

## 5. `src/iso_assistant/automation/execution/__init__.py`

```python
"""Execution state layer for the Universal Automation Engine."""

from .errors import (
    ExecutionError,
    InputModelValidationError,
    InputResolutionError,
    InvalidExecutionStateTransitionError,
    InvalidNodeOutputError,
    MissingExternalInputError,
    MissingExternalInputFieldError,
    MissingNodeOutputError,
    MissingOutputFieldError,
)
from .input_resolver import InputResolver
from .sequential_executor import SequentialWorkflowExecutor
from .state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeExecutionState,
    NodeRunStatus,
    WorkflowExecutionState,
    WorkflowRunStatus,
)

__all__ = [
    "ExecutionError",
    "ExecutionErrorInfo",
    "ExecutionResult",
    "InputModelValidationError",
    "InputResolutionError",
    "InputResolver",
    "InvalidExecutionStateTransitionError",
    "InvalidNodeOutputError",
    "MissingExternalInputError",
    "MissingExternalInputFieldError",
    "MissingNodeOutputError",
    "MissingOutputFieldError",
    "NodeExecutionState",
    "NodeRunStatus",
    "SequentialWorkflowExecutor",
    "WorkflowExecutionState",
    "WorkflowRunStatus",
]
```

---

## 6. `src/iso_assistant/automation/execution/errors.py`

```python
"""Typed errors for the execution state layer.

All execution errors derive from :class:`ExecutionError`, which itself derives
from the automation core :class:`~iso_assistant.automation.errors.AutomationError`,
so every expected execution failure is catchable through a common base class and
never through a generic :class:`Exception`.
"""

from iso_assistant.automation.errors import AutomationError


class ExecutionError(AutomationError):
    """Base class for all execution-related errors."""


class InvalidExecutionStateTransitionError(ExecutionError):
    """Raised when an execution state transition is invalid.

    Identifies the attempted operation, the current state, and the reason the
    transition is not permitted.
    """

    def __init__(self, operation: str, current_state: str, reason: str) -> None:
        self.operation = operation
        self.current_state = current_state
        self.reason = reason
        super().__init__(
            "Invalid state transition for '"
            + operation
            + "': current state is "
            + repr(current_state)
            + "; "
            + reason
        )


class InputResolutionError(ExecutionError):
    """Base class for all input resolution failures.

    Identifies the node for which input resolution failed.
    """

    def __init__(self, node_id: str, message: str) -> None:
        self.node_id = node_id
        super().__init__(
            "Input resolution failed for node "
            + repr(node_id)
            + ": "
            + message
        )


class MissingNodeOutputError(InputResolutionError):
    """Raised when a referenced node output is not available in node_outputs."""

    def __init__(self, node_id: str, source_node_id: str) -> None:
        self.source_node_id = source_node_id
        super().__init__(
            node_id,
            "node output from source node "
            + repr(source_node_id)
            + " is not available",
        )


class MissingOutputFieldError(InputResolutionError):
    """Raised when a requested output field is absent from the source output."""

    def __init__(self, node_id: str, source_node_id: str, output_field: str) -> None:
        self.source_node_id = source_node_id
        self.output_field = output_field
        super().__init__(
            node_id,
            "output field "
            + repr(output_field)
            + " is absent on source node "
            + repr(source_node_id)
            + " output",
        )


class InvalidNodeOutputError(InputResolutionError):
    """Raised when a runtime output is not a Pydantic BaseModel instance."""

    def __init__(
        self, node_id: str, source_node_id: str, output_type: str
    ) -> None:
        self.source_node_id = source_node_id
        self.output_type = output_type
        super().__init__(
            node_id,
            "runtime output from source node "
            + repr(source_node_id)
            + " is not a Pydantic BaseModel instance (got "
            + output_type
            + ")",
        )


class InputModelValidationError(InputResolutionError):
    """Raised when resolved values cannot produce the required input model."""

    def __init__(self, node_id: str, message: str, cause: Exception) -> None:
        self.cause = cause
        super().__init__(node_id, message + " (caused by: " + str(cause) + ")")


class MissingExternalInputError(InputResolutionError):
    """Raised when an external input key is not supplied at execution time."""

    def __init__(self, node_id: str, input_key: str) -> None:
        self.input_key = input_key
        super().__init__(
            node_id,
            "external input key "
            + repr(input_key)
            + " was not supplied at execution time",
        )


class MissingExternalInputFieldError(InputResolutionError):
    """Raised when a requested field is absent from the supplied external input."""

    def __init__(
        self, node_id: str, input_key: str, input_field: str
    ) -> None:
        self.input_key = input_key
        self.input_field = input_field
        super().__init__(
            node_id,
            "external input field "
            + repr(input_field)
            + " is absent on supplied input for key "
            + repr(input_key),
        )
```

---

## 7. `src/iso_assistant/automation/execution/input_resolver.py`

```python
"""Input resolver for converting compiled node mappings into validated input models.

Resolves a compiled node's declarative input mapping (literal values and node
output references) into a validated Pydantic input model instance for a task
handler. Contains no task execution logic, no handler invocation, and no
workflow orchestration.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.workflow import CompiledNode
from iso_assistant.automation.workflow.models import (
    ExternalInputReference,
    LiteralInput,
    NodeOutputReference,
)

from .errors import (
    InputModelValidationError,
    InputResolutionError,
    InvalidNodeOutputError,
    MissingExternalInputError,
    MissingExternalInputFieldError,
    MissingNodeOutputError,
    MissingOutputFieldError,
)


def _thaw_value(value: Any) -> Any:
    """Recursively convert frozen containers to independent mutable equivalents.

    - ``tuple`` -> ``list``
    - ``MappingProxyType`` / ``Mapping`` -> ``dict``
    - scalars and other types -> unchanged

    Does not mutate the original value. Nested structures are preserved.
    """
    if isinstance(value, MappingProxyType):
        return {key: _thaw_value(val) for key, val in value.items()}
    if isinstance(value, Mapping):
        return {key: _thaw_value(val) for key, val in value.items()}
    if isinstance(value, tuple):
        return [_thaw_value(item) for item in value]
    return value


class InputResolver:
    """Resolves a compiled node's input mapping into a validated input model.

    The resolver is stateless and safe to reuse for multiple nodes and workflow
    runs. It never mutates the compiled node, its input mapping, or the
    supplied node outputs.
    """

    def resolve(
        self,
        compiled_node: CompiledNode,
        task_metadata: TaskMetadata,
        node_outputs: Mapping[str, BaseModel],
        external_inputs: Mapping[str, Any] | None = None,
    ) -> BaseModel:
        """Resolve ``compiled_node``'s input mapping into an input model.

        Args:
            compiled_node: The compiled node whose input mapping to resolve.
            task_metadata: Task metadata providing the target input schema.
            node_outputs: Mapping of source node IDs to their output model
                instances, used to resolve ``NodeOutputReference`` entries.
            external_inputs: Optional mapping of external input keys to their
                supplied runtime values, used to resolve
                ``ExternalInputReference`` entries.

        Returns:
            An instance of ``task_metadata.input_schema`` populated with the
            resolved input values.

        Raises:
            MissingNodeOutputError: a referenced source node output is missing.
            MissingOutputFieldError: a referenced output field is absent.
            InvalidNodeOutputError: a runtime output is not a BaseModel.
            MissingExternalInputError: an external input key was not supplied.
            MissingExternalInputFieldError: an external input field is absent.
            InputModelValidationError: resolved values fail schema validation.
        """
        input_schema = task_metadata.input_schema
        resolved: dict[str, Any] = {}

        for target_field, entry in compiled_node.input_mapping.items():
            if isinstance(entry, LiteralInput):
                resolved[target_field] = _thaw_value(entry.value)
            elif isinstance(entry, NodeOutputReference):
                resolved[target_field] = self._resolve_node_output(
                    compiled_node.node_id, entry, node_outputs
                )
            elif isinstance(entry, ExternalInputReference):
                resolved[target_field] = self._resolve_external_input(
                    compiled_node.node_id, entry, external_inputs
                )
            else:  # pragma: no cover - InputEntry is a closed union
                raise InputResolutionError(
                    compiled_node.node_id,
                    "unknown input entry type for field "
                    + repr(target_field)
                    + ": "
                    + type(entry).__name__,
                )

        try:
            return input_schema.model_validate(resolved, strict=True)
        except PydanticValidationError as exc:
            raise InputModelValidationError(
                compiled_node.node_id,
                "resolved values cannot produce input model "
                + input_schema.__name__,
                exc,
            ) from exc

    @staticmethod
    def _resolve_node_output(
        node_id: str,
        entry: NodeOutputReference,
        node_outputs: Mapping[str, BaseModel],
    ) -> Any:
        """Resolve a single ``NodeOutputReference`` to its runtime value."""
        if entry.node_id not in node_outputs:
            raise MissingNodeOutputError(node_id, entry.node_id)

        output = node_outputs[entry.node_id]
        if not isinstance(output, BaseModel):
            raise InvalidNodeOutputError(
                node_id, entry.node_id, type(output).__name__
            )

        if entry.output_field not in type(output).model_fields:
            raise MissingOutputFieldError(
                node_id, entry.node_id, entry.output_field
            )

        return getattr(output, entry.output_field)

    @staticmethod
    def _resolve_external_input(
        node_id: str,
        entry: ExternalInputReference,
        external_inputs: Mapping[str, Any] | None,
    ) -> Any:
        """Resolve a single ``ExternalInputReference`` to its runtime value."""
        if external_inputs is None or entry.input_key not in external_inputs:
            raise MissingExternalInputError(node_id, entry.input_key)

        external_value = external_inputs[entry.input_key]

        if isinstance(external_value, BaseModel):
            if entry.input_field not in type(external_value).model_fields:
                raise MissingExternalInputFieldError(
                    node_id, entry.input_key, entry.input_field
                )
            return getattr(external_value, entry.input_field)

        if isinstance(external_value, Mapping):
            if entry.input_field not in external_value:
                raise MissingExternalInputFieldError(
                    node_id, entry.input_key, entry.input_field
                )
            return external_value[entry.input_field]

        raise MissingExternalInputFieldError(
            node_id, entry.input_key, entry.input_field
        )
```

---

## 8. `src/iso_assistant/automation/execution/sequential_executor.py`

```python
"""Sequential workflow execution engine.

Executes a compiled workflow plan node by node in the topological order
produced by the compiler. Uses :class:`InputResolver` to resolve declarative
input mappings and invokes registered task handlers. Contains no persistence,
no async execution, and no parallel scheduling.

On failure, the executor captures the exception structurally in an
:class:`ExecutionResult` rather than propagating it to the caller.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel

from iso_assistant.automation.contracts import (
    ExecutionContext,
    TaskHandler,
    TaskMetadata,
)
from iso_assistant.automation.execution import InputResolver
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeRunStatus,
    WorkflowExecutionState,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import CompiledNode, CompiledPlan

__all__ = ["SequentialWorkflowExecutor"]


class SequentialWorkflowExecutor:
    """Executes a :class:`CompiledPlan` sequentially, node by node.

    The executor is stateless across runs: each call to :meth:`execute`
    creates a fresh :class:`WorkflowExecutionState` and a fresh output store.
    It is safe to reuse the same executor instance for multiple workflow runs.
    """

    def __init__(
        self,
        registry: TaskRegistry,
        input_resolver: InputResolver | None = None,
    ) -> None:
        self._registry = registry
        self._input_resolver = input_resolver or InputResolver()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute(
        self,
        plan: CompiledPlan,
        context: ExecutionContext,
        external_inputs: Mapping[str, Any] | None = None,
    ) -> ExecutionResult:
        """Execute ``plan`` sequentially and return an :class:`ExecutionResult`.

        The result always contains the final workflow state. On success,
        ``error`` is ``None`` and ``node_outputs`` holds every completed
        node's output. On failure, ``error`` is populated with structured
        failure information and ``node_outputs`` holds only outputs from
        nodes that reached :data:`NodeRunStatus.SUCCEEDED` before the
        failure.

        Runtime exceptions are captured and represented in the returned
        result; they are not re-raised to the caller.

        Args:
            plan: The compiled workflow plan to execute.
            context: The execution context providing run and actor identifiers.
            external_inputs: Optional mapping of external input keys to their
                supplied runtime values, used to resolve
                ``ExternalInputReference`` entries in node input mappings.
                External data is passed separately from the compiled plan and
                is never copied into compiled structures.

        Returns:
            An :class:`ExecutionResult` wrapping the final workflow state,
            completed node outputs, and optional failure information.
        """
        state = WorkflowExecutionState.from_plan(plan, context.run_id)
        state = state.start()

        node_outputs: dict[str, BaseModel] = {}
        error_info: ExecutionErrorInfo | None = None

        for node_id in state.execution_order:
            if error_info is not None:
                break

            try:
                compiled_node = self._node_by_id(plan, node_id)
                metadata = self._registry.get(
                    compiled_node.task_type, compiled_node.task_version
                )
                handler: TaskHandler = metadata.handler

                # Resolve inputs using previously produced outputs and
                # externally supplied input values.
                resolved_input = self._input_resolver.resolve(
                    compiled_node,
                    metadata,
                    MappingProxyType(node_outputs),
                    external_inputs,
                )

                # Transition node to RUNNING before invoking the handler.
                state = state.start_node(node_id)

                node_context = state.build_context(
                    run_id=state.run_id,
                    project_id=context.project_id,
                    actor_user_id=context.actor_user_id,
                    correlation_id=context.correlation_id,
                )
                output = handler(node_context, resolved_input)

                self._validate_output(node_id, metadata, output)

                # Store output only after the node successfully reaches
                # SUCCEEDED, so a failed node's output is never reported.
                state = state.complete_node(node_id)
                node_outputs[node_id] = output
            except Exception as exc:  # noqa: BLE001 - spec requires catching Exception, not BaseException
                error_info = self._build_error_info(exc, node_id)
                state = self._fail_node_and_workflow(state, node_id, exc)

        if error_info is None:
            state = state.complete()
            return ExecutionResult(
                state=state,
                node_outputs=node_outputs,
                error=None,
            )
        return ExecutionResult(
            state=state,
            node_outputs=node_outputs,
            error=error_info,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _node_by_id(plan: CompiledPlan, node_id: str) -> CompiledNode:
        for node in plan.nodes:
            if node.node_id == node_id:
                return node
        raise KeyError(f"Node '{node_id}' not found in compiled plan.")

    @staticmethod
    def _validate_output(
        node_id: str, metadata: TaskMetadata, output: Any
    ) -> None:
        """Verify the handler output matches the declared output schema."""
        if not isinstance(output, metadata.output_schema):
            raise TypeError(
                "Handler for node '"
                + node_id
                + "' returned output of type "
                + type(output).__name__
                + "; expected "
                + metadata.output_schema.__name__
                + "."
            )

    @staticmethod
    def _build_error_info(exc: Exception, node_id: str) -> ExecutionErrorInfo:
        """Build structured failure information from a caught exception.

        Does not store the raw exception object.
        """
        return ExecutionErrorInfo(
            exception_type=type(exc).__name__,
            message=str(exc),
            node_id=node_id,
        )

    def _fail_node_and_workflow(
        self,
        state: WorkflowExecutionState,
        node_id: str,
        exc: Exception,
    ) -> WorkflowExecutionState:
        """Mark the current node as FAILED (if RUNNING) and the workflow as FAILED.

        The workflow error message includes the exception type and message for
        diagnostic purposes.
        """
        try:
            current_node_state = state.node_state(node_id)
        except KeyError:
            current_node_state = None  # pragma: no cover - should not happen

        diagnostic = (
            type(exc).__name__
            + ": "
            + str(exc)
        )

        if (
            current_node_state is not None
            and current_node_state.status == NodeRunStatus.RUNNING
        ):
            state = state.fail_node(
                node_id, error=diagnostic
            )

        state = state.fail(error=diagnostic)
        return state
```

---

## 9. `src/iso_assistant/runtime/composition.py`

```python
"""Runtime composition for Phase 6 ISO 27001 components.

Constructs and wires the Universal Automation Engine components with the
existing ISO 27001 task handlers and document analyzer.

Global analyzer registration limitation
---------------------------------------
The existing ``analyze_document_handler`` obtains its analyzer through the
module-level global ``register_analyzer()`` / ``_get_analyzer()`` mechanism
in ``iso_assistant.automation.tasks.iso27001.document_analysis``. This
factory uses that mechanism because it is the only supported way to wire an
analyzer into the handler without modifying the Core Engine.

Consequence: the analyzer registration is global process state shared across
all runtime instances. Creating two runtimes with different analyzers causes
the second registration to overwrite the first, so a previously created
runtime will execute document analysis with the newly registered analyzer.
This is a pre-existing limitation of the global mechanism, not introduced by
this composition layer. A follow-up task should address per-instance analyzer
injection if runtime isolation is required.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution import (
    InputResolver,
    SequentialWorkflowExecutor,
)
from iso_assistant.automation.execution.state import ExecutionResult
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001 import (
    DOCUMENT_ANALYSIS_METADATA,
    DOCUMENT_EXTRACTION_METADATA,
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentAnalyzer,
    register_analyzer,
)
from iso_assistant.automation.workflow import (
    CompiledPlan,
    WorkflowCompiler,
    WorkflowValidator,
)


@dataclass(frozen=True)
class ISO27001Runtime:
    """Typed container for the configured Phase 6 runtime components.

    All components share a single :class:`TaskRegistry` instance, so the
    validator, compiler, and executor operate on the same registered task
    metadata. The container is immutable to prevent accidental reconfiguration
    after creation.
    """

    registry: TaskRegistry
    validator: WorkflowValidator
    compiler: WorkflowCompiler
    resolver: InputResolver
    executor: SequentialWorkflowExecutor

    def execute_with_external_inputs(
        self,
        plan: CompiledPlan,
        context: ExecutionContext,
        external_inputs: Mapping[str, Any] | None = None,
    ) -> ExecutionResult:
        """Execute ``plan`` with externally supplied input values.

        Delegates to :meth:`SequentialWorkflowExecutor.execute` with the
        supplied ``external_inputs`` mapping. External data is passed
        separately from the compiled plan and is never copied into compiled
        structures.

        Args:
            plan: The compiled workflow plan to execute.
            context: The execution context providing run and actor identifiers.
            external_inputs: Optional mapping of external input keys to their
                supplied runtime values.

        Returns:
            An :class:`ExecutionResult` wrapping the final workflow state,
            completed node outputs, and optional failure information.
        """
        return self.executor.execute(
            plan, context, external_inputs=external_inputs
        )


def register_iso27001_tasks(registry: TaskRegistry) -> None:
    """Register the four existing ISO 27001 task metadata objects.

    Uses :meth:`TaskRegistry.register`, preserving its existing
    duplicate-registration behavior (raises :class:`~iso_assistant.automation.errors.DuplicateTaskError`
    if any task type/version is already present). Registration is explicit and
    deterministic; no automatic module-import side effects occur.

    Args:
        registry: The registry to populate.

    Raises:
        DuplicateTaskError: If any task type/version is already registered.
    """
    registry.register(DOCUMENT_EXTRACTION_METADATA)
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)


def create_iso27001_runtime(
    document_analyzer: DocumentAnalyzer,
) -> ISO27001Runtime:
    """Create and configure a Phase 6 runtime for ISO 27001 task execution.

    The factory:

    1. Constructs a fresh :class:`TaskRegistry`.
    2. Registers the four ISO 27001 task metadata objects.
    3. Constructs the validator, compiler, resolver, and sequential executor,
       all sharing the same registry instance.
    4. Configures the supplied document analyzer via the existing
       :func:`register_analyzer` mechanism.

    No environment variables are read, no secrets are loaded, no OpenAI
    client is created, no database is connected, and no workflow is executed.

    Args:
        document_analyzer: A :class:`DocumentAnalyzer` implementation. Use
            :class:`FakeLLMClient`-backed
            :class:`~iso_assistant.automation.tasks.iso27001.llm_document_analyzer.LLMDocumentAnalyzer`
            for offline/deterministic operation.

    Returns:
        A frozen :class:`ISO27001Runtime` container with typed access to all
        components.

    Note:
        The analyzer is registered through the module-level global
        :func:`register_analyzer` in ``document_analysis.py``. This global
        state is shared across all runtime instances, so creating multiple
        runtimes with different analyzers will cause cross-instance
        contamination. See the module-level limitation note above.
    """
    registry = TaskRegistry()
    register_iso27001_tasks(registry)

    validator = WorkflowValidator(registry)
    compiler = WorkflowCompiler(registry)
    resolver = InputResolver()
    executor = SequentialWorkflowExecutor(registry, resolver)

    register_analyzer(document_analyzer)

    return ISO27001Runtime(
        registry=registry,
        validator=validator,
        compiler=compiler,
        resolver=resolver,
        executor=executor,
    )
```

---

## Files Included

The following production files constitute the complete TASK 6.6.3 production source delivery:

| # | File | Status |
|---|------|--------|
| 1 | `src/iso_assistant/automation/workflow/models.py` | Modified — added `ExternalInputField`, `ExternalInputDeclaration`, `ExternalInputReference`, `external_inputs` field on `WorkflowDefinition`, `InputEntry` union extended |
| 2 | `src/iso_assistant/automation/workflow/__init__.py` | Modified — added `ExternalInputDeclaration`, `ExternalInputField`, `ExternalInputReference` to exports |
| 3 | `src/iso_assistant/automation/workflow/validation.py` | Modified — added `ExternalInputReference` validation branch in `_validate_mappings` |
| 4 | `src/iso_assistant/automation/workflow/compiler.py` | Modified — added `external_inputs` field on `CompiledPlan`, `ExternalInputReference` handling in `_freeze_input_mapping` |
| 5 | `src/iso_assistant/automation/execution/__init__.py` | Modified — added `MissingExternalInputError`, `MissingExternalInputFieldError` to exports |
| 6 | `src/iso_assistant/automation/execution/errors.py` | Modified — added `MissingExternalInputError`, `MissingExternalInputFieldError` |
| 7 | `src/iso_assistant/automation/execution/input_resolver.py` | Modified — `resolve()` accepts `external_inputs` parameter; added `_resolve_external_input()` |
| 8 | `src/iso_assistant/automation/execution/sequential_executor.py` | Modified — `execute()` accepts `external_inputs` parameter |
| 9 | `src/iso_assistant/runtime/composition.py` | Modified — added `execute_with_external_inputs()` method on `ISO27001Runtime` |

No additional custom modules are required to understand external input injection. All imports resolve to existing repository packages (`iso_assistant.automation.*` and `iso_assistant.runtime`).

**Confirmation:** The contents above match the exact current state of the working copy on disk at `C:\projects\backup\1511\AI-ISO27001`.