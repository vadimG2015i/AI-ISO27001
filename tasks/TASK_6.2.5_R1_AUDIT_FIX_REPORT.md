# TASK 6.2.5-R1-AUDIT-FIX — Final Type and Serialization Audit

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Implementation only  
**Predecessor:** TASK 6.2.5-R1 — Literal Value Immutability & Type-Safe Validation

---

## 1. Changes Made

### 1.1 `src/iso_assistant/automation/workflow/compiler.py`

- Changed `_freeze_input_mapping()` parameter annotation from `MappingProxyType[str, InputEntry]` to `Mapping[str, InputEntry]`. The return type remains `MappingProxyType[str, InputEntry]`.
- Added `from collections.abc import Mapping` import.
- Import ordering fixed by ruff.

### 1.2 `src/iso_assistant/automation/workflow/models.py`

- Added `from collections.abc import Mapping` import.
- Added `field_serializer` to imports from pydantic.
- Added `_serialize_frozen()` helper function: recursively converts `tuple` → `list` and `MappingProxyType` → `dict` for JSON-compatible serialization.
- Added `@field_serializer("value", mode="plain")` + `@staticmethod` on `LiteralInput._serialize_value()`: converts frozen literal values to JSON-compatible types during `model_dump()` / `model_dump_json()`.
- Added `@field_serializer("input_mapping", mode="plain")` + `@staticmethod` on `WorkflowNode._serialize_input_mapping()`: converts `MappingProxyType` to `dict` during serialization.

### 1.3 `_deep_freeze` usage audit

`_deep_freeze` is **used** and was **kept**:
- Defined in `models.py:84`, recursively self-referencing at lines 92–94.
- Imported and called in `tests/unit/automation/workflow/test_workflow_models.py:419–421` (`test_literal_input_idempotent_freeze`).
- Not removed, per the task instruction ("If it is unused, remove it").

### 1.4 Tests added (`tests/unit/automation/workflow/test_workflow_models.py`)

Three serialization tests:

1. `test_literal_input_serialization_nested` — `LiteralInput` with nested dicts and lists; verifies `model_dump()` and `model_dump_json()` produce JSON-compatible output with correct round-trip.
2. `test_workflow_node_serialization` — `WorkflowNode` with literal and node-output mapping entries; verifies `model_dump()` and `model_dump_json()`.
3. `test_workflow_definition_serialization` — `WorkflowDefinition` with nodes and edges; verifies `model_dump()` and `model_dump_json()`.

---

## 2. Exact LiteralInput Contract (unchanged from R1)

`LiteralInput.value` accepts only JSON-compatible values:

**Accepted:** `None`, `bool`, `int`, finite `float`, `str`, `list` (stored as `tuple`), `Mapping` with `str` keys (stored as `MappingProxyType`).

**Rejected:** custom objects, Pydantic models, dataclass instances, `tuple`, `set`/`frozenset`, `bytes`/`bytearray`, non-`str` mapping keys, blank-string keys, `NaN`/`Infinity`/`-Infinity` floats, cyclic structures.

Validation occurs in `LiteralInput`'s `field_validator(mode="after")` via `_validate_literal_value()`, with cycle detection using object IDs in a `seen` set.

---

## 3. Serialization Fix

**Problem:** Pydantic cannot serialize `MappingProxyType` or `tuple` natively. `model_dump_json()` failed with `PydanticSerializationError: Unable to serialize unknown type: <class 'mappingproxy'>`.

**Fix:** Added `@field_serializer(mode="plain")` methods:

- `LiteralInput._serialize_value()`: recursively converts `tuple` → `list` and `MappingProxyType` → `dict` via `_serialize_frozen()`.
- `WorkflowNode._serialize_input_mapping()`: converts `MappingProxyType` to `dict`.

**No weakening of deep immutability:** The stored values remain deeply frozen (`tuple`, `MappingProxyType`). Serializers only transform during `model_dump()` / `model_dump_json()` output, not during storage.

**No acceptance of unsupported literal types:** The validator (`_validate_literal_value`) is unchanged; serializers only affect output representation.

---

## 4. Aliasing Protection

Unchanged from R1. `compiler._freeze_input_mapping()` uses thaw → validate → freeze: each `LiteralInput` value is thawed (`_thaw()`), reconstructed via `LiteralInput(value=thawed)` (which re-validates and re-freezes), producing an independent copy. `NodeOutputReference` entries are reconstructed from immutable string fields.

---

## 5. Test Results

**Workflow tests:** `.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/workflow`

**Result: 109 passed, 0 failed**

**Full automation suite:** `.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation`

**Result: 121 passed, 0 failed**

**mypy:** `.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/workflow`

**Result: Success: no issues found in 5 source files**

**ruff:** `.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/workflow tests/unit/automation/workflow`

**Result: All checks passed!**

---

## 6. Known Limitations

- `LiteralInput.value` typed as `Any` — `arbitrary_types_allowed=True` remains in `model_config`; custom mutable objects are rejected at validation time.
- Type compatibility is conservative: only `Any`, identical types, and subclass relationships accepted.
- Pre-existing mypy errors in `contracts.py`/`task_registry.py` (duplicate `TaskMetadataDTO` definition) are outside this task's scope and were not addressed.

---

## 7. Confirmation

- **Task handlers are never invoked** by the compiler — verified by tests where handlers raise `RuntimeError` if called.
- **CompiledPlan contains no handler objects or references to `TaskMetadata`** — verified by tests.
- **No Git operations performed** — no commit, staging, reset, clean, checkout, or branch changes.
- **No unrelated production files modified** — only `src/iso_assistant/automation/workflow/` files and `tests/unit/automation/workflow/` test files.
- **`automation/contracts.py` and `automation/registry/task_registry.py` are unchanged.**
- **`WorkflowError` hierarchy, DAG validation, topological sort algorithm are unchanged.**

---

**Report path:** `tasks/TASK_6.2.5_R1_AUDIT_FIX_REPORT.md`
