# TASK 6.4.1-R2 Audit — Task Identity, Input Boundary & Registration Audit

Status: Research only. No production code or tests modified.

---

## 1. Task Identity — `task_run_id` Semantics

### 1.1 All uses of `ExecutionContext.task_run_id`

| File | Line | Usage |
|------|------|-------|
| `src/iso_assistant/automation/contracts.py` | 35 | Field declaration: `task_run_id: uuid.UUID = Field(..., description="Identifier for this task execution")` |
| `src/iso_assistant/automation/contracts.py` | 44 | Included in `ensure_uuid` before-validator field list |
| `src/iso_assistant/automation/execution/state.py` | 191 | `build_context()` parameter: `task_run_id: uuid.UUID | None = None` |
| `src/iso_assistant/automation/execution/state.py` | 205 | `effective_task_run_id = task_run_id if task_run_id is not None else uuid.uuid4()` |
| `src/iso_assistant/automation/execution/state.py` | 209, 216 | Passed into constructed `ExecutionContext` |
| `src/iso_assistant/automation/execution/sequential_executor.py` | 110 | `task_run_id=context.task_run_id` passed to `build_context()` |
| `tests/unit/automation/execution/test_sequential_executor.py` | 125 | `_make_context()` generates one `task_run_id=uuid.uuid4()` per call |
| `tests/unit/automation/execution/test_state.py` | 708 | Asserts `ctx.task_run_id is not None` (no uniqueness assertion across nodes) |

No logging, tracing, metrics, or result-storage code reads `task_run_id` anywhere in `src/`. It exists only as a field transported into `ExecutionContext` and handed to handlers.

### 1.2 All calls to `WorkflowExecutionState.build_context()`

Single call site: `src/iso_assistant/automation/execution/sequential_executor.py:105-111`.

```python
node_context = state.build_context(
    run_id=state.run_id,
    project_id=context.project_id,
    actor_user_id=context.actor_user_id,
    correlation_id=context.correlation_id,
    task_run_id=context.task_run_id,   # R1 addition
)
```

### 1.3 Identifier semantics — before vs after R1

**Before R1:** `build_context()` generated `uuid.uuid4()` for every node unconditionally. Each node in a multi-node workflow received a distinct `task_run_id`, unrelated to the workflow-level `context.task_run_id`.

**After R1:** The executor forwards `context.task_run_id` to every node. All nodes in a workflow share the same `task_run_id` value.

### 1.4 Answers to the four questions

**Q1: Should each node have a unique `task_run_id`?**

No — not based on the current contract. The `ExecutionContext` docstring (`contracts.py:28-31`) describes it as "Minimal context passed to a task handler" containing "only identifiers." The field description on `task_run_id` (`contracts.py:35`) is "Identifier for this task execution." Ambiguity: "task execution" could mean (a) the execution of a single node, or (b) the execution of a task-type within a workflow run.

The existing multi-node test `test_multi_node_workflow_succeeds` (`tests/unit/automation/execution/test_sequential_executor.py:182`) creates one `ExecutionContext` via `_make_context()` (which generates one `task_run_id`) and passes it to the executor for a two-node plan. Under R1 both nodes receive the same `task_run_id`. The test does not assert anything about `task_run_id` values, so it passes under either semantics.

The R1 change makes `task_run_id` identical to `run_id` for all nodes in a workflow — effectively collapsing task-level identity into run-level identity. That makes `task_run_id` redundant for distinguishing individual node executions.

**Q2: Should `run_id` remain common for all nodes of one workflow?**

Yes. `run_id` is set once in `WorkflowExecutionState.from_plan()` (`state.py:166-176`) from `context.run_id` and is never changed per node. `state.run_id` is passed to every `build_context()` call (`sequential_executor.py:106`). This is correct and should not change.

**Q3: What behaviour aligns with existing contracts and architecture?**

The contract description ("Identifier for this task execution") most naturally maps to a *per-node* execution identifier, since each node invocation is a distinct task execution within a workflow run. Sharing one `task_run_id` across all nodes (post-R1) erases the ability to correlate logs/results/traces to a specific node execution.

However, changing to per-node `task_run_id` would be a behavioural change from R1. The audit's role is to surface the tension, not to decide unilaterally. Two internally consistent options exist:

- **Option A (per-node identity):** `build_context()` generates `uuid.uuid4()` per node when `task_run_id` is not explicitly provided (pre-R1 behaviour). `run_id` stays common. This restores distinct identity per node execution.
- **Option B (run-level identity):** Keep R1 behaviour — all nodes share `context.task_run_id`. Then `task_run_id` is effectively an alias for `run_id` within a workflow, and its separate existence is redundant.

