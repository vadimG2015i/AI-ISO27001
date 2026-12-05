# TASK 6.2.5-R1-SERIALIZER-FIX — Nested Serialization Fix for WorkflowNode.input_mapping

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Implementation only  
**Predecessor:** TASK 6.2.5-R1 — Literal Value Immutability & Type-Safe Validation

---

## 1. Problem

`WorkflowNode._serialize_input_mapping()` was a `mode="plain"` field serializer returning `{k: v for k, v in mapping.items()}`, where `v` are raw Pydantic model instances (`LiteralInput`, `NodeOutputReference`). While Pydantic's implicit recursive serialization happened to produce correct output, this approach:

- Relied on incidental Pydantic behavior rather than explicit serialization
- Did not guarantee that nested entries were converted to ordinary dictionaries
- Could produce Pydantic model instances in serialized output in some code paths

## 2. Fix Applied

**File:** `src/iso_assistant/automation/workflow/models.py`

Changed `WorkflowNode._serialize_input_mapping()` to explicitly call `v.model_dump()` on each entry:

```python
@field_serializer("input_mapping", mode="plain")
@staticmethod
def _serialize_input_mapping(
    mapping: MappingProxyType[str, InputEntry],
) -> dict[str, Any]:
    return {k: v.model_dump() for k, v in mapping.items()}
```

This ensures:
- Each nested `LiteralInput` entry serializes to `{"kind": "literal", "value": ...}` (using `LiteralInput._serialize_value` which converts frozen containers via `_serialize_frozen`)
- Each nested `NodeOutputReference` entry serializes to `{"kind": "node_output", "node_id": ..., "output_field": ...}`
- No Pydantic model instances remain in the serialized `input_mapping`
- The original frozen model is not mutated (serializers are read-only)

## 3. Files Changed

| File | Change |
|------|--------|
| `src/iso_assistant/automation/workflow/models.py` | `_serialize_input_mapping()` now calls `v.model_dump()` on each entry |
| `tests/unit/automation/workflow/test_workflow_models.py` | Added 7 explicit serialization tests |

## 4. Tests Added

| Test | Verifies |
|------|----------|
| `test_input_mapping_literal_entry_serializes_as_dict` | Literal entry → `{"kind": "literal", "value": ...}`, plain dict, not a model instance |
| `test_input_mapping_node_output_entry_serializes_as_dict` | Node output entry → `{"kind": "node_output", "node_id": ..., "output_field": ...}` |
| `test_input_mapping_no_pydantic_model_instances` | No Pydantic model instances in serialized `input_mapping` |
| `test_input_mapping_serialization_python_mode` | `model_dump(mode="python")` produces plain dicts |
| `test_input_mapping_serialization_json_mode` | `model_dump_json()` produces valid JSON with nested entries |
| `test_serialization_does_not_mutate_frozen_model` | Original frozen model unchanged after serialization |

## 5. Test Results

**Workflow tests:** `.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/workflow`

**Result: 115 passed, 0 failed**

**Full automation suite:** `.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation`

**Result: 127 passed, 0 failed**

**mypy:** `.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/workflow`

**Result: Success: no issues found in 5 source files**

**ruff:** `.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/workflow tests/unit/automation/workflow`

**Result: All checks passed!**

## 6. Confirmation

- **Deep immutability preserved:** Original frozen models are not mutated by serialization
- **No weakening of LiteralInput validation:** Validator unchanged; still rejects non-JSON-compatible types
- **No additional types accepted:** Only existing `LiteralInput` and `NodeOutputReference` entries are serialized
- **No Git operations performed** — no commit, staging, reset, clean, checkout, or branch changes
- **No unrelated production files modified** — only `src/iso_assistant/automation/workflow/models.py` and `tests/unit/automation/workflow/test_workflow_models.py`
- **`automation/contracts.py` and `automation/registry/task_registry.py` are unchanged**
- **`WorkflowError` hierarchy, DAG validation, topological sort algorithm are unchanged**

---

**Report path:** `tasks/TASK_6.2.5_R1_SERIALIZER_FIX_REPORT.md`
