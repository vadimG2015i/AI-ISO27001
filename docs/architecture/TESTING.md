# AI-ISO27001 — Testing & Quality Assurance Strategy

> **Document Status:** Test Documentation & Strategy Specification  
> **Repository:** `C:\projects\AI-ISO27001`  
> **Last Updated:** 2026-11-08  
> **Recorded Test Baseline:** 38 passed, 2 skipped (reported in the supplied project documentation; not rerun as part of this documentation reconciliation).

---

## 1. Overview and Quality Gates

The **AI-ISO27001** project enforces strict quality standards through automated tests, linting, and static analysis:
- **Pytest**: Unit, security, and integration testing.
- **Ruff**: Static code analysis and PEP 8 style formatting.
- **Pip Check**: Dependency graph and version compatibility verification.

### Current Test Execution Command
```bash
pytest -v
ruff check .
pip check
```

---

## 2. Phase 1 Test Results (Implemented & Passing)

The Phase 1 test suite verifies secure ingestion, parser resilience, database initialization, and attack vector mitigations.

### Recorded Status (not independently re-executed for this documentation update):
- Total Tests: **40**
- Passed: **38**
- Skipped: **2** (documented as Windows symlink-creation tests requiring elevated privileges).
- Failed: **0**

Treat these numbers as a historical report from the supplied documentation, not as a fresh test result for the current archive.

### Breakdown of Implemented Unit Tests (`tests/unit/`):
| Test Module | Coverage Scope | Result |
| :--- | :--- | :--- |
| `test_security.py` | Extension validation, MIME/magic byte sniffing, size limits, path sanitization, traversal attacks, symlink escape checks. | Passed (2 skipped on non-admin Windows) |
| `test_extractors.py` | `pdfplumber` text/table extraction, `python-docx` headings/paragraphs, `openpyxl` multi-sheet workbooks, corrupted file handling. | Passed |
| `test_db.py` | Clean DB initialization via `Base.metadata.create_all()`, schema compatibility verification, `UniqueConstraint("project_id", "file_hash")`, repository CRUD. | Passed |

---

## 3. Phase 2 Test Specifications (Planned for Implementation)

When Phase 2 development begins, the following test modules and scenarios will be implemented to validate the Document Understanding & Analysis pipeline.

> [!IMPORTANT] Status: All Phase 2 Tests are PLANNED
> The test modules and suites described below represent formal technical requirements for Phase 2 development. None of them are implemented in the current codebase.

### 3.1 Planned Unit Tests (`tests/unit/`)

1. **`test_chunker.py` (PLANNED)**:
   - Verify character-based chunking with configurable overlap (1200 / 150 chars).
   - Test retention of structural metadata (`page_number`, `sheet_name`, `section_breadcrumb`, `table_index`).
   - Verify character offset calculation `[char_offset_start, char_offset_end)` and fallback to `char_offsets_available = False` for ambiguous repeated phrases.

2. **`test_rules_engine.py` (PLANNED)**:
   - Verify deterministic lexical matching against `rules-v1.json`.
   - Verify canonical JSON serialization and consistent SHA-256 composite hashing.

3. **`test_mock_provider.py` (PLANNED)**:
   - Test structured Pydantic output generation from `MockLLMProvider`.
   - Verify zero-network, offline execution.

4. **`test_evidence_classifier.py` (PLANNED)**:
   - Test strict separation between `finding_category`, `evidence_type`, `verification_status`, and `verification_scope`.
   - Verify taxonomy enforcement:
     - `EVIDENCE_OF_DESIGN` with `UNVERIFIED_OPERATION` (`verification_scope` is NULL);
     - `EVIDENCE_OF_DESIGN` with `HUMAN_VERIFIED` strictly permits `verification_scope = DESIGN_AUTHENTICITY`;
     - `EVIDENCE_OF_DESIGN` with `HUMAN_VERIFIED` does not prove operational execution (rejection of `OPERATIONAL_EFFECTIVENESS` scope);
     - `EVIDENCE_OF_CLAIM` with `UNVERIFIED_CLAIM`;
     - `EVIDENCE_OF_OPERATION` with `EXTRACTED_FROM_ARTIFACT`;
     - `EVIDENCE_OF_OPERATION` with `HUMAN_VERIFIED` and `OPERATIONAL_EFFECTIVENESS`;
     - `EVIDENCE_OF_NON_COMPLIANCE` exclusively with `HUMAN_VERIFIED` and `NON_COMPLIANCE_CONFIRMATION`.
   - Test rejection of forbidden combinations (e.g. `EVIDENCE_OF_NON_COMPLIANCE` with `UNVERIFIED_CLAIM` or `EVIDENCE_OF_DESIGN` with `EXTRACTED_FROM_ARTIFACT`).
   - Test mandatory fields for `HUMAN_VERIFIED` (`verified_by`, `verified_at`, `verification_notes`, `verification_scope`).
   - Test semantic modality classification (`OBLIGATION`, `PROHIBITION`, `RECOMMENDATION`, `PERMISSION`, `DECLARATIVE_FACT`).
   - Test independent statement negation polarity (`is_negated` independently evaluated, not auto-assigned `True` for `EXPLICIT_DEFICIENCY`).
   - Test distinction between `EXPLICIT_DEFICIENCY` and document silence (no findings created for missing topics).

