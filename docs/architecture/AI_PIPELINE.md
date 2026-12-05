# AI-ISO27001 — AI Pipeline Specification

> **Document Status:** Technical Design Specification (Phase 2)  
> **Repository:** `C:\projects\AI-ISO27001`  
> **Last Updated:** 2026-11-08  
> **Implementation State:** Designed for Phase 2; not yet implemented in code.

---

## 1. Overview and Scope Boundaries

The AI Pipeline in **AI-ISO27001** is responsible for transforming raw extracted document text (`Document.raw_text`) into structured, verifiable facts and audit-grade evidence references with semantic modality and exact source traceability.

> [!NOTE] Runtime Pipeline Stages vs. Development Milestones
> - **Runtime Processing Stages (Stages 2.1–2.6)**: Document the execution sequence for analyzing a single document in runtime (Normalization -> Chunking -> Pre-Filter -> Content Extraction -> Evidence Synthesis -> Hashing & Persistence).
> - **Development Milestones (Milestones 2.1–2.5)**: Document the engineering delivery phases for building the code in [`docs/PHASE2_SPECIFICATION.md`](PHASE2_SPECIFICATION.md) (2.1 Models -> 2.2 Normalizer -> 2.3 Chunker -> 2.4 Extractor -> 2.5 Orchestrator). These are distinct numbering systems.

### 1.1 Strict Scope Boundaries: Phase 2 vs. Phase 3
To preserve modularity and prevent audit hallucinations, the system maintains strict functional separation:

- **Inside Phase 2 Scope (Document Understanding & Content Analysis)**:
  - Text normalization, structure extraction, and section hierarchy preservation.
  - Semantic chunking with precise multi-format coordinates (pages, sheets, tables, sections).
  - Orthogonal semantic modality extraction (obligations, prohibitions, recommendations, permissions, declarative facts, negation polarity, temporal status, exceptions).
  - Evidence synthesis categorizing statements into a multi-dimensional audit taxonomy (`finding_category`, `evidence_type`, `verification_status`, `verification_scope`).
  - Concurrent analysis reservation via `BEGIN IMMEDIATE`, worker lease ownership protocol (`lease_token`), atomic Transaction C validation, and stale runs recovery.
- **Outside Phase 2 Scope (Belongs Strictly to Phase 3: Gap Analysis & ISO Mapping)**:
  - Automated mapping of findings to specific ISO/IEC 27001:2022 clauses (Clauses 4–10) or Annex A controls (93 controls).
  - Injecting target ISO control guidance or compliance evaluation rules into prompts.
  - Synthesizing compliance verdicts (e.g., "Compliant", "Non-Compliant", "Partially Compliant").
  - Risk assessment (ISO 27005) and Statement of Applicability (SoA) management.

---

### Phase 2 → Phase 3 handoff

Phase 2 ends with versioned findings and evidence references. It does not decide ISO conformity, calculate project gap status, create risk acceptance decisions, or approve SoA applicability. Phase 3 consumes the evidence pool and maps it to the versioned control catalog; a missing mention in one document is not itself a deficiency. See [`PHASE3_SPECIFICATION.md`](PHASE3_SPECIFICATION.md) for the domain workflow.

## 2. Pipeline Execution Stages (Runtime Processing 2.1–2.6)

Phase 2 processes documents through a multi-stage deterministic runtime pipeline:

