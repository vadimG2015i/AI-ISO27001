# TASK 6.2.5-R1 — Literal Value Immutability & Type-Safe Validation

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Implementation only  
**Predecessor:** TASK 6.2.5 — Workflow Integrity, Deep Immutability & Validation Hardening

---

## 1. Changed Files

| File | Change |
|------|--------|
| `src/iso_assistant/automation/workflow/models.py` | JSON-compatible `LiteralInput.value` contract, deep freeze with cycle detection, aligned model annotations (`tuple`/`Mapping`) |
| `src/iso_assistant/automation/workflow/validation.py` | Fixed `_thaw()` — removed frozenset branch, thaw tuple→list and MappingProxyType→dict |
| `src/iso_assistant/automation/workflow/compiler.py` | Thaw → validate → freeze pattern for `LiteralInput` independence in `CompiledPlan` |
| `tests/unit/automation/workflow/test_workflow_models.py` | Added LiteralInput JSON-compatible value contract tests |
| `tests/unit/automation/workflow/test_compiler.py` | Added compiler source independence tests for mutable literal values |
| `tests/unit/automation/workflow/test_input_mapping.py` | Added validation tests for `list[str]`, `dict[str, int]`, nested structures |

---

## 2. Exact LiteralInput Contract

`LiteralInput.value` accepts only JSON-compatible values:

**Accepted:**
- `None`
- `bool`
- `int`
- finite `float` (`NaN`, `Infinity`, `-Infinity` rejected)
- `str`
- `list` containing accepted values (stored as `tuple`)
- `dict` / `Mapping` with `str` keys and accepted values (stored as `MappingProxyType`)

**Rejected (raises `pydantic.ValidationError`):**
- Arbitrary user objects
- Pydantic models and dataclass instances
- `tuple`
- `set` / `frozenset`
- `bytes` / `bytearray`
- Dictionaries with non-`str` keys or blank-string keys
- Cyclic structures (self-referencing lists/dicts)

Validation happens in `LiteralInput`'s `field_validator(mode="after")` via `_validate_literal_value()`, which recursively validates and deep-freezes while tracking object IDs in a `seen` set for cycle detection.

---

## 3. Aliasing Protection Implementation

**`models.py` — `_validate_literal_value()`:**
- Creates a new independent copy of every container:
  - `list` → new `tuple` with recursively validated items
  - `Mapping` (including `MappingProxyType`) → new `MappingProxyType` with recursively validated values
- Tracks `id(value)` in a `seen` set during recursion to detect cycles
- Removes the ID from `seen` after processing each container (allows shared non-cyclic references)
- Never stores a reference to the original mutable container

**`compiler.py` — `_freeze_input_mapping()`:**
- For each `LiteralInput` entry: thaws the frozen value (tuple→list, MappingProxyType→dict) via `_thaw()`, then constructs a new `LiteralInput(value=thawed)` which re-validates and re-freezes
- This guarantees the compiled plan holds no shared references with the source workflow
- `NodeOutputReference` entries are reconstructed from their immutable string fields

**`_deep_freeze()`:** Idempotent — calling it on an already-frozen value returns an equivalent frozen value (tuples stay tuples, MappingProxyType stays MappingProxyType).

---

## 4. CompiledPlan Independence from WorkflowDefinition

`CompiledPlan` does not share mutable references with the source `WorkflowDefinition`:

1. **New mapping entries**: `_freeze_input_mapping()` constructs new `LiteralInput` and `NodeOutputReference` instances — the plan does not reference the original entry objects.
2. **Thaw → validate → freeze**: `LiteralInput.value` is thawed to a JSON-compatible mutable representation, passed through the `LiteralInput` constructor (which validates and re-freezes), and stored as a new independent object.
3. **Deep-frozen values**: All nested containers in `LiteralInput.value` are frozen (`tuple`, `MappingProxyType`), preventing mutation through any reference.
4. **Frozen dataclasses**: `CompiledPlan` and `CompiledNode` are `@dataclass(frozen=True)`; `input_mapping` is `MappingProxyType`; `dependencies` and `nodes` are tuples.

