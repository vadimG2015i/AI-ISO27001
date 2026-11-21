# AI-ISO27001 — System Architecture

> **Document Status:** Architectural Reference Specification  
> **Repository:** `C:\projects\AI-ISO27001`  
> **Last Updated:** 2026-11-08  
> **System State:** Phase 1 baseline implemented; Phase 2 specified; Phase 3 domain workflows specified. Phase 3 service implementations remain incomplete in the supplied snapshot.

---

## 1. High-Level System Overview

The **AI-ISO27001** assistant is designed to automate and accelerate organizational compliance readiness against the **ISO/IEC 27001:2022** standard (Mandatory Management Clauses 4–10 and 93 Annex A controls).

The system enforces a strict layered architecture:
1. **Presentation Layer (Streamlit UI)**: Interactive user journeys for project selection, document ingestion, gap analysis visualization, risk treatment, and audit reports.
2. **Business Service Layer**: Domain coordination including document management, ISO standard catalog evaluation, semantic analysis orchestration, and scoring calculations.
3. **Extraction & Ingestion Engine (Phase 1 Baseline)**: Secure file handling, format detection, magic byte verification, path traversal prevention, and structured text extraction.
4. **AI & Analysis Orchestrator (Phase 2 Specification)**: Multi-layer deterministic semantic evaluation pipeline utilizing a local, offline-by-default `MockLLMProvider` or configurable external LLM backends with strict JSON schemas.
5. **Persistence Layer (SQLAlchemy 2.0 & SQLite)**: ACID-compliant relational storage with foreign key constraints, composite deduplication indexes, application-level append-only audit logging (without OS/disk-level physical immutability claims), and historical analysis retention.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Streamlit Presentation                          │
│   (Upload Dashboard | Gap Analysis Matrix | Risk Register | Reports)   │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                           Service Layer                                │
│   ┌───────────────────────┬──────────────────────┬─────────────────┐   │
│   │   Document Service    │ ContentAnalysisServ. │  Risk Service   │   │
│   │ (Ingestion & Storage) │ (Stages 2.1-2.6 P2)  │ (Matrix & SoA)  │   │
│   └───────────┬───────────┴──────────┬───────────┴────────┬────────┘   │
└───────────────┼──────────────────────┼────────────────────┼────────────┘
                │                      │                    │
                ▼                      ▼                    ▼
┌─────────────────────────┐  ┌──────────────────┐  ┌─────────────────────┐
│    Extractor Engine     │  │  AI Orchestrator │  │ Persistence (SQLite)│
│ ┌─────────────────────┐ │  │ ┌──────────────┐ │  │ ┌─────────────────┐ │
│ │ PDF (pdfplumber)    │ │  │ │ Analysis     │ │  │ │ SQLAlchemy 2.0  │ │
│ ├─────────────────────┤ │  │ │ Pipeline (P2)│ │  │ ├─────────────────┤ │
│ │ DOCX (python-docx)  │ │  │ ├──────────────┤ │  │ │ SQLite DB Engine│ │
│ ├─────────────────────┤ │  │ │ Gap Analysis │ │  │ ├─────────────────┤ │
│ │ XLSX (openpyxl)     │ │  │ │ Engine (P3)  │ │  │ │ Composite FKs & │ │
│ └─────────────────────┘ │  │ ├──────────────┤ │  │ │ CHECK Constr.   │ │
│                         │  │ │ Pydantic v2  │ │  │ ├─────────────────┤ │
│                         │  │ │ Schemas      │ │  │ │ Lease & Log     │ │
│                         │  │ └──────────────┘ │  │ └─────────────────┘ │
└─────────────────────────┘  └──────────────────┘  └─────────────────────┘
                                       │ (Phase 3 Gap Analysis)
                                       ▼
                             ┌───────────────────┐
                             │ ISO 27001:2022 KB │
                             │ 93 Annex A + Cls  │
                             └───────────────────┘