```
                  Document.raw_text (Extracted in Phase 1)
                                     │
                                     ▼
      ┌─────────────────────────────────────────────────────────────┐
      │ Stage 2.1: Document Normalization & Classification          │
      │ - Standardizes whitespace and Markdown tables               │
      │ - Identifies document type (Policy, Report, Log, etc.)      │
      └──────────────────────────────┬──────────────────────────────┘
                                     │ Normalized text & structure
                                     ▼
      ┌─────────────────────────────────────────────────────────────┐
      │ Stage 2.2: Semantic Chunking & Coordinate Localization      │
      │ - Chunk size: 1200 chars / Overlap: 150 chars (Design Dec.) │
      │ - Preserves page_number, sheet_name, table_index, breadcrumb│
      │ - Yields DocumentChunk entities                             │
      └──────────────────────────────┬──────────────────────────────┘
                                     │ Chunks with context
                                     ▼
      ┌─────────────────────────────────────────────────────────────┐
      │ Stage 2.3: Rule Pre-Filter & Lexical Pattern Matching       │
      │ - Deterministic regex & token matching using 'rules-v1'     │
      │ - Filters relevant security, procedural, and factual chunks │
      └──────────────────────────────┬──────────────────────────────┘
                                     │ Pre-filtered candidates
                                     ▼
      ┌─────────────────────────────────────────────────────────────┐
      │ Stage 2.4: Content Extraction (Modality & Facts)            │
      │ - Provider Client: MockLLMProvider (Default) or Ext. LLM    │
      │ - Strictly constrained to Pydantic v2 schemas               │
      │ - Extracts statement_modality, is_negated, temporal_status  │
      │ - Yields ContentFinding entities with [start, end) offsets  │
      └──────────────────────────────┬──────────────────────────────┘
                                     │ Validated findings
                                     ▼
      ┌─────────────────────────────────────────────────────────────┐
      │ Stage 2.5: Evidence Synthesis & Veracity Validation         │
      │ - Maps finding_category -> evidence_type -> status/scope    │
      │ - Multi-level validation: Pydantic, Service, SQLite CHECK   │
      │ - Prevents automatic creation of EVIDENCE_OF_NON_COMPLIANCE │
      │ - Yields EvidenceReference entities                         │
      └──────────────────────────────┬──────────────────────────────┘
                                     │ Findings & Evidence
                                     ▼
      ┌─────────────────────────────────────────────────────────────┐
      │ Stage 2.6: Canonical Hashing & Transactional Persistence    │
      │ - Transaction C starts with BEGIN IMMEDIATE                 │
      │ - Lease Ownership verified INSIDE transaction               │
      │ - Bulk commit of chunks, findings, evidence references      │
      │ - AnalysisRun transitioned to COMPLETED (lease_token=NULL)  │
      │ - Isolated transaction persistence for FAILED status        │
      │ - History preserved on document deletion (ondelete=SET NULL)│
      └─────────────────────────────────────────────────────────────┘
```

---

## 3. Architecture & Module Paths (Planned for Phase 2)

All Phase 2 analysis logic is encapsulated under `src/iso_assistant/analysis/`:

```
src/iso_assistant/analysis/
├── __init__.py
├── normalizer.py             # DocumentNormalizer (Whitespace, headings, tables)
├── classifier.py             # DocumentClassifier (Security document taxonomy)
├── chunker.py                # SemanticChunker (1200 char window / 150 overlap)
├── rules_engine.py           # Canonical rules evaluator (rules-v1)
├── content_extractor.py      # Modality, negation polarity, and fact extraction
├── evidence_synthesizer.py   # EvidenceReference generator & taxonomy validator
├── service.py                # ContentAnalysisService (Orchestrator, locking, retries)
└── schemas.py                # Pydantic v2 domain schemas
```

### Planned Database Entity Mapping (SQLAlchemy 2.0)
Phase 2 components map directly to the database models documented in [`docs/DATABASE.md`](DATABASE.md):
- `AnalysisRun`: Session execution record with versioning, worker lease ownership (`lease_token`, `worker_id`, `heartbeat_at`, `lease_expires_at`), execution timestamps (`created_at`, `started_at`, `finished_at`), lifecycle invariants, and composite hash.
- `DocumentChunk`: Text chunks linked via `analysis_run_id`. Unique `(analysis_run_id, id)` and `(analysis_run_id, sequence_index)`.
- `ContentFinding`: Extracted factual assertions with multi-dimensional modality, exact quote offsets, and composite foreign key `(analysis_run_id, chunk_id)` referencing `DocumentChunk`.
- `EvidenceReference`: Traceable audit evidence with composite foreign keys to `ContentFinding` and `DocumentChunk` ensuring all belong to the same `analysis_run_id`.