Tests confirm that mutating source `dict`/`list` objects after compilation does not affect the plan.

---

## 5. `_thaw()` and Type Checking

`_thaw()` in `validation.py`:
- `tuple` → `list` (frozen list restored to mutable list for `TypeAdapter`)
- `MappingProxyType` → independent `dict` (frozen mapping restored to mutable dict)
- Scalars → unchanged
- **Removed**: `frozenset` branch (sets/frozensets are not valid literal values under the new contract)

`_literal_compatible()` thaws the value, then calls `TypeAdapter(field_type).validate_python(thawed, strict=True)`. This correctly validates `list[str]`, `dict[str, int]`, and nested structures against their field types.

No broad `except Exception` — only `(PydanticValidationError, TypeError, ValueError)` are caught.

---

## 6. Model Annotation Alignment

| Field | Old Annotation | New Annotation | Stored Type |
|-------|---------------|----------------|-------------|
| `WorkflowDefinition.nodes` | `list[WorkflowNode]` | `tuple[WorkflowNode, ...]` | `tuple` |
| `WorkflowDefinition.edges` | `list[WorkflowEdge]` | `tuple[WorkflowEdge, ...]` | `tuple` |
| `WorkflowNode.input_mapping` | `dict[str, InputEntry]` | `Mapping[str, InputEntry]` | `MappingProxyType` |

Input compatibility is preserved: users can still pass lists for `nodes`/`edges` and dicts for `input_mapping`; Pydantic coerces them and the validators convert to the final frozen types.

`model_dump()` and standard Pydantic serialization work correctly with the frozen types.

---

## 7. Test Results

**Test command:** `.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/workflow`

**Result: 106 passed, 0 failed** (34 pre-existing + 72 new)

**Full automation suite:** `.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation`

**Result: 118 passed, 0 failed**

**mypy:** `.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/workflow`

**Result: Success: no issues found in 5 source files**

**ruff:** `.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/workflow tests/unit/automation/workflow`

**Result: All checks passed!**

---

## 8. Known Limitations

1. `LiteralInput.value` typed as `Any` — custom mutable objects that are not `dict`/`list`/`set` are rejected at validation, but `arbitrary_types_allowed=True` remains in `model_config` for compatibility with other Pydantic features.
2. Type compatibility is conservative: only `Any`, identical types, and subclass relationships are accepted. `list[str]` output is not considered compatible with `Sequence[str]` input.
3. `get_type_hints()` may fail for complex forward references involving `TYPE_CHECKING` imports; these are caught as `NameError` and reported as validation errors.
4. The 8 pre-existing mypy errors in `contracts.py`/`task_registry.py` (duplicate `TaskMetadataDTO` definition) are not addressed as they are outside this task's scope.

---

## 9. Confirmation

- **Task handlers are never invoked** by the compiler — verified by tests where handlers raise `RuntimeError` if called, and compilation succeeds.
- **CompiledPlan contains no handler objects or references to `TaskMetadata`** — verified by tests.
- **No Git operations performed** — no commit, staging, reset, clean, checkout, or branch changes.
- **No unrelated production files modified** — only `src/iso_assistant/automation/workflow/` files and `tests/unit/automation/workflow/` test files.
- **`automation/contracts.py` and `automation/registry/task_registry.py` are unchanged.**
- **`WorkflowError` hierarchy, DAG validation, topological sort algorithm are unchanged.**

---

**Report path:** `tasks/TASK_6.2.5_R1_REPORT.md`

**Final verification summary:**
- Tests: 118 passed (106 workflow + 12 pre-existing automation), 0 failed
- mypy: Clean on workflow package (5 source files)
- ruff: Clean on workflow package