Given the field name `task_run_id` (not `run_id`), **Option A** better matches the contract's intent. The executor should not override the caller's intent to distinguish node executions.

**Q4: What tests are needed for multi-node workflow?**

For a multi-node workflow (e.g., extract → analyze), tests should assert:

1. All nodes share the same `run_id` (workflow-level identity).
2. Each node receives a distinct `task_run_id` (per-node execution identity) — under Option A.
3. The `task_run_id` received by each handler differs from its siblings and from `run_id`.
4. `correlation_id` and `actor_user_id` flow through unchanged to all nodes.
5. The capturing handler in the integration test records the `task_run_id` it receives per node and asserts uniqueness.

---

## 2. Document Size Limit

### 2.1 Existing mechanisms

| Mechanism | File:Line | What it checks | When |
|-----------|-----------|---------------|------|
| `settings.max_file_size_bytes` | `src/iso_assistant/config.py:45-48` | Default 25 MiB (`25 * 1024 * 1024`) | Config load |
| `FileValidator.validate_file()` | `src/iso_assistant/security/file_validator.py:99` | `file_size > settings.max_file_size_bytes` (line 122) | After `content: bytes` already in memory |
| `DocumentService.ingest_document()` | `src/iso_assistant/services/document_service.py:125` | Calls `FileValidator.validate_file(filename, content)` | Content already in memory as `bytes` |
| `ui/evidence.py` | `ui/evidence.py:423` | `uploaded.size > settings.max_file_size_bytes` | Before `uploaded.getvalue()` in UI |

### 2.2 Handler exposure

`extract_document_handler` (`document_extraction.py:75-122`) has **no size check whatsoever**. It:

1. Receives `content_b64` as a string (already potentially multi-MB in memory).
2. Calls `base64.b64decode(content_b64, validate=True)` at line 98 — fully decodes into memory before any size check could occur.
3. Passes decoded bytes to `ExtractorFactory.get_extractor()` + `extractor.extract()`.

The handler can be invoked directly through `SequentialWorkflowExecutor` without ever touching `DocumentService.ingest_document()` or `FileValidator`. There is no ingestion-layer guard between a workflow definition and the handler.

### 2.3 Answers to the four questions

**Q1: Is the handler protected from an oversized Base64 payload?**

No. The handler decodes arbitrary-length base64 into memory with no preceding size guard. A malicious or accidental workflow definition can embed a multi-gigabyte base64 string in a `LiteralInput` value, causing OOM before any extractor runs.

**Q2: Can the existing `settings.max_file_size_bytes` be reused without a new limit?**

Yes. The same setting (`config.py:45`) is already the single source of truth for upload size across `FileValidator`, `DocumentService`, and the UI. Reusing it avoids introducing a divergent second limit.

**Q3: Where should size be checked — before or after Base64 decode, or both?**

- **Before decode:** Check the base64 string length as a cheap pre-filter. Base64 expands ~33%, so `len(content_b64) * 3 / 4` approximates the decoded byte count. This rejects obviously oversized payloads before allocating decoded memory.
- **After decode:** Check `len(content_bytes)` against `settings.max_file_size_bytes` exactly, matching `FileValidator`'s semantics on raw bytes.
- **Both** is the defense-in-depth approach: pre-filter on the encoded string, exact check on decoded bytes.

**Q4: How to avoid duplication and drift between ingestion and automation?**

Extract a shared helper (e.g., `iso_assistant/security/file_validator.py` or a new `iso_assistant/security/size_limit.py`) that validates `len(content_bytes)` against `settings.max_file_size_bytes`. Call it from:

1. `extract_document_handler` after base64 decode (before extractor).
2. `FileValidator.validate_file` (already does this at line 122 — could delegate to the helper).

This keeps one limit value, one error message format, and one check location.

### 2.4 Risks if left unchanged

- **Denial of service via memory exhaustion:** A workflow with a huge base64 payload in `LiteralInput` decodes fully in `extract_document_handler` before any size guard.
- **Inconsistent limits:** Ingestion enforces 25 MiB; automation enforces none. A document rejected by `DocumentService.ingest_document()` can be smuggled through the automation engine by embedding its base64 in a workflow definition.
- **No audit trail:** Oversized payloads reaching the handler leave no structured rejection record (no `ValidationResult`).

### 2.5 Recommended minimal solution

1. Add a shared size-check function in `src/iso_assistant/security/file_validator.py` (or reuse the existing inline check at line 122) that raises `DocumentValidationError` when `len(content) > settings.max_file_size_bytes`.
2. In `extract_document_handler`, after base64 decode (line 98) and before `ExtractorFactory.get_extractor()` (line 103), check `len(content_bytes)` against `settings.max_file_size_bytes`.
3. Optionally add a pre-decode check on `len(input_model.content_b64)` to avoid allocating decoded memory for obviously oversized payloads.

