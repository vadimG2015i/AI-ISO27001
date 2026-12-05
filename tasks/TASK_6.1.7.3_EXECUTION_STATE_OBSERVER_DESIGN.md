# TASK 6.1.7.3 — Execution State & Persistence Observer Design

---

## 1. Current State Architecture

| Component | Definition (excerpt) | File |
|---|---|---|
| **NodeRunStatus** | ```python
class NodeRunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
``` | `src/iso_assistant/automation/execution/state.py` |
| **NodeExecutionState** | ```python
@dataclass(frozen=True)
class NodeExecutionState:
    node_id: str
    status: NodeRunStatus = NodeRunStatus.PENDING
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    def __post_init__(self):
        if self.started_at is not None: …
        if self.finished_at is not None: …
``` | Same |
| **WorkflowRunStatus** | ```python
class WorkflowRunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
``` | Same |
| **WorkflowExecutionState** | Immutable aggregate state. Important fields: `run_id`, `workflow_id`, `workflow_version`, `status`, `nodes: Mapping[str, NodeExecutionState]`, `execution_order: tuple[str, ...]`, timestamps `created_at`, `started_at`, `finished_at`, `error`. Constructor validates node‑id mapping and timestamps. | Same |
| **ExecutionErrorInfo** | ```python
@dataclass(frozen=True)
class ExecutionErrorInfo:
    exception_type: str
    message: str
    node_id: str | None = None
``` | Same |
| **ExecutionResult** | Wraps final `WorkflowExecutionState`, a read‑only `node_outputs: Mapping[str, BaseModel]`, and optional `error`. Enforces invariants (status must be SUCCEEDED/FAILED, outputs only for SUCCEEDED nodes, etc.). | Same |

### Key Methods (source excerpts)

* **`WorkflowExecutionState.from_plan(plan, run_id)`** – builds a fresh state with every node in `PENDING` and `execution_order` taken from the compiled plan. Generates `NodeExecutionState(node_id=…)` for each node. (`lines 162‑176`)
* **`start(at=None)`** – validates current status is `PENDING`, then returns a new state with `status = RUNNING` and `started_at = _timestamp(at)`. (`lines 236‑242`)
* **`start_node(node_id, at=None)`** – requires workflow `RUNNING`; node must be `PENDING`. Returns a new state where that node’s `status = RUNNING`, `started_at = _timestamp(at)`. (`lines 308‑324`)
* **`complete_node(node_id, at=None)`** – requires workflow `RUNNING`; node must be `RUNNING`. Returns new state with node `status = SUCCEEDED`, `finished_at = _timestamp(at)`. (`lines 326‑342`)
* **`fail_node(node_id, error, at=None)`** – requires workflow `RUNNING`; node must be `RUNNING`. Returns new state with node `status = FAILED`, `finished_at = _timestamp(at)`, `error = error`. (`lines 344‑363`)
* **`complete(at=None)`** – requires workflow `RUNNING`; all nodes must already be `SUCCEEDED`. Returns new state with `status = SUCCEEDED`, `finished_at = _timestamp(at)`. (`lines 250‑268`)
* **`fail(error, at=None)`** – requires workflow `RUNNING`. Returns new state with `status = FAILED`, `finished_at = _timestamp(at)`, `error = error`. (`lines 275‑294`)
* **`build_context(run_id, project_id, actor_user_id, correlation_id=None)`** – creates an `ExecutionContext` for a node, generating a fresh `task_run_id = uuid.uuid4()`. (`lines 186‑203`)
* **`node_state(node_id)`** – returns the immutable `NodeExecutionState` for the given `node_id` or raises `KeyError`. (`lines 178‑182`)

---

## 2. ID Generation and Lifecycle

| Aspect | Source | Details |
|---|---|---|
| **run_id** | `SequentialWorkflowExecutor.execute` → `WorkflowExecutionState.from_plan(plan, context.run_id)` | Supplied by the caller (usually a freshly generated `uuid.uuid4()` in the test or service layer). The executor never creates it.
| **task_run_id** | `WorkflowExecutionState.build_context` | New `uuid.uuid4()` for **every node execution**; therefore each node gets a distinct `task_run_id`.
| **Single task_run_id per workflow?** | No – `build_context` is called for each node, generating a fresh UUID each time.
| **Node‑specific run identifier** | `task_run_id` generated per node (see above). No separate `node_run_id` field; the per‑node UUID is the `task_run_id`.
| **Timestamps** | Helper `_now()` and `_timestamp(at)` used in `WorkflowExecutionState` and node helpers. Fields: `created_at` (workflow creation), `started_at`/`finished_at` for workflow and each node. All timestamps are **timezone‑aware UTC** and validated by `_validate_timestamp`.
| **workflow_id & node_id** | Stored as plain strings in `WorkflowExecutionState.workflow_id` and `NodeExecutionState.node_id`. They come directly from the compiled plan (`plan.workflow_id`, `plan.version`, `node.node_id`).
| **Reconstruction of execution order** | The immutable `execution_order: tuple[str, …]` inside `WorkflowExecutionState` preserves the topological order. Combined with each node’s `status` you can derive exactly which nodes have run, are running, or are pending.

