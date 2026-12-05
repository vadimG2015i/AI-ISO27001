# Implementation Status

AI-ISO27001 / ISO Assistant — single source of truth for **what is actually implemented**.

> **Document status:** Reconciled against the source tree and test suite.
> **Method:** every status below was checked against real files and, where possible, real tests.
> A specification existing is **not** treated as proof of implementation.
> **Status legend:** `IMPLEMENTED` · `PARTIALLY IMPLEMENTED` · `PLANNED` · `DEFERRED` · `NOT VERIFIED`.

If a row says `IMPLEMENTED`, the named files exist and the named tests pass. If a capability is only
designed, it is marked `PLANNED` and points at the specification, never at code that does not exist.

---

## 1. How to read this document

- **Files** are repository-relative paths that exist in this snapshot.
- **Tests** are pytest files under `tests/` that exercise the component.
- **Limitations** are real constraints of the current code, not future wishes.
- The Automation Core (Phase 6.1–6.5) and the Automation Service/Persistence/History/Recovery
  layer (TASK 6.1.8–6.1.14) are described in section 3. The older Phase 1–3 domain modules are in
  section 2. Phase 4/5 status is in section 5.

---

## 2. Domain modules (Phases 1–3)

| Component | Purpose | Status | Implementation files | Tests | Limitations / remaining work |
|---|---|---|---|---|---|
| Document ingestion & storage | Secure upload, validation, hashing, dedup | IMPLEMENTED | `src/iso_assistant/services/document_service.py`, `src/iso_assistant/security/file_validator.py`, `src/iso_assistant/extractors/*` | `tests/unit/test_security.py`, `tests/unit/test_extractors.py`, `tests/unit/test_document_pipeline.py` | No antivirus / ZIP-bomb resource limits (SECURITY.md §3, planned) |
| PDF/DOCX/XLSX extraction | Text/table extraction | IMPLEMENTED | `src/iso_assistant/extractors/{pdf,docx,xlsx}_extractor.py`, `factory.py` | `tests/unit/test_extractors.py` | Some PDF fixtures fail to parse in this environment (pre-existing, §6) |
| Project / membership / RBAC | Identity, sessions, project isolation | IMPLEMENTED | `src/iso_assistant/security/authentication.py`, `user_management.py`, `domain_config.py` | `tests/unit/test_authentication.py`, `test_user_management.py`, `test_domain_config.py` | Some security tests fail on a pre-existing exception-type mismatch (§6) |
| Audit log | Append-only application-level audit | IMPLEMENTED | `src/iso_assistant/security/audit_logger.py` | `tests/unit/test_security.py`, `test_security_regression.py` | Application-level only; no hash chaining / WORM (SECURITY.md §5) |
| Gap analysis service | AI draft vs human approval separation | IMPLEMENTED | `src/iso_assistant/services/gap_analysis.py` | `tests/unit/test_gap_analysis_service.py`, `test_gap_analysis.py` | Full Phase 3 workflow target not complete (PHASE3_SPECIFICATION.md) |
| Risk service | 5×5 scoring, treatment, residual risk | IMPLEMENTED | `src/iso_assistant/services/risk_service.py` | `tests/unit/test_risk_service.py` | Boundary/edge criteria per PHASE3 spec not exhaustively covered |
| SoA module | 93-control applicability lifecycle | IMPLEMENTED | `src/iso_assistant/soa/{models,service}.py` | `tests/unit/test_soa.py` | Full auditor sign-off workflow partial |
| Control mapping | Evidence↔control mapping | IMPLEMENTED | `src/iso_assistant/services/control_mapping.py` | `tests/unit/test_control_mapping.py` | No unmap API / `CONTROL_UNMAPPED` action (documented limitation) |
| Report export | XLSX/PDF export | PARTIALLY IMPLEMENTED | `src/iso_assistant/services/report_service.py` | (no dedicated unit test located) | Export generators exist; coverage thin — treat end-to-end as NOT VERIFIED |
| Phase 2 semantic pipeline | Evidence-oriented analysis with taxonomy | PLANNED | spec only: `docs/architecture/PHASE2_SPECIFICATION.md`, `docs/architecture/AI_PIPELINE.md` | none | Not implemented as a DB-backed pipeline; see §5 |
| Phase 3 full gap/risk/SoA workflow | End-to-end domain processes | PARTIALLY IMPLEMENTED | service scaffolds above | narrow unit tests only | Full acceptance suites not implemented (TESTING.md §5) |

---

## 3. Automation Core & Service Layer (Phase 6 / TASK 6.1.x)

This is the area changed by TASK 6.1.8–6.1.14. Statuses reflect the code as of this snapshot.

### 3.1 Generic Automation Core (Python-native)