---

## 4. Evidence Classification, Human Verification Scope & Matrix

In compliance auditing, statements within policies must never be confused with evidence that controls are actively operating. Furthermore, evidence verification requires strict human accountability and distinct scoping.

### 4.1 Taxonomy Dimensions
The evidence model separates **four distinct, orthogonal dimensions**:
1. `finding_category`: What the text represents (`POLICY_MANDATE`, `OPERATIONAL_CLAIM`, `OPERATIONAL_RECORD`, `PROCESS_DESCRIPTION`, `ORGANIZATIONAL_ROLE`, `EXPLICIT_DEFICIENCY`).
2. `evidence_type`: How the evidence functions in an audit (`EVIDENCE_OF_DESIGN`, `EVIDENCE_OF_CLAIM`, `EVIDENCE_OF_OPERATION`, `EVIDENCE_OF_NON_COMPLIANCE`).
3. `verification_status`: The trust level of the statement (`UNVERIFIED_OPERATION`, `UNVERIFIED_CLAIM`, `EXTRACTED_FROM_ARTIFACT`, `HUMAN_VERIFIED`).
4. `verification_scope`: Scope of human verification (mandatory when `verification_status = HUMAN_VERIFIED`):
   - `DESIGN_AUTHENTICITY`: Human confirmed the policy is genuine, formally approved, and in effect. **Does not prove operational execution.**
   - `OPERATIONAL_EFFECTIVENESS`: Human verified the control is actively operating based on audit artifacts or technical inspection.
   - `NON_COMPLIANCE_CONFIRMATION`: Human confirmed the existence of a control failure or security defect.

### 4.2 Allowed Combinations Matrix

| Source Context | `finding_category` | `evidence_type` | `verification_status` | `verification_scope` | Operational Meaning |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Policy, Procedure, Standard | `POLICY_MANDATE` | `EVIDENCE_OF_DESIGN` | `UNVERIFIED_OPERATION` | `NULL` | Policy design. **Does not prove operation.** |
| Policy Verified by Human Auditor | `POLICY_MANDATE` | `EVIDENCE_OF_DESIGN` | `HUMAN_VERIFIED` | `DESIGN_AUTHENTICITY` | Approved policy verified by human. **Does not prove operation.** |
| Annual Report, Self-Assessment | `OPERATIONAL_CLAIM` | `EVIDENCE_OF_CLAIM` | `UNVERIFIED_CLAIM` | `NULL` | Author statement. Requires verification. |
| Operational Claim Verified by Auditor | `OPERATIONAL_CLAIM` | `EVIDENCE_OF_CLAIM` | `HUMAN_VERIFIED` | `OPERATIONAL_EFFECTIVENESS` | Auditor confirmed claimed control operates in practice. |
| Claimed Non-Compliance Confirmed | `OPERATIONAL_CLAIM` | `EVIDENCE_OF_CLAIM` | `HUMAN_VERIFIED` | `NON_COMPLIANCE_CONFIRMATION` | Auditor confirmed deficiency or gap identified in claim. |
| Ordinary Document Text with Deficiency | `EXPLICIT_DEFICIENCY` | `EVIDENCE_OF_CLAIM` | `UNVERIFIED_CLAIM` | `NULL` | Textual deficiency claim. **Not proof of non-compliance.** |
| Deficiency Claim Verified by Auditor | `EXPLICIT_DEFICIENCY` | `EVIDENCE_OF_CLAIM` | `HUMAN_VERIFIED` | `NON_COMPLIANCE_CONFIRMATION` | Human auditor confirmed textual deficiency claim. |
| Machine Log, SIEM Alert, IdP Export | `OPERATIONAL_RECORD` | `EVIDENCE_OF_OPERATION` | `EXTRACTED_FROM_ARTIFACT` | `NULL` | Primary technical data extracted from machine artifact. |
| Machine Artifact with Failure/Defect | `EXPLICIT_DEFICIENCY` | `EVIDENCE_OF_OPERATION` | `EXTRACTED_FROM_ARTIFACT` | `NULL` | Technical machine evidence of defect. |
| Primary Artifact Verified by Auditor | `OPERATIONAL_RECORD` | `EVIDENCE_OF_OPERATION` | `HUMAN_VERIFIED` | `OPERATIONAL_EFFECTIVENESS` | Human verified the active operation of the control. |
| Non-Compliance Confirmed by Auditor | `EXPLICIT_DEFICIENCY` | `EVIDENCE_OF_NON_COMPLIANCE` | `HUMAN_VERIFIED` | `NON_COMPLIANCE_CONFIRMATION` | Formally confirmed audit non-compliance. |

