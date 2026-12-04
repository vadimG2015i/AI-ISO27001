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