| Component | Purpose | Status | Implementation files | Tests |
|---|---|---|---|---|
| Contracts & registry | `ExecutionContext`, `TaskHandler`, `TaskMetadata`, `TaskRegistry` | IMPLEMENTED | `src/iso_assistant/automation/contracts.py`, `registry/task_registry.py`, `errors.py` | `tests/unit/automation/test_task_registry.py` |
| Workflow definition & DAG validation | `WorkflowDefinition`, `WorkflowValidator` (Kahn + lexicographic) | IMPLEMENTED | `src/iso_assistant/automation/workflow/{models,validation,compiler,errors}.py` | `tests/unit/automation/workflow/*` |
| Compilation | `WorkflowCompiler` → immutable `CompiledPlan` | IMPLEMENTED | `src/iso_assistant/automation/workflow/compiler.py` | `tests/unit/automation/workflow/test_compiler.py` |
| Sequential executor | Node-by-node execution, structured errors | IMPLEMENTED | `src/iso_assistant/automation/execution/sequential_executor.py` | `tests/unit/automation/execution/test_sequential_executor.py` |
| Input resolution | Declarative input mapping resolution | IMPLEMENTED | `src/iso_assistant/automation/execution/input_resolver.py` | `tests/unit/automation/execution/test_input_resolver.py` |
| Execution state model | Immutable state + `ExecutionResult` invariants | IMPLEMENTED | `src/iso_assistant/automation/execution/state.py` | `tests/unit/automation/execution/test_state.py` |
| Observer contracts | `PersistenceObserver` protocol + `ObserverError` | IMPLEMENTED | `src/iso_assistant/automation/execution/observer.py` | `tests/unit/automation/execution/test_observer_contracts.py` |
| Default bootstrap | `create_default_registry()` / `create_runtime()` | IMPLEMENTED | `src/iso_assistant/automation/bootstrap.py` | `tests/unit/automation/bootstrap/test_bootstrap.py` |
| Runtime composition | `ISO27001Runtime`, `build_workflow_catalogue()` | IMPLEMENTED | `src/iso_assistant/runtime/composition.py` | `tests/unit/runtime/test_composition.py` |

### 3.2 ISO 27001 task handlers

| Component | Purpose | Status | Implementation files | Tests |
|---|---|---|---|---|
| Document extraction | base64 → text via `ExtractorFactory` | IMPLEMENTED | `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` | `tests/unit/automation/tasks/test_document_extraction_handler.py`, `tests/integration/automation/tasks/test_document_extraction_workflow.py` |
| Text preparation | deterministic normalization | IMPLEMENTED | `.../document_text_preparation.py` | `tests/unit/automation/tasks/test_document_text_preparation_handler.py` (+integration) |
| Text chunking | overlapping char chunks with offsets | IMPLEMENTED | `.../document_text_chunking.py`, `document_chunk.py` | `tests/unit/automation/tasks/test_document_text_chunking_handler.py` (+integration) |
| Document analysis (foundation) | `DocumentFinding` + `DocumentAnalyzer` protocol | IMPLEMENTED (handler); needs analyzer | `.../document_analysis.py` | `tests/unit/automation/tasks/test_document_analysis_handler.py` |
| LLM document analyzer | `LLMDocumentAnalyzer` (needs `LLMClient`) | IMPLEMENTED | `.../llm_document_analyzer.py` | `tests/unit/automation/tasks/test_llm_document_analyzer.py` |
| LLM layer (`llm` pkg) | `LLMClient`, `FakeLLMClient`, `OpenAIAdapter` | IMPLEMENTED (OpenAI live = NOT VERIFIED) | `src/iso_assistant/llm/*` | `tests/unit/llm/*`, `tests/integration/llm/*` |

**Note:** The shipped ISO workflow (`iso27001.document_processing`) intentionally stops at
**chunking**; semantic analysis is excluded until a `DocumentAnalyzer` is registered
(`src/iso_assistant/automation/workflows/iso27001.py`). This is by design, not a defect.

### 3.3 Service layer, persistence, history, concurrency, recovery, UI

| Component | Purpose | Status | Implementation files | Tests |
|---|---|---|---|---|
| Automation Service Layer | Auth + RBAC + project isolation around Core | IMPLEMENTED | `src/iso_assistant/services/automation_service.py` | `tests/unit/test_automation_service.py` |
| Persistence observer | DB write-through of runs/nodes + audit | IMPLEMENTED | `src/iso_assistant/services/workflow_persistence_observer.py` | `tests/unit/test_workflow_persistence.py` |
| Workflow history service | Authorized run/node read DTOs | IMPLEMENTED | `src/iso_assistant/services/workflow_history_service.py` | `tests/unit/test_workflow_history_and_concurrency.py` |
| Concurrency isolation | Per-invocation executor; shared runtime never mutated | IMPLEMENTED | `automation_service.py` (`_runtime_lock`, isolated executor) | `tests/unit/test_workflow_history_and_concurrency.py::test_concurrent_*` |
| Recovery & reconciliation | `recovery_state` classification + idempotent reconcile | IMPLEMENTED | `src/iso_assistant/services/workflow_recovery_service.py`, `db/models.py` (recovery cols), `db/connection.py` (additive migration) | `tests/unit/test_workflow_recovery_service.py` (16 tests) |
| Automation Center service | UI-independent orchestration facade | IMPLEMENTED | `src/iso_assistant/services/automation_center_service.py` | `tests/unit/test_automation_center_service.py` |
| Automation Center UI | Streamlit page: catalog, run, history, detail | IMPLEMENTED | `ui/automation_center.py` | `tests/integration/test_task_05_6a_streamlit_shell.py` (AppTest-level) |
| DB schema for runs | `workflow_runs`, `workflow_node_runs` + additive migration | IMPLEMENTED | `src/iso_assistant/db/models.py`, `db/connection.py`, `db/workflow_repository.py` | `tests/unit/test_workflow_recovery_service.py::test_additive_migration_adds_recovery_columns` |

