# Phase 6 — Technical Overview

AI-ISO27001 Compliance Assistant

---

**Document status:** Technical reference — describes the real state of the repository as implemented. No planned or aspirational functionality is presented as implemented.

**Repository:** `C:\projects\backup\1511\AI-ISO27001`

**Source root:** `src/iso_assistant/`

---

## 1. Phase Overview

### 1.1 Purpose

Phase 6 implements the automation and LLM integration layer of the AI-ISO27001 Compliance Assistant. It provides a provider-independent contract for Large Language Model (LLM) clients, a deterministic sequential workflow execution engine for multi-step document processing, and a set of ISO 27001-specific task handlers that transform normalized document text into structured findings with full source traceability.

### 1.2 Primary goals

- Provide a synchronous, provider-independent `LLMClient` protocol that any LLM backend can satisfy without leaking provider-specific types into the application core.
- Implement a deterministic, sequential workflow engine that compiles DAG-based workflow definitions into immutable execution plans and executes them node by node.
- Integrate ISO 27001 document processing as automation tasks: extraction, text preparation, chunking, and semantic analysis.
- Enable offline, deterministic regression testing using `FakeLLMClient` and golden evaluation datasets without real API calls.
- Isolate the low-level `llm` package from the high-level `ai` package — the `llm` layer does not import or depend on `iso_assistant.ai`.

### 1.3 Scope boundaries

| In scope (implemented) | Out of scope (not implemented) |
|---|---|
| `LLMRequest` / `LLMResponse` canonical models | Real OpenAI API calls (SDK only; not verified live) |
| `LLMClient` protocol and error hierarchy | Async or parallel workflow execution |
| `FakeLLMClient` deterministic test double | Retry execution, cancellation tokens |
| `OpenAIAdapter` using OpenAI Responses API (SDK only; real API calls not verified) | Distributed workers, queues (Celery/Redis), LangGraph/Temporal |
| `LLMDocumentAnalyzer` implementing `DocumentAnalyzer` protocol | Automatic model quality evaluation |
| ISO 27001 task handlers (extraction, preparation, chunking, analysis) | Schedules / domain events / triggers |
| Workflow definition, DAG validation, compilation | Controlled parallelism / branching / approval-resume |
| Sequential workflow execution engine | External integrations / trusted plugin packs |
| In-memory `TaskRegistry` + `create_default_registry()` bootstrap | Production hardening (load limits, backup/restore) |
| Application runtime composition (`runtime/composition.py`) | |
| Automation Service Layer (auth/RBAC/isolation) | |
| Database persistence of workflow runs (`workflow_runs`, `workflow_node_runs`) | |
| Workflow history service (authorized read DTOs) | |
| Concurrency isolation (per-invocation executor) | |
| Recovery & persistence reconciliation (`recovery_state`) | |
| Automation Center UI (catalog / run / history / detail) | |

> **Reconciliation note:** the rows above marked "implemented" were added by TASK
> 6.1.8–6.1.14. Earlier revisions of this table listed "Application runtime / workflow
> bootstrap", "Streamlit UI integration", and "Database persistence of workflow runs" as
> out-of-scope; that is no longer true. See `../IMPLEMENTATION_STATUS.md` §3.

### 1.4 Place in the overall architecture

Phase 6 coexists with the existing AI orchestration layer (`iso_assistant.ai`, which supports `mock` and `ollama` providers). Phase 6 introduces a separate, lower-level `iso_assistant.llm` package that is intentionally independent of `iso_assistant.ai`. The two layers have no cross-dependency: `iso_assistant.llm` does not import `iso_assistant.ai`.

Phase 6 does not replace the existing service layer or persistence layer. It coordinates calls to existing services (e.g. `ExtractorFactory`) through automation task handlers but does not own database access or file persistence.

### 1.5 Capabilities provided