### 4.3 Multi-Level Validation Architecture
1. **Pydantic Validation**: Validates schema compliance, type safety, character offset interval bounds `[start, end)`, and mandatory fields.
2. **Service-Level Validation**:
   - Automated extraction from ordinary text is prohibited from generating `EVIDENCE_OF_NON_COMPLIANCE` or `HUMAN_VERIFIED`.
   - `HUMAN_VERIFIED` is strictly an independent user action with `verified_by`, `verified_at`, `verification_notes`, and matching `verification_scope`.
   - For `EVIDENCE_OF_DESIGN` + `HUMAN_VERIFIED`, strictly only `verification_scope = DESIGN_AUTHENTICITY` is allowed.
   - For `EVIDENCE_OF_CLAIM` + `HUMAN_VERIFIED`, allowed scopes are `OPERATIONAL_EFFECTIVENESS` and `NON_COMPLIANCE_CONFIRMATION`.
   - For `EVIDENCE_OF_OPERATION` + `HUMAN_VERIFIED`, strictly `verification_scope = OPERATIONAL_EFFECTIVENESS`.
   - For `EVIDENCE_OF_NON_COMPLIANCE`, strictly `verification_status = HUMAN_VERIFIED` and `verification_scope = NON_COMPLIANCE_CONFIRMATION`.
   - Any combination of dimensions outside the matrix raises a service validation exception `EvidenceValidationError`.
3. **Database-Level CHECK Constraints**: Enforces matrix invariants directly in SQLite without NULL-logic loopholes, ensuring unverified records have `verification_scope IS NULL` and verified records possess all mandatory audit columns.

### 4.4 Human Verification Workflow & Preservation
- **Auditor Role & Authority**: Verification operations require an authenticated user with verified audit permissions (`ISMS_AUDITOR`).
- **Isolation from Pipeline**: Automated re-runs in Phase 2 allocate a new `run_version` and insert independent sets of chunks, findings, and evidence references. They never overwrite or mutate existing `AnalysisRun` records or their human-verified evidence.

---

## 5. Multi-Dimensional Semantic Modality

To prevent erroneous conclusions, semantic interpretation is separated into four independent axes:

1. **Statement Modality (`statement_modality`)**:
   - `OBLIGATION`: Strict mandate (*"shall"*, *"must"*, *"обязан"*).
   - `PROHIBITION`: Normative prohibition (*"shall not"*, *"must not"*, *"запрещается"*).
   - `RECOMMENDATION`: Guidance (*"should"*, *"рекомендуется"*).
   - `PERMISSION`: Discretionary permission (*"may"*, *"допускается"*).
   - `DECLARATIVE_FACT`: Factual assertion without normative verbs (*"Logs are retained for 365 days"*).
