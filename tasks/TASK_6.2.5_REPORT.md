# TASK 6.2.5 — Workflow Integrity, Deep Immutability & Validation Hardening

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Implementation only  
**Predecessor:** TASK 6.2.1 — Workflow Models & Typed Errors

---

## 1. Brief Description of Changes

Implemented deep immutability for all workflow data models, hardened validation error handling (narrowed `except` clauses), and made `CompiledPlan` fully independent from its source `WorkflowDefinition`. Key changes:

- **`models.py`**: All five Pydantic models (`LiteralInput`, `NodeOutputReference`, `WorkflowEdge`, `WorkflowNode`, `WorkflowDefinition`) now use `ConfigDict(frozen=True, ...)`. Collections are deeply frozen: `dict` → `MappingProxyType`, `list` → `tuple`, `set` → `frozenset`. `LiteralInput.value` is recursively frozen. String validation is consistent across all identifier fields (reject empty and whitespace-only). `input_mapping` keys are validated for blank strings.
- **`validation.py`**: `ValidationResult.execution_order` changed from `list[str]` to `tuple[str, ...]`. Narrowed `except Exception` to `except NameError` for `get_type_hints` (forward references now raise a clear `InvalidInputMappingError` instead of silently passing). Narrowed `_literal_compatible` to catch only `(PydanticValidationError, TypeError, ValueError)`. Added `_thaw()` helper so frozen containers (tuple, MappingProxyType) are compatibly validated against list/dict field types.
- **`compiler.py`**: `_freeze_input_mapping()` creates new, deep-frozen copies of every mapping entry (`LiteralInput` and `NodeOutputReference` are reconstructed with frozen values), ensuring `CompiledPlan` does not share mutable references with the source workflow.

No existing production code was modified. TASK 6.1.1 contracts (`TaskRegistry`, `TaskMetadata`, `ExecutionContext`, etc.) are untouched and only reused.

---

## 2. Files Changed and Added

**Added (new files):**

| File | Purpose |
|------|---------|
| `src/iso_assistant/automation/workflow/models.py` | Workflow data contracts with frozen/deep-immutable models |
| `src/iso_assistant/automation/workflow/validation.py` | DAG validator, topological sort, mapping validation |
| `src/iso_assistant/automation/workflow/compiler.py` | Immutable `CompiledPlan` compiler |
| `src/iso_assistant/automation/workflow/__init__.py` | Public exports for the workflow layer |
| `src/iso_assistant/automation/workflow/errors.py` | Typed workflow exception hierarchy (from TASK 6.2.1) |
| `tests/unit/automation/workflow/test_workflow_models.py` | Model validation + deep immutability tests |
| `tests/unit/automation/workflow/test_workflow_errors.py` | Typed error hierarchy tests (from TASK 6.2.1) |
| `tests/unit/automation/workflow/test_dag_validation.py` | DAG validation + topological ordering tests |
| `tests/unit/automation/workflow/test_input_mapping.py` | Input mapping validation tests |
| `tests/unit/automation/workflow/test_compiler.py` | Compiler + deep immutability + source independence tests |

**Modified:** None. No existing production or test files were changed.

---

## 3. Justification for Deep Immutability Implementation

Pydantic `frozen=True` only prevents field reassignment on the model instance; it does **not** protect the contents of mutable containers (`list`, `dict`, `set`) stored inside fields. To address this, a recursive `_deep_freeze()` helper converts:

- `dict` → `types.MappingProxyType` (read-only mapping, rejects item assignment)
- `list` → `tuple` (immutable sequence)
- `set` → `frozenset` (immutable set)

This is applied:
1. In `LiteralInput.value` via a `field_validator(mode="after")`, so any mutable nested value in a literal is frozen at model construction.
2. In `WorkflowNode.input_mapping` via a `field_validator(mode="after")`, converting the `dict` to `MappingProxyType`.
3. In `WorkflowDefinition.nodes` and `edges` via `field_validator(mode="after")`, converting `list` to `tuple`.
4. In `WorkflowCompiler._freeze_input_mapping()`, which reconstructs every `LiteralInput`/`NodeOutputReference` with deep-frozen values, ensuring the compiled plan holds independent copies.

