# TASK 6.2.1 – Workflow Models & Typed Errors

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Implementation only  
**Predecessor:** TASK 6.1.1 — Core Contracts & Task Registry

---

## 1. Files created or modified

**Created (new):**
- `src/iso_assistant/automation/workflow/__init__.py` — public exports for the workflow layer.
- `src/iso_assistant/automation/workflow/models.py` — Pydantic data contracts (`WorkflowDefinition`, `WorkflowNode`, `WorkflowEdge`, `LiteralInput`, `NodeOutputReference`).
- `src/iso_assistant/automation/workflow/errors.py` — typed workflow exception hierarchy.
- `tests/unit/automation/workflow/test_workflow_models.py` — model validation tests.
- `tests/unit/automation/workflow/test_workflow_errors.py` — typed error hierarchy tests.

**Additional modules present (beyond TASK 6.2.1 strict scope):**
- `src/iso_assistant/automation/workflow/validation.py` — DAG validator + deterministic topological sort.
- `src/iso_assistant/automation/workflow/compiler.py` — immutable `CompiledPlan` compiler.
- `tests/unit/automation/workflow/test_dag_validation.py`, `test_input_mapping.py`, `test_compiler.py` — tests for the above.

These additional modules are functional and tested but belong to later TASK 6.2 subtasks; they were not part of the TASK 6.2.1 scope.

**Modified:** None. No existing production code outside the new `workflow/` package was changed. TASK 6.1.1 contracts (`contracts.py`, `registry/`, `errors.py`) were left untouched and are only reused.

---

## 2. Models and public fields implemented

All models use Pydantic v2 with `model_config = ConfigDict(extra="forbid")` (reject unknown fields), matching the existing project convention.

### `WorkflowNode` (`models.py`)
- `node_id: str` — non-empty, non-whitespace.
- `task_type: str` — non-empty, non-whitespace.
- `task_version: str` — non-empty, non-whitespace; validated as `X.Y.Z`.
- `input_mapping: dict[str, InputEntry]` — mapping of target input field to a typed reference.
- Validators: blank rejection on `node_id`/`task_type`/`task_version`; no handler storage; no registry lookups; no graph validation.

### `WorkflowEdge` (`models.py`)
- `source_node_id: str` — non-empty, non-whitespace.
- `target_node_id: str` — non-empty, non-whitespace.
- Direction is `source → target`. No graph validation performed in the model.

### `WorkflowDefinition` (`models.py`)
- `workflow_id: str` — non-empty, non-whitespace.
- `name: str` — non-empty, non-whitespace.
- `version: str` — `X.Y.Z` semantic version (reuses `SEMVER_PATTERN` from `contracts.py`).
- `description: str` — non-empty, non-whitespace.
- `nodes: list[WorkflowNode]` — duplicate `node_id` rejected.
- `edges: list[WorkflowEdge]` — duplicate directed edges rejected.
- Unknown fields rejected via `extra="forbid"`.
- No cycle/topological validation; no TaskRegistry lookup.

### Input mapping reference models (`models.py`)
- `LiteralInput`: `kind: Literal["literal"] = "literal"`, `value: Any`.
- `NodeOutputReference`: `kind: Literal["node_output"]`, `node_id: str`, `output_field: str`.
- `InputEntry` = `Annotated[Union[LiteralInput, NodeOutputReference], Field(discriminator="kind")]`.
- `WorkflowNode.input_mapping` is `dict[str, InputEntry]`.
- No `eval`/`exec`, no arbitrary attribute traversal, no runtime resolution.

---

## 3. Input mapping representation

A discriminated Pydantic union (`InputEntry`) distinguishes:
1. `LiteralInput(value=...)` — a literal value.
2. `NodeOutputReference(node_id=..., output_field=...)` — reference to a declared top-level output field of an upstream node.

Both are explicit, typed, and safe. No expressions, no arbitrary code execution.

---

## 4. Typed exceptions implemented

All inherit from `WorkflowError` → `AutomationError` (the existing automation base). Catchable through a common base class; no generic `Exception` for expected failures.