2. **Polarity / Negation (`is_negated: bool`)**:
   - Indicates grammatical and logical statement polarity (*"MFA is not enabled"* -> `True`, *"Five backup failures were recorded"* -> `False`, *"System uses a vulnerable software version"* -> `False`).
   - **Crucial Distinction**: `is_negated` describes statement polarity and **does not independently establish non-compliance**. It is **not** automatically set to `True` for `EXPLICIT_DEFICIENCY`. A normative prohibition (*"Sharing credentials is prohibited"*) is represented as `statement_modality = PROHIBITION`, `is_negated = False`.
3. **Temporal Status (`temporal_status`)**:
   - `NORMATIVE_CURRENT`: Currently governing rule, standard, or active configuration state.
   - `HISTORICAL_RECORD`: Retrospective historical account (*"In Q3 2024, an external penetration test identified 2 vulnerabilities"*).
4. **Exceptions & Conditions (`has_exception: bool`)**:
   - Set to `True` when the statement contains conditions or escape clauses (*"unless approved by CISO"*, *"except for isolated test environments"*).

---

## 6. Document Chunking & Coordinate Traceability

### 6.1 Chunking Parameters
The pipeline standardizes on character-based chunking with structural boundary awareness:
- **Chunk Size (`chunk_size`)**: `1200` characters.
- **Chunk Overlap (`chunk_overlap`)**: `150` characters.
- **Unit**: Characters (Unicode characters after NFKC normalization).
- *Design Note*: Character-based chunking provides stable, tokenizer-independent alignment for exact string slicing and offset calculation. If future performance testing warrants migrating to token-based windows, this change must be introduced via a new `engine_version` and included in the canonical hash.

All chunking settings are mandatory components of the canonical configuration hash.

### 6.2 Location Precision & Quote Offsets
Source references strictly enforce:
- **Location Precision (`location_precision`)**:
  - `EXACT`: Precise coordinates known (`page_number`, `sheet_name`, or `table_index` combined with `section_breadcrumb`).
  - `SECTION_ONLY`: Section header known, but pagination unavailable (e.g. standard DOCX).
  - `DOCUMENT_ONLY`: Document known, but section hierarchy missing.
  - `UNKNOWN`: Location within document cannot be determined.
- **Character Offsets (`char_offset_start`, `char_offset_end`)**:
  - Offsets are calculated **strictly relative to `DocumentChunk.content`**.
  - Uses standard Python half-open intervals: `[start, end)`.
  - Invariant: `DocumentChunk.content[char_offset_start:char_offset_end] == exact_quote`.
  - If a quote appears multiple times in a chunk and cannot be unambiguously resolved, `char_offset_start` and `char_offset_end` are set to `None`, and `char_offsets_available` is set to `False`. Inventing approximate offsets is prohibited.

---

## 7. Evidence Integrity: Deficiencies vs. Conceptual Absence

The pipeline enforces strict rules regarding missing data:
1. **Explicit Deficiencies (`EXPLICIT_DEFICIENCY`)**:
   - Generated **only** when the text explicitly documents a failure, vulnerability, non-compliance, or missing safeguard (e.g., *"Database audit logging is currently disabled"*).
   - Generates an `EvidenceReference` with `evidence_type = "EVIDENCE_OF_CLAIM"` (or `"EVIDENCE_OF_OPERATION"` if backed by a machine artifact).
2. **Missing Information (Silence in Documents / Non-Action Rule)**:
   - In Phase 2, `INFORMATION_ABSENT` is a conceptual principle, not an entity or database record.
   - If an ingested document does not mention a topic (e.g. a Password Policy does not mention Physical Perimeter Security), the pipeline **must not** generate any finding or deficiency.
   - Evaluating whether missing controls constitute a gap belongs strictly to Phase 3 (Gap Analysis), which compares the aggregate evidence base against the ISO 27001 standard.

---

## 8. Deterministic Hashing, Worker Lease Protocol & Stale Recovery

