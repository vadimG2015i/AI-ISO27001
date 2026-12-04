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
