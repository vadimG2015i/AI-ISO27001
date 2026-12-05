# TASK 6.3.1-R1 — Execution State Model Correction

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Corrective implementation  
**Predecessor:** TASK 6.3.1 — Runtime State Model for Workflow Execution

---

## 1. Files Changed

| File | Action | Purpose |
|------|--------|---------|
| `src/iso_assistant/automation/execution/state.py` | Rewritten | Corrected field names, transition rules, immutability, timestamp normalization |
| `tests/unit/automation/execution/test_state.py` | Rewritten | Updated tests for corrected contract; added immutability, transition, and timestamp tests |
| `tasks/TASK_6.3.1-R1_REPORT.md` | New | This completion report |

**Not modified:** `contracts.py`, `task_registry.py`, workflow models/compiler, `execution/errors.py`, other production modules.

---

## 2. Summary of Corrections

### Field renames
- `WorkflowExecutionState.version` → `workflow_version`
- `WorkflowExecutionState.completed_at` → `finished_at`
- `NodeExecutionState.completed_at` → `finished_at`

### New field
- `WorkflowExecutionState.created_at` — initialized automatically at construction via `default_factory=lambda: _now()`; also set via `__post_init__` when `None` is passed explicitly

### Workflow transition rules (enforced)
| Operation | From → To | Additional requirements |
|-----------|-----------|------------------------|
| `start()` | PENDING → RUNNING | — |
| `complete()` | RUNNING → SUCCEEDED | All tracked nodes must be SUCCEEDED |
| `fail()` | RUNNING → FAILED | Not permitted from PENDING or terminal states |

No transitions are permitted from terminal states (SUCCEEDED, FAILED). `fail()` from PENDING is rejected.

### Node transition rules (enforced)
All node transitions require the parent workflow to be RUNNING:

| Operation | From → To |
|-----------|-----------|
| `start_node()` | PENDING → RUNNING |
| `complete_node()` | RUNNING → SUCCEEDED |
| `fail_node()` | RUNNING → FAILED |
| `skip_node()` | PENDING → SKIPPED |

`fail_node()` from PENDING is rejected. No node transitions while workflow is PENDING, SUCCEEDED, or FAILED. No transitions from terminal node states.

### Immutability guarantees
- `WorkflowExecutionState.__post_init__` defensively copies the supplied nodes mapping into an independent `MappingProxyType`
- Every mapping key is validated to match the corresponding `NodeExecutionState.node_id` (raises `ValueError` on mismatch)
- `execution_order` is stored as an immutable `tuple`
- All transitions use `dataclasses.replace()` to return new instances; the original state and its node states are never mutated

### Timestamp behavior
- All timestamps are timezone-aware UTC
- Naive timestamps are rejected with `ValueError`
- Aware datetimes with non-UTC offsets are normalized to UTC via `astimezone(UTC)`
- `created_at` is set at construction
- `started_at` is set on `start()`
- `finished_at` is set on `complete()`, `fail()`, `complete_node()`, `fail_node()`, `skip_node()`

### `ExecutionContext` reuse
`build_context()` continues to reuse `ExecutionContext` from `iso_assistant.automation.contracts`. The `type: ignore[call-arg]` suppression on the `correlation_id=None` call path is **necessary** because `ExecutionContext`'s `before` validator (`ensure_uuid`) rejects an explicit `None` for `correlation_id` at runtime (it attempts `uuid.UUID(str(None))`). The conditional branch omits `correlation_id` entirely when `None`, which is the only way to satisfy both the runtime contract and mypy without modifying `contracts.py`.

---

## 3. State Transition Rules Implemented

**Workflow-level:**
- `start()`: PENDING → RUNNING; rejects if not PENDING; rejects from terminal states
- `complete()`: RUNNING → SUCCEEDED; rejects if not RUNNING; rejects from terminal states; rejects if any node is not SUCCEEDED
- `fail()`: RUNNING → FAILED; rejects if not RUNNING; rejects from terminal states; **rejects from PENDING** (changed from original TASK 6.3.1)

**Node-level (all require workflow == RUNNING):**
- `start_node()`: PENDING → RUNNING; rejects if node not PENDING
- `complete_node()`: RUNNING → SUCCEEDED; rejects if node not RUNNING
- `fail_node()`: RUNNING → FAILED; rejects if node not RUNNING; **rejects from PENDING** (changed from original TASK 6.3.1)
- `skip_node()`: PENDING → SKIPPED; rejects if node not PENDING

---

## 4. Tests Added or Changed

**Retained (unchanged intent):**
- Enum value tests for `WorkflowRunStatus` and `NodeRunStatus`
- Typed error inheritance and attribute tests
- Unknown node `KeyError` behavior
- UUID string conversion in `from_plan`
- `ExecutionContext` reuse via `build_context()` (with and without `correlation_id`)

**Corrected (old invalid-behavior tests removed/replaced):**
- `test_fail_workflow_from_pending_allowed` → `test_fail_workflow_from_pending_raises`
- `test_fail_node_from_pending_allowed` → `test_fail_node_from_pending_raises`
- All workflow `complete()` tests now require all nodes SUCCEEDED
- All node transition tests now explicitly start the workflow first
- All successful workflow `complete()` tests complete every node first

**Added:**
- `test_direct_construction_copies_nodes_mapping` — mutating the original dict after construction does not affect state
- `test_direct_construction_validates_key_matches_node_id` — key/node_id mismatch raises `ValueError`
- `test_direct_creation_sets_created_at` — `created_at` initialized on direct construction
- `test_original_state_unchanged_after_transition` — original state immutable after `start()`
- `test_start_workflow_from_terminal_raises`, `test_complete_workflow_from_terminal_raises`, `test_fail_workflow_from_terminal_raises`
- `test_start_node_while_workflow_pending_raises`, `test_start_node_after_workflow_succeeded_raises`, `test_start_node_after_workflow_failed_raises`
- `test_complete_node_after_workflow_complete_raises`
- `test_fail_node_after_workflow_failed_raises`
- `test_complete_workflow_with_pending_nodes_raises`, `test_complete_workflow_with_running_nodes_raises`, `test_complete_workflow_with_failed_nodes_raises`, `test_complete_workflow_with_skipped_nodes_raises`
- `test_aware_timestamp_normalized_to_utc` — non-UTC offset normalized to UTC
- `test_created_at_is_utc`, `test_finished_at_set_on_complete`, `test_finished_at_set_on_fail`

---

## 5. Test and Quality-Check Results

### Focused execution state tests:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/execution/test_state.py
```
**Result: 52 passed, 0 failed**

### Full automation test suite:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation
```
**Result: 179 passed, 0 failed**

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

## 6. Remaining Limitations

1. `build_context()` auto-generates `task_run_id` with `uuid.uuid4()`; callers cannot supply a custom task run ID.
2. `node_state()` raises `KeyError` for unknown nodes rather than returning a default state.
3. The `type: ignore[call-arg]` on `build_context()` is necessary because `ExecutionContext`'s `before` validator rejects explicit `None` for `correlation_id` at runtime; modifying `contracts.py` is out of scope for this task.
4. No dependency scheduling, skip propagation, or execution logic is implemented (belongs to TASK 6.3.2+).