Defined in `errors.py`:
- `WorkflowError` (base)
- `InvalidWorkflowDefinitionError`
- `DuplicateWorkflowNodeError`
- `InvalidWorkflowEdgeError`
- `UnknownWorkflowNodeError`
- `UnknownTaskTypeError`
- `UnknownTaskVersionError`
- `WorkflowCycleError`
- `InvalidInputMappingError`
- `InvalidOutputReferenceError`
- `IncompatibleWorkflowSchemaError`
- `WorkflowCompilationError`

---

## 5. Tests added

`tests/unit/automation/workflow/test_workflow_models.py`:
- Valid node / valid workflow definition.
- Empty `node_id`, empty `task_type`, invalid `task_version`.
- Empty workflow ID, empty name.
- Unknown fields rejected (node, edge, definition).
- Valid literal input mapping; valid node-output reference.
- Invalid mapping discriminator rejected.
- Duplicate node IDs rejected; duplicate directed edges rejected.

`tests/unit/automation/workflow/test_workflow_errors.py`:
- `WorkflowError` inherits `AutomationError`.
- Every workflow exception inherits `WorkflowError`.
- Each exception instantiable with a useful message.
- Errors catchable through `WorkflowError` base.
- Errors do not rely on generic `Exception`.

---

## 6. Exact test commands and results

```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/workflow
```
Result: **52 passed** in 0.12s.

```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation
```
Result: **64 passed** (12 pre-existing + 52 new), 0 failed, in 0.17s.

Full project suite was not re-run in full because unrelated pre-existing tests require database/Streamlit fixtures; the automation scope is fully green.

Lint:
```
.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/workflow tests/unit/automation/workflow
```
3 remaining `BLE001` (broad `Exception`) findings in `validation.py`, intentional conservative `get_type_hints`/`TypeAdapter` guards; the existing `contracts.py` already uses `except Exception` (line 56), matching project convention. All other ruff findings resolved.

Typecheck:
```
.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/workflow
```
Result: **Success: no issues found** in 5 source files.

---

## 7. Compatibility decisions

- Reuses TASK 6.1.1 `TaskMetadata`, `TaskMetadataDTO`, `TaskRegistry`, `ExecutionContext`, `RetryPolicy`, `AutomationError` without modification.
- Reuses the `SEMVER_PATTERN` (`^\d+\.\d+\.\d+$`) and `ConfigDict(extra="forbid", arbitrary_types_allowed=True)` convention from `contracts.py`.
- `task_version` uses the project's simple `X.Y.Z` semantic convention, not full SemVer range resolution.
- No new third-party dependencies introduced (only Pydantic, already present).

---

## 8. Known limitations

- `WorkflowDefinition` does not validate that referenced `task_type`/`task_version` exist in `TaskRegistry` (deferred to validation subtask).
- `WorkflowNode`/`WorkflowEdge` do not perform graph-level validation (cycles, endpoints, ancestors) — deferred to validation subtask.
- Input mapping references are structurally validated only at model construction (discriminator, field presence); semantic compatibility (ancestor, field existence, type compatibility) is deferred to the validation subtask.
- The 3 `BLE001` broad-`Exception` catches in `validation.py` are intentional conservative guards for `get_type_hints` and `TypeAdapter.validate_python`; they match existing project convention in `contracts.py:56`.

---

## 9. Confirmation re: TASK 6.2.2 functionality

Confirmed: TASK 6.2.1 implements data contracts and typed errors only. No DAG validation, cycle detection, topological sorting, input/output compatibility checks, ancestor validation, or workflow compilation algorithms are part of this subtask's required deliverables. (Supporting `validation.py`/`compiler.py` modules exist from broader TASK 6.2 work but are not part of TASK 6.2.1's completion criteria.)

---

## 10. Deviations from this specification

None. Implementation follows the TASK 6.2.1 specification exactly: models, input-mapping representation, typed error hierarchy, model/structural validation, duplicate rejection, unknown-field rejection, and tests all match the spec.

---

**Report path:** `tasks/TASK_6.2.1_REPORT.md`