```

---

## 2. Separation of Development Phases

### 2.1 Implemented Baseline (Phase 1)
- **File Validation & Ingestion**:
  - Whitelist validation (`.pdf`, `.docx`, `.xlsx`).
  - Magic byte / signature verification via `file_validator.py`.
  - Path traversal and symlink boundary enforcement (`resolve()` and `is_relative_to(upload_dir)`).
  - Exclusive file creation (`mode="xb"`) to prevent overwriting an existing target; this is not an atomic transaction spanning filesystem and database.
  - SHA-256 deduplication per project.
- **Text & Structure Extraction**:
  - `PDFExtractor`: Text, table extraction, and per-page boundary tracking.
  - `DOCXExtractor`: Paragraph text, headings, tables.
  - `XLSXExtractor`: Sheet names, cell grids, multi-sheet text representation.
- **Persistence Foundation**:
  - SQLite database initialized via SQLAlchemy `Base.metadata.create_all()`.
  - Schema compatibility validation on startup.
  - Core models: `Project`, `Document`, `ISOControl`, `AuditLog`.

### 2.2 Planned Specification (Phase 2)
- **Document Chunking & Structure Preservation**:
  - Hierarchical chunking preserving page, sheet, section, table, and exact character offsets (1200 chars / 150 overlap).
- **Two-Phase Semantic Evaluation**:
  - Deterministic pre-filter using ruleset (`rules-v1`).
  - Structured semantic classification (`MockLLMProvider` fallback or LLM API).
- **Audit-Grade Evidence Taxonomy**:
  - Four orthogonal dimensions: `finding_category`, `evidence_type`, `verification_status`, and `verification_scope`.
  - Separation of Design Intent (`EVIDENCE_OF_DESIGN`), Claims (`EVIDENCE_OF_CLAIM`), and Operation (`EVIDENCE_OF_OPERATION`).
  - Explicit distinction: `EVIDENCE_OF_DESIGN` with `HUMAN_VERIFIED` strictly verifies policy authenticity (`DESIGN_AUTHENTICITY`) and **does not prove operational execution**.
  - `EVIDENCE_OF_NON_COMPLIANCE` restricted to human-confirmed non-compliance (`NON_COMPLIANCE_CONFIRMATION`).
  - Multi-dimensional modality (Obligation, Prohibition, Recommendation, Permission, Fact) with independent statement negation polarity (`is_negated` is not tied to deficiencies).
  - Distinction between explicit control deficiencies (`EXPLICIT_DEFICIENCY`) and silence/absence (no findings created for missing topics).
- **Reproducibility, Worker Lease Protocol & Transactions**:
  - Deterministic composite hashing: `SHA-256(canonical_json(config))` where `document_content_hash = SHA-256(Document.raw_text.encode("utf-8"))`.
  - Unified UTC canonical time model: SQLite standard strings `YYYY-MM-DD HH:MM:SS.ffffff` without `Z` (lexicographically monotonic), mapped via SQLAlchemy `UTCDateTime(TypeDecorator)` rejecting naive datetimes on write and preserving explicit UTC objects on read.
  - Concurrency management via SQLite `BEGIN IMMEDIATE` locks in Transaction A, preventing parallel runs for the same document and parameters.
  - Write-lock precedence: deadlines and timestamps `:now` are computed strictly after acquiring SQLite write-lock across all state-modifying operations.
  - Worker lease ownership (`lease_token`, `worker_id`, `heartbeat_at`, `lease_expires_at`) with separate durations for `PENDING` (60s) and `RUNNING` (180s), with `worker_id` retained permanently across all lifecycle statuses as an audit log trail.
  - Explicit atomic state transition `PENDING -> RUNNING` resetting `lease_expires_at` to `started_at + LEASE_DURATION_RUNNING`.
  - Uniform completion semantics: `finished_at` captures final terminal timestamp for both `COMPLETED` and `FAILED` runs, eliminating false-success ambiguity.
  - Protected error writing: old worker cannot overwrite database state after lease loss or recovery invalidation.
  - Elimination of race conditions: Transaction C opens with `BEGIN IMMEDIATE` and verifies active lease inside the transaction (`WHERE lease_expires_at >= :now`), preventing concurrent recovery collision.
  - Distinct Transactional Boundaries: Transaction A (Reservation), Stage B (Execution with heartbeat requiring `lease_expires_at >= :now`, retry ceiling on `SQLITE_BUSY`, and safe abort on `rowcount == 0` or local deadline), Transaction C (Persistence with BEGIN IMMEDIATE).
  - Stale runs recovery under `BEGIN IMMEDIATE` for both `PENDING` and `RUNNING` where `lease_expires_at < :now` recording `finished_at`.
  - Cross-run relational integrity enforced by composite foreign keys `(analysis_run_id, chunk_id)` and `(analysis_run_id, finding_id)`, with `document_id` normalized to `AnalysisRun`.
  - Separate transactional persistence of `FAILED` status and diagnostics upon rollback.
  - Idempotent re-use of completed runs when `force_reanalysis=False`.
  - History preservation via `ondelete="SET NULL"` on `document_id` and `project_id`, configured with `passive_deletes=True` in ORM to prevent cascade deletion.

---

For the detailed implemented intake behavior and its limitations, see [`PHASE1_SPECIFICATION.md`](PHASE1_SPECIFICATION.md). The Phase 2 runtime and persistence behavior in this document is a target design, not a description of currently available code.

Phase 3 target domain behavior (control mapping, Gap Analysis, Risk Register and SoA) is specified in [`PHASE3_SPECIFICATION.md`](PHASE3_SPECIFICATION.md). Existing Phase 3 service classes in the supplied snapshot contain `NotImplementedError` placeholders; model presence must not be interpreted as completed workflows.

## 3. Data Flow Diagram

```
+---------------------------------------------------------------------------------+
|                               PHASE 1 (INGESTION)                               |
|                                                                                 |
|  Uploaded File                                                                  |
|       │                                                                         |
|       ▼                                                                         |
|  [File Validator] ──> Check Extension, Magic Bytes, Size, Traversal Risk        |
|       │                                                                         |
|       ▼                                                                         |
|  [Storage Engine] ──> Write atomic 'xb' to data/uploads/{project_id}/{hash}.ext |
|       │                                                                         |
|       ▼                                                                         |
|  [Extractor] ───────> PDF / DOCX / XLSX Parser                                  |
|       │                                                                         |
|       ▼                                                                         |
|  [Document Row] ────> Insert into 'documents' (raw_text, extracted_metadata)    |
+---------------------------------------┬-----------------------------------------+
                                        │
                                        ▼