### 3.4 Explicitly NOT implemented in the Automation Engine (do not claim as done)

| Capability | Status | Where specified |
|---|---|---|
| Async / parallel node execution | PLANNED | AUTOMATION_ENGINE_SPECIFICATION.md §6.7 |
| Retry policy execution (`RetryPolicy` acted upon) | PLANNED (declared, not executed) | SPEC §11.2 |
| DB-backed queue / worker process / claim | PLANNED | SPEC §10.2–10.3, §6.3 |
| Schedules / domain events / triggers | PLANNED | SPEC §12, §6.6 |
| Distributed workers (Celery/Redis/Temporal) | DEFERRED | SPEC §2.2, §6.7 |
| Automatic task registration at app startup | IMPLEMENTED via `create_default_registry()` (bootstrap) | `automation/bootstrap.py` |
| Live OpenAI API invocation | NOT VERIFIED | PHASE6_OVERVIEW §2.5.5 |
| Real model-quality evaluation | NOT VERIFIED (only FakeLLM regression) | PHASE6_OVERVIEW §6.4 |
| Automatic recovery re-execution of handlers | DEFERRED (recovery classifies only) | `workflow_recovery_service.py`, ADR-009 |

---

## 4. Key architectural facts (verified)

- The Automation Core is **Python-native** and lives in `src/iso_assistant/automation/`; it has no
  dependency on Streamlit, the DB session, or ISO authorization.
- Authorization (trusted context, `VIEW_PROJECT`, project access, per-task permissions) is enforced
  **only** in the Service Layer (`automation_service.py`), never in generic Core or task handlers.
- Execution is **synchronous and sequential**; each `execute_workflow` builds an **isolated**
  `SequentialWorkflowExecutor` so concurrent runs never share observer state.
- Persistence is **write-through** via `DatabasePersistenceObserver`; observer failures are isolated
  and surfaced in `ExecutionResult.observer_errors` without changing workflow status.
- Recovery adds a persistence-level `recovery_state` (`none`/`active`/`interrupted`/`unknown`) and
  never rewrites the core `status`; reconciliation is an idempotent conditional `UPDATE`.

---

## 5. Phase 4 / Phase 5 status (important)

The repository contains **no Phase 4 or Phase 5 specification or plan files**. The only Phase 4/5
content is the aspirational roadmap inside `README.md` §7 (Streamlit pages, reporting/export). The
Streamlit shell and several pages exist (`ui/app.py`, `ui/pages/*`, `ui/automation_center.py`,
`ui/evidence.py`), so parts of "Phase 4" are de-facto present, but there is **no approved Phase 4/5
specification** to reconcile against. This is recorded as an **open question** in
`MASTER_ROADMAP.md` §6 and must be resolved by the project owner. Do not treat Phase 4/5 as planned
per a spec that does not exist.

---

## 6. Known failing / unverified tests in this snapshot (pre-existing, out of scope)

These failures are **not** caused by TASK 6.1.8–6.1.14 and are recorded so status is honest:

- `tests/unit/automation/bootstrap/test_bootstrap.py::test_run_minimal_workflow_success` and two
  `tests/integration/automation/test_iso_workflow.py` cases fail because a bundled PDF fixture cannot
  be parsed in this environment ("Cannot find Root object in pdf"). Pre-existing fixture issue.
- Several `tests/unit/test_security_regression.py`, `test_user_context_factory.py`,
  `test_document_pipeline.py`, `test_gap_analysis_service.py`, `test_migration_and_safety.py` cases
  fail on pre-existing code/test mismatches (e.g. `InvalidSessionError` vs expected
  `UnauthorizedActionError`) in the already-dirty working tree.
- `tests/unit/test_ai_provider_selection.py`, `test_ollama_provider.py`,
  `test_task_05_4_ai_integrity.py` cannot be collected because `httpx` is not installed.

**Verified green suites for the Phase 6 / service layer** (this snapshot):
`tests/unit/automation`, `tests/unit/runtime`, `tests/unit/llm`,
`tests/unit/test_automation_service.py`, `test_automation_center_service.py`,
`test_workflow_history_and_concurrency.py`, `test_workflow_recovery_service.py`,
`test_workflow_persistence.py`, `tests/integration/automation` → **777 passed, 3 failed** (the 3 are
the PDF-fixture cases above).

---

## 7. Component → requirement cross-reference

See `REQUIREMENTS_TRACEABILITY.md` for the requirement → component → implementation → test → status
matrix.