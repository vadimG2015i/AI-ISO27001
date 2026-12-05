# Requirements Traceability

Links requirements → architectural component → implementation → tests → status.
A requirement is only "Covered" if a test actually exercises it; partial coverage is stated.

> Status legend: `IMPLEMENTED` · `PARTIAL` · `PLANNED` · `NOT VERIFIED`.
> Verified test counts: see `IMPLEMENTATION_STATUS.md` §6.

---

## 1. Automation Core (Phase 6.1–6.5)

| Req ID | Requirement | Component | Implementation | Tests | Status |
|---|---|---|---|---|---|
| AC-1 | Task contract (ctx + input→output, metadata) | Contracts | `automation/contracts.py` | `tests/unit/automation/test_task_registry.py` | IMPLEMENTED |
| AC-2 | Explicit task registry (versioned) | Registry | `automation/registry/task_registry.py` | `tests/unit/automation/test_task_registry.py` | IMPLEMENTED |
| AC-3 | Workflow definition (DAG, typed mappings) | Workflow models | `automation/workflow/models.py` | `tests/unit/automation/workflow/test_workflow_models.py`, `test_input_mapping.py` | IMPLEMENTED |
| AC-4 | Deterministic DAG validation (Kahn + lexicographic) | Validator | `automation/workflow/validation.py` | `tests/unit/automation/workflow/test_dag_validation.py` | IMPLEMENTED |
| AC-5 | Compilation to immutable plan | Compiler | `automation/workflow/compiler.py` | `tests/unit/automation/workflow/test_compiler.py` | IMPLEMENTED |
| AC-6 | Sequential execution + structured errors | Executor | `automation/execution/sequential_executor.py` | `tests/unit/automation/execution/test_sequential_executor.py` | IMPLEMENTED |
| AC-7 | Input resolution | Resolver | `automation/execution/input_resolver.py` | `tests/unit/automation/execution/test_input_resolver.py` | IMPLEMENTED |
| AC-8 | State model + result invariants | State | `automation/execution/state.py` | `tests/unit/automation/execution/test_state.py` | IMPLEMENTED |
| AC-9 | Observer protocol | Observer | `automation/execution/observer.py` | `tests/unit/automation/execution/test_observer_contracts.py` | IMPLEMENTED |
| AC-10 | Retry policy acted upon | Executor | `contracts.py` (declared) | none | PLANNED |
| AC-11 | Async / parallel execution | Executor | — | none | PLANNED |
| AC-12 | Worker/queue/scheduler | — | — | none | PLANNED |

## 2. ISO 27001 task handlers (Phase 6.4)

| Req ID | Requirement | Component | Implementation | Tests | Status |
|---|---|---|---|---|---|
| ISO-1 | Document extraction (PDF/DOCX/XLSX) | Task handler | `tasks/iso27001/document_extraction.py` | `tests/unit/automation/tasks/test_document_extraction_handler.py`, `tests/integration/automation/tasks/test_document_extraction_workflow.py` | IMPLEMENTED |
| ISO-2 | Text preparation (normalization) | Task handler | `.../document_text_preparation.py` | `tests/unit/automation/tasks/test_document_text_preparation_handler.py` | IMPLEMENTED |
| ISO-3 | Text chunking (overlap + offsets) | Task handler | `.../document_text_chunking.py` | `tests/unit/automation/tasks/test_document_text_chunking_handler.py` | IMPLEMENTED |
| ISO-4 | Analysis foundation (findings + analyzer protocol) | Handler/protocol | `.../document_analysis.py` | `tests/unit/automation/tasks/test_document_analysis_handler.py` | IMPLEMENTED |
| ISO-5 | End-to-end ISO workflow | Workflow def | `automation/workflows/iso27001.py` | `tests/integration/automation/test_iso_document_processing_workflow.py` | IMPLEMENTED (PDF fixture caveat) |
| ISO-6 | Semantic analysis in shipped workflow | Workflow def | excluded by design | — | PLANNED (needs analyzer) |

## 3. LLM layer (Phase 6.5)

| Req ID | Requirement | Component | Implementation | Tests | Status |
|---|---|---|---|---|---|
| LLM-1 | Provider-agnostic `LLMClient` contract | `llm` pkg | `llm/contracts.py` | `tests/unit/llm/test_contracts.py` | IMPLEMENTED |
| LLM-2 | Error hierarchy | `llm` pkg | `llm/exceptions.py` | `tests/unit/llm/test_exceptions.py` | IMPLEMENTED |
| LLM-3 | Deterministic FakeLLMClient | `llm` pkg | `llm/fake.py` | `tests/unit/llm/test_fake.py` | IMPLEMENTED |
| LLM-4 | OpenAIAdapter (SDK) | `llm` pkg | `llm/openai_adapter.py` | `tests/unit/llm/test_openai_adapter.py`, `tests/integration/llm/test_openai_adapter_integration.py` | IMPLEMENTED (mocked SDK) |
| LLM-5 | Live OpenAI invocation | `llm` pkg | `llm/openai_adapter.py` | `tests/integration/llm_live/*` (opt-in) | NOT VERIFIED |
| LLM-6 | Real model-quality evaluation | — | — | FakeLLM regression only | NOT VERIFIED |