5. **`test_zip_bomb_protection.py` (PLANNED)**:
   - Rejection of archives exceeding 100 MB uncompressed limit.
   - Rejection of archives with more than 1,000 entries.
   - Rejection of single member exceeding 50 MB.
   - Rejection of compression ratios exceeding 100:1.
   - Rejection of zip entries with directory traversal paths (`..`, absolute paths).
   - Rejection of encrypted/password-protected archives.
   - Graceful handling of corrupted/truncated zip structures.
   - DefusedXML protection against Billion Laughs and external entity expansion.

---

### 3.2 Planned Concurrency, Lease & Transaction Tests (`tests/unit/` & `tests/integration/`)

6. **`test_concurrent_analysis.py` (PLANNED)**:
   - Execute parallel analysis requests across distinct SQLite connections / threads.
   - Verify that when two threads request analysis for the same document and configuration:
     - Only one `AnalysisRun` enters `PENDING` / `RUNNING` with an active `lease_token`.
     - The second thread receives `AnalysisInProgressError` with the active run ID.
     - No duplicate `PENDING` or `RUNNING` rows are created in `analysis_runs`.
   - Verify atomic `run_version` allocation under concurrent load without gaps or collisions.
   - Verify proper retry with exponential jitter backoff on `SQLITE_BUSY`.

7. **`test_force_reanalysis.py` (PLANNED)**:
   - When `force_reanalysis=False`, verify existing `COMPLETED` run is returned immediately without executing pipeline.
   - When `force_reanalysis=True`, verify a new `run_version` is allocated, previous versions are preserved, and historical results remain intact.
   - When `force_reanalysis=True` but another worker is actively running the same analysis (`status IN ('PENDING', 'RUNNING')` with active lease), verify rejection with `AnalysisInProgressError`.

8. **`test_stale_runs.py` (PLANNED)**:
   - Recovery does not terminate an active worker as long as heartbeat is updated within lease window.
   - Recovery invalidates stale `PENDING` run when `lease_expires_at < :now` by updating `status = 'FAILED'`, clearing `lease_token`, recording `finished_at = :now`, and recording diagnostic message.
   - Recovery invalidates stale `RUNNING` run when `lease_expires_at < :now` by updating `status = 'FAILED'`, clearing `lease_token`, recording `finished_at = :now`, and recording diagnostic message.
   - Stale runs are never automatically marked as successful.
   - A new analysis can be started after a stale run is marked as `FAILED`.

9. **`test_worker_lease_lifecycle.py` (PLANNED)**:
   - Verify separate lease durations: `LEASE_DURATION_PENDING = 60s` in Transaction A and `LEASE_DURATION_RUNNING = 180s` upon `PENDING -> RUNNING` transition.
   - Verify transition `PENDING -> RUNNING` updates `started_at`, `heartbeat_at`, and `lease_expires_at` atomically with active lease check.
   - Verify that heartbeat update requires `lease_expires_at >= :now`. If lease has expired, `rowcount == 0` causes immediate worker abort and raises `LeaseLostError`.
   - Verify that a worker never retries heartbeat when `rowcount == 0` (retries cannot revive an expired lease).
   - Verify that a stale worker whose lease expired cannot commit results in Transaction C (intra-transaction verification fails, rolls back, raises `LeaseLostError`).
   - Verify protected error recording: old worker whose lease expired or was revoked by Recovery cannot overwrite database record with its error (`rowcount == 0`).
   - Verify that recovery winning the race before Transaction C causes Transaction C to fail safely.
   - Verify that Transaction C winning the race before recovery causes recovery to no-op safely.
   - Verify that a worker cannot revive an expired or invalidated lease token.
   - Verify that heartbeat cannot update a lease after it has been revoked.
   - Verify that heartbeat retry exhaustion on `SQLITE_BUSY` causes the worker to safely abort upon reaching `local_lease_expires_at`.
   - Verify canonical UTC time model: timestamps stored as `YYYY-MM-DD HH:MM:SS.SSS` without `Z` (lexicographical parity in SQLite), mapped to Python UTC timezone, `finished_at` populated for both `COMPLETED` and `FAILED`.
   - Verify that `COMPLETED` status is always committed atomically with all child chunks and findings.