### 8.1 Hash Composition and Canonical Digest
Every `AnalysisRun` computes a deterministic composite hash:
1. `document_content_hash`: SHA-256 computed on the original, unnormalized extracted text `Document.raw_text.encode("utf-8")` from Phase 1.
   *(Note: `Document.file_hash` is maintained separately as the SHA-256 of the original binary file).*
2. `composite_run_hash`: SHA-256 computed on the canonical JSON digest combining `document_content_hash` and all execution parameters.

```python
import hashlib
import json

# Hash original raw text before Phase 2 normalization
document_content_hash = hashlib.sha256(doc.raw_text.encode("utf-8")).hexdigest()

canonical_config = {
    "analyzer_backend": "RULE_BASED",          # or "MOCK_LLM", "OPENAI", etc.
    "analyzer_version": "1.0.0",
    "chunk_overlap": 150,                       # In characters
    "chunk_size": 1200,                         # In characters
    "document_content_hash": document_content_hash,
    "engine_version": "2.0.0",
    "model_fingerprint": None,                  # Captured for external LLMs
    "normalization_settings": {
        "clean_whitespace": True,
        "preserve_tables": True
    },
    "prompt_version": None,                     # Captured when prompt templates used
    "provider_parameters": {},                  # Generation params (temperature, etc.)
    "ruleset_version": "rules-v1",              # Versioned ruleset identifier
    "schema_version": "1.0.0"
}

canonical_digest = json.dumps(
    canonical_config,
    sort_keys=True,
    separators=(",", ":"),
    ensure_ascii=True
).encode("utf-8")

composite_run_hash = hashlib.sha256(canonical_digest).hexdigest()
```
*(Standard Python deterministic serialization is utilized; no claim of formal RFC 8785 compliance is made).*

> [!WARNING] External Provider Fingerprint Integrity
> For external LLM services, any missing model fingerprint, prompt version, or generation parameter **must not silently be treated as identical to default values**. Missing parameters yield an explicit non-matching configuration digest to avoid invalid cache re-use.

### 8.2 Worker Lease Protocol, Heartbeat Loss & Race Elimination
1. **Lease Token Ownership, Durations & Canonical UTC Time Model**:
   - Each analysis execution is uniquely owned by a worker via a generated `lease_token` (UUID) and `worker_id` (`hostname:pid:uuid`). `worker_id` is maintained permanently across all statuses (`PENDING`, `RUNNING`, `COMPLETED`, `FAILED`) as an audit trail.
   - **Separate Lease Durations**:
     - `LEASE_DURATION_PENDING = 60s`: Granted in Transaction A; expires quickly if worker fails before transition.
     - `LEASE_DURATION_RUNNING = 180s`: Granted at the start of Stage B upon `PENDING -> RUNNING` transition and renewed every 30 seconds via heartbeat.
   - **Write-Lock Acquired Before Deadline Computation**:
     - In all transactions modifying or validating lease state (Transaction A reservation, `PENDING -> RUNNING` transition, heartbeat renewal, Recovery execution, Transaction C completion, and `FAILED` error persistence), the timestamp `:now` is obtained **strictly after acquiring the SQLite write-lock** (`BEGIN IMMEDIATE`). This prevents lease deadline skew caused by queueing delays.
   - **PENDING -> RUNNING Transition**:
     ```sql
     UPDATE analysis_runs
     SET status = 'RUNNING',
         started_at = :now,
         heartbeat_at = :now,
         lease_expires_at = :now + :lease_duration_running
     WHERE id = :run_id 
       AND lease_token = :lease_token 
       AND status = 'PENDING' 
       AND lease_expires_at >= :now;
     ```
     If `rowcount == 0`, worker aborts immediately with `LeaseLostError`.
   - **Unified Canonical UTC Time Model**:
     - SQLite canonical representation: string `YYYY-MM-DD HH:MM:SS.ffffff` in **UTC** (26 characters, without `Z` suffix, matching SQLAlchemy SQLite dialect serialization).
     - SQLAlchemy 2.0 mapping: `UTCDateTime(TypeDecorator)` with `DateTime(timezone=False)` rejecting naive datetimes (`ValueError`) on write and returning explicit `timezone.utc` datetime objects on read.
     - All timestamps (`created_at`, `started_at`, `finished_at`, `heartbeat_at`, `lease_expires_at`, `verified_at`) are generated and compared strictly in UTC. Local time mixing is prohibited.