+---------------------------------------------------------------------------------+
|                               PHASE 2 (PLANNED)                                 |
|                                                                                 |
|  Document.raw_text + Document.extracted_metadata                                |
|       │                                                                         |
|       ▼                                                                         |
|  [Transaction A]    ──> BEGIN IMMEDIATE -> Recovery (PENDING & RUNNING) -> Reserve PENDING+lease |
|       │                                                                         |
|       ▼                                                                         |
|  [Semantic Chunker] ──> Generates DocumentChunk (1200 chars, pages, sheets)     |
|       │                                                                         |
|       ▼                                                                         |
|  [Rules Pre-filter] ──> Deterministic Lexical Pattern Matching (rules-v1)       |
|       │                                                                         |
|       ▼                                                                         |
|  [Content Extractor]──> MockLLMProvider / Structured Pydantic Output            |
|       │                 (Modality, Category, Negation, Offsets [start, end))    |
|       ▼                                                                         |
|  [Evidence Synthesis]─> Multi-Level Validation (Pydantic + Service + CHECK)     |
|       │                                                                         |
|       ▼                                                                         |
|  [Transaction C]    ──> BEGIN IMMEDIATE                                         |
|       │                 Verify lease_token & lease_expires_at inside tx         |
|       │                 Bulk commit (Chunks, Findings, EvidenceReferences)      |
|       │                 Update AnalysisRun (COMPLETED, finished_at, lease=NULL) |
|       ▼                                                                         |
|  [Audit Persistence]──> SQLite (History preserved if Document deleted)          |
+---------------------------------------┬-----------------------------------------+
                                        │
                                        ▼ (Output forwarded to Phase 3)
+---------------------------------------------------------------------------------+
|                               PHASE 3 (PLANNED)                                 |
|                                                                                 |
|  EvidenceReferences + ISO 27001:2022 Reference KB                               |
|       │                                                                         |
|       ▼                                                                         |
|  [Gap Analysis Service] ─> Maps Evidence to 93 Annex A Controls & Cls 4-10      |
+---------------------------------------------------------------------------------+
```

---

## 4. Key Architectural Guarantees

1. **Zero External Data Leakage**: Default provider is `MockLLMProvider`, requiring zero outbound network requests and zero paid API tokens.
2. **Audit History Preservation**:
   - Deletion of a source document sets `document_id = NULL` on `AnalysisRun`, leaving the historical analysis intact.
   - Deletion of a project must not silently cascade-destroy audit history: `project_id` uses `ON DELETE SET NULL` with denormalized project/organization snapshots. Full destruction of audit history requires an explicit administrative override procedure.
3. **Idempotence & Worker Lease Safety**:
   - Re-analyzing the same document with identical configuration reuses the existing completed run when `force_reanalysis=False`.
   - Concurrent calls for active runs return `AnalysisInProgressError` to avoid duplicate processing.
   - Re-running with `force_reanalysis=True` allocates a new `run_version` while preserving prior history.
   - Workers execute under a lease protocol with intra-transaction `BEGIN IMMEDIATE` verification in Transaction C, preventing stale workers from overwriting database state.
4. **Data Integrity & Concurrency**:
   - Handled through SQLAlchemy 2.0 sessions with three distinct transactional boundaries (A: Reservation, B: Execution, C: Persistence).
   - Database unique constraints `(document_id, run_version)` and `(analysis_run_id, sequence_index)`, composite foreign keys, and SQLite busy-retry decorators with exponential jitter backoff.
   - Foreign key constraints enabled on every connection (`PRAGMA foreign_keys = ON;`).
