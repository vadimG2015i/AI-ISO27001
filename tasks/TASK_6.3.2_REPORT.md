# TASK 6.3.2 — Input Resolver

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Implementation only  
**Predecessor:** TASK 6.3.1-R1-FINAL — Runtime State Immutability Hardening

---

## 1. Files Changed

| File | Action | Purpose |
|------|--------|---------|
| `src/iso_assistant/automation/execution/errors.py` | Extended | Added `InputResolutionError` hierarchy (5 error classes) |
| `src/iso_assistant/automation/execution/input_resolver.py` | New | `InputResolver.resolve()` implementation with local thaw helper |
| `src/iso_assistant/automation/execution/__init__.py` | Extended | Exports new error classes and `InputResolver` |
| `tests/unit/automation/execution/test_input_resolver.py` | New | 25 tests covering all resolver behaviors |
| `tasks/TASK_6.3.2_REPORT.md` | New | This completion report |

**Not modified:** `contracts.py`, `workflow/models.py`, `workflow/compiler.py`, `workflow/validation.py`, `registry/task_registry.py`, existing state model.

---

## 2. Implementation Decisions

### `InputResolver.resolve(compiled_node, task_metadata, node_outputs) -> BaseModel`

The resolver iterates over `compiled_node.input_mapping`, resolving each entry based on its discriminated `kind`:

- **`LiteralInput`**: value is thawed via local `_thaw_value()` (tuple→list, Mapping/MappingProxyType→dict, scalars unchanged), recursively preserving nested structures.
- **`NodeOutputReference`**: looks up `entry.node_id` in `node_outputs`, validates the output is a `BaseModel`, confirms `entry.output_field` exists in `type(output).model_fields`, and reads the top-level field value via `getattr()`.

After all entries are resolved, the collected dict is validated with `task_metadata.input_schema.model_validate(resolved, strict=True)`. Pydantic `ValidationError` is caught and re-raised as `InputModelValidationError` with the original exception as `__cause__`.

### Local thaw helper (`_thaw_value`)

Implemented locally in `input_resolver.py` (not imported from `workflow.validation.py` per requirements). Converts:
- `MappingProxyType` / `Mapping` → `dict`
- `tuple` → `list`
- Scalars and other types → unchanged

Recursively processes nested structures. Does not mutate the original value.

### Typed error hierarchy (`errors.py`)

| Class | Parent | Context |
|-------|--------|---------|
| `InputResolutionError` | `ExecutionError` | Base; carries `node_id` |
| `MissingNodeOutputError` | `InputResolutionError` | Source node output missing; carries `source_node_id` |
| `MissingOutputFieldError` | `InputResolutionError` | Output field absent; carries `source_node_id`, `output_field` |
| `InvalidNodeOutputError` | `InputResolutionError` | Output not a `BaseModel`; carries `source_node_id`, `output_type` |
| `InputModelValidationError` | `InputResolutionError` | Schema validation failed; carries `cause` (original exception) |

No broad `Exception` catching — only `PydanticValidationError` is caught and wrapped.

### Immutability and isolation

- `CompiledNode.input_mapping` is never mutated (iterated only).
- `node_outputs` is never mutated (read-only access).
- Frozen literal values are never mutated (`_thaw_value` creates new containers).
- `InputResolver` is stateless — no per-execution mutable state stored.
- Safe to reuse for multiple nodes and workflow runs.

### `build_context` type suppression (from TASK 6.3.1-R1)

The `# type: ignore[call-arg]` on `build_context()` in `state.py` was reviewed and **retained**. It is necessary because `ExecutionContext`'s `before` validator (`ensure_uuid`) rejects an explicit `None` for `correlation_id` at runtime (`uuid.UUID(str(None))` raises). The method omits `correlation_id` entirely when `None`, which mypy's pydantic plugin flags as a missing named argument. Since `contracts.py` cannot be modified, the suppression is required.

---

## 3. Verification Results

### Input resolver tests:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/execution/test_input_resolver.py
```
**Result: 25 passed, 0 failed**

### Full automation test suite:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation
```
**Result: 216 passed, 0 failed**

### Ruff:
```
.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/execution tests/unit/automation/execution
```
**Result: All checks passed!**

### Mypy:
```
.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/execution
```
**Result: Success: no issues found** in the execution package.

Pre-existing errors (unrelated to this task, in `contracts.py` and `task_registry.py` from TASK 6.1.1):
- 6 × `no-redef` on duplicated `TaskMetadataDTO` fields in `contracts.py`
- 2 × `name-defined` on `TaskMetadataDTO` in `task_registry.py`

---

## 4. Test Coverage

| Category | Tests |
|----------|-------|
| Literal resolution (string, int, bool, float, None) | 5 |
| Nested lists and mappings | 2 |
| Frozen MappingProxyType thawed to dict | 1 |
| Original frozen values unchanged | 1 |
| Node output reference (single) | 1 |
| Node output reference (multiple upstream) | 1 |
| Missing node output | 1 |
| Missing output field | 1 |
| Invalid non-BaseModel output | 1 |
| Input model validation (success) | 1 |
| Missing required input field | 1 |
| Invalid literal type | 1 |
| Pydantic error wrapped with cause | 1 |
| Default values for unmapped optional fields | 2 |
| Isolation (no mapping mutation) | 1 |
| Isolation (no output mutation) | 1 |
| Isolation (no shared mutable data) | 1 |
| Scope (no handler invocation) | 1 |
| Scope (no registry access) | 1 |

Total: 25 tests

---

## 5. Remaining Limitations

1. Only top-level output fields are supported — no nested paths, dotted expressions, or dynamic attribute traversal (by design per spec).
2. No async execution, retries, queues, workers, persistence, or database integration.
3. Does not implement the sequential execution engine (belongs to TASK 6.3.3+).
4. The `type: ignore[call-arg]` on `build_context()` in `state.py` is retained due to the `ExecutionContext` runtime contract (cannot modify `contracts.py`).
5. Pre-existing mypy errors in `contracts.py` and `task_registry.py` are unrelated to this task.