2. **Heartbeat Protocol & Safe Abort**:
   - Periodic heartbeat updates execute in short dedicated transactions:
     ```sql
     UPDATE analysis_runs 
     SET heartbeat_at = :now, lease_expires_at = :now + :lease_duration_running
     WHERE id = :run_id 
       AND lease_token = :lease_token 
       AND status = 'RUNNING' 
       AND lease_expires_at >= :now;
     ```
   - **Zero Rowcount Check (`rowcount == 0`)**:
     - If `rowcount == 0`, the worker has lost ownership of the lease (the lease already expired or was revoked by Recovery).
     - The worker **must immediately stop execution** and raise `LeaseLostError("Lease expired or revoked; worker lost ownership")`.
     - **No Revival**: Retries cannot revive an expired lease.
   - **Retry Exhaustion on Database Contention (`SQLITE_BUSY`)**:
     - Heartbeat retry (up to 3 retries, exponential backoff with jitter 50–150 ms) applies **only** to transient `SQLITE_BUSY` database lock errors while the local lease has not yet expired.
     - **Safe Abort on Heartbeat Failure**: If heartbeat retries fail, the worker can only continue in-memory processing until its locally recorded `local_lease_expires_at` (UTC deadline). If that deadline passes without successful lease renewal, the worker **must immediately abort execution** and raise `LeaseExpiredError`.
     - **No Token Revival**: Once a lease expires or is invalidated, the worker cannot revive it. Full re-run via a new reservation transaction is required.
3. **Atomic Recovery via `BEGIN IMMEDIATE`**:
   - Recovery opens a transaction with `BEGIN IMMEDIATE` and runs conditional updates for both stale `PENDING` and `RUNNING` runs, recording `finished_at = :now`:
     - For stale `PENDING` runs:
       ```sql
       UPDATE analysis_runs 
       SET status = 'FAILED', 
           processing_error = 'Pending lease expired; worker never started analysis',
           lease_token = NULL,
           lease_expires_at = NULL,
           finished_at = :now
       WHERE id = :run_id AND status = 'PENDING' AND lease_expires_at < :now;
       ```
     - For stale `RUNNING` runs:
       ```sql
       UPDATE analysis_runs 
       SET status = 'FAILED', 
           processing_error = 'Running lease expired; worker heartbeat lost',
           lease_token = NULL,
           lease_expires_at = NULL,
           finished_at = :now
       WHERE id = :run_id AND status = 'RUNNING' AND lease_expires_at < :now;
       ```
   - If `lease_expires_at >= :now`, 0 rows are updated, and recovery does not touch active processes.
4. **Elimination of Race Between Recovery and Transaction C**:
   - Transaction C begins with **`BEGIN IMMEDIATE`**.
   - Verification of `id=:id AND status='RUNNING' AND lease_token=:my_token AND lease_expires_at >= :now` is performed **inside Transaction C**.
   - If recovery acquired lock first and invalidated lease, Transaction C check finds 0 rows, rolls back, and raises `LeaseLostError`.
   - If Transaction C acquired lock first, recovery is blocked until Transaction C commits `status = 'COMPLETED'` and clears `lease_token`.
   - Concurrent successful completion of the same run by both Transaction C and Recovery is physically impossible.