## 4. Service layer, persistence, history, concurrency, recovery, UI (TASK 6.1.8–6.1.14)

| Req ID | Requirement | Component | Implementation | Tests | Status |
|---|---|---|---|---|---|
| SVC-1 | Auth + RBAC + project isolation around Core | Service Layer | `services/automation_service.py` | `tests/unit/test_automation_service.py` | IMPLEMENTED |
| SVC-2 | Per-task permission enforcement (fail-closed) | Service Layer | `automation_service.py` (`_require_workflow_permissions`) | `tests/unit/test_automation_service.py` | IMPLEMENTED |
| PER-1 | DB persistence of runs/nodes | Observer | `services/workflow_persistence_observer.py`, `db/models.py` | `tests/unit/test_workflow_persistence.py` | IMPLEMENTED |
| PER-2 | Transactional run/node/audit | Observer | `workflow_persistence_observer.py` (`_transaction`) | `tests/unit/test_workflow_persistence.py`, `test_security.py` | IMPLEMENTED |
| PER-3 | Additive schema migration | DB | `db/connection.py` | `tests/unit/test_workflow_recovery_service.py::test_additive_migration_adds_recovery_columns` | IMPLEMENTED |
| HIS-1 | Authorized history read DTOs | History | `services/workflow_history_service.py` | `tests/unit/test_workflow_history_and_concurrency.py` | IMPLEMENTED |
| HIS-2 | History filters + pagination | History | `workflow_history_service.py` | `tests/unit/test_workflow_history_and_concurrency.py::test_pagination_and_filters` | IMPLEMENTED |
| CON-1 | Concurrency isolation (no event leak) | Service Layer | `automation_service.py` (isolated executor) | `test_workflow_history_and_concurrency.py::test_concurrent_*` | IMPLEMENTED |
| CON-2 | Observer failure isolation | Executor | `sequential_executor.py` (`_notify`) | `test_workflow_history_and_concurrency.py::test_concurrent_observer_failure_isolated` | IMPLEMENTED |
| REC-1 | Recovery classification (none/active/interrupted/unknown) | Recovery | `services/workflow_recovery_service.py` | `tests/unit/test_workflow_recovery_service.py` | IMPLEMENTED |
| REC-2 | Idempotent, concurrency-safe reconcile | Recovery | `workflow_recovery_service.py` (conditional UPDATE) | `test_workflow_recovery_service.py::test_concurrent_reconcile_is_safe`, `test_reconcile_persists_and_is_idempotent` | IMPLEMENTED |
| REC-3 | Recovery never rewrites status / never re-executes | Recovery | `workflow_recovery_service.py` | `test_workflow_recovery_service.py` | IMPLEMENTED |
| UI-1 | Automation Center (catalog/run/history/detail) | UI + facade | `ui/automation_center.py`, `services/automation_center_service.py` | AppTest shell tests | IMPLEMENTED (browser E2E NOT VERIFIED) |
| UI-2 | Recovery state surfaced in history | UI | `ui/automation_center.py` (Recovery column/filter) | AppTest-level | IMPLEMENTED (browser NOT VERIFIED) |

## 5. Domain (Phase 1–3)

| Req ID | Requirement | Component | Implementation | Tests | Status |
|---|---|---|---|---|---|
| DOM-1 | Secure ingestion (validation, hashing, dedup) | Document service | `services/document_service.py`, `security/file_validator.py` | `test_security.py`, `test_extractors.py` | IMPLEMENTED |
| DOM-2 | Gap analysis (AI draft vs human) | Gap service | `services/gap_analysis.py` | `test_gap_analysis_service.py` | IMPLEMENTED |
| DOM-3 | Risk scoring (5×5) | Risk service | `services/risk_service.py` | `test_risk_service.py` | IMPLEMENTED |
| DOM-4 | SoA 93-control lifecycle | SoA | `soa/service.py` | `test_soa.py` | PARTIAL |
| DOM-5 | Phase 2 evidence pipeline (DB-backed) | — | spec only | none | PLANNED |
| DOM-6 | Phase 3 full acceptance suites | services | partial | narrow | PARTIAL |

---

## Coverage notes (honest gaps)
- **AC-10/AC-11/AC-12, ISO-6, DOM-5** are specified but not implemented — no test can cover them.
- **LLM-5/LLM-6** are NOT VERIFIED (no live API run; FakeLLM only).
- **UI-1/UI-2** are covered at AppTest level only; full browser E2E is NOT VERIFIED.
- **ISO-5 / DOM-1** depend on PDF fixtures that fail to parse in this environment (pre-existing).
- **DOM-4** SoA is partial; full auditor sign-off not exhaustively tested.