No new numeric limit — reuse `settings.max_file_size_bytes`.

### 2.6 Tests to add

1. Handler rejects base64 whose decoded size exceeds `settings.max_file_size_bytes` (monkeypatch setting to a small value, encode oversized bytes, assert `ValueError`).
2. Handler accepts base64 whose decoded size is at or below the limit.
3. Handler rejects base64 string whose *encoded* length alone would imply a decoded size over the limit (pre-decode guard, if implemented).
4. Verify `DocumentValidationError` / `ValueError` message mentions size limit.

---

## 3. Registration of ISO 27001 Task Handlers

### 3.1 Where `TaskRegistry` is created

`TaskRegistry` (`src/iso_assistant/automation/registry/task_registry.py:14`) is an in-memory, per-instance registry. Every caller creates its own `TaskRegistry()`:

| File | Line | Context |
|------|------|---------|
| `tests/integration/automation/tasks/test_document_extraction_workflow.py` | 89, 205, 215, 224 | `registry = TaskRegistry(); registry.register(DOCUMENT_EXTRACTION_METADATA)` |
| `tests/unit/automation/tasks/test_document_extraction_handler.py` | — | Uses `DOCUMENT_EXTRACTION_METADATA` directly (no registry) |
| `tests/unit/automation/execution/test_sequential_executor.py` | 132 | `registry = TaskRegistry()` with ad-hoc metadata |
| `tests/unit/automation/workflow/test_compiler.py` | — | `registry = TaskRegistry()` with ad-hoc metadata |

No application-level `TaskRegistry` singleton exists in `src/`.

### 3.2 Bootstrap / registration mechanism

None exists for task handlers. The only bootstrap in the codebase is `BootstrapService.bootstrap_admin()` (`src/iso_assistant/security/bootstrap.py:64`) for the initial administrator user — unrelated to tasks.

The CLI entry point (`pyproject.toml:42` → `iso_assistant.cli:main`) handles admin commands only. There is no FastAPI app, no `__main__.py`, no app factory, and no service startup hook where task handlers could be registered.

### 3.3 Answers to the four questions

**Q1: Is `DOCUMENT_EXTRACTION_METADATA` available to the real application or only tests?**

Only tests. It is defined in `document_extraction.py:125` and re-exported via `tasks/iso27001/__init__.py:3-8`, but no code in `src/` (outside the task module itself) imports or registers it. Every `registry.register(DOCUMENT_EXTRACTION_METADATA)` call is inside test files.

**Q2: Where should ISO 27001 task registration occur?**

There is no application bootstrap lifecycle in `src/` to hook into. Registration currently happens ad-hoc in each test that builds a `TaskRegistry`. Until an app entry point exists (FastAPI app, service startup, or DI container), registration cannot be centralized.

**Q3: Is a separate registry bootstrap needed, or does the existing mechanism suffice?**

The existing `TaskRegistry.register()` mechanism suffices for programmatic registration. What is missing is an *invocation point* — code that calls `registry.register(DOCUMENT_EXTRACTION_METADATA)` during application startup. No such point exists yet.

**Q4: How to avoid circular imports?**

`document_extraction.py` imports from `contracts`, `extractors.base`, and `extractors.factory` — no cycle. A future bootstrap module that imports `document_extraction` and creates a `TaskRegistry` would import from `automation.registry`, which imports from `automation.contracts` — no cycle as long as the bootstrap module lives outside `automation/` (e.g., in `iso_assistant/` or a new `iso_assistant/bootstrap/` module).

### 3.4 Risks if left unchanged

- `DOCUMENT_EXTRACTION_METADATA` is invisible to any non-test consumer. The handler exists but cannot be discovered or used by the application.
- Each test creates its own `TaskRegistry` and registers the metadata independently — duplication, risk of inconsistent registration across tests.
- No path for PHASE 6.4 multi-node ISO 27001 workflows to discover the handler at runtime.

### 3.5 Recommended approach

Do **not** add registration yet (per task constraint: "Не добавлять регистрацию, пока не будет понятно, как устроен текущий жизненный цикл приложения"). Instead:

1. Document that `DOCUMENT_EXTRACTION_METADATA` must be registered by the caller before use (already evident from test patterns).
2. When an application bootstrap/startup hook is created (FastAPI lifespan, service init, or CLI command), add `registry.register(DOCUMENT_EXTRACTION_METADATA)` there, importing from `iso_assistant.automation.tasks.iso27001`.
3. Keep registration in tests as-is until then.

---

## 4. Recommended Fixes & Test Plan