5. **Protected Worker Error Recording (Safe Failure Persistence)**:
   - When an in-memory error occurs on Stage B, worker attempts to record `FAILED` status conditionally:
     ```sql
     UPDATE analysis_runs 
     SET status = 'FAILED',
         processing_error = :error_text,
         lease_token = NULL,
         lease_expires_at = NULL,
         finished_at = :now
     WHERE id = :run_id 
       AND lease_token = :my_token 
       AND status = 'RUNNING' 
       AND lease_expires_at >= :now;
     ```
   - If `rowcount == 0`, lease has already expired or was revoked by Recovery. The old worker is prevented from overwriting the database status or error message recorded by Recovery.

---

## 9. Transactional Boundaries & Relational Integrity

### 9.1 Three Distinct Transactional Stages
1. **Transaction A — Reservation**:
   - Mode: `BEGIN IMMEDIATE`.
   - Actions: Invalidate expired stale `PENDING` and `RUNNING` runs (`lease_expires_at < :now`), check active runs (`lease_expires_at >= :now`), allocate `run_version`, insert `AnalysisRun(PENDING, lease_token, worker_id, created_at=:now, lease_expires_at=:now+LEASE_DURATION_PENDING)`.
   - Finishes with `COMMIT` (releases lock).
2. **Stage B — Memory Analysis Execution**:
   - Actions: Transition `PENDING -> RUNNING` (`started_at=:now, heartbeat_at=:now, lease_expires_at=:now+LEASE_DURATION_RUNNING`), perform normalization, classification, chunking, rules filtering, fact extraction, and evidence synthesis.
   - Periodic updates to `heartbeat_at` and `lease_expires_at` (`WHERE lease_expires_at >= :now`) without holding an open write lock across the analysis.
   - Aborts if `rowcount == 0` or if `local_lease_expires_at` is reached without heartbeat confirmation.
3. **Transaction C — Results Persistence**:
   - Mode: `BEGIN IMMEDIATE`.
   - Inside transaction: validates active lease and `RUNNING` status (`WHERE id=:id AND status='RUNNING' AND lease_token=:my_token AND lease_expires_at >= :now`). If invalid -> `ROLLBACK`, raises `LeaseLostError`.
   - Bulk insert `DocumentChunk`, `ContentFinding`, `EvidenceReference`.
   - Updates `AnalysisRun`: `status = 'COMPLETED'`, `lease_token = NULL`, `lease_expires_at = NULL`, `finished_at = :now`, stats.
   - Finishes with `COMMIT`.

**Failure Handling Across Rollbacks**:
- If an unhandled exception occurs in Stage B or Transaction C:
  1. Transaction C is completely rolled back (`session.rollback()`).
  2. In an **isolated, separate transaction**, the worker updates `AnalysisRun` with lease condition check:
     `UPDATE analysis_runs SET status = 'FAILED', lease_token = NULL, lease_expires_at = NULL, finished_at = :now, processing_error = :err WHERE id = :id AND lease_token = :token AND status = 'RUNNING' AND lease_expires_at >= :now;`
     If `rowcount == 0`, the write is ignored to protect Recovery's diagnosis.
  3. If the DB is locked or disk fails, log via `logging.critical` and raise `AnalysisExecutionError`.

### 9.2 Cross-Run Relational Integrity (Composite Keys)
- `document_chunks`: `UniqueConstraint("analysis_run_id", "id", name="uq_chunk_run_id")`.
- `content_findings`: `ForeignKeyConstraint(["analysis_run_id", "chunk_id"], ["document_chunks.analysis_run_id", "document_chunks.id"], ondelete="CASCADE")` and `UniqueConstraint("analysis_run_id", "id", name="uq_finding_run_id")`.
- `evidence_references`: Composite foreign keys enforcing both `(analysis_run_id, finding_id)` and `(analysis_run_id, chunk_id)` match the parent `AnalysisRun`.
- `PRAGMA foreign_keys = ON;` is enforced on every connection.
- `document_id` is eliminated from child tables, preventing update anomalies.