10. **`test_transaction_boundaries.py` (PLANNED)**:
    - Verify Transaction A commits `PENDING` and lease before heavy analysis (Stage B) begins.
    - Verify Stage B does not hold open SQLite write-lock.
    - Verify Transaction C commits `document_chunks`, `content_findings`, and `evidence_references` together with `AnalysisRun(COMPLETED)` in a single atomic transaction.
    - Verify that interrupting Stage B leaves no orphaned chunks or findings in the database.

11. **`test_failed_persistence.py` (PLANNED)**:
    - Simulate an exception during Stage B or Transaction C.
    - Verify Transaction C rolls back completely (0 chunks/findings persisted).
    - Verify an isolated transaction updates `AnalysisRun`: `status = 'FAILED'`, `lease_token = NULL`, `lease_expires_at = NULL`, `finished_at` populated, `processing_error` populated (only if worker still owns lease).
    - Verify that an expired worker cannot overwrite `FAILED` status or message already set by Recovery.
    - Verify the original `PENDING` record is not lost upon rollback.

12. **`test_database_integrity.py` (PLANNED)**:
    - Test composite foreign keys: verify `content_findings` cannot reference a `chunk_id` from a different `analysis_run_id`.
    - Verify `evidence_references` cannot reference findings or chunks belonging to a different `analysis_run_id`.
    - Test SQLite CHECK constraints:
      - Reject `confidence_score < 0.0` or `confidence_score > 1.0`.
      - Reject invalid enum values in `status`, `statement_modality`, `finding_category`.
      - Reject `HUMAN_VERIFIED` with missing `verified_by`, `verified_at`, `verification_notes` or `verification_scope`.
      - Reject non-null verification audit fields when status is not `HUMAN_VERIFIED`.
      - Test full evidence matrix combinations: reject `EVIDENCE_OF_NON_COMPLIANCE` with `UNVERIFIED_CLAIM`, reject `EVIDENCE_OF_DESIGN` with `OPERATIONAL_EFFECTIVENESS`, verify `EVIDENCE_OF_CLAIM` with `HUMAN_VERIFIED` strictly accepts `OPERATIONAL_EFFECTIVENESS` or `NON_COMPLIANCE_CONFIRMATION`.
      - Reject invalid lifecycle timestamp/lease combinations (e.g. `COMPLETED` with non-null `lease_token`, `RUNNING` with null `started_at`, missing `worker_id` in terminal states).

13. **`test_project_deletion.py` (PLANNED)**:
    - Test document deletion: verify `document_id` becomes `NULL` while `AnalysisRun` and child records survive.
    - Test project deletion: verify `project_id` becomes `NULL` (`ON DELETE SET NULL`), ORM `passive_deletes=True` prevents cascade destruction, and denormalized snapshots preserve `source_project_name` and `source_organization_name`.

14. **`test_analysis_pipeline.py` (PLANNED Integration)**:
    - End-to-end integration flow: Ingest synthetic policy PDF -> Chunk -> Evaluate with `MockLLMProvider` -> Persist run -> Query findings.
    - Verify identical `composite_run_hash` on repeated runs.

---

## 4. Test Environment Guidelines

- **In-Memory SQLite & Temp DBs**: Concurrency and transaction boundary tests must use temporary file-based SQLite databases (with WAL mode enabled) to test realistic multi-connection locking, as `:memory:` databases are connection-isolated.
- **Deterministic Mocking**: All tests must run without external API keys or active internet connections.
- **Windows Symlink Handling**: Tests involving symbolic links must use `pytest.mark.skipif` when running on Windows environments where symlink privileges are restricted.