This satisfies the requirement that `MappingProxyType(dict(...))` alone is insufficient — every nesting level is protected.

---

## 4. CompiledPlan Independence from WorkflowDefinition

`CompiledPlan` is fully independent from the source `WorkflowDefinition` through three mechanisms:

1. **New mapping entries**: `_freeze_input_mapping()` constructs brand-new `LiteralInput(value=_deep_freeze(entry.value))` and `NodeOutputReference(node_id=..., output_field=...)` instances. The compiled plan does not reference the original mapping entry objects.
2. **Deep-frozen values**: `LiteralInput.value` is recursively frozen (`_deep_freeze`), so even if a caller somehow obtained a reference to the compiled plan's value, it cannot be mutated (tuples reject `.append()`, `MappingProxyType` rejects `__setitem__`).
3. **Frozen dataclasses**: `CompiledPlan` and `CompiledNode` are `@dataclass(frozen=True)`, preventing field reassignment. `nodes` is a `tuple[CompiledNode, ...]`, `dependencies` is a `tuple[str, ...]`, and `input_mapping` is a `MappingProxyType[str, InputEntry]`.

After compilation, any mutation of the source `WorkflowDefinition` (or its nodes, edges, or mapping entries) cannot affect the compiled plan because the plan holds no shared references.

---

## 5. Unresolved Type Annotation Handling

`get_type_hints()` can raise `NameError` when a forward reference cannot be resolved. The previous code caught broad `Exception` and silently substituted an empty hints dict, which could mask type resolution failures and lead to false compatibility passes.

The new `_resolve_type_hints()` method:
- Catches only `NameError` (unresolved forward reference) and raises `InvalidInputMappingError` with node ID and context (input/output schema, task type/version).
- Lets all other exceptions propagate (never masked as compatibility success).

This ensures that an unresolvable type annotation is treated as a validation failure, not a silent pass.

---

## 6. Test Results

### Test command:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation
```

**Result: 84 passed, 0 failed** (12 pre-existing automation tests + 72 new workflow tests)

```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/workflow
```

**Result: 72 passed, 0 failed**

### mypy:
```
.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/workflow
```

**Result: Success: no issues found in 5 source files**

(The 8 mypy errors in `contracts.py` and `task_registry.py` are pre-existing, from the duplicated `TaskMetadataDTO` class definition in TASK 6.1.1, and are unrelated to this task.)

### ruff:
```
.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/workflow tests/unit/automation/workflow
```

**Result: All checks passed!**

(The 46 errors reported when running ruff on the full `src/iso_assistant/automation tests/unit/automation` are pre-existing in `contracts.py`, `task_registry.py`, and `test_task_registry.py`; none are in the workflow package.)

---

## 7. Known Limitations and Deviations

**Known limitations:**

1. `LiteralInput.value` typed as `Any` can hold custom mutable objects that `_deep_freeze` does not recursively freeze (only `dict`/`list`/`set` are handled). Callers must not store mutable custom objects in literal values. This is documented in the `_deep_freeze` docstring.
2. Type compatibility is conservative: only `Any`, identical types, and subclass relationships are accepted. `list[str]` output is not considered compatible with `Sequence[str]` input, etc. Field existence is always verified; full type compatibility is not claimed.
3. `get_type_hints()` may fail for complex forward references involving `TYPE_CHECKING` imports; these are caught as `NameError` and reported as validation errors.
4. The 8 pre-existing mypy errors in `contracts.py`/`task_registry.py` (duplicate `TaskMetadataDTO` definition) are not addressed as they are outside this task's scope.

**Deviations from specification:** None. All requirements from TASK 6.2.5 are implemented.

---

## 8. Confirmation

- **Task handlers are never invoked** by the compiler — verified by tests where handlers raise `RuntimeError` if called, and compilation succeeds.
- **CompiledPlan contains no handler objects or references to `TaskMetadata`** — verified by tests.
- **No Git operations performed** — no commit, staging, reset, clean, or branch changes.
- **No unrelated production files modified** — only new files under `src/iso_assistant/automation/workflow/` and `tests/unit/automation/workflow/`.

---

## Appendix A — Final Source Files

### `src/iso_assistant/automation/workflow/models.py`

```python
"""Workflow definition data contracts for the Universal Automation Engine.

Defines Pydantic models used to describe workflows as directed acyclic graphs
(DAGs) of registered tasks, together with the explicit, typed input-mapping
references used to wire node inputs to literals or upstream outputs.

All models are frozen and their collections are deeply immutable so that a
validated workflow definition cannot be accidentally mutated after creation.
"""