---

## 3. Node Status Transitions (as used by the executor)

1. **Before any work** – all nodes are `PENDING` (`from_plan`).
2. **InputResolver succeeds** → executor calls `state.start_node(node_id)` → node becomes `RUNNING`.
3. **Handler returns without error** → `state.complete_node(node_id)` → node becomes `SUCCEEDED`.
4. **Handler raises** or **any exception** (including InputResolver failure) → executor catches, builds `ExecutionErrorInfo`, then calls `_fail_node_and_workflow` which (if node status is `RUNNING`) marks node `FAILED`; otherwise node stays `PENDING`. Workflow status becomes `FAILED`.
5. **Workflow finalisation** – if the loop finishes without error, executor calls `state.complete()` → workflow `SUCCEEDED`. If an error occurred, the workflow is already `FAILED`.

---

## 4. Failure Scenarios – InputResolver Errors

* **Where the error occurs** – `InputResolver.resolve` is invoked **before** `state.start_node`.
* **State impact** – The node remains `PENDING`. The `except` block records `error_info` and calls `_fail_node_and_workflow`. Since the node is not `RUNNING`, `_fail_node_and_workflow` does **not** change the node’s status; it stays `PENDING`.
* **Subsequent nodes** – All later nodes stay `PENDING` because the executor breaks out of the loop after the first error.
* **ExecutionResult** – `error` is populated; `state.status` is `FAILED`; `node_outputs` contains only outputs from nodes that reached `SUCCEEDED` **before** the failure (none in this case).
* **Outputs** – No output for the failing node (it never succeeded), and no output for any later nodes.

---

## 5. PersistenceObserver Protocol (minimal contract)

```python
from typing import Protocol, Mapping
from pydantic import BaseModel
from iso_assistant.automation.execution.state import (
    WorkflowExecutionState,
    NodeExecutionState,
    ExecutionErrorInfo,
    ExecutionResult,
)
from iso_assistant.automation.contracts import ExecutionContext

class PersistenceObserver(Protocol):
    """Observer that receives immutable snapshots of the execution lifecycle.

    Implementations may persist to a database, event store, or external system.
    All calls are **synchronous**; the executor should catch any exception so
    persistence failures never abort the workflow.
    """

    def on_workflow_start(self, state: WorkflowExecutionState) -> None: ...
    def on_node_start(self, node_state: NodeExecutionState, ctx: ExecutionContext) -> None: ...
    def on_node_success(
        self,
        node_state: NodeExecutionState,
        output: BaseModel,
        ctx: ExecutionContext,
    ) -> None: ...
    def on_node_failure(
        self,
        node_state: NodeExecutionState,
        error: ExecutionErrorInfo,
        ctx: ExecutionContext,
        stage: str = "execution",  # "resolution" or "execution"
    ) -> None: ...
    def on_workflow_finish(self, result: ExecutionResult) -> None: ...
```

### Argument rationale
* **Immutable snapshots** – All state objects are frozen dataclasses / Pydantic models; observers cannot mutate them.
* **Run & task identifiers** – `ExecutionContext` (passed to node callbacks) contains `run_id`, freshly generated `task_run_id`, `project_id`, `actor_user_id`, and optional `correlation_id`. These are stable for the duration of the node execution.
* **Error handling** – The executor must wrap each observer call in `try/except` and **log** any persistence exception. The log entry is the minimal mechanism to capture persistence failures without adding SQLAlchemy or any DB dependency.
* **Synchronous vs async** – Keeping the observer synchronous guarantees that the persisted snapshot reflects the exact moment of the state transition. If an implementation needs async behaviour it can enqueue the data internally.

---

## 6. Final Observer Error Contract

### 6.1  Separation of Concerns
* **Workflow execution errors** – represented by `ExecutionResult.error` (an `ExecutionErrorInfo`). They affect the workflow status (`FAILED`).
* **Observer / persistence errors** – **must not** mutate the workflow status. They are reported **separately**.

### 6.2  Proposed API Extension (design‑only)
* Introduce an immutable data class `ObserverError`:
  ```python
  @dataclass(frozen=True)
  class ObserverError:
      callback: str                 # e.g. "on_node_failure"
      node_id: str | None = None   # populated for node‑level callbacks
      exception_type: str
      message: str
  ```
* Extend `ExecutionResult` with an optional field `observer_errors: tuple[ObserverError, ...] = ()`.
* The executor, after catching an observer exception, creates an `ObserverError` instance and **adds it** to a temporary list. When the workflow finishes, the list (possibly empty) is attached to the `ExecutionResult` as an immutable tuple.
* This design leaves the current `ExecutionResult` semantics unchanged for existing callers – they simply ignore the new field if they are not interested.

### 6.3  Consequences for Future Changes
* Adding `observer_errors` does **not** change the success/failure semantics of the workflow; a workflow that succeeded will still have `state.status == SUCCEEDED` even if persistence failed.
* Service Layer code that *needs* to react to persistence problems can inspect `result.observer_errors` after the executor returns, or configure a logger handler as a fallback.