## 5. Phase 3 test specification (planned; not implemented as a complete workflow)

The supplied snapshot contains limited tests for risk score bands, GapAssessment field separation and SoA Pydantic validation. These do not validate the complete Phase 3 business processes. The full target is defined in [`PHASE3_SPECIFICATION.md`](PHASE3_SPECIFICATION.md).

Required suites before Phase 3 acceptance:

- **Catalog/mapping:** catalog version selection, unknown control rejection, many-to-many mapping, evidence provenance, duplicate/idempotent runs.
- **Gap assessment:** `INFORMATION_ABSENT` vs `EXPLICIT_DEFICIENCY` vs `INSUFFICIENT_EVIDENCE`; no automatic `NON_COMPLIANT`; AI draft never overwrites human approval; review authorization and state transitions.
- **Metrics:** denominator/scope correctness; excluded and not-assessed controls are transparent; no misleading single compliance percentage.
- **Risk:** likelihood/impact boundaries 1..5, score consistency, all risk bands and boundary values, configured criteria, treatment transitions, acceptance authority, residual risk not reduced merely by a planned treatment.
- **SoA:** complete 93-control baseline, uniqueness, mandatory justification, applicability/implementation distinction, approval history.
- **Audit/transactions:** domain mutation and audit event commit or rollback together; audit failure rolls back; actor/time/reason recorded.
- **Concurrency/history:** optimistic locking or equivalent, duplicate request handling, revision preservation, no mutation of approved historical snapshots.
- **Security:** role matrix, unauthorized approval/rejection/acceptance attempts, prompt-injection content treated as data.
- **Migrations:** upgrade from the supplied schema, FK integrity, data preservation, rollback/backup procedure.

Do not mark Phase 3 complete based only on `test_risk_calculation_score_and_levels`, `test_gap_assessment_state_separation` or `test_valid_soa_entry`; these are narrow unit/model checks.

---

## 6. Phase 6 / Automation testing (Implemented)

> **Baseline note:** the "38 passed, 2 skipped" figure in the header is a **historical Phase 1**
> report. For the current Phase 6 / service layer, see the verified counts below (this snapshot).

### 6.1 Verified suites (this snapshot)

Running the automation/service/runtime/LLM suites:

```bash
python -m pytest tests/unit/automation tests/unit/runtime tests/unit/llm \
  tests/unit/test_automation_service.py tests/unit/test_automation_center_service.py \
  tests/unit/test_workflow_history_and_concurrency.py \
  tests/unit/test_workflow_recovery_service.py tests/unit/test_workflow_persistence.py \
  tests/integration/automation -q
```

Result: **777 passed, 3 failed**. The 3 failures are pre-existing PDF-fixture parse errors
(`test_bootstrap.py::test_run_minimal_workflow_success` and two `test_iso_workflow.py` cases —
"Cannot find Root object in pdf"), not regressions of the automation layer.

### 6.2 What each suite covers

| Suite | Scope |
|---|---|
| `tests/unit/automation/**` | contracts, registry, workflow models, DAG validation, compiler, input resolver, sequential executor, state, observer contracts, task handlers |
| `tests/unit/runtime/test_composition.py` | runtime composition & catalogue |
| `tests/unit/llm/**`, `tests/integration/llm/**` | LLM contracts, FakeLLMClient, OpenAIAdapter (mocked SDK), golden-dataset regression |
| `tests/unit/test_automation_service.py` | auth/RBAC/project isolation, per-invocation executor isolation |
| `tests/unit/test_workflow_persistence.py` | DB write-through, node/run persistence, audit |
| `tests/unit/test_workflow_history_and_concurrency.py` | history DTOs, filters, concurrency isolation |
| `tests/unit/test_workflow_recovery_service.py` | recovery classification, idempotent reconcile, concurrency, additive migration |
| `tests/integration/automation/**` | end-to-end ISO document workflow (extraction→prep→chunk) |

### 6.3 Not covered / NOT VERIFIED

- **Live OpenAI calls** — `tests/integration/llm_live/` require `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1`
  and real credentials; not run by default.
- **Browser E2E of the Automation Center** — AppTest-level only; full browser session NOT VERIFIED.
- **`httpx`-dependent suites** (`test_ai_provider_selection.py`, `test_ollama_provider.py`,
  `test_task_05_4_ai_integrity.py`) cannot be collected in this environment (dependency absent).