### 4.1 Fix 1 — `task_run_id` semantics (state.py / sequential_executor.py)

**Decision needed before implementation:** per-node (Option A) vs run-level (Option B) identity. The audit recommends Option A (per-node `task_run_id`, `run_id` common) because it matches the contract field description "Identifier for this task execution."

If Option A is chosen:
- Revert `sequential_executor.py:110` to not pass `task_run_id=context.task_run_id` (let `build_context()` generate per-node UUIDs).
- Or keep the parameter but have the executor generate a fresh UUID per node rather than forwarding the context's.

### 4.2 Fix 2 — Document size limit (document_extraction.py + file_validator.py)

- Add size check in `extract_document_handler` after base64 decode, using `settings.max_file_size_bytes`.
- Reuse `FileValidator` logic or extract a shared helper.
- No new numeric constant.

### 4.3 Fix 3 — Registration

Deferred until an application bootstrap lifecycle exists. No code change now.

### 4.4 Test plan

| Area | Test | File |
|------|------|------|
| Task identity | Multi-node workflow: all nodes share `run_id` | `tests/unit/automation/execution/test_sequential_executor.py` |
| Task identity | Multi-node workflow: each node gets distinct `task_run_id` (per-node) | `tests/unit/automation/execution/test_sequential_executor.py` |
| Task identity | Integration: capturing handler records per-node `task_run_id`, asserts uniqueness | `tests/integration/automation/tasks/test_document_extraction_workflow.py` |
| Size limit | Handler rejects base64 decoding to > `max_file_size_bytes` | `tests/unit/automation/tasks/test_document_extraction_handler.py` |
| Size limit | Handler accepts base64 decoding to ≤ `max_file_size_bytes` | `tests/unit/automation/tasks/test_document_extraction_handler.py` |
| Size limit | Pre-decode guard rejects oversized encoded string | `tests/unit/automation/tasks/test_document_extraction_handler.py` |

---

## Appendix: Full Source of Analyzed Files

### `src/iso_assistant/automation/contracts.py` (lines 27-59 — ExecutionContext)

See full file above. `task_run_id` at line 35 with description "Identifier for this task execution." Included in `ensure_uuid` validator (lines 42-57).

### `src/iso_assistant/automation/execution/state.py` (lines 185-219 — build_context)

```python
    @staticmethod
    def build_context(
        run_id: uuid.UUID,
        project_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        correlation_id: uuid.UUID | None = None,
        task_run_id: uuid.UUID | None = None,
    ) -> ExecutionContext:
        """..."""
        effective_task_run_id = task_run_id if task_run_id is not None else uuid.uuid4()
        if correlation_id is not None:
            return ExecutionContext(
                run_id=run_id,
                task_run_id=effective_task_run_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                correlation_id=correlation_id,
            )
        return ExecutionContext(  # type: ignore[call-arg]
            run_id=run_id,
            task_run_id=effective_task_run_id,
            project_id=project_id,
            actor_user_id=actor_user_id,
        )
```

### `src/iso_assistant/automation/execution/sequential_executor.py` (lines 105-111)

```python
                node_context = state.build_context(
                    run_id=state.run_id,
                    project_id=context.project_id,
                    actor_user_id=context.actor_user_id,
                    correlation_id=context.correlation_id,
                    task_run_id=context.task_run_id,
                )
```

### `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` (full, 139 lines)

See file above. Handler at lines 75-122 decodes base64 at line 98 with no size guard. `DOCUMENT_EXTRACTION_METADATA` at lines 125-139.

### `src/iso_assistant/security/file_validator.py` (lines 99-132 — size check)

```python
        file_size = len(content)
        ...
        # 2. Size check: Exceeds threshold
        if file_size > settings.max_file_size_bytes:
            max_mb = settings.max_file_size_bytes / (1024 * 1024)
            return ValidationResult(
                ...
                error_message=f"File exceeds maximum allowed upload size ({max_mb:.1f} MB).",
            )
```

### `src/iso_assistant/config.py` (lines 45-48)

```python
    max_file_size_bytes: int = Field(
        default=25 * 1024 * 1024,  # 25 MB
        description="Maximum allowed upload file size in bytes",
    )
```

### `src/iso_assistant/automation/tasks/iso27001/__init__.py`

```python
from .document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
__all__ = [
    "DOCUMENT_EXTRACTION_METADATA",
    "DocumentExtractionInput",
    "DocumentExtractionOutput",
    "extract_document_handler",
]
```

### `src/iso_assistant/automation/registry/task_registry.py` (full, 104 lines)

In-memory registry, per-instance. `register()` at line 27, `get()` at line 44. No singleton, no bootstrap.
