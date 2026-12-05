# TASK 6.3.1-R1-FINAL — Runtime State Immutability Hardening

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Corrective implementation  
**Predecessor:** TASK 6.3.1-R1 — Execution State Model Correction

---

## 1. Files Changed

| File | Action | Purpose |
|------|--------|---------|
| `src/iso_assistant/automation/execution/state.py` | Edited | Added `execution_order` tuple conversion, timestamp validation/normalization in `__post_init__` for both dataclasses |
| `tests/unit/automation/execution/test_state.py` | Edited | Added tests for `execution_order` immutability and timestamp validation for both `NodeExecutionState` and `WorkflowExecutionState` |
| `tasks/TASK_6.3.1-R1-FINAL_REPORT.md` | New | This completion report |

**Not modified:** `contracts.py`, `task_registry.py`, workflow models/compiler, `execution/errors.py`, other production modules.

---

## 2. Summary of Corrections

### `execution_order` immutability
- `WorkflowExecutionState.__post_init__` now converts `execution_order` to a `tuple` via `object.__setattr__(self, "execution_order", tuple(self.execution_order))`
- Passing a mutable `list` to the constructor no longer affects the stored state — it is copied into an immutable tuple

### Timestamp validation and normalization
Added `_validate_timestamp()` helper (keeps `None` as `None`, raises `ValueError` for naive datetimes, normalizes aware datetimes to UTC via `astimezone(UTC)`). Applied in `__post_init__` for:

| Field | Class | Behavior |
|-------|-------|----------|
| `created_at` | `WorkflowExecutionState` | Initialized to current UTC when omitted/`None`; validated/normalized when supplied |
| `started_at` | `WorkflowExecutionState` | Validated/normalized when supplied; `None` stays `None` |
| `finished_at` | `WorkflowExecutionState` | Validated/normalized when supplied; `None` stays `None` |
| `started_at` | `NodeExecutionState` | Validated/normalized when supplied; `None` stays `None` |
| `finished_at` | `NodeExecutionState` | Validated/normalized when supplied; `None` stays `None` |

The existing `_timestamp()` function (used by transition methods) now delegates to `_validate_timestamp()` and defaults to `now()` when `None`.

### `build_context` type suppression
The `# type: ignore[call-arg]` on `build_context()` is **retained**. It is necessary because `ExecutionContext`'s `before` validator (`ensure_uuid`) rejects an explicit `None` for `correlation_id` at runtime (`uuid.UUID(str(None))` raises). The method omits `correlation_id` entirely when `None`, which mypy's pydantic plugin flags as a missing named argument. Since `contracts.py` cannot be modified, the suppression is required and documented.

---

## 3. State Transition Rules (Preserved from TASK 6.3.1-R1)

All transition semantics are unchanged:

**Workflow-level:**
| Operation | From → To | Conditions |
|-----------|-----------|------------|
| `start()` | PENDING → RUNNING | Rejects if not PENDING; rejects from terminal |
| `complete()` | RUNNING → SUCCEEDED | Requires all nodes SUCCEEDED; rejects from terminal |
| `fail()` | RUNNING → FAILED | Rejects from PENDING; rejects from terminal |

**Node-level (all require workflow == RUNNING):**
| Operation | From → To | Conditions |
|-----------|-----------|------------|
| `start_node()` | PENDING → RUNNING | Rejects if node not PENDING |
| `complete_node()` | RUNNING → SUCCEEDED | Rejects if node not RUNNING |
| `fail_node()` | RUNNING → FAILED | Rejects if node not RUNNING; rejects from PENDING |
| `skip_node()` | PENDING → SKIPPED | Rejects if node not PENDING |

---

## 4. Immutability Guarantees

- `execution_order`: converted to `tuple` in `__post_init__`; external list mutation cannot affect stored state
- `nodes`: defensively copied into `MappingProxyType`; keys validated against `node_id`
- All transitions use `dataclasses.replace()` returning new instances; original state and node states never mutated
- `NodeExecutionState` is `@dataclass(frozen=True)` with timestamp validation in `__post_init__`

---

## 5. Timestamp Behavior

- All timestamps are timezone-aware UTC
- Naive datetimes raise `ValueError` ("timestamp must be timezone-aware")
- Aware datetimes are normalized to UTC via `astimezone(UTC)`
- `None` remains `None` for optional timestamps
- `created_at` initialized to current UTC when omitted or explicitly `None`
- Validation applies to both transition-supplied timestamps (via `_timestamp()`) and direct constructor arguments (via `__post_init__`)

---

## 6. Tests Added

| Test | Purpose |
|------|---------|
| `test_direct_construction_copies_execution_order` | List → tuple; external list mutation doesn't affect state |
| `test_node_execution_state_naive_started_at_rejected` | Naive `started_at` raises `ValueError` |
| `test_node_execution_state_naive_finished_at_rejected` | Naive `finished_at` raises `ValueError` |
| `test_node_execution_state_aware_started_at_normalized_to_utc` | Aware `started_at` normalized to UTC |
| `test_node_execution_state_aware_finished_at_normalized_to_utc` | Aware `finished_at` normalized to UTC |
| `test_node_execution_state_none_timestamps_stay_none` | `None` timestamps remain `None` |
| `test_workflow_execution_state_naive_created_at_rejected` | Naive `created_at` raises `ValueError` |
| `test_workflow_execution_state_naive_started_at_rejected` | Naive `started_at` raises `ValueError` |
| `test_workflow_execution_state_naive_finished_at_rejected` | Naive `finished_at` raises `ValueError` |
| `test_workflow_execution_state_aware_created_at_normalized_to_utc` | Aware `created_at` normalized to UTC |
| `test_workflow_execution_state_aware_started_at_normalized_to_utc` | Aware `started_at` normalized to UTC |
| `test_workflow_execution_state_created_at_none_initialized_to_utc` | `created_at=None` initialized to current UTC |

---

## 7. Exact Test and Quality-Check Results

### Execution state tests:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/execution/test_state.py
```
**Result: 64 passed, 0 failed**

### Full automation test suite:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation
```
**Result: 191 passed, 0 failed**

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

## 8. Remaining Limitations

1. `build_context()` auto-generates `task_run_id` with `uuid.uuid4()`; callers cannot supply a custom task run ID.
2. `node_state()` raises `KeyError` for unknown nodes.
3. The `type: ignore[call-arg]` on `build_context()` is necessary because `ExecutionContext`'s `before` validator rejects explicit `None` for `correlation_id` at runtime; modifying `contracts.py` is out of scope.
4. No dependency scheduling, skip propagation, or execution logic is implemented (belongs to TASK 6.3.2+).