- Register and look up versioned task types through an in-memory `TaskRegistry` using explicit `register()` calls.
- Define workflows as DAGs of registered tasks with typed input mappings (literals or upstream output references).
- Validate workflow definitions: task existence, edge validity, acyclicity, input/output type compatibility, output reference reachability.
- Compile validated workflow definitions into immutable `CompiledPlan` instances with deterministic topological ordering (Kahn's algorithm with lexicographic tie-breaking).
- Execute compiled plans sequentially, capturing successes and failures in an immutable `ExecutionResult`.
- Extract text from PDF/DOCX/XLSX documents via the existing `ExtractorFactory`.
- Normalize extracted text deterministically (CRLF/CR → LF, trailing whitespace trim, empty-line collapse, strip).
- Split normalized text into ordered, overlapping character-based chunks with source-position tracking.
- Analyze document chunks through an injected `LLMClient`, producing `DocumentFinding` objects with offsets relative to normalized text and verbatim `source_quote` values verified against chunk text.
- Run offline regression tests using golden datasets and `FakeLLMClient`, computing precision/recall/F1 on a strict four-field match key.

---

## 2. Implemented Stages

### 2.1 PHASE 6.1 — Core Contracts & Task Registry

**File:** `src/iso_assistant/automation/contracts.py`

Defines the foundational types for the Universal Automation Engine:

- **`ExecutionContext`** — Pydantic model carrying run, task, project, and actor identifiers (all UUIDs). Stateless by design: no credentials or database sessions.
- **`TaskHandler`** — `@runtime_checkable` Protocol. A callable accepting `ExecutionContext` and a Pydantic input model, returning a Pydantic output model.
- **`RetryPolicy`** — Typed retry policy (`max_retries`, `backoff_seconds`). Declared on `TaskMetadata` but not acted upon by the current sequential executor.
- **`TaskMetadata`** — Declarative description of a task type: `task_type`, `version` (semver), `name`, `description`, `input_schema`, `output_schema`, `required_permissions`, `retry_policy`, and `handler` callable.
- **`TaskMetadataDTO`** — Serializable, handler-free view of `TaskMetadata` for safe public listing.

**File:** `src/iso_assistant/automation/registry/task_registry.py`

- **`TaskRegistry`** — In-memory registry keyed by `(task_type, version)`. Supports `register()`, `get()`, `list_tasks()`, and `list_metadata()`.
  - `register()` raises `DuplicateTaskError` on duplicate `(task_type, version)`.
  - `get()` raises `UnknownTaskError` for missing type, `UnknownVersionError` for missing version.
  - `list_metadata()` / `list_tasks()` return `TaskMetadataDTO` objects — handlers are never exposed.

**Task registration:** `TaskRegistry` has no `execute()` method. Registration and lookup are separate from execution. The application composition root `create_default_registry()` (`src/iso_assistant/automation/bootstrap.py`) registers the built-in ISO 27001 task metadata; there is no magic auto-discovery. ISO 27001 task modules define `TaskMetadata` instances (e.g. `DOCUMENT_EXTRACTION_METADATA`, `DOCUMENT_TEXT_PREPARATION_METADATA`, `DOCUMENT_TEXT_CHUNKING_METADATA`, `DOCUMENT_ANALYSIS_METADATA`) which the bootstrap registers explicitly.

**Errors:** `AutomationError` base, `ContractError`, `ValidationError`, `RegistryError`, `DuplicateTaskError`, `UnknownTaskError`, `UnknownVersionError` in `src/iso_assistant/automation/errors.py`.

---

### 2.2 PHASE 6.2 — Workflow Definition & DAG Validation

**File:** `src/iso_assistant/automation/workflow/models.py`

Defines frozen, immutable Pydantic models for workflow definitions:

- **`LiteralInput`** — A JSON-compatible literal value (None, bool, int, finite float, str, list, or mapping) supplied to a task input field. Values are deeply frozen and validated against JSON-compatible types.
- **`NodeOutputReference`** — A reference to an upstream node's output field (`node_id`, `output_field`).
- **`InputEntry`** — Discriminated union of `LiteralInput` | `NodeOutputReference`.
- **`WorkflowEdge`** — A dependency edge (`source_node_id → target_node_id`). Self-edges are prohibited.
- **`WorkflowNode`** — A node referencing one registered task type and version, with an `input_mapping` of target fields to `InputEntry` values.
- **`WorkflowDefinition`** — A DAG: `workflow_id`, `name`, `version` (semver), `description`, `nodes` (unique IDs), `edges` (unique pairs).

**File:** `src/iso_assistant/automation/workflow/validation.py`

- **`WorkflowValidator`** — Validates a `WorkflowDefinition` and produces a deterministic execution order:
  1. Task validation — every node references a registered task type and version.
  2. Edge validation — edges reference existing nodes; self-edges rejected.
  3. Topological ordering — Kahn's algorithm with a min-heap for lexicographic tie-breaking by `node_id`, guaranteeing deterministic order regardless of input ordering. Cycles raise `WorkflowCycleError`.
  4. Mapping validation — required input fields are mapped, unknown target fields rejected, literal type compatibility checked, output references must point to ancestor nodes, source output fields must exist, and source/target types must be compatible.

**File:** `src/iso_assistant/automation/workflow/compiler.py`

- **`WorkflowCompiler`** — Compiles a validated `WorkflowDefinition` into an immutable `CompiledPlan`:
  - **`CompiledNode`** — `node_id`, `task_type`, `task_version`, `input_mapping` (frozen), `dependencies` (sorted tuple of ancestor node IDs).
  - **`CompiledPlan`** — `workflow_id`, `version`, `nodes` (tuple of `CompiledNode`). No handler objects, no execution state. Fully independent of the source definition.
- The compiler never invokes task handlers and performs no I/O.

**Errors:** `WorkflowError` base, `InvalidWorkflowDefinitionError`, `DuplicateWorkflowNodeError`, `InvalidWorkflowEdgeError`, `UnknownWorkflowNodeError`, `UnknownTaskTypeError`, `UnknownTaskVersionError`, `WorkflowCycleError`, `InvalidInputMappingError`, `InvalidOutputReferenceError`, `IncompatibleWorkflowSchemaError`, `WorkflowCompilationError` in `src/iso_assistant/automation/workflow/errors.py`.

---

### 2.3 PHASE 6.3 — Workflow Execution Engine

**File:** `src/iso_assistant/automation/execution/state.py`

Immutable runtime state model:

- **`WorkflowRunStatus`** — `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`.
- **`NodeRunStatus`** — `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `SKIPPED`.
- **`NodeExecutionState`** — Per-node immutable state (`node_id`, `status`, timestamps, `error`).
- **`WorkflowExecutionState`** — Aggregate state built from a `CompiledPlan` via `from_plan()`. All transitions (`start`, `complete`, `fail`, `start_node`, `complete_node`, `fail_node`, `skip_node`) return new instances. Provides `build_context()` to create `ExecutionContext` for individual node executions.
- **`ExecutionErrorInfo`** — Immutable structured failure info (`exception_type`, `message`, `node_id`). Does not store the raw exception object.
- **`ExecutionResult`** — Immutable result wrapping `state`, `node_outputs`, and optional `error`. Enforces consistency invariants (SUCCEEDED ↔ error=None, FAILED ↔ error≠None, output keys match SUCCEEDED nodes).

**File:** `src/iso_assistant/automation/execution/input_resolver.py`

- **`InputResolver`** — Stateless resolver that converts a compiled node's declarative input mapping into a validated Pydantic input model instance. Resolves `LiteralInput` values and `NodeOutputReference` entries against previously produced node outputs. Never mutates inputs.

**File:** `src/iso_assistant/automation/execution/sequential_executor.py`

- **`SequentialWorkflowExecutor`** — Executes a `CompiledPlan` sequentially, node by node, in topological order:
  1. Creates fresh `WorkflowExecutionState` and output store.
  2. For each node: looks up `TaskMetadata` from `TaskRegistry`, resolves inputs via `InputResolver`, transitions node to RUNNING, builds `ExecutionContext`, invokes the handler, validates output type against declared output schema, transitions to SUCCEEDED, stores output.
  3. On any exception during node execution (including `InputResolver` errors, handler errors, output validation errors): catches the exception, builds `ExecutionErrorInfo` (`exception_type`, `message`, `node_id`), marks node and workflow FAILED, stops execution.
  4. Returns `ExecutionResult` with final state, completed outputs, and optional `error`.

**Error handling semantics:**

Errors are divided into four categories:

1. **Pre-compilation errors** — Invalid `WorkflowDefinition` or `WorkflowNode`/`WorkflowEdge` construction raises Pydantic `ValidationError` at object creation time. These propagate to the caller immediately.

2. **Compilation errors** — `WorkflowCompiler.compile()` calls `WorkflowValidator.validate()`. Validation failures (unknown task type, unknown version, cycle, invalid mapping, incompatible types, unreachable output reference) raise `WorkflowCompilationError` (or a subclass of `WorkflowError`). These propagate to the caller; `ExecutionResult` is never produced.

3. **Runtime errors inside the execution loop** — Errors during handler lookup (`TaskRegistry.get()` raising `UnknownTaskError`/`UnknownVersionError`), input resolution (`InputResolver` raising `MissingNodeOutputError`, `MissingOutputFieldError`, `InvalidNodeOutputError`, `InputModelValidationError`), handler execution (any `Exception`), or output validation (`TypeError` from schema mismatch) are all caught by the executor's `except Exception` block. The exception is converted to `ExecutionErrorInfo` and stored in `ExecutionResult.error`. The workflow is marked FAILED. These errors do **not** propagate to the caller.

4. **No errors propagate from `execute()`** — Once `SequentialWorkflowExecutor.execute()` is called with a valid `CompiledPlan`, it always returns an `ExecutionResult`. Runtime failures are captured in the result, not re-raised.

**Error handling limitations:** No retry mechanism (`RetryPolicy` is declared on `TaskMetadata` but not acted upon). No persistence/checkpointing. No async. No automatic cancellation.

---

### 2.4 PHASE 6.4 — ISO 27001 Integration

Four task handlers are implemented under `src/iso_assistant/automation/tasks/iso27001/`. Each is a pure function (`ExecutionContext`, input model) → output model, defined as `TaskMetadata`. They are registered by the application composition root `create_default_registry()` (`automation/bootstrap.py`); there is no magic auto-discovery.

#### 2.4.1 Document Extraction

**File:** `src/iso_assistant/automation/tasks/iso27001/document_extraction.py`

- **Task type:** `iso27001.document_extraction`, version `1.0.0`
- **Input:** `DocumentExtractionInput` (`filename`, `content_b64` — base64-encoded document bytes)
- **Output:** `DocumentExtractionOutput` (`filename`, `file_type`, `extraction_status`, `raw_text`, `character_count`, `word_count`, `page_count`, `sheet_count`, `table_count`, `warnings`, `metadata`)
- **Handler:** `extract_document_handler` — delegates to the existing `ExtractorFactory` (PDF via pdfplumber, DOCX via python-docx, XLSX via openpyxl). Enforces max file size before and after decoding. No AI, no database, no file persistence.
- **Pipeline position:** First step — produces `raw_text` from an uploaded document.

#### 2.4.2 Document Text Preparation

**File:** `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py`

- **Task type:** `iso27001.document_text_preparation`, version `1.0.0`
- **Input:** `DocumentTextPreparationInput` (`filename`, `raw_text`)
- **Output:** `DocumentTextPreparationOutput` (`filename`, `prepared_text`, `original_character_count`, `prepared_character_count`, `word_count`, `is_empty`, `warnings`)
- **Handler:** `prepare_document_text` — deterministic normalization: CRLF/CR → LF, trailing spaces/tabs trimmed per line, 3+ consecutive empty lines collapsed to 2, leading/trailing document whitespace stripped. No AI processing.
- **Pipeline position:** Second step — normalizes `raw_text` into `prepared_text`.

#### 2.4.3 Document Text Chunking

**File:** `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py`

- **Task type:** `iso27001.document_text_chunking`, version `1.0.0`
- **Input:** `DocumentTextChunkingInput` (`filename`, `prepared_text`, `chunk_size` default 2000, `chunk_overlap` default 200)
- **Output:** `DocumentTextChunkingOutput` (`filename`, `chunk_batch` of type `DocumentChunkBatch`, `chunk_count`, `original_character_count`, `is_empty`, `warnings`)
- **Handler:** `chunk_document_text` — deterministic character-based chunking with backward natural-boundary search (paragraph, line, sentence punctuation, word boundary). First chunk starts at offset 0, last ends at `len(text)`. Complete coverage with no gaps. Overlapping chunks. No semantic chunking, no embeddings, no vector DB.
- **Pipeline position:** Third step — splits `prepared_text` into ordered `DocumentChunk` objects.

**Shared contract:** `DocumentChunk` and `DocumentChunkBatch` (in `document_chunk.py`) are the shared model between chunking output and analysis input, enabling real `NodeOutputReference` data flow in workflows.

**Offset semantics for chunks:** `DocumentChunk.start_offset` and `DocumentChunk.end_offset` are character offsets into `prepared_text` (the normalized text output by Document Text Preparation). They are **not** offsets into the original `raw_text` or the source binary document. There is no mapping from `prepared_text` offsets back to `raw_text` offsets.

#### 2.4.4 Document Analysis Foundation

**File:** `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`

- **`FindingType`** — Enum: `POLICY_STATEMENT`, `PROCESS_DESCRIPTION`, `CONTROL_DESCRIPTION`, `RESPONSIBILITY`, `EVIDENCE_REFERENCE`, `RISK_STATEMENT`, `OTHER`.
- **`DocumentAnalysisInput`** — `filename`, `chunk_batch` (`DocumentChunkBatch`). Validates sequential chunk indexes and non-decreasing start offsets.
- **`DocumentFinding`** — A detected statement with full traceability: `finding_id`, `finding_type`, `statement`, `source_filename`, `source_chunk_index`, `source_start_offset` (inclusive), `source_end_offset` (exclusive), `source_quote` (verbatim), `confidence` (optional 0.0–1.0). Validates `source_end_offset > source_start_offset` and non-blank quote.
- **`DocumentAnalysisOutput`** — `filename`, `findings`, `finding_count`, `analyzed_chunk_count`, `warnings`. Validates `finding_count == len(findings)` and deterministic ordering by `(chunk_index, start_offset)`.
- **`DocumentAnalyzer`** — `@runtime_checkable` Protocol with `analyze_chunks(chunks: list[DocumentChunk]) -> list[DocumentFinding]`. No provider SDK imported.
- **`analyze_document_handler`** — Invokes the configured `DocumentAnalyzer` (obtained via global `register_analyzer()` / `_get_analyzer()`), converts raw findings to `DocumentFinding` models, cross-validates traceability against input chunks (filename match, chunk existence, offset bounds, quote match), sorts findings deterministically, returns `DocumentAnalysisOutput`. Raises `DocumentAnalyzerError` if no analyzer is registered.
- **Task metadata:** `DOCUMENT_ANALYSIS_METADATA`, task type `iso27001.document_analysis`, version `1.0.0`.

**Errors:** `DocumentAnalyzerError`, `InvalidDocumentFindingError` in `src/iso_assistant/automation/errors.py`.

**Offset semantics for findings:** `DocumentFinding.source_start_offset` and `DocumentFinding.source_end_offset` are character offsets into `prepared_text` (the normalized text). `LLMDocumentAnalyzer` computes them as `chunk.start_offset + local_offset` where `local_offset` comes from the LLM response. The analyzer verifies `source_quote` matches `chunk.text[local_start:local_end]` exactly. Offsets are relative to `prepared_text`, not `raw_text` or the source document.

---

### 2.5 PHASE 6.5 — LLM Integration

#### 2.5.1 LLM contracts

**File:** `src/iso_assistant/llm/contracts.py`

- **`LLMRequest`** — Canonical provider-agnostic request: `prompt` (min 1), `model` (min 1), `temperature` (0.0–2.0, default 0.0), `max_tokens` (optional), `system` (optional), `stream` (bool, default False). `prompt` and `system` are separate fields; they are not concatenated.
- **`LLMResponse`** — Canonical provider-agnostic response: `text` (min 1), `model`, `finish_reason` (optional), `request_id` (optional), `provider` (optional), `usage` (optional dict of ints).
- **`LLMClient`** — `@runtime_checkable` Protocol with `complete(request: LLMRequest) -> LLMResponse`. Synchronous only.

#### 2.5.2 Error hierarchy

**File:** `src/iso_assistant/llm/exceptions.py`

- `LLMError` (base)
- `LLMConfigurationError` — missing or invalid client configuration
- `LLMProviderError` — provider unreachable or returned an error
- `LLMTimeoutError` — request exceeded configured timeouts
- `LLMAuthenticationError` — authentication failed
- `LLMRateLimitError` — provider rate-limited the client

The module docstring states exceptions are safe to surface (no secrets, full prompts, document content, or raw provider bodies), but adapter error messages may include provider-specific information (e.g. exception type names). Callers should not assume exceptions are completely free of provider-specific content.

#### 2.5.3 FakeLLMClient

**File:** `src/iso_assistant/llm/fake.py`

- **`FakeLLMClient`** — Deterministic test double satisfying `LLMClient`. Returns a pre-configured `LLMResponse` for every `complete()` call unless an error is configured. Tracks `call_count` and `requests` history. Supports `set_response()`, `clear()`, and configurable `error`. Does **not** import `iso_assistant.ai` and does not inherit from `AbstractLLMProvider`.

#### 2.5.4 LLMDocumentAnalyzer

**File:** `src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py`

- **`LLMDocumentAnalyzer`** — Implements `DocumentAnalyzer` protocol. Constructor takes `llm_client: LLMClient`, `model: str`, `filename: str`.
- **Flow per chunk:** build `LLMRequest` (system and user prompts as separate fields) → call `llm_client.complete()` → parse JSON response via `_LLMResponseDTO` DTO → build `DocumentFinding` objects with absolute offsets (`chunk.start_offset + local_offset`) → verify `source_quote` matches `chunk.text[local_start:local_end]` exactly.
- **Key design decisions:** `source_filename` comes from the constructor (not trusted from LLM); absolute offsets are computed by the analyzer (not trusted from LLM); `source_quote` is verified against chunk text; LLM errors are wrapped in `DocumentAnalyzerError`; temperature is 0.0 (deterministic).

#### 2.5.5 OpenAIAdapter

**File:** `src/iso_assistant/llm/openai_adapter.py`

- **`OpenAIAdapter`** — Implements `LLMClient` using the official OpenAI Python SDK (`openai` package, Responses API). Constructor accepts optional `api_key`, `timeout`, or an injected `client`. Maps `LLMRequest` → `client.responses.create()` (model, input, temperature, instructions, max_output_tokens, stream=False, store=False). Maps SDK response → `LLMResponse` (output_text → text, status check, model, request_id, usage). Maps SDK exceptions (`APITimeoutError`, `AuthenticationError`, `RateLimitError`, `APIConnectionError`, `APIStatusError`, `APIError`) to project exceptions with `__cause__` preserved. `stream=True` is rejected before any SDK call. `close()` closes only owned clients.
- **SDK version:** `openai>=1.66.0` (declared in `pyproject.toml`).
- **Live API calls:** No real OpenAI API calls are made in tests. Integration tests use a real `OpenAI` SDK client instance with `responses.create` mocked. Live integration tests exist under `tests/integration/llm_live/` but require `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1` and valid credentials; they are not run by default and actual API invocation has not been verified.

#### 2.5.6 Layer separation: `ai` vs `llm`

- **`iso_assistant.ai`** — High-level AI orchestration (`AIClient`, `AbstractLLMProvider`, `MockLLMProvider`, `OllamaProvider`, structured output schemas for gap assessment, risk assessment, SoA justification). Supports `mock` and `ollama` providers only. `openai`, `gemini`, `anthropic`, `azure` are explicitly listed as unsupported.
- **`iso_assistant.llm`** — Low-level provider-independent contracts (`LLMClient`, `LLMRequest`, `LLMResponse`), error hierarchy, `FakeLLMClient`, `OpenAIAdapter`. Does **not** import `iso_assistant.ai`. The `llm` layer is structurally independent and provider-agnostic.
- The two layers coexist: `ai` is used by existing application code; `llm` is used by Phase 6 document analysis. No cross-dependency from `llm` to `ai`.

#### 2.5.7 Testing infrastructure

**Golden dataset** — `tests/fixtures/llm_evaluation/`:
- `iso_policy_sample.json` — Information Security Policy, 4 findings
- `iso_access_control_sample.json` — Access Control Policy, 6 findings
- `iso_incident_management_sample.json` — Incident Management Procedure, 5 findings
- Total: 15 findings covering all 7 `FindingType` values
- All offsets verified against `source_text` (the normalized prepared text used in tests): `source_text[start_offset:end_offset] == source_quote`
- `metrics.py` — `compute_metrics()` using `collections.Counter` with strict four-field match key `(finding_type, start_offset, end_offset, source_quote)`. One-to-one matching handles duplicates correctly.

**Test files:**
- `tests/unit/llm/test_contracts.py` — LLMRequest/LLMResponse/LLMClient contract tests
- `tests/unit/llm/test_exceptions.py` — Error hierarchy tests
- `tests/unit/llm/test_fake.py` — FakeLLMClient behavior tests
- `tests/unit/llm/test_openai_adapter.py` — OpenAIAdapter unit tests (injected MagicMock clients)
- `tests/unit/llm/test_evaluation_dataset.py` — Dataset integrity, analyzer regression, metrics, FakeLLMClient, multi-chunk tests
- `tests/integration/llm/test_llm_evaluation_regression.py` — Full pipeline through `analyze_document_handler`, determinism, all finding types, multi-chunk offsets, error handling
- `tests/integration/llm/test_openai_adapter_integration.py` — Tests using real `OpenAI` SDK class with mocked `responses.create`
- `tests/unit/automation/tasks/test_llm_document_analyzer.py` — Tests for LLMDocumentAnalyzer
- `tests/unit/automation/tasks/test_document_*.py` — Tests for each ISO 27001 task handler
- `tests/unit/automation/workflow/` — Compiler, DAG validation, input mapping, error, model tests
- `tests/unit/automation/execution/` — Input resolver, sequential executor, state tests
- `tests/unit/automation/test_task_registry.py` — Registry tests

**Offline regression tests** use `FakeLLMClient` as a deterministic test double — they do **not** call the real OpenAI API and do **not** measure the quality of a real OpenAI model. They verify pipeline integration and the handling of predetermined responses only. Real model quality evaluation must be conducted separately on an independent set of results.

**Live OpenAI integration tests** (`tests/integration/llm_live/`) require explicit opt-in via `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1` plus valid OpenAI credentials. They are not run by default. Actual OpenAI API invocation against a live key **has not been verified** in this codebase; the tests exist but have not been executed against the real OpenAI service.

---

### 2.6 PHASE 6.6 (as built) — Service Layer, Persistence, History, Recovery, UI

The Phase 6 Overview originally marked "Application Runtime & Workflow Integration" as
**Planned**. It has since been implemented across TASK 6.1.8–6.1.14. This section records the
as-built state. (The target-spec milestone "6.6 Schedules & Domain Events" is still **Planned** —
see `AUTOMATION_ENGINE_SPECIFICATION.md` §20.)

**Automation Service Layer** — `src/iso_assistant/services/automation_service.py`
- `AutomationService.execute_workflow(...)` is the only place where ISO auth, project isolation
  and RBAC meet generic execution. Enforces, in order: definition type, trusted context
  (`require_trusted_context`), project access, per-task permission union. Fail-closed before any
  handler runs.
- Builds an **isolated** `SequentialWorkflowExecutor` per call (shared runtime executor is never
  mutated), guarded by a lazy-init `threading.Lock`.

**Persistence observer** — `src/iso_assistant/services/workflow_persistence_observer.py`
- `DatabasePersistenceObserver` writes `workflow_runs` / `workflow_node_runs` write-through and
  audits lifecycle actions. One commit per event; `task_run_id` is never fabricated for
  resolution-stage failures. Records `owner_id`, `heartbeat_at`, `lease_expires_at` for recovery.

**Workflow history** — `src/iso_assistant/services/workflow_history_service.py`
- Authorized, project-scoped read DTOs (`WorkflowRunSummary`, `WorkflowRunDetail`,
  `WorkflowNodeRunSummary`). Never exposes raw node output or secrets; only availability/truncation
  flags. Supports status/correlation/recovery/date filters and pagination.

**Recovery & reconciliation** — `src/iso_assistant/services/workflow_recovery_service.py`
- Adds a persistence-level `recovery_state` (`none`/`active`/`interrupted`/`unknown`) derived from
  owner/lease/heartbeat. `reconcile_run` / `reconcile_all` persist the classification via an
  idempotent conditional `UPDATE`. Recovery **never** rewrites the core `status` and **never**
  re-executes handlers.

**Automation Center** — `src/iso_assistant/services/automation_center_service.py` + `ui/automation_center.py`
- UI-independent facade (catalogue discovery, input validation, execution, history, recovery) and a
  Streamlit page with Workflows / History / Run-detail views. Synchronous; no background jobs.

**Schema** — `src/iso_assistant/db/models.py`, `db/connection.py`
- `workflow_runs` (+ recovery columns) and `workflow_node_runs`; additive, default-safe migration
  for existing databases.

---

## 3. Overall Architecture

```mermaid
graph TD
    subgraph Core["Universal Automation Engine (Phase 6.1-6.3)"]
        TR[TaskRegistry]
        TM[TaskMetadata]
        EC[ExecutionContext]
        TH[TaskHandler Protocol]
        WD[WorkflowDefinition]
        WV[WorkflowValidator]
        WC[WorkflowCompiler]
        CP[CompiledPlan]
        CN[CompiledNode]
        SE[SequentialWorkflowExecutor]
        IR[InputResolver]
        WES[WorkflowExecutionState]
        ER[ExecutionResult]
        EEI[ExecutionErrorInfo]
    end

    subgraph ISO["ISO 27001 Task Handlers (Phase 6.4)"]
        DE[Document Extraction Handler]
        DTP[Document Text Preparation Handler]
        DC[Document Text Chunking Handler]
        DA[Document Analysis Handler]
        DOC[DocumentAnalyzer Protocol]
        DF[DocumentFinding]
        DCB[DocumentChunk / DocumentChunkBatch]
    end

    subgraph LLM["LLM Integration Layer (Phase 6.5)"]
        LRC[LLMRequest / LLMResponse]
        LCP[LLMClient Protocol]
        LE[LLM Error Hierarchy]
        FLC[FakeLLMClient]
        OAI[OpenAIAdapter]
        LDA[LLMDocumentAnalyzer]
    end

    subgraph Ext["External / Existing"]
        OA[OpenAI SDK Responses API]
        EF[Extractor Factory]
        AI[iso_assistant.ai - separate layer]
    end

    TR -.->|lookup| SE
    WD --> WC
    WV --> WC
    WC --> CP
    CP --> SE
    SE --> IR
    SE --> TR
    SE --> TH
    IR --> WES
    SE --> WES
    SE --> ER
    SE --> EEI

    DE -->|raw_text| DTP
    DTP -->|prepared_text| DC
    DC -->|DocumentChunkBatch| DA
    DOC -.-> LDA
    DA -->|invokes| DOC
    LDA -->|uses| LCP
    LDA -->|produces| DF
    DCB -.-> DA

    LCP -.-> FLC
    LCP -.-> OAI
    OAI -->|wraps| OA
    LDA -.->|validates against| DCB
```

**Key structural relationships:**

- `TaskRegistry` stores `TaskMetadata` (including `handler` callables). `SequentialWorkflowExecutor` looks up handlers from the registry at execution time via `TaskRegistry.get()`.
- `WorkflowCompiler` depends on both `TaskRegistry` (for task lookup during compilation) and `WorkflowValidator` (for DAG validation). Output is `CompiledPlan`.
- `SequentialWorkflowExecutor` depends on `CompiledPlan`, `TaskRegistry`, and `InputResolver`. Produces `ExecutionResult`.
- `DocumentAnalysisHandler` (ISO 27001 layer) is a `TaskHandler`. It invokes a `DocumentAnalyzer` implementation obtained via global `register_analyzer()`.
- `LLMDocumentAnalyzer` implements `DocumentAnalyzer` and depends on `LLMClient` (not on any concrete provider).
- `FakeLLMClient` and `OpenAIAdapter` both satisfy `LLMClient`. `OpenAIAdapter` wraps the OpenAI SDK.
- `iso_assistant.ai` is a **separate, parallel layer** — no dependency from `llm` to `ai`.

---

## 4. Document Processing Pipeline

```mermaid
flowchart LR
    subgraph Input["Source Document"]
        DOC["Document file (PDF / DOCX / XLSX)"]
    end

    subgraph Phase64["Phase 6.4 — ISO 27001 Task Pipeline"]
        DE["Document Extraction"]
        DTP["Document Text Preparation"]
        DC["Document Text Chunking"]
        DA["Document Analysis"]
    end

    subgraph OffsetModel["Offset Model"]
        OFFSET["Offsets use Python string indices.<br/>Interval start-inclusive, end-exclusive.<br/>Relative to prepared_text (normalized), not raw_text or source document."]
    end

    DOC -->|base64 content| DE
    DE -->|raw_text| DTP
    DTP -->|prepared_text| DC
    DC -->|DocumentChunk objects| DA
    DA -->|DocumentFinding objects| OUT["Structured Findings<br/>with traceability"]

    DC -.->|chunk offsets in prepared_text| OFFSET
    DA -.->|finding offsets in prepared_text| OFFSET
    DA -.->|source_quote verbatim slice| OFFSET
```

**Pipeline stages and data flow:**

1. **Document Extraction** — Source document (PDF/DOCX/XLSX) → `raw_text` via `ExtractorFactory`. The document bytes are passed base64-encoded.
2. **Document Text Preparation** — `raw_text` → `prepared_text` via deterministic normalization (CRLF/CR → LF, trailing whitespace trim, empty-line collapse, strip). No content is added or removed beyond whitespace normalization.
3. **Document Text Chunking** — `prepared_text` → ordered `DocumentChunk` objects with `start_offset`/`end_offset` tracking character positions in `prepared_text`. Chunks overlap; first starts at 0, last ends at `len(prepared_text)`. Complete coverage with no gaps.
4. **Document Analysis** — `DocumentChunk[]` → `DocumentFinding[]`. Each finding carries:
   - `source_chunk_index` — which chunk produced it
   - `source_start_offset` / `source_end_offset` — `[start, end)` interval in `prepared_text`
   - `source_quote` — verbatim text slice, verified to match `chunk.text[local_start:local_end]`
   - `finding_type` — one of the 7 `FindingType` values
   - `statement` — detected statement text

**Offset convention:** All offsets use Python string indices with a half-open interval `[start, end)` — the start is inclusive, the end is exclusive. Offsets are relative to `prepared_text` (the normalized text output by Document Text Preparation), **not** `raw_text` or the source binary document. There is no mapping from `prepared_text` offsets back to `raw_text` offsets. Local offsets (within a chunk) are converted to offsets within `prepared_text` by `LLMDocumentAnalyzer` as `chunk.start_offset + local_offset`. The analyzer does not trust offsets or source metadata from the LLM.

---

## 5. Execution Model

### 5.1 Real limitations of the current Workflow Engine

The following capabilities are **not** present in the current implementation:

- **Only sequential execution** — `SequentialWorkflowExecutor` processes nodes one at a time in topological order. No async, no parallel, no concurrent node execution.
- **No async/parallel execution** — The `LLMClient` protocol is synchronous (`complete()` returns `LLMResponse`). No `asyncio`, no `async/await`.
- **No queues or distributed workers** — No Celery, Redis, RabbitMQ, or any message broker. The registry is in-memory per instance.
- **No retry mechanism** — `RetryPolicy` is declared on `TaskMetadata` but the sequential executor does not act on it. A failed node fails the workflow immediately.
- **No persistence/checkpointing** — `WorkflowExecutionState` and `ExecutionResult` are immutable in-memory objects. No database storage of workflow runs, no checkpoints, no resume after interruption.
- **No automatic cancellation** — Once started, execution runs to completion or first failure. No cancellation tokens, no timeout-based abortion at the engine level.
- **No automatic task registration** — `TaskRegistry` is populated only through explicit `register()` calls. There is no application bootstrap that registers ISO 27001 task handlers automatically.

### 5.2 Error handling categories

| Category | When it occurs | How it is handled | Propagates to caller? |
|---|---|---|---|
| Object construction errors | Creating invalid `WorkflowDefinition`, `WorkflowNode`, etc. | Pydantic `ValidationError` raised | Yes |
| Compilation errors | `WorkflowCompiler.compile()` → `WorkflowValidator.validate()` | `WorkflowCompilationError` / `WorkflowError` subclass raised | Yes |
| Runtime errors | Inside `SequentialWorkflowExecutor.execute()` loop | Caught by `except Exception`, stored as `ExecutionErrorInfo` in `ExecutionResult.error` | No |
| Registry lookup errors | `TaskRegistry.get()` during execution | Caught by executor, stored in `ExecutionResult.error` | No |
| Input resolution errors | `InputResolver.resolve()` during execution | Caught by executor, stored in `ExecutionResult.error` | No |
| Output validation errors | Handler output type mismatch | Caught by executor, stored in `ExecutionResult.error` | No |

Once `SequentialWorkflowExecutor.execute()` is called with a valid `CompiledPlan`, it always returns an `ExecutionResult`. Runtime failures are captured in the result, not re-raised.

### 5.3 Execution flow

```
WorkflowDefinition → WorkflowValidator → CompiledPlan → SequentialWorkflowExecutor
                                                      │
                                                      ▼
                                               ExecutionResult
                                               (state + outputs + optional error)
```

Each `execute()` call creates a fresh `WorkflowExecutionState` and output store. The executor is stateless across runs and safe to reuse.

---

## 6. Testing Architecture

### 6.1 Test levels

| Level | Location | Purpose |
|---|---|---|
| Unit tests | `tests/unit/llm/`, `tests/unit/automation/` | Test individual components in isolation (contracts, exceptions, FakeLLMClient, OpenAIAdapter logic, task handlers, workflow models, executor, state) |
| Integration tests | `tests/integration/llm/` | Test full pipeline: `FakeLLMClient` → `LLMDocumentAnalyzer` → `DocumentAnalysisHandler` using golden datasets |
| Live OpenAI tests | `tests/integration/llm_live/` | Opt-in tests requiring `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1` and real credentials |
| Fake LLM tests | Throughout `tests/unit/llm/` and `tests/unit/automation/tasks/` | Use `FakeLLMClient` as test double; no network, no SDK, deterministic |

### 6.2 Golden Dataset

Three synthetic ISO 27001-like documents in `tests/fixtures/llm_evaluation/` with 15 expected findings covering all 7 `FindingType` values. Offsets are programmatically verified against the document text used in tests.

### 6.3 Evaluation Metrics

`tests/fixtures/llm_evaluation/metrics.py` — `compute_metrics()` computes precision, recall, F1, TP, FP, FN using `collections.Counter` with a strict four-field match key: `(finding_type, start_offset, end_offset, source_quote)`. One-to-one matching handles duplicate findings correctly.

### 6.4 Offline regression tests

**Important distinction:** Offline regression tests verify the correctness of integration and the handling of predetermined `FakeLLMClient` responses. They do **not** measure the quality of a real OpenAI model. A passing offline regression suite means the pipeline correctly processes known inputs and produces expected outputs; it does not validate model accuracy on real documents.

Real model quality evaluation must be conducted separately on an independent set of results, using real (or realistically mocked) LLM responses.

---

## 7. Architectural Decisions

The following decisions are reflected in the implemented code:

- **Custom sequential Workflow Engine** instead of LangGraph/Temporal — no external orchestration engine is used as the product core. The engine is Python-native and lives in `src/iso_assistant/automation/`.
- **Independent contracts and implementations** — `LLMClient` protocol in `iso_assistant.llm` is structurally separate from `AbstractLLMProvider` in `iso_assistant.ai`. No cross-dependency from `llm` to `ai`.
- **Compilation separate from execution** — `WorkflowCompiler` produces an immutable `CompiledPlan` with no handlers or state; `SequentialWorkflowExecutor` consumes the plan at runtime.
- **Deterministic document processing** — Text normalization, chunking, and offset computation are all deterministic with no randomization.
- **Provider-independent LLM abstraction** — `LLMClient` protocol with `LLMRequest`/`LLMResponse` canonical models; any backend satisfying the protocol can be plugged in.
- **Fake LLM for offline testing** — `FakeLLMClient` enables deterministic tests without network, SDK, or API keys.
- **OpenAI provider integration (SDK only, not verified live)** — `OpenAIAdapter` wraps the OpenAI Responses API, mapping to the canonical contract. No real OpenAI API invocation has been verified in this codebase.
- **Verification over trust** — `LLMDocumentAnalyzer` verifies `source_quote` against chunk text and computes offsets itself; it does not trust offsets, quotes, or source metadata from the LLM.
- **Explicit task registration with a bootstrap factory** — `TaskRegistry` is populated through explicit `register()` calls; `create_default_registry()` (`automation/bootstrap.py`) provides the application composition root. There is no magic auto-discovery.

No new architectural decisions beyond those above are attributed to the project in this document.

---

## 8. Current Status

| Phase | Name | Status |
|---|---|---|
| 6.1 | Core Contracts & Task Registry | Completed |
| 6.2 | Workflow Definition & DAG Validation | Completed |
| 6.3 | Workflow Execution Engine | Completed |
| 6.4 | ISO 27001 Integration | Completed |
| 6.5 | LLM Integration | Completed |
| 6.6 | Application Runtime & Workflow Integration | Implemented (TASK 6.1.8–6.1.14); schedules/domain-events still Planned |

**Phase 6.6 (as built)** — service layer, persistence, history, concurrency isolation, recovery and
the Automation Center UI are implemented (see §2.6). The target-spec "6.6 Schedules & Domain Events"
(`AUTOMATION_ENGINE_SPECIFICATION.md` §20) is a **separate, still-planned** milestone.

---

## 9. Phase 6.6 — Schedules & Domain Events (target, still Planned)

The target-spec milestone 6.6 (persisted schedules, domain events/outbox, deduplication, trigger
security) is **Planned**, not implemented. No scheduler, queue, or event bus exists in the current
code. The as-built 6.6 work (service/persistence/history/recovery/UI) is documented in §2.6 and
`../IMPLEMENTATION_STATUS.md` §3.3.

The following candidate directions remain **open** (not committed) for the schedules/events milestone:

1. **Schedules** — persisted schedules with timezone handling.
2. **Domain events / outbox** — reliable dispatch and deduplication.
3. **Trigger security** — authorization for event/schedule-triggered runs.

The earlier candidate directions (runtime composition, task bootstrap, end-to-end document workflow,
application/API integration, runtime integration tests) are now **done** (see §2.6) and are no longer
listed as open.

---

## 10. Known Limitations and Future Work

The following are known limitations of the current implementation, not defects:

- **Live OpenAI tests require opt-in and credentials** — `tests/integration/llm_live/` tests are not run by default and require `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1` plus valid OpenAI credentials. Actual OpenAI API invocation has not been verified with a real key.
- **Fake LLM evaluation does not confirm real model quality** — Offline regression tests using `FakeLLMClient` verify pipeline integration, not the accuracy or quality of a real OpenAI model on real documents.
- **Application runtime, persistence and UI are now implemented** — the Automation Service Layer, DB persistence of runs, workflow history, recovery and the Automation Center UI exist (TASK 6.1.8–6.1.14, see §2.6). What remains absent is a **worker/queue runtime**: execution is synchronous and in-process.
- **Task registration uses an explicit bootstrap factory** — `create_default_registry()` registers the built-in handlers; there is no magic auto-discovery.
- **Async, parallel execution, retry, and checkpointing are out of scope** — the engine is sequential and in-memory; `RetryPolicy` is declared but not acted upon. No worker process, queue, or scheduler exists.
- **Exception safety not fully guaranteed** — LLM exception messages may contain provider-specific information (e.g. exception type names). Callers should not assume exceptions are completely free of provider-specific content.

---

## Appendix: Source Files Reference

### Core Engine
- `src/iso_assistant/automation/contracts.py` — `ExecutionContext`, `TaskHandler`, `RetryPolicy`, `TaskMetadata`, `TaskMetadataDTO`
- `src/iso_assistant/automation/errors.py` — `AutomationError`, `DocumentAnalyzerError`, `InvalidDocumentFindingError`, registry errors
- `src/iso_assistant/automation/registry/task_registry.py` — `TaskRegistry`
- `src/iso_assistant/automation/workflow/models.py` — `LiteralInput`, `NodeOutputReference`, `InputEntry`, `WorkflowEdge`, `WorkflowNode`, `WorkflowDefinition`
- `src/iso_assistant/automation/workflow/validation.py` — `WorkflowValidator`, `ValidationResult`
- `src/iso_assistant/automation/workflow/compiler.py` — `WorkflowCompiler`, `CompiledNode`, `CompiledPlan`
- `src/iso_assistant/automation/workflow/errors.py` — Workflow error hierarchy
- `src/iso_assistant/automation/execution/state.py` — `WorkflowExecutionState`, `NodeExecutionState`, `ExecutionResult`, `ExecutionErrorInfo`
- `src/iso_assistant/automation/execution/input_resolver.py` — `InputResolver`
- `src/iso_assistant/automation/execution/sequential_executor.py` — `SequentialWorkflowExecutor`
- `src/iso_assistant/automation/execution/errors.py` — Execution error types

### ISO 27001 Tasks
- `src/iso_assistant/automation/tasks/iso27001/__init__.py` — Package exports
- `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` — `extract_document_handler`, `DOCUMENT_EXTRACTION_METADATA`
- `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` — `prepare_document_text`, `DOCUMENT_TEXT_PREPARATION_METADATA`
- `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` — `chunk_document_text`, `DOCUMENT_TEXT_CHUNKING_METADATA`
- `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` — `DocumentChunk`, `DocumentChunkBatch`
- `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` — `FindingType`, `DocumentAnalyzer`, `DocumentFinding`, `DocumentAnalysisInput/Output`, `analyze_document_handler`, `DOCUMENT_ANALYSIS_METADATA`, `register_analyzer`
- `src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py` — `LLMDocumentAnalyzer`

### LLM Layer
- `src/iso_assistant/llm/__init__.py` — Package exports
- `src/iso_assistant/llm/contracts.py` — `LLMRequest`, `LLMResponse`, `LLMClient`
- `src/iso_assistant/llm/exceptions.py` — `LLMError` hierarchy
- `src/iso_assistant/llm/fake.py` — `FakeLLMClient`
- `src/iso_assistant/llm/openai_adapter.py` — `OpenAIAdapter`

### Parallel (separate) Layer
- `src/iso_assistant/ai/__init__.py`, `client.py`, `provider_base.py`, `schemas.py`, `errors.py` — `AIClient`, `AbstractLLMProvider`, `MockLLMProvider`, `OllamaProvider` (no dependency from `llm`)

### Test Fixtures
- `tests/fixtures/llm_evaluation/metrics.py` — `compute_metrics()`
- `tests/fixtures/llm_evaluation/iso_policy_sample.json` — 4 findings
- `tests/fixtures/llm_evaluation/iso_access_control_sample.json` — 6 findings
- `tests/fixtures/llm_evaluation/iso_incident_management_sample.json` — 5 findings

### Test Files
- `tests/unit/llm/test_contracts.py`, `test_exceptions.py`, `test_fake.py`, `test_openai_adapter.py`, `test_evaluation_dataset.py`
- `tests/integration/llm/test_llm_evaluation_regression.py`, `test_openai_adapter_integration.py`
- `tests/unit/automation/tasks/test_document_*.py`, `test_llm_document_analyzer.py`
- `tests/unit/automation/workflow/test_*.py`
- `tests/unit/automation/execution/test_*.py`
- `tests/unit/automation/test_task_registry.py`

---

*This document describes the real state of the repository as of the current source snapshot. No planned functionality is described as implemented.*