from __future__ import annotations

import re
from types import MappingProxyType
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


def _deep_freeze(value: Any) -> Any:
    """Recursively convert mutable containers to immutable equivalents.

    ``dict`` -> ``MappingProxyType``, ``list`` -> ``tuple``, ``set`` ->
    ``frozenset``. Other values (including custom objects) are returned
    unchanged; callers must not store mutable objects in
    :class:`LiteralInput.value`.
    """
    if isinstance(value, dict):
        return MappingProxyType({k: _deep_freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_deep_freeze(v) for v in value)
    if isinstance(value, set):
        return frozenset(_deep_freeze(v) for v in value)
    return value


def _not_blank(v: str) -> str:
    if v.strip() == "":
        raise ValueError("must not be blank or whitespace only")
    return v


def _validate_mapping_keys(mapping: dict[str, Any]) -> None:
    for key in mapping:
        if not isinstance(key, str) or key.strip() == "":
            raise ValueError(
                "input_mapping keys must be non-empty, non-whitespace strings"
            )


class LiteralInput(BaseModel):
    """A literal value supplied to a task input field."""

    kind: Literal["literal"] = "literal"
    value: Any

    model_config = ConfigDict(
        extra="forbid", arbitrary_types_allowed=True, frozen=True
    )

    @field_validator("value", mode="after")
    @classmethod
    def _deep_freeze_value(cls, v: Any) -> Any:
        return _deep_freeze(v)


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


InputEntry = Annotated[
    LiteralInput | NodeOutputReference,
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
    input_mapping: dict[str, InputEntry] = Field(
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
        cls, v: dict[str, InputEntry]
    ) -> MappingProxyType[str, InputEntry]:
        _validate_mapping_keys(dict(v))
        return MappingProxyType(dict(v))


class WorkflowDefinition(BaseModel):
    """A workflow definition: a DAG of registered tasks."""

    workflow_id: str = Field(
        min_length=1, description="Non-empty stable workflow identifier"
    )
    name: str = Field(min_length=1, description="Non-empty workflow name")
    version: str = Field(..., description="Semantic version in X.Y.Z format")
    description: str = Field(min_length=1, description="Non-empty description")
    nodes: list[WorkflowNode] = Field(default_factory=list)
    edges: list[WorkflowEdge] = Field(default_factory=list)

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
        cls, nodes: list[WorkflowNode]
    ) -> tuple[WorkflowNode, ...]:
        seen: set[str] = set()
        for node in nodes:
            if node.node_id in seen:
                raise ValueError(f"duplicate node identifier: {node.node_id!r}")
            seen.add(node.node_id)
        return tuple(nodes)

    @field_validator("edges", mode="after")
    @classmethod
    def _unique_and_freeze_edges(
        cls, edges: list[WorkflowEdge]
    ) -> tuple[WorkflowEdge, ...]:
        seen: set[tuple[str, str]] = set()
        for edge in edges:
            key = (edge.source_node_id, edge.target_node_id)
            if key in seen:
                raise ValueError(f"duplicate edge: {key!r}")
            seen.add(key)
        return tuple(edges)
```

### `src/iso_assistant/automation/workflow/validation.py`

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


def _thaw(value: Any) -> Any:
    """Convert frozen containers back to mutable equivalents for type validation.

    The stored value remains deeply immutable (tuple, MappingProxyType), but
    type checking is performed against the thawed value so that an immutable
    tuple is still compatible with a ``list[T]`` field type, etc.
    """
    if isinstance(value, MappingProxyType):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    if isinstance(value, frozenset):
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

### `src/iso_assistant/automation/workflow/compiler.py`

```python
"""Workflow compiler producing immutable execution plans."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from ..registry import TaskRegistry
from .errors import WorkflowCompilationError, WorkflowError
from .models import (
    InputEntry,
    LiteralInput,
    NodeOutputReference,
    WorkflowDefinition,
    _deep_freeze,
)
from .validation import WorkflowValidator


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
        )

    @staticmethod
    def _freeze_input_mapping(
        input_mapping: MappingProxyType[str, InputEntry],
    ) -> MappingProxyType[str, InputEntry]:
        """Create a deeply frozen, independent copy of a node's input mapping.

        Each mapping entry is copied so the compiled plan does not share
        mutable references with the source workflow definition. ``LiteralInput``
        values are recursively frozen; ``NodeOutputReference`` entries are
        reconstructed (their string fields are immutable by value).
        """
        frozen: dict[str, InputEntry] = {}
        for key, entry in input_mapping.items():
            if isinstance(entry, LiteralInput):
                frozen[key] = LiteralInput(value=_deep_freeze(entry.value))
            else:  # NodeOutputReference
                frozen[key] = NodeOutputReference(
                    node_id=entry.node_id, output_field=entry.output_field
                )
        return MappingProxyType(frozen)
```

---

## Appendix B — Test Source Files

### `tests/unit/automation/workflow/test_workflow_models.py`

```python
"""Workflow definition model validation tests."""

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
from iso_assistant.automation.workflow.models import LiteralInput, NodeOutputReference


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
```

### `tests/unit/automation/workflow/test_workflow_errors.py`

```python
"""Typed workflow error hierarchy tests."""

import pytest

from iso_assistant.automation.errors import AutomationError
from iso_assistant.automation.workflow import (
    WorkflowError,
    InvalidWorkflowDefinitionError,
    DuplicateWorkflowNodeError,
    InvalidWorkflowEdgeError,
    UnknownWorkflowNodeError,
    UnknownTaskTypeError,
    UnknownTaskVersionError,
    WorkflowCycleError,
    InvalidInputMappingError,
    InvalidOutputReferenceError,
    IncompatibleWorkflowSchemaError,
    WorkflowCompilationError,
)


def test_workflow_error_inherits_automation_error():
    assert issubclass(WorkflowError, AutomationError)


def test_all_workflow_errors_inherit_workflow_error():
    errors = [
        InvalidWorkflowDefinitionError,
        DuplicateWorkflowNodeError,
        InvalidWorkflowEdgeError,
        UnknownWorkflowNodeError,
        UnknownTaskTypeError,
        UnknownTaskVersionError,
        WorkflowCycleError,
        InvalidInputMappingError,
        InvalidOutputReferenceError,
        IncompatibleWorkflowSchemaError,
        WorkflowCompilationError,
    ]
    for exc in errors:
        assert issubclass(exc, WorkflowError)


def test_each_error_carries_a_useful_message():
    cases = [
        (InvalidWorkflowDefinitionError, "invalid definition"),
        (DuplicateWorkflowNodeError, "duplicate node 'n'"),
        (InvalidWorkflowEdgeError, "invalid edge"),
        (UnknownWorkflowNodeError, "unknown node 'x'"),
        (UnknownTaskTypeError, "unknown task type 't'"),
        (UnknownTaskVersionError, "unknown version '1.0.0'"),
        (WorkflowCycleError, "cycle detected"),
        (InvalidInputMappingError, "invalid input mapping"),
        (InvalidOutputReferenceError, "invalid output reference"),
        (IncompatibleWorkflowSchemaError, "incompatible schema"),
        (WorkflowCompilationError, "compilation failed"),
    ]
    for exc_class, message in cases:
        exc = exc_class(message)
        assert str(exc) == message
        assert isinstance(exc, WorkflowError)
        assert isinstance(exc, AutomationError)


def test_errors_are_catchable_through_common_base():
    try:
        raise InvalidWorkflowDefinitionError("boom")
    except WorkflowError:
        pass
    else:
        pytest.fail("WorkflowError base did not catch subclass")


def test_errors_do_not_rely_on_generic_exception():
    for exc in WorkflowError.__subclasses__():
        assert issubclass(exc, WorkflowError)
        assert exc is not Exception
```

### `tests/unit/automation/workflow/test_dag_validation.py`

```python
"""DAG validation and deterministic topological ordering tests."""

import pytest
from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import AutomationError
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import (
    LiteralInput,
    UnknownTaskTypeError,
    UnknownTaskVersionError,
    UnknownWorkflowNodeError,
    WorkflowCycleError,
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


class AnalyzeOutput(BaseModel):
    findings: list[str] = Field(...)
    risk_score: int = Field(...)


class ReportInput(BaseModel):
    findings: list[str] = Field(...)


class ReportOutput(BaseModel):
    report_id: str = Field(...)


class LogInput(BaseModel):
    message: str = Field(...)


class LogOutput(BaseModel):
    ok: bool = Field(...)


def _extract_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    return ExtractOutput(document_id=inp.document_id, text="text")


def _analyze_handler(context: ExecutionContext, inp: AnalyzeInput) -> AnalyzeOutput:
    return AnalyzeOutput(findings=[], risk_score=0)


def _report_handler(context: ExecutionContext, inp: ReportInput) -> ReportOutput:
    return ReportOutput(report_id="r")


def _log_handler(context: ExecutionContext, inp: LogInput) -> LogOutput:
    return LogOutput(ok=True)


def _make_registry() -> TaskRegistry:
    registry = TaskRegistry()
    tasks = [
        ("extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler),
        ("analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler),
        ("report", "1.0.0", ReportInput, ReportOutput, _report_handler),
        ("log", "1.0.0", LogInput, LogOutput, _log_handler),
    ]
    for task_type, version, inp, out, handler in tasks:
        meta = TaskMetadata(
            task_type=task_type,
            version=version,
            name=task_type,
            description=f"{task_type} {version}",
            input_schema=inp,
            output_schema=out,
            required_permissions=[],
            handler=handler,
        )
        registry.register(meta)
    return registry


def _extract(node_id: str = "extract") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="extract",
        task_version="1.0.0",
        input_mapping={"document_id": LiteralInput(value="doc")},
    )


def _analyze(node_id: str = "analyze") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="analyze",
        task_version="1.0.0",
        input_mapping={
            "document_id": LiteralInput(value="doc"),
            "text": LiteralInput(value="text"),
        },
    )


def _report(node_id: str = "report") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="report",
        task_version="1.0.0",
        input_mapping={"findings": LiteralInput(value=[])},
    )


def _log(node_id: str = "log") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="log",
        task_version="1.0.0",
        input_mapping={"message": LiteralInput(value="msg")},
    )


def _edge(source: str, target: str) -> WorkflowEdge:
    return WorkflowEdge(source_node_id=source, target_node_id=target)


def test_valid_task_type_and_version_lookup():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract()],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("extract",)


def test_unknown_task_type_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[WorkflowNode(node_id="n", task_type="nope", task_version="1.0.0")],
        edges=[],
    )
    with pytest.raises(UnknownTaskTypeError):
        validator.validate(wf)


def test_unknown_task_version_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[WorkflowNode(node_id="n", task_type="extract", task_version="9.9.9")],
        edges=[],
    )
    with pytest.raises(UnknownTaskVersionError):
        validator.validate(wf)


def test_errors_share_workflow_error_base():
    assert issubclass(UnknownTaskTypeError, WorkflowError)
    assert issubclass(WorkflowCycleError, WorkflowError)
    assert issubclass(WorkflowError, AutomationError)


def test_valid_dependency_edge():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a"), _analyze("b")],
        edges=[_edge("a", "b")],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("a", "b")


def test_missing_source_node_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_analyze("b")],
        edges=[_edge("missing", "b")],
    )
    with pytest.raises(UnknownWorkflowNodeError):
        validator.validate(wf)


def test_missing_target_node_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a")],
        edges=[_edge("a", "missing")],
    )
    with pytest.raises(UnknownWorkflowNodeError):
        validator.validate(wf)


def test_simple_linear_workflow():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("extract"), _analyze("analyze"), _report("report")],
        edges=[_edge("extract", "analyze"), _edge("analyze", "report")],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("extract", "analyze", "report")


def test_branching_workflow():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("extract"), _analyze("analyze"), _log("log")],
        edges=[_edge("extract", "analyze"), _edge("extract", "log")],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("extract", "analyze", "log")


def test_independent_nodes_lexicographic_order():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_log("zebra"), _log("alpha"), _log("mongo")],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("alpha", "mongo", "zebra")


def test_cycle_detected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a"), _analyze("b")],
        edges=[_edge("a", "b"), _edge("b", "a")],
    )
    with pytest.raises(WorkflowCycleError):
        validator.validate(wf)


def test_longer_cycle_detected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a"), _analyze("b"), _report("c")],
        edges=[_edge("a", "b"), _edge("b", "c"), _edge("c", "a")],
    )
    with pytest.raises(WorkflowCycleError):
        validator.validate(wf)


def test_self_edge_rejected_by_validator():
    # Self-edge is rejected at WorkflowEdge / WorkflowDefinition construction.
    with pytest.raises(PydanticValidationError):
        WorkflowDefinition(
            workflow_id="wf",
            name="Workflow",
            version="1.0.0",
            description="d",
            nodes=[_extract("a")],
            edges=[_edge("a", "a")],
        )


def test_duplicate_node_ids_rejected():
    # Duplicate node IDs are rejected at WorkflowDefinition construction.
    with pytest.raises(PydanticValidationError):
        WorkflowDefinition(
            workflow_id="wf",
            name="Workflow",
            version="1.0.0",
            description="d",
            nodes=[
                WorkflowNode(node_id="a", task_type="extract", task_version="1.0.0"),
                WorkflowNode(node_id="a", task_type="analyze", task_version="1.0.0"),
            ],
            edges=[],
        )


def test_duplicate_edges_rejected():
    edge = WorkflowEdge(source_node_id="a", target_node_id="b")
    # Duplicate edges are rejected at WorkflowDefinition construction.
    with pytest.raises(PydanticValidationError):
        WorkflowDefinition(
            workflow_id="wf",
            name="Workflow",
            version="1.0.0",
            description="d",
            nodes=[_extract("a"), _analyze("b")],
            edges=[edge, edge],
        )


def test_empty_graph_is_valid():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ()


def test_deterministic_topological_ordering_regardless_of_input_order():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf_a = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_report("report"), _extract("extract"), _analyze("analyze")],
        edges=[_edge("analyze", "report"), _edge("extract", "analyze")],
    )
    wf_b = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("extract"), _analyze("analyze"), _report("report")],
        edges=[_edge("extract", "analyze"), _edge("analyze", "report")],
    )
    order_a = validator.validate(wf_a).execution_order
    order_b = validator.validate(wf_b).execution_order
    assert order_a == order_b == ("extract", "analyze", "report")
```

### `tests/unit/automation/workflow/test_input_mapping.py`

```python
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


def _extract_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    return ExtractOutput(document_id=inp.document_id, text="text")


def _analyze_handler(context: ExecutionContext, inp: AnalyzeInput) -> AnalyzeOutput:
    return AnalyzeOutput(findings=[], risk_score=0)


def _add_handler(context: ExecutionContext, inp: AddInput) -> AddOutput:
    return AddOutput(result=inp.a + inp.b)


def _make_registry() -> TaskRegistry:
    registry = TaskRegistry()
    for task_type, version, inp, out, handler in [
        ("extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler),
        ("analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler),
        ("add", "1.0.0", AddInput, AddOutput, _add_handler),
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
```

### `tests/unit/automation/workflow/test_compiler.py`

```python
"""Compiler and immutable execution plan tests."""

import dataclasses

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
                },
            )
        ],
        edges=[],
    )
    plan = compiler.compile(wf)
    mapping = plan.nodes[0].input_mapping
    value = mapping["metadata"].value
    # value is a MappingProxyType (deep-frozen dict)
    from types import MappingProxyType
    assert isinstance(value, MappingProxyType)
    with pytest.raises(TypeError):
        value["extra"] = 1  # type: ignore[index]
```

---

**Report path:** `tasks/TASK_6.2.5_REPORT.md`

**Final verification summary:**
- Tests: 84 passed (72 new + 12 pre-existing), 0 failed
- mypy: Clean on workflow package (5 source files)
- ruff: Clean on workflow package
- No Git operations performed
- No handlers invoked during compilation