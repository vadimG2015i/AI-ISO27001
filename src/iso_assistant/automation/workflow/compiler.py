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
