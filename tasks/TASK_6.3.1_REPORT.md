# TASK 6.3.1 — Runtime State Model for Workflow Execution

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Implementation only  
**Predecessor:** TASK 6.2.5 — Workflow Integrity, Deep Immutability & Validation Hardening

---

## 1. Brief Description of Changes

Implemented the immutable runtime state model for workflow execution (no task execution logic). Added the `execution` subpackage under `automation` with status enums, per-node execution state, an aggregate workflow execution state built from a compiled plan, and typed state-transition errors.

Key changes:

- **`execution/errors.py`**: `ExecutionError` (base, derives from `AutomationError`) and `InvalidExecutionStateTransitionError` (identifies operation, current state, and reason).
- **`execution/state.py`**: `WorkflowRunStatus` (PENDING/RUNNING/SUCCEEDED/FAILED) and `NodeRunStatus` (PENDING/RUNNING/SUCCEEDED/FAILED/SKIPPED) enums; `NodeExecutionState` (immutable per-node state); `WorkflowExecutionState` (immutable aggregate with `from_plan(plan, run_id)` factory and state transitions). All timestamps are timezone-aware UTC; an optional `at` parameter supports deterministic tests.
- **`execution/__init__.py`**: Public exports.
- **`tests/unit/automation/execution/test_state.py`**: 33 tests covering enums, defaults, immutability, `from_plan`, workflow/node transitions, invalid-transition errors, timestamp validation, and `ExecutionContext` reuse.

`build_context()` reuses `ExecutionContext` from `iso_assistant.automation.contracts` rather than duplicating it. No task handlers are invoked; no I/O is performed.

No existing production code was modified. TASK 6.1.1 contracts and TASK 6.2.x workflow layer are untouched and only reused.

---

## 2. Files Changed and Added

**Added (new files):**

| File | Purpose |
|------|---------|
| `src/iso_assistant/automation/execution/__init__.py` | Public exports for the execution state layer |
| `src/iso_assistant/automation/execution/errors.py` | Typed execution exception hierarchy |
| `src/iso_assistant/automation/execution/state.py` | Status enums, node/workflow state models, transitions |
| `tests/unit/automation/execution/test_state.py` | State model tests (33 tests) |

**Modified:** None. No existing production or test files were changed.

---

## 3. Design Decisions

**Immutability:** `NodeExecutionState` and `WorkflowExecutionState` are `@dataclass(frozen=True)`. Every transition (`start`, `complete`, `fail`, `start_node`, `complete_node`, `fail_node`, `skip_node`) returns a new instance via `dataclasses.replace()` rather than mutating in place.

**Timestamp handling:** All timestamps are timezone-aware UTC (`datetime.now(UTC)`). An optional `at: datetime | None` parameter on every transition supports deterministic tests; when `None`, the current UTC time is used. A provided naive timestamp raises `ValueError`.

**`from_plan` factory:** Accepts `run_id` as `uuid.UUID | str` (string is coerced to `UUID`). Creates all nodes in `PENDING` state, preserves `execution_order` from the plan, and is independent of the plan's node tuple.

**Node state lookup:** `node_state(node_id)` returns the tracked `NodeExecutionState` or raises `KeyError` for unknown nodes.

**`ExecutionContext` reuse:** `build_context()` constructs an `ExecutionContext` from `iso_assistant.automation.contracts` (not duplicated). `task_run_id` is auto-generated with `uuid.uuid4()`. `correlation_id` is only passed when non-None because Pydantic's `before` validator rejects explicit `None`.

**Transitions:** Workflow-level `start`/`complete`/`fail` and node-level `start_node`/`complete_node`/`fail_node`/`skip_node` each validate the current state and raise `InvalidExecutionStateTransitionError` (identifying operation, current state, reason) for invalid transitions.

---

## 4. Test Results

### Test command:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/execution/test_state.py
```

**Result: 33 passed, 0 failed**

### Full automation suite:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation
```

**Result: 160 passed, 0 failed**

### mypy:
```
.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/execution
```

**Result: Success: no issues found** in the execution package.

(8 pre-existing mypy errors in `contracts.py` and `task_registry.py` from TASK 6.1.1 — duplicate `TaskMetadataDTO` class definition — are unrelated to this task.)

### ruff:
```
.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/execution tests/unit/automation/execution
```

**Result: All checks passed!**

---

## 5. Known Limitations and Deviations

**Known limitations:**

1. `build_context()` auto-generates `task_run_id` with `uuid.uuid4()`; callers cannot supply a custom task run ID. This is sufficient for the state layer; the executor layer can refine this.
2. `node_state()` raises `KeyError` for unknown nodes rather than returning a default PENDING state, to avoid silently masking references to untracked nodes.

**Deviations from specification:** None. All requirements from TASK 6.3.1 are implemented.

---

## 6. Confirmation

- **Task handlers are never invoked** — verified by tests; the state model contains no execution logic.
- **ExecutionContext is reused** from `iso_assistant.automation.contracts` — not duplicated or modified.
- **All timestamps are timezone-aware UTC** — naive timestamps are rejected with `ValueError`.
- **No Git operations performed** — no commit, staging, reset, clean, or branch changes.
- **No unrelated production files modified** — only new files under `src/iso_assistant/automation/execution/` and `tests/unit/automation/execution/`.
