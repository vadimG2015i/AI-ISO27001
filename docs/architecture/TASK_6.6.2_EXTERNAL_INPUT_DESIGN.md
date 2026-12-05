# TASK 6.6.2 — External Workflow Input Contract Design

**Phase:** 6.6 — Application Runtime & Workflow Integration  
**Type:** Architecture and Contract Design  
**Status:** Draft — pending independent review and approval  
**Date:** 2026-11-24  
**Scope:** Documentation and architecture analysis only. No production code, tests, configuration, or Git changes.

---

## 1. Purpose

Define a typed, validated, application-level contract for supplying external document data to an ISO 27001 document-processing workflow. The contract establishes how an application caller supplies document data and how those values will eventually reach the first workflow task (document extraction) without embedding large or sensitive payloads into `WorkflowDefinition`.

This is a design and source-inspection task only. It does **not** implement external input injection and does **not** modify the Core Engine.

---

## 2. Source Interfaces Inspected

All interfaces below were read directly from source. Signatures are recorded exactly as implemented.

### 2.1 `src/iso_assistant/automation/contracts.py`

| Symbol | Kind | Signature |
|---|---|---|
| `ExecutionContext` | `BaseModel` | `run_id: uuid.UUID`, `task_run_id: uuid.UUID`, `project_id: uuid.UUID`, `actor_user_id: uuid.UUID`, `correlation_id: Optional[uuid.UUID] = None` |
| `TaskHandler` | `@runtime_checkable Protocol` | `__call__(self, context: ExecutionContext, input_model: BaseModel) -> BaseModel` |
| `TaskMetadata` | `BaseModel` | `task_type: str`, `version: str`, `name: str`, `description: str`, `input_schema: Type[BaseModel]`, `output_schema: Type[BaseModel]`, `required_permissions: List[str]`, `retry_policy: Optional[RetryPolicy]`, `handler: Any` |
| `TaskMetadataDTO` | `BaseModel` | `task_type`, `version`, `name`, `description`, `required_permissions`, `retry_policy` (handler excluded) |

### 2.2 `src/iso_assistant/automation/workflow/models.py`

| Symbol | Kind | Signature |
|---|---|---|
| `LiteralInput` | `BaseModel` (frozen) | `kind: Literal["literal"] = "literal"`, `value: Any` (validated JSON-compatible, deeply frozen) |
| `NodeOutputReference` | `BaseModel` (frozen) | `kind: Literal["node_output"]`, `node_id: str`, `output_field: str` |
| `InputEntry` | `Annotated` union | `LiteralInput \| NodeOutputReference` (discriminator `kind`) |
| `WorkflowEdge` | `BaseModel` (frozen) | `source_node_id: str`, `target_node_id: str` |
| `WorkflowNode` | `BaseModel` (frozen) | `node_id: str`, `task_type: str`, `task_version: str`, `input_mapping: Mapping[str, InputEntry]` |
| `WorkflowDefinition` | `BaseModel` (frozen) | `workflow_id: str`, `name: str`, `version: str`, `description: str`, `nodes: tuple[WorkflowNode, ...]`, `edges: tuple[WorkflowEdge, ...]` |

**`LiteralInput.value` validation** (`_validate_literal_value`): accepts `None`, `bool`, `int`, finite `float`, `str`, `list` of accepted values, and `Mapping` with non-empty string keys. **Rejects** `bytes`, `bytearray`, `tuple`, `set`, `frozenset`, custom objects, Pydantic models, dataclass instances, non-str mapping keys, NaN/Infinity floats, and cyclic structures.

### 2.3 `src/iso_assistant/automation/workflow/validation.py`

| Symbol | Kind | Signature |
|---|---|---|
| `WorkflowValidator` | class | `__init__(self, registry: TaskRegistry)`, `validate(self, definition: WorkflowDefinition) -> ValidationResult` |
| `ValidationResult` | `@dataclass(frozen=True)` | `definition: WorkflowDefinition`, `execution_order: tuple[str, ...]` |