---

## 7. Corrections – InputResolver Failure Distinction

* **Two distinct failure stages**
  1. **Resolution stage** – occurs **before** `state.start_node`. The node never moves to `RUNNING` and stays `PENDING` in the immutable state model.
  2. **Execution stage** – occurs **after** `state.start_node`. The node status is `RUNNING` and will be transitioned to `FAILED` if the handler raises.
* **Observer event enrichment**
  * The `on_node_failure` callback receives an additional keyword argument `stage` with possible values:
    * `"resolution"` – InputResolver raised; node status is still `PENDING`.
    * `"execution"` – Handler raised; node status will be `FAILED`.
* **State‑model impact** – No change to `WorkflowExecutionState` or `NodeExecutionState` is required. The distinction is purely informational for the observer and downstream Service Layer.

---

## 8. Corrections – ExecutionContext & Identifier Visibility

| Callback | Identifiers Available |
|---|---|
| `on_workflow_start(state)` | `state.run_id` (workflow‑level), `state.workflow_id`, `state.workflow_version`. No `task_run_id` because no node context exists yet.
| `on_node_start(node_state, ctx)` | `ctx.run_id` (workflow‑level), `ctx.task_run_id` (node‑level, **generated after** `state.start_node` but **before** the handler runs), `ctx.project_id`, `ctx.actor_user_id`, `ctx.correlation_id` (optional). `node_state.node_id` also available.
| `on_node_success(node_state, output, ctx)` | Same identifiers as `on_node_start`.
| `on_node_failure(node_state, error, ctx, stage=…)` | Same identifiers as `on_node_start`. `stage` indicates whether the failure happened during resolution or execution.
| `on_workflow_finish(result)` | `result.state.run_id`, `result.state.workflow_id`, final `result.state.status`. No `task_run_id` because it is node‑specific.

* **Source of `task_run_id`** – Generated inside `WorkflowExecutionState.build_context` (see lines 186‑203). It is called **once per node**, **after** the executor has transitioned the node to `RUNNING` via `state.start_node` and **right before** the handler is invoked. The resulting `ExecutionContext` (containing the UUID) is passed to the handler and to the observer callbacks.
* **No fake `task_run_id` for workflow‑start** – The workflow‑level start event deliberately does **not** contain a `task_run_id`; only the immutable `run_id` identifies the overall workflow instance.

---

## 9. Required Future Code Changes (unchanged from previous version)
| File | Change | Reason |
|---|---|---|
| `sequential_executor.py` | Add optional `observer: PersistenceObserver \| None` argument to `__init__`. | Provides a hook for persistence without altering existing API.
| `sequential_executor.py` | Call `observer.on_workflow_start(state)` right after `state.start()`. | Capture workflow start.
| `sequential_executor.py` | After `state.start_node(node_id)` invoke `observer.on_node_start(node_state, node_context)`. | Record node entry.
| `sequential_executor.py` | After successful handler & `state.complete_node(node_id)` invoke `observer.on_node_success(node_state, output, node_context)`. | Store output.
| `sequential_executor.py` | In the `except` block, after building `error_info` and before `state = self._fail_node_and_workflow(...)`, call `observer.on_node_failure(node_state, error_info, node_context, stage="resolution" if resolver_failed else "execution")`. | Persist failures with stage distinction.
| `sequential_executor.py` | After the loop, before returning the `ExecutionResult`, call `observer.on_workflow_finish(result)`. | Final snapshot.
| `sequential_executor.py` | Wrap each observer call in `try: … except Exception as e: logger.warning("PersistenceObserver error: %s", e)` to avoid coupling core execution to persistence failures. | Isolation of concerns.
| `execution/state.py` | No changes required – the state objects are already immutable and suitable for persistence. |

---

## 10. Acceptance Criteria
1. **Observer receives five calls** (`workflow_start`, `node_start`, `node_success`/`node_failure`, `workflow_finish`) for every successful workflow run.
2. **All snapshot objects are immutable** – attempts to modify them raise an exception.
3. **run_id** is constant across the whole workflow; each node receives a **distinct `task_run_id`** via `ExecutionContext`.
4. **Timestamps** (`created_at`, `started_at`, `finished_at`) are UTC‑aware and validated.
5. **Failure before `start_node`** (e.g., InputResolver exception) results in a `node_failure` event where the node status is still `PENDING` and the workflow ends with `FAILED`.
6. **Persistence errors do not abort the workflow** – they are logged (or routed to a custom logger handler) and ignored by the executor.
7. **Service Layer can monitor persistence failures** by inspecting the `observer_errors` field of `ExecutionResult` (future API) or by attaching a logger handler.
8. **No modifications to existing business logic** – the executor’s return values (`ExecutionResult`) remain unchanged for now.

---

**Document location:** `C:\projects\backup\1511\AI-ISO27001\TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md`

---

*End of design document.*