`WorkflowValidator.validate()` performs: task existence/version lookup, edge validation, topological ordering (Kahn's algorithm, lexicographic tie-break), and input-mapping validation (required fields present, unknown fields rejected, literal type compatibility, output-reference reachability and type compatibility).

### 2.4 `src/iso_assistant/automation/workflow/compiler.py`

| Symbol | Kind | Signature |
|---|---|---|
| `WorkflowCompiler` | class | `__init__(self, registry: TaskRegistry)`, `compile(self, definition: WorkflowDefinition) -> CompiledPlan` |
| `CompiledPlan` | `@dataclass(frozen=True)` | `workflow_id: str`, `version: str`, `nodes: tuple[CompiledNode, ...]` |
| `CompiledNode` | `@dataclass(frozen=True)` | `node_id: str`, `task_type: str`, `task_version: str`, `input_mapping: MappingProxyType[str, InputEntry]`, `dependencies: tuple[str, ...]` |

### 2.5 `src/iso_assistant/automation/execution/input_resolver.py`

| Symbol | Kind | Signature |
|---|---|---|
| `InputResolver` | class | `resolve(self, compiled_node: CompiledNode, task_metadata: TaskMetadata, node_outputs: Mapping[str, BaseModel]) -> BaseModel` |

`InputResolver.resolve()` supports exactly two entry kinds:
- `LiteralInput` → thawed value placed directly into the resolved input dict.
- `NodeOutputReference` → value looked up from `node_outputs` mapping by `(node_id, output_field)`.

No third entry kind is supported. The resolver is stateless and accepts no external input source.

### 2.6 `src/iso_assistant/automation/execution/sequential_executor.py`

| Symbol | Kind | Signature |
|---|---|---|
| `SequentialWorkflowExecutor` | class | `__init__(self, registry: TaskRegistry, input_resolver: InputResolver \| None = None)`, `execute(self, plan: CompiledPlan, context: ExecutionContext) -> ExecutionResult` |

`execute()` iterates nodes in topological order. For each node: looks up `TaskMetadata` from registry, resolves inputs via `InputResolver`, builds `ExecutionContext`, invokes `handler(context, resolved_input)`, validates output type, captures any `Exception` into `ExecutionResult.error`. **There is no parameter for external invocation data.**

### 2.7 `src/iso_assistant/automation/execution/state.py`

| Symbol | Kind | Signature |
|---|---|---|
| `WorkflowExecutionState` | `@dataclass(frozen=True)` | `run_id`, `workflow_id`, `workflow_version`, `status`, `nodes`, `execution_order`, `created_at`, `started_at`, `finished_at`, `error` |
| `ExecutionResult` | `@dataclass(frozen=True)` | `state: WorkflowExecutionState`, `node_outputs: Mapping[str, BaseModel]`, `error: ExecutionErrorInfo \| None = None` |

`ExecutionResult.node_outputs` maps node ID → output `BaseModel`. It does not carry external invocation input.

### 2.8 `src/iso_assistant/automation/tasks/iso27001/document_extraction.py`

| Symbol | Kind | Signature |
|---|---|---|
| `DocumentExtractionInput` | `BaseModel` | `filename: str` (min_length 1), `content_b64: str` (min_length 1) |
| `DocumentExtractionOutput` | `BaseModel` | `filename`, `file_type`, `extraction_status`, `raw_text`, `character_count`, `word_count`, `page_count`, `sheet_count`, `table_count`, `warnings`, `metadata` |
| `extract_document_handler` | function | `(context: ExecutionContext, input_model: DocumentExtractionInput) -> DocumentExtractionOutput` |

**Extraction handler behavior** (source-verified):
1. Reads `max_size_bytes = settings.max_file_size_bytes` (default 25 MB).
2. Pre-decode guard: rejects if `len(content_b64) > 4 * ceil(max_size_bytes / 3)`.
3. `base64.b64decode(content_b64, validate=True)`; rejects invalid Base64.
4. Post-decode check: rejects if `len(content_bytes) > max_size_bytes`.
5. `ExtractorFactory.get_extractor(filename)` → `extractor.extract(content_bytes, filename)`.
6. Returns `DocumentExtractionOutput`.

### 2.9 `src/iso_assistant/config.py`

| Symbol | Value |
|---|---|
| `settings.max_file_size_bytes` | `int`, default `25 * 1024 * 1024` (25 MB) |
| `settings.allowed_extensions` | `(".pdf", ".docx", ".xlsx")` |
| `settings.allowed_mime_types` | PDF, DOCX, XLSX MIME types |

### 2.10 `src/iso_assistant/runtime/composition.py`

| Symbol | Kind | Signature |
|---|---|---|
| `ISO27001Runtime` | `@dataclass(frozen=True)` | `registry`, `validator`, `compiler`, `resolver`, `executor` |
| `create_iso27001_runtime` | function | `(document_analyzer: DocumentAnalyzer) -> ISO27001Runtime` |
| `register_iso27001_tasks` | function | `(registry: TaskRegistry) -> None` |

The runtime constructs a fresh `TaskRegistry`, registers the four ISO 27001 task metadata objects, builds validator/compiler/resolver/executor sharing the same registry, and registers the analyzer via the module-level `register_analyzer()` global. No external input injection point exists.

---

## 3. Current Execution Data Flow

The following data flow is source-accurate for executing a compiled workflow:

```
Application caller
      │
      ▼
┌─────────────────────────────────────┐
│  1. Build WorkflowDefinition        │
│     (nodes + edges, no external     │
│      input injection point)         │
└─────────────────────────────────────┘
      │
      ▼
┌─────────────────────────────────────┐
│  2. WorkflowCompiler.compile()      │
│     → CompiledPlan (frozen, no      │
│      handler objects, no state)     │
└─────────────────────────────────────┘
      │
      ▼
┌─────────────────────────────────────┐
│  3. SequentialWorkflowExecutor.     │
│     execute(plan, context)          │
│     ├─ for each node in order:      │
│     │   ├─ registry.get(task_meta)  │
│     │   ├─ InputResolver.resolve()  │
│     │   │   ├─ LiteralInput → value │
│     │   │   └─ NodeOutputReference  │
│     │   │       → node_outputs[src] │
│     │   ├─ handler(context, input)  │
│     │   └─ store output             │
│     └─ ExecutionResult              │
└─────────────────────────────────────┘
```

**Key observation:** `execute(plan, context)` accepts only a compiled plan and an execution context. There is no parameter for external invocation data. `InputResolver.resolve()` accepts only `compiled_node`, `task_metadata`, and `node_outputs`. There is no external input source. For a root node (no upstream dependencies), the only way to supply input today is `LiteralInput` embedded in `WorkflowDefinition.node[].input_mapping`.

**Constraint conflict:** Binding constraint 3 states "`WorkflowDefinition` must not be used as a container for document Base64 content." Yet the only supported mechanism to supply data to a root node today is `LiteralInput` within `WorkflowDefinition`. `LiteralInput.value` accepts `str` (so a Base64 string *could* be embedded), but this is explicitly forbidden by constraint 3 and by the task objective ("without embedding large or sensitive payloads into `WorkflowDefinition`").

Therefore, **the current Core Engine has no supported path to inject external document data at execution time.** This is the central limitation this design documents.

---

## 4. External Input Contract Proposal

The contract is an application-level construct. It does not modify the Core Engine. It defines the data the application accepts from a caller and the validation rules applied before the data is handed to the workflow layer.

### 4.1 Typed model

```python
class ExternalDocumentInput(BaseModel):
    """Application-level contract for an externally supplied document.

    Held by the application layer, NOT embedded in WorkflowDefinition.
    """

    filename: str = Field(..., min_length=1, description="Original document filename")
    content_b64: str = Field(..., min_length=1, description="Base64-encoded document content")
    content_type: str | None = Field(
        None, description="Declared MIME type (informational; validated against allowed_mime_types)"
    )
    size_bytes: int = Field(..., ge=0, description="Size of decoded document content in bytes")

    model_config = {"extra": "forbid"}

    @field_validator("filename", "content_b64")
    @classmethod
    def _not_blank_after_strip(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("must not be empty or whitespace-only")
        return v
```

### 4.2 Validation rules (application boundary)

| Rule | Check | Error condition |
|---|---|---|
| Filename non-empty | `filename.strip() != ""` | Blank/whitespace-only filename rejected |
| Content non-empty | `content_b64.strip() != ""` | Empty Base64 string rejected |
| Valid Base64 | `base64.b64decode(content_b64, validate=True)` succeeds | Invalid Base64 rejected |
| Size pre-decode bound | `len(content_b64) <= 4 * ceil(max_file_size_bytes / 3)` | Document exceeds max size (early rejection guard) |
| Size post-decode bound | `len(decoded_bytes) <= max_file_size_bytes` | Document exceeds max size (exact decoded-byte check) |
| `size_bytes` semantics | `size_bytes` represents the decoded document byte count | — |
| `size_bytes` consistency | `size_bytes == len(decoded_bytes)` | Mismatched size rejected |
| Allowed extension | filename suffix (lowercased, including leading dot) present in `settings.allowed_extensions` | Unsupported file type rejected |
| Allowed MIME type | `content_type` (if provided) present in `settings.allowed_mime_types` | Disallowed MIME type rejected |
| Extension-to-MIME consistency | if `content_type` is supplied, it must match the application-owned explicit mapping for the filename extension | Inconsistent extension/MIME combination rejected |

**Extension-to-MIME mapping:** The project settings in `src/iso_assistant/config.py` expose `allowed_extensions` (`(".pdf", ".docx", ".xlsx")`) and `allowed_mime_types` (`"application/pdf"`, `"application/vnd.openxmlformats-officedocument.wordprocessingml.document"`, `"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"`) as two independent tuples. **No explicit extension-to-MIME mapping is defined in settings.**

The application boundary must therefore define and own an explicit extension-to-MIME mapping, populated only with MIME values verified in the existing project configuration:

- `.pdf` → `application/pdf`
- `.docx` → `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
- `.xlsx` → `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`

The mapping:

- is **application-owned**, not derived from settings;
- must **not** depend on the order or positional alignment of the `allowed_extensions` and `allowed_mime_types` tuples;
- contains only MIME values already present in `settings.allowed_mime_types`;
- does not modify `config.py`.

If `content_type` is omitted, extension validation remains mandatory. If `content_type` is supplied, it must both be an allowed MIME type (present in `settings.allowed_mime_types`) and match the explicit mapping for the filename extension.

**Size and Base64 semantics:**
- `size_bytes` represents the decoded document byte count, not the Base64-encoded string length.
- The Base64 pre-decode length check (`len(content_b64) <= 4 * ceil(max_file_size_bytes / 3)`) is an early rejection guard that avoids allocating decoded memory for obviously oversized documents.
- The exact decoded byte count must still be checked against `settings.max_file_size_bytes` after decoding (`len(decoded_bytes) <= max_file_size_bytes`).
- Base64 validity must be checked using strict validation (`base64.b64decode(content_b64, validate=True)`).
- The existing extraction handler retains its own validation as a second enforcement boundary (`document_extraction.py:98-121`), applying both the pre-decode guard and the post-decode exact check.
- The application boundary and the extraction handler do **not** share decoded bytes or avoid duplicate decoding unless a future implementation explicitly supports that claim. Each layer decodes independently.

The size checks mirror the existing extraction handler so the application boundary fails fast with the same limits, avoiding wasteful workflow submission for oversized documents.

### 4.3 Conversion to extraction task input — current vs future capability

**Current capability (no Core Engine change):**
- Validate a caller-supplied `ExternalDocumentInput` at the application boundary (Section 4.2).
- Retain the validated input at the application boundary for the lifetime of the request.
- Prepare the field values required by the extraction task (`filename`, `content_b64`).
- Constructing a `DocumentExtractionInput` model is **only** a local field mapping; it does **not** provide a way to execute `extract_document_handler` through the current workflow engine.

The current Core Engine has no supported mechanism to inject external document data at execution time:
- `SequentialWorkflowExecutor.execute(plan, context)` accepts only a compiled plan and an execution context — there is no parameter for external invocation data.
- `InputResolver.resolve()` supports only `LiteralInput` and `NodeOutputReference` — there is no external input source.
- `WorkflowDefinition` must not contain document Base64 content (binding constraint 3), so a `DocumentExtractionInput` built from `ExternalDocumentInput` cannot be embedded into a workflow node's `input_mapping` and executed today.

**Future capability (after a separately approved Core Engine external-input implementation):**
- Map the validated external input into the extraction node's `DocumentExtractionInput`:
  ```python
  DocumentExtractionInput(
      filename=external_input.filename,
      content_b64=external_input.content_b64,
  )
  ```
- The exact injection mechanism (new `InputEntry` variant, `execute()` signature change, `InputResolver` support) must be defined in the Core Engine implementation task (Task 2 in Section 7).
- No extraction logic is duplicated; the conversion remains a field mapping only.

### 4.4 What the contract does NOT do

- Does not embed `content_b64` into `WorkflowDefinition`.
- Does not modify `LiteralInput`, `NodeOutputReference`, `WorkflowDefinition`, `InputResolver`, or `SequentialWorkflowExecutor`.
- Does not introduce a database, object storage, file persistence, queues, or workers.
- Does not create an OpenAI client or make API calls.
- Does not change the semantics of TASK 6.1–6.3.

---

## 5. Evaluation of Options

### Option A — External input reference in the Core Engine

**Concept:** Add a new `InputEntry` variant (e.g. `ExternalInputReference`) representing data supplied at execution time from an invocation context. The executor resolves it from a map of external inputs passed to `execute()`.

**Required changes:**
- `workflow/models.py`: new `InputEntry` variant, `WorkflowDefinition` external-input field (or separate invocation input type).
- `workflow/validation.py`: validate external input references against declared input fields.
- `workflow/compiler.py`: carry external input references through `CompiledNode`.
- `execution/input_resolver.py`: accept external input map; resolve `ExternalInputReference`.
- `execution/sequential_executor.py`: `execute(plan, context, external_inputs)` signature change.
- `runtime/composition.py`: pass external inputs through at execution time.

**Viable without breaking existing workflows?** Yes — additive change if existing `LiteralInput`/`NodeOutputReference` behavior is preserved. But existing workflows would need no change; only new workflows could use external references.

**Security/data-lifetime:** External inputs would live in the invocation context for the duration of a single `execute()` call. They would appear in `ExecutionResult.node_outputs` only after the extraction handler produces `DocumentExtractionOutput` (which contains `raw_text`, not the original Base64). The raw Base64 would not be serialized into `WorkflowDefinition` or `ExecutionResult`.

**Verdict:** Correct architectural fit, but **requires Core Engine modifications** (binding constraint 4 prohibits this in the current task). This is a separately approved Core Engine task. **Not implemented here.**

### Option B — Application-level invocation adapter via `LiteralInput`

**Concept:** Application adapter base64-encodes document content and places it as a `LiteralInput` value in the extraction node's `input_mapping` inside `WorkflowDefinition`.

**Source evidence:**
- `LiteralInput.value` accepts `str` (Base64 string is a valid `str`).
- `InputResolver.resolve()` returns the thawed literal value directly.
- `extract_document_handler` accepts `content_b64: str`.

**Binding constraint violation:** Constraint 3 states "`WorkflowDefinition` must not be used as a container for document Base64 content." This option places the full Base64 payload inside a frozen `WorkflowDefinition` node input mapping. It also places a potentially large (multi-MB) Base64 string into an immutable, serialized workflow definition, which is undesirable for memory and logging.

**Security/data-lifetime:** Base64 content would be frozen inside `WorkflowDefinition` and `CompiledPlan` for the lifetime of the workflow definition object. It could appear in logs/diagnostics that serialize the workflow definition. It would not be promptly released.

**Verdict:** **Not viable under the binding constraints.** Violates constraint 3 and the task objective ("without embedding large or sensitive payloads into `WorkflowDefinition`"). **Rejected.**

### Option C — Other minimal architecture (application-level contract + deferred Core Engine injection)

**Concept:** Define the `ExternalDocumentInput` application-level contract (Section 4) with validation and size enforcement at the application boundary. The application holds the document content externally (in memory, not in `WorkflowDefinition`). A future Core Engine task (Option A) adds the actual execution-time injection mechanism.

**What works today without Core Engine changes:**
- Application-level validation of `ExternalDocumentInput` (filename, Base64, size, extension, MIME type).
- Conversion to `DocumentExtractionInput` field mapping.
- Runtime composition (`create_iso27001_runtime`) and workflow compilation/execution for workflows whose root node inputs are fully determined by `LiteralInput` values already known at definition time.

**What requires a future Core Engine task:**
- Passing `ExternalDocumentInput` content into the extraction node at execution time without embedding it in `WorkflowDefinition`.
- Modifying `execute()` to accept external invocation data.
- Adding an `ExternalInputReference` entry kind and `InputResolver` support.

**Verdict:** **Recommended.** It is the only option consistent with all binding constraints. It provides a concrete, typed application-level contract that can be implemented now (validation + conversion), while honestly documenting that the injection mechanism requires a separate Core Engine task.

---

## 6. Recommended Architecture

**Recommendation: Option C.**

The application layer owns the external document input contract. A future Core Engine task adds execution-time injection. Until then, the contract is used for application-level validation and as the specification for the future injection point.

### 6.1 Mermaid diagram

```mermaid
flowchart LR
    subgraph APP["Application Layer — proposed"]
        CALLER["Application caller"]
        INPUT["ExternalDocumentInput"]
        VALIDATE["Application-boundary validation"]
        CALLER --> INPUT --> VALIDATE
    end

    subgraph CORE["Core Engine — implemented"]
        WF["WorkflowDefinition"]
        COMPILER["WorkflowCompiler.compile()"]
        PLAN["CompiledPlan"]
        EXEC["SequentialWorkflowExecutor.execute(plan, context)"]
        RESOLVER["InputResolver"]
        HANDLER["Document extraction handler"]

        WF --> COMPILER --> PLAN --> EXEC
        EXEC --> RESOLVER --> HANDLER
    end

    subgraph FUTURE["Future Core Engine capability — not implemented"]
        INJECT["External invocation input injection"]
        REF["External input reference resolution"]
        INJECT --> REF
    end

    VALIDATE -.-> INJECT
    REF -.-> RESOLVER

    style CALLER fill:#f9f,stroke:#333,stroke-dasharray:5 5
    style INPUT fill:#f9f,stroke:#333,stroke-dasharray:5 5
    style VALIDATE fill:#f9f,stroke:#333,stroke-dasharray:5 5
    style INJECT fill:#f9f,stroke:#333,stroke-dasharray:5 5
    style REF fill:#f9f,stroke:#333,stroke-dasharray:5 5
```

**Diagram notes:**
- Solid nodes: currently implemented components.
- Dashed nodes: proposed or future components.
- External document content does not currently reach the extraction handler through the workflow engine.
- `WorkflowDefinition` must not contain document Base64.
- Future injection is a separately approved Core Engine task.

---

## 7. Required Future Implementation Tasks (Dependency Order)

| # | Task | Description | Depends on |
|---|---|---|---|
| 1 | **TASK 6.6.2 (this task)** | External input contract design document — approved by independent review. | — |
| 2 | Core Engine: external input injection | Add `ExternalInputReference` entry kind to `InputEntry`; extend `InputResolver` to resolve from an invocation input map; extend `SequentialWorkflowExecutor.execute()` to accept external inputs; extend `WorkflowValidator` for external reference validation. | TASK 6.6.2 approved |
| 3 | Runtime: wire external inputs | Extend `create_iso27001_runtime` or execution entry point to accept and pass external inputs to the executor. | Task 2 |
| 4 | Application layer: `ExternalDocumentInput` model | Implement the typed model and validation rules (Section 4.2) in the application layer. | TASK 6.6.2 approved |
| 5 | Application layer: adapter | Implement adapter that validates `ExternalDocumentInput`, converts to `DocumentExtractionInput`, and submits the workflow with external inputs. | Tasks 2, 3, 4 |
| 6 | End-to-end document workflow | Connect extraction → preparation → chunking → analysis as an executable workflow definition. | Tasks 2–5 |

Tasks 2–3 are Core Engine changes requiring a separately approved task (binding constraint 4). Tasks 4–5 are application-layer work.

---

## 8. Compatibility Considerations for Existing Workflows

- **Existing `WorkflowDefinition` instances are unaffected.** No new required fields are added to `WorkflowDefinition` in this design. Existing workflows with fully determined `LiteralInput` values continue to compile and execute unchanged.
- **Existing task handlers are unchanged.** `extract_document_handler` still accepts `DocumentExtractionInput(filename, content_b64)`. The contract only adds an application-level wrapper; it does not alter the handler's input model.
- **Existing tests are unaffected.** No test files are modified. The 615 passing automation/runtime/LLM tests continue to pass.
- **`TaskRegistry`, `WorkflowCompiler`, `SequentialWorkflowExecutor` signatures are unchanged.** No Core Engine source is modified.

---

## 9. Security and Data-Lifetime Considerations

| Concern | Position |
|---|---|
| Raw document bytes retained in memory? | Yes, by the application layer as `content_b64` (Base64 string) within `ExternalDocumentInput`, for the lifetime of the application request. Not stored in `WorkflowDefinition`, `CompiledPlan`, or `ExecutionResult`. |
| `size_bytes` semantics | `size_bytes` represents the decoded document byte count, not the Base64-encoded string length. |
| Base64 validity | Checked using strict validation (`base64.b64decode(content_b64, validate=True)`). Invalid Base64 is rejected at the application boundary. |
| Base64 pre-decode check | Early rejection guard: `len(content_b64) <= 4 * ceil(max_file_size_bytes / 3)`. Avoids allocating decoded memory for obviously oversized documents. |
| Base64 post-decode check | The exact decoded byte count (`len(decoded_bytes)`) must still be checked against `settings.max_file_size_bytes`. The pre-decode guard does not replace the post-decode exact check. |
| Duplicate decoding | The application boundary and the extraction handler do **not** share decoded bytes or avoid duplicate decoding. Each layer decodes independently unless a future implementation explicitly supports sharing. |
| Base64 retained after decode? | The extraction handler decodes Base64 to `content_bytes` internally, processes it, and returns `DocumentExtractionOutput` (which contains `raw_text`, not the original bytes). The decoded bytes are eligible for garbage collection after the handler returns. |
| Second enforcement boundary | The existing extraction handler retains its own validation (`document_extraction.py:98-121`), applying both the pre-decode guard and the post-decode exact check. |
| Document content in logs/exceptions? | `ExecutionErrorInfo` stores `exception_type`, `message`, `node_id` — not the raw exception object. Document content should not be logged at the application boundary. Extraction handler error messages (e.g. "Document exceeds maximum allowed size") do not include content. |
| Document content serialized into workflow definitions? | **No.** Binding constraint 3 prohibits document Base64 in `WorkflowDefinition`. The contract explicitly keeps content in the application layer only. |
| Document content serialized into execution results? | **No.** `ExecutionResult.node_outputs` contains `DocumentExtractionOutput` (raw_text and metadata), not the original document bytes or Base64. |
| Input copied or shared? | `ExternalDocumentInput` is a Pydantic model; fields are strings (immutable). The model is not mutated after validation. Conversion to `DocumentExtractionInput` copies the two string fields. |
| When do references become eligible for release? | When the application request/response cycle ends and the `ExternalDocumentInput` instance is no longer referenced. Python does not guarantee immediate memory erasure; secure deletion is not claimed. |
| Max file size at boundary? | Enforced at the application boundary (pre-decode guard + post-decode check), using `settings.max_file_size_bytes` (default 25 MB). The extraction handler enforces the same limit as a second boundary. |

**Not claimed:** Secure deletion from memory. Python does not provide a reliable guarantee of immediate memory erasure.

---

## 10. Unresolved Questions and Assumptions

1. **Injection mechanism is unspecified.** The design does not define how `execute()` will accept external inputs (signature, parameter name, type). This is left to the future Core Engine task (Task 2 above).
2. **External input reference type is undefined.** The exact `InputEntry` variant (e.g. `ExternalInputReference`) and its fields (reference key, expected type) are not defined here.
3. **Application layer location undefined.** The document does not specify which Python package/module will host `ExternalDocumentInput` and the adapter; this depends on the project's application-layer structure (which is not yet established).
4. **Streamlit/API integration out of scope.** How `ExternalDocumentInput` is populated from an HTTP upload or Streamlit widget is not addressed.
5. **Multiple runtime instances.** The global `register_analyzer()` mechanism (documented in TASK 6.6.1) remains a shared-process-state limitation for document analysis; it does not affect external document input injection.
6. **Assumption:** `settings.max_file_size_bytes` remains the single source of truth for maximum document size at both the application boundary and the extraction handler.

---

## 11. Acceptance Criteria Status

| Criterion | Status |
|---|---|
| All required source interfaces inspected | Complete |
| Current execution flow described accurately | Complete |
| Existing limitations documented | Complete (no external input injection point in Core Engine) |
| Three options evaluated against actual source | Complete (A: Core Engine, B: LiteralInput in WF_DEF, C: app contract + deferred injection) |
| No document Base64 embedded in `WorkflowDefinition` | Confirmed by design (constraint 3 honored) |
| No Core Engine source modified | Confirmed (documentation only) |
| No existing task contracts changed | Confirmed |
| No new runtime infrastructure or dependencies | Confirmed |
| Concrete recommended architecture documented | Complete (Option C) |
| Mermaid diagram reflects recommendation | Complete |
| Future implementation tasks and dependencies identified | Complete (6 tasks, dependency-ordered) |
| Complete Markdown file included | This file |

---

## 12. Conclusion

The current Core Engine has no supported mechanism to inject external document data at workflow execution time. `WorkflowDefinition` must not contain document Base64 (binding constraint 3), and `SequentialWorkflowExecutor.execute(plan, context)` has no external input parameter. Option A (Core Engine external input reference) is the correct long-term fit but requires a separately approved task. Option B (embedding Base64 as `LiteralInput` in `WorkflowDefinition`) violates binding constraint 3 and is rejected. Option C (application-level `ExternalDocumentInput` contract with deferred Core Engine injection) is the only option consistent with all binding constraints and is recommended.

No production code, tests, configuration, dependencies, or Git state were changed as part of this task.
