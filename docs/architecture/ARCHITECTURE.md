# AI-ISO27001 --- System Architecture

> **Document Status:** Architectural Reference Specification  

> **Repository:** `C:\projects\AI-ISO27001`  

> **Last Updated:** 2026-11-08  

> **System State:** Phase 1 baseline implemented; Phase 2
specified; Phase 3 domain workflows specified. Phase 3 service
implementations remain incomplete in the supplied snapshot.

---

> **CANONICAL STATUS NOTICE (documentation reconciliation).**
> This document is the **canonical** system-architecture reference. For the
> authoritative, code-verified component status see
> [`../IMPLEMENTATION_STATUS.md`](../IMPLEMENTATION_STATUS.md); for the unified
> plan see [`../MASTER_ROADMAP.md`](../MASTER_ROADMAP.md).
>
> **Since this text was written, the Automation layer (Phase 6 / TASK 6.1.8–6.1.14)
> has been implemented:** Automation Service Layer, DB persistence of workflow runs,
> workflow history, concurrency isolation, recovery/reconciliation, and the
> Automation Center UI. Statements below that describe the Automation Center,
> persistence, history, or service layer as "not implemented" are **superseded** —
> see `IMPLEMENTATION_STATUS.md` §3. The Phase 2 semantic pipeline and the full
> Phase 3 acceptance suites remain **planned/partial**.

---

## 1. High-Level System Overview

The **AI-ISO27001** assistant is designed to automate and
accelerate organizational compliance readiness against the **ISO/IEC
27001:2022** standard (Mandatory Management Clauses 4--10 and 93
Annex A controls).

The system enforces a strict layered architecture:

1. **Presentation Layer (Streamlit UI)**: Interactive user
journeys for project selection, document ingestion, gap analysis
visualization, risk treatment, and audit reports.

2. **Business Service Layer**: Domain coordination including
document management, ISO standard catalog evaluation, semantic analysis
orchestration, and scoring calculations.

3. **Extraction & Ingestion Engine (Phase 1 Baseline)**: Secure
file handling, format detection, magic byte verification, path traversal
prevention, and structured text extraction.

4. **AI & Analysis Orchestrator (Phase 2 Specification)**:
Multi-layer deterministic semantic evaluation pipeline utilizing a
local, offline-by-default `MockLLMProvider` or configurable external
LLM backends with strict JSON schemas.

5. **Persistence Layer (SQLAlchemy 2.0 & SQLite)**:
ACID-compliant relational storage with foreign key constraints,
composite deduplication indexes, application-level append-only audit
logging (without OS/disk-level physical immutability claims), and
historical analysis retention.

```

┌────────────────────────────────────────────────────────────────────────┐

│                        Streamlit Presentation                        
 │

│   (Upload Dashboard | Gap Analysis Matrix | Risk Register |
Reports)   │

└──────────────────────────────────┬─────────────────────────────────────┘

                                   │

                                   ▼

┌────────────────────────────────────────────────────────────────────────┐

│                           Service Layer                              
 │

│   ┌───────────────────────┬──────────────────────┬─────────────────┐  
│

│   │   Document Service    │ ContentAnalysisServ. │  Risk Service   │  
│

│   │ (Ingestion & Storage) │ (Stages 2.1-2.6 P2)  │ (Matrix & SoA)  │  
│

│   └───────────┬───────────┴──────────┬───────────┴────────┬────────┘  
│

└───────────────┼──────────────────────┼────────────────────┼────────────┘

                │                      │                    │

                ▼                      ▼                    ▼

┌─────────────────────────┐  ┌──────────────────┐
 ┌─────────────────────┐

│    Extractor Engine     │  │  AI Orchestrator │  │ Persistence
(SQLite)│

│ ┌─────────────────────┐ │  │ ┌──────────────┐ │  │ ┌─────────────────┐
│

│ │ PDF (pdfplumber)    │ │  │ │ Analysis     │ │  │ │ SQLAlchemy 2.0  │
│

│ ├─────────────────────┤ │  │ │ Pipeline (P2)│ │  │ ├─────────────────┤
│

│ │ DOCX (python-docx)  │ │  │ ├──────────────┤ │  │ │ SQLite DB Engine│
│

│ ├─────────────────────┤ │  │ │ Gap Analysis │ │  │ ├─────────────────┤
│

│ │ XLSX (openpyxl)     │ │  │ │ Engine (P3)  │ │  │ │ Composite FKs & │
│

│ └─────────────────────┘ │  │ ├──────────────┤ │  │ │ CHECK Constr.   │
│

│                         │  │ │ Pydantic v2  │ │  │ ├─────────────────┤
│

│                         │  │ │ Schemas      │ │  │ │ Lease & Log     │
│

│                         │  │ └──────────────┘ │  │ └─────────────────┘
│

└─────────────────────────┘  └──────────────────┘
 └─────────────────────┘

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

  - Path traversal and symlink boundary enforcement (`resolve()` and
`is_relative_to(upload_dir)`).

  - Exclusive file creation (`mode="xb"`) to prevent overwriting an
existing target; this is not an atomic transaction spanning filesystem
and database.

  - SHA-256 deduplication per project.

- **Text & Structure Extraction**:

  - `PDFExtractor`: Text, table extraction, and per-page boundary
tracking.

  - `DOCXExtractor`: Paragraph text, headings, tables.

  - `XLSXExtractor`: Sheet names, cell grids, multi-sheet text
representation.

- **Persistence Foundation**:

  - SQLite database initialized via SQLAlchemy
`Base.metadata.create_all()`.

  - Schema compatibility validation on startup.

  - Core models: `Project`, `Document`, `ISOControl`,
`AuditLog`.

### 2.2 Planned Specification (Phase 2)

- **Document Chunking & Structure Preservation**:

  - Hierarchical chunking preserving page, sheet, section, table, and
exact character offsets (1200 chars / 150 overlap).

- **Two-Phase Semantic Evaluation**:

  - Deterministic pre-filter using ruleset (`rules-v1`).

  - Structured semantic classification (`MockLLMProvider` fallback or
LLM API).

- **Audit-Grade Evidence Taxonomy**:

  - Four orthogonal dimensions: `finding_category`, `evidence_type`,
`verification_status`, and `verification_scope`.

  - Separation of Design Intent (`EVIDENCE_OF_DESIGN`), Claims
(`EVIDENCE_OF_CLAIM`), and Operation (`EVIDENCE_OF_OPERATION`).

  - Explicit distinction: `EVIDENCE_OF_DESIGN` with `HUMAN_VERIFIED`
strictly verifies policy authenticity (`DESIGN_AUTHENTICITY`) and
**does not prove operational execution**.

  - `EVIDENCE_OF_NON_COMPLIANCE` restricted to human-confirmed
non-compliance (`NON_COMPLIANCE_CONFIRMATION`).

  - Multi-dimensional modality (Obligation, Prohibition, Recommendation,
Permission, Fact) with independent statement negation polarity
(`is_negated` is not tied to deficiencies).

  - Distinction between explicit control deficiencies
(`EXPLICIT_DEFICIENCY`) and silence/absence (no findings created for
missing topics).

- **Reproducibility, Worker Lease Protocol & Transactions**:

  - Deterministic composite hashing: `SHA-256(canonical_json(config))`
where `document_content_hash =
SHA-256(Document.raw_text.encode("utf-8"))`.

  - Unified UTC canonical time model: SQLite standard strings
`YYYY-MM-DD HH:MM:SS.ffffff` without `Z` (lexicographically
monotonic), mapped via SQLAlchemy `UTCDateTime(TypeDecorator)`
rejecting naive datetimes on write and preserving explicit UTC objects
on read.

  - Concurrency management via SQLite `BEGIN IMMEDIATE` locks in
Transaction A, preventing parallel runs for the same document and
parameters.

  - Write-lock precedence: deadlines and timestamps `:now` are
computed strictly after acquiring SQLite write-lock across all
state-modifying operations.

  - Worker lease ownership (`lease_token`, `worker_id`,
`heartbeat_at`, `lease_expires_at`) with separate durations for
`PENDING` (60s) and `RUNNING` (180s), with `worker_id` retained
permanently across all lifecycle statuses as an audit log trail.

  - Explicit atomic state transition `PENDING -> RUNNING` resetting
`lease_expires_at` to `started_at + LEASE_DURATION_RUNNING`.

  - Uniform completion semantics: `finished_at` captures final
terminal timestamp for both `COMPLETED` and `FAILED` runs,
eliminating false-success ambiguity.

  - Protected error writing: old worker cannot overwrite database state
after lease loss or recovery invalidation.

  - Elimination of race conditions: Transaction C opens with `BEGIN
IMMEDIATE` and verifies active lease inside the transaction (`WHERE
lease_expires_at >= :now`), preventing concurrent recovery collision.

  - Distinct Transactional Boundaries: Transaction A (Reservation),
Stage B (Execution with heartbeat requiring `lease_expires_at >=
:now`, retry ceiling on `SQLITE_BUSY`, and safe abort on `rowcount
== 0` or local deadline), Transaction C (Persistence with BEGIN
IMMEDIATE).

  - Stale runs recovery under `BEGIN IMMEDIATE` for both `PENDING`
and `RUNNING` where `lease_expires_at < :now` recording
`finished_at`.

  - Cross-run relational integrity enforced by composite foreign keys
`(analysis_run_id, chunk_id)` and `(analysis_run_id, finding_id)`,
with `document_id` normalized to `AnalysisRun`.

  - Separate transactional persistence of `FAILED` status and
diagnostics upon rollback.

  - Idempotent re-use of completed runs when `force_reanalysis=False`.

  - History preservation via `ondelete="SET NULL"` on `document_id`
and `project_id`, configured with `passive_deletes=True` in ORM to
prevent cascade deletion.

---

For the detailed implemented intake behavior and its limitations, see
[`PHASE1_SPECIFICATION.md`](PHASE1_SPECIFICATION.md). The Phase 2
runtime and persistence behavior in this document is a target design,
not a description of currently available code.

Phase 3 target domain behavior (control mapping, Gap Analysis, Risk
Register and SoA) is specified in
[`PHASE3_SPECIFICATION.md`](PHASE3_SPECIFICATION.md). Existing Phase
3 service classes in the supplied snapshot contain
`NotImplementedError` placeholders; model presence must not be
interpreted as completed workflows.

## 3. Data Flow Diagram

```

+---------------------------------------------------------------------------------+

|                               PHASE 1 (INGESTION)                    
          |

|                                                                      
          |

|  Uploaded File                                                      
           |

|       │                                                              
          |

|       ▼                                                              
          |

|  [File Validator] ──> Check Extension, Magic Bytes, Size,
Traversal Risk        |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Storage Engine] ──> Write atomic 'xb' to
data/uploads/{project_id}/{hash}.ext |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Extractor] ───────> PDF / DOCX / XLSX Parser                    
             |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Document Row] ────> Insert into 'documents' (raw_text,
extracted_metadata)    |

+---------------------------------------┬-----------------------------------------+

                                        │

                                        ▼

+---------------------------------------------------------------------------------+

|                               PHASE 2 (PLANNED)                      
          |

|                                                                      
          |

|  Document.raw_text + Document.extracted_metadata                    
           |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Transaction A]    ──> BEGIN IMMEDIATE -> Recovery (PENDING &
RUNNING) -> Reserve PENDING+lease |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Semantic Chunker] ──> Generates DocumentChunk (1200 chars,
pages, sheets)     |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Rules Pre-filter] ──> Deterministic Lexical Pattern Matching
(rules-v1)       |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Content Extractor]──> MockLLMProvider / Structured Pydantic
Output            |

|       │                 (Modality, Category, Negation, Offsets
[start, end))    |

|       ▼                                                              
          |

|  [Evidence Synthesis]─> Multi-Level Validation (Pydantic +
Service + CHECK)     |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Transaction C]    ──> BEGIN IMMEDIATE                          
              |

|       │                 Verify lease_token & lease_expires_at inside
tx         |

|       │                 Bulk commit (Chunks, Findings,
EvidenceReferences)      |

|       │                 Update AnalysisRun (COMPLETED, finished_at,
lease=NULL) |

|       ▼                                                              
          |

|  [Audit Persistence]──> SQLite (History preserved if Document
deleted)          |

+---------------------------------------┬-----------------------------------------+

                                        │

                                        ▼ (Output forwarded to Phase 3)

+---------------------------------------------------------------------------------+

|                               PHASE 3 (PLANNED)                      
          |

|                                                                      
          |

|  EvidenceReferences + ISO 27001:2022 Reference KB                    
          |

|       │                                                              
          |

|       ▼                                                              
          |

|  [Gap Analysis Service] ─> Maps Evidence to 93 Annex A Controls &
Cls 4-10      |

+---------------------------------------------------------------------------------+

```

---

## 4. Key Architectural Guarantees

1. **Zero External Data Leakage**: Default provider is
`MockLLMProvider`, requiring zero outbound network requests and zero
paid API tokens.

2. **Audit History Preservation**:

   - Deletion of a source document sets `document_id = NULL` on
`AnalysisRun`, leaving the historical analysis intact.

   - Deletion of a project must not silently cascade-destroy audit
history: `project_id` uses `ON DELETE SET NULL` with denormalized
project/organization snapshots. Full destruction of audit history
requires an explicit administrative override procedure.

3. **Idempotence & Worker Lease Safety**:

   - Re-analyzing the same document with identical configuration reuses
the existing completed run when `force_reanalysis=False`.

   - Concurrent calls for active runs return `AnalysisInProgressError`
to avoid duplicate processing.

   - Re-running with `force_reanalysis=True` allocates a new
`run_version` while preserving prior history.

   - Workers execute under a lease protocol with intra-transaction
`BEGIN IMMEDIATE` verification in Transaction C, preventing stale
workers from overwriting database state.

4. **Data Integrity & Concurrency**:

   - Handled through SQLAlchemy 2.0 sessions with three distinct
transactional boundaries (A: Reservation, B: Execution, C: Persistence).

   - Database unique constraints `(document_id, run_version)` and
`(analysis_run_id, sequence_index)`, composite foreign keys, and
SQLite busy-retry decorators with exponential jitter backoff.

   - Foreign key constraints enabled on every connection (`PRAGMA
foreign_keys = ON;`).

------------------------------------------------------------------------

# 5. Milestone 6.0+ --- Universal Automation Engine

## 5.1 Purpose and scope

The Universal Automation Engine is the execution foundation for
long-running, repeatable, auditable application workflows. It is a
platform capability, not an ISO-specific subsystem.

The engine must allow trusted application tasks to be composed into
versioned workflows and executed independently of the presentation
layer. The first implementation focuses on a reliable sequential
execution foundation. Scheduling, parallel execution, external
integrations, and advanced orchestration are later milestones.

The engine must not be coupled to Streamlit. Streamlit, a future REST
API, and CLI commands are clients of the application layer; they must
not execute task handlers directly.

## 5.2 Architectural principles

1.  **Presentation independence:** the core and worker runtime must run
    without importing Streamlit.
2.  **Domain separation:** the automation core contains no ISO 27001
    business rules. ISO-specific operations are exposed as registered
    task adapters.
3.  **Reuse existing services:** task handlers call existing
    application/domain services. The engine must not duplicate document
    ingestion, AI analysis, gap analysis, risk, or SoA business logic.
4.  **Explicit registration:** only trusted, application-registered
    handlers may execute. Workflow data may select a registered task
    type and version but may not provide Python code, import paths,
    shell commands, or arbitrary expressions.
5.  **Validated contracts:** task inputs, outputs, workflow definitions,
    and execution context are validated at their boundaries.
6.  **Auditable lifecycle:** workflow runs, task runs, attempts, and
    state transitions must be persisted with sufficient history to
    diagnose and reconstruct execution.
7.  **Permission revalidation:** authorization is checked when a run is
    requested and rechecked by the worker at execution time. A queued
    request is not a permanent authorization grant.
8.  **Safe failure and recovery:** retries, lease ownership,
    cancellation, and recovery must never allow a stale worker to
    overwrite newer state.
9.  **Incremental implementation:** begin with a sequential
    single-worker runtime. Do not introduce distributed orchestration
    infrastructure before the database and workload requirements justify
    it.
10. **Minimal dependencies:** reuse the project's existing Python,
    Pydantic, SQLAlchemy, and database stack. New dependencies require
    an explicit architectural reason.

## 5.3 Target logical architecture

``` text
Presentation Layer
  Streamlit UI | Future REST API | CLI
                 |
                 v
Automation Application Layer
  WorkflowService | RunService | AccessPolicy
                 |
                 v
Universal Automation Core
  Task Registry | Workflow Validator | Compiler
  State Machine | Execution Contracts | Executor
                 |
                 v
Worker Runtime
  Claim | Execute | Heartbeat | Retry | Recovery
                 |
        +--------+---------+
        |                  |
        v                  v
Persistence Layer     Registered Task Adapters
  Workflows              ISO / Documents
  WorkflowRuns            AI / Analysis
  TaskRuns                Gap Analysis
  TaskAttempts            Risk / SoA
  ExecutionEvents         Future Integrations
```

The presentation layer calls application services. Application services
validate requests and permissions, create or inspect workflow runs, and
expose safe status information. The worker claims eligible work,
revalidates access, invokes only registered handlers, and persists state
transitions through repositories.

## 5.4 Proposed package boundaries

The following is the target package layout. It is a design boundary, not
a claim that these files already exist.

``` text
src/iso_assistant/automation/
├── __init__.py
├── contracts.py
├── errors.py
├── registry/
│   ├── __init__.py
│   └── task_registry.py
├── workflow/
│   ├── __init__.py
│   ├── definitions.py
│   ├── validator.py
│   └── compiler.py
├── runtime/
│   ├── __init__.py
│   ├── engine.py
│   ├── executor.py
│   ├── state_machine.py
│   └── context.py
├── persistence/
│   ├── __init__.py
│   ├── models.py
│   └── repository.py
├── worker/
│   ├── __init__.py
│   ├── worker.py
│   └── cli.py
├── policies/
│   ├── retry.py
│   └── execution.py
└── tasks/
    ├── __init__.py
    └── iso/
```

Package names may be aligned with established repository conventions
during implementation, but the separation of responsibilities must be
preserved.

## 5.5 Core domain contracts

### Task definition

A task is a trusted, versioned unit of application work. Its definition
exposes:

-   `task_type`: stable identifier, namespaced where appropriate.
-   `version`: explicit task contract version.
-   `name` and `description`: safe human-readable metadata.
-   `input_schema` and `output_schema`: validation contracts.
-   `required_permissions`: permissions needed to execute the task.
-   `retry_policy`: declarative retry metadata.
-   `handler`: trusted in-process implementation registered by
    application code.

A task type/version pair is unique within a registry. Registering a
duplicate pair must fail explicitly. A workflow must refer to a task by
its registered type and version; it must never carry an executable
handler.

### Execution context

The execution context is the minimal, explicit identity and correlation
envelope passed to a handler. The initial contract contains:

-   `run_id`
-   `task_run_id`
-   `project_id`
-   `actor_user_id`
-   `correlation_id`

The context must not contain passwords, bearer tokens, raw credentials,
unrestricted database sessions, or mutable global application state. Any
future context extension must preserve backward compatibility or
introduce a clearly versioned contract.

### Workflow definition

A workflow is a versioned declarative definition. Its nodes identify:

-   stable node ID;
-   `task_type`;
-   `task_version`;
-   `depends_on` relationships;
-   validated task input configuration.

The workflow validator rejects duplicate node IDs, unknown task
versions, invalid inputs, missing dependencies, dependency cycles, and
invalid graph structures. The initial engine supports a directed acyclic
graph (DAG), executed sequentially in dependency order. Workflow
definitions cannot contain arbitrary Python, shell commands, dynamic
imports, or unrestricted expression evaluation.

### Execution records

The persistence model distinguishes:

-   **Workflow:** reusable versioned definition.
-   **WorkflowRun:** one requested execution of a workflow, including
    workflow version, project, initiator, input parameters, lifecycle
    state, timestamps, and result summary.
-   **TaskRun:** one node execution within a workflow run.
-   **TaskAttempt:** one concrete attempt to execute a task run.
    Attempts are retained as history; a retry creates a new attempt
    rather than erasing the previous failure.
-   **ExecutionEvent:** append-oriented lifecycle and diagnostic event
    history.

The exact SQLAlchemy schema and relationships are specified in the
persistence milestone after the current database configuration and
transaction conventions are verified.

## 5.6 Registry and handler rules

-   Each application/engine instance receives an explicitly constructed
    registry.
-   There is no process-wide mutable global registry singleton.
-   Only trusted handlers registered by application code can be
    resolved.
-   Duplicate `(task_type, version)` registration is rejected.
-   Lookup requires both task type and version.
-   Unknown task types and versions produce typed errors.
-   Registry metadata listing exposes safe descriptive metadata, not
    credentials or executable internals.
-   Workflow JSON cannot trigger imports, filesystem plugin discovery,
    or arbitrary handler construction.
-   Input is validated before handler invocation; handler output is
    validated against the declared output schema.

## 5.7 Runtime lifecycle and reliability

The initial runtime is sequential and single-worker. The lifecycle
vocabulary must be centralized in a state machine rather than scattered
across UI and handler code.

The implementation must define and test legal transitions for workflow
runs and task runs, including pending, running, successful completion,
failure, cancellation, and recovery states as appropriate to the final
state model.

Before implementing database-backed claims or multiple workers, verify
the actual database backend, SQLAlchemy session conventions, SQLite
transaction behavior, and existing UTC timestamp policy in the
repository.

If SQLite is the active backend, concurrency and claim semantics must be
designed specifically for SQLite. Do not assume that a generic
`SELECT ... FOR UPDATE` implementation provides row-level locking. Where
write serialization is required, use a transaction strategy compatible
with the repository's established SQLite practices.

Worker reliability requirements for the persistence/runtime milestones:

-   atomically claim eligible work;
-   establish explicit worker ownership and lease expiry;
-   heartbeat only while ownership remains valid;
-   reject state writes from a worker whose lease has expired or been
    replaced;
-   recover expired work deterministically;
-   keep attempt history and failure diagnostics;
-   make terminal state transitions idempotent;
-   apply retry ceilings and bounded backoff;
-   distinguish task failure from worker/process failure;
-   ensure authorization is rechecked before execution.

The detailed lease durations, SQL predicates, transaction boundaries,
and retry timings must be fixed in the relevant implementation
specification after repository verification. Do not copy Phase 2
analysis-run lease values into automation runs without validating that
they are appropriate.

## 5.8 Security boundaries

-   A workflow definition is data, never code.
-   No arbitrary `eval`, `exec`, shell execution, or dynamic import
    based on workflow input.
-   No secrets in workflow definitions, execution context, logs, or task
    output metadata.
-   Project and actor identity must be explicit.
-   Access policy is checked both at request time and execution time.
-   Task handlers receive only the context and validated input they
    need.
-   Errors exposed to UI/API clients must not leak secrets or internal
    stack traces; detailed diagnostics remain in controlled logs/events.
-   Audit history must identify the actor, workflow/version,
    task/version, attempt, timestamps, and outcome.

## 5.9 Integration with existing phases

The Automation Engine orchestrates application capabilities; it does not
replace them.

Planned task adapters may call existing or future services for:

-   document ingestion and extraction (Phase 1);
-   document chunking and semantic analysis (Phase 2 target);
-   ISO control mapping and Gap Analysis (Phase 3 target);
-   Risk Register and Statement of Applicability workflows (Phase 3
    target);
-   future reporting and integrations.

Important status constraint: the supplied architecture snapshot states
that Phase 1 is the implemented baseline, Phase 2 is specified, and
Phase 3 service implementations remain incomplete in that snapshot.
Automation task adapters must not pretend that an underlying domain
operation is implemented merely because a model, interface, or
placeholder exists. Each adapter must call a real service and report
unsupported operations explicitly.

## 5.10 Milestone roadmap

  ----------------------------------------------------------------------------------
  Milestone               Scope                   Acceptance outcome
  ----------------------- ----------------------- ----------------------------------
  6.0                     Architecture and        Approved architecture, contracts,
                          boundaries              security boundaries, and
                                                  implementation sequence

  6.1                     Core contracts and      Validated task contracts,
                          registry                execution context, typed errors,
                                                  isolated registry, focused tests

  6.2                     Workflow definitions    Versioned workflow schema, DAG
                          and validation          validation, dependency checks,
                                                  safe compilation

  6.3                     Persistence and state   Workflow/run/task/attempt/event
                          machine                 persistence and tested legal state
                                                  transitions

  6.4                     Worker and execution    Sequential worker, safe
                          runtime                 claim/execute/heartbeat/recovery
                                                  lifecycle

  6.5                     ISO task adapters       Thin adapters to implemented
                                                  domain services, with permissions
                                                  and typed inputs/outputs

  6.6                     Automation application  Workflow/run services, access
                          services and API        policy, status and control
                          boundary                operations

  6.7                     Automation Center UI    UI for definitions, execution,
                                                  progress, results, and authorized
                                                  controls

  6.8                     Scheduling and event    Controlled scheduled and
                          triggers                event-driven execution

  6.9                     Advanced execution and  Carefully scoped parallelism,
                          hardening               integrations, observability,
                                                  operational hardening
  ----------------------------------------------------------------------------------

The roadmap is sequential at the contract and reliability foundations.
Do not jump to UI, scheduling, or parallel execution before the
execution contracts, persistence, and worker lifecycle are stable.

## 5.11 Definition of done for Milestone 6.0

Milestone 6.0 is complete when:

1.  The boundaries between presentation, application services, core,
    worker, persistence, and task adapters are documented.
2.  Task, workflow, run, attempt, event, and execution-context
    responsibilities are unambiguous.
3.  Workflow data is explicitly non-executable.
4.  Handler registration and versioning rules are explicit.
5.  Authorization and worker ownership boundaries are documented.
6.  The initial execution model is explicitly sequential/single-worker.
7.  Database-specific concurrency decisions are deferred until
    repository verification.
8.  The 6.1--6.9 implementation sequence and exclusions are agreed.

------------------------------------------------------------------------

# 6. Implementation Specification --- TASK 6.1.1

## Core Contracts & Task Registry

**Status:** First implementation task; not considered complete until its
code and test results are reviewed and accepted.

### 6.1.1 Objective

Implement the foundational task contracts and explicit task registry for
the Universal Automation Engine. This task establishes the trusted task
boundary only. It does not implement workflow execution or persistence.

### 6.1.2 Scope

1.  Task metadata and version contract.
2.  Task execution context contract.
3.  Typed task input/output validation.
4.  Task handler protocol or abstract base class.
5.  Explicit `TaskRegistry`.
6.  Registry lookup by task type and version.
7.  Duplicate registration protection.
8.  Typed exceptions for registry and contract errors.
9.  Focused unit tests.

### 6.1.3 Contract requirements

A task definition must expose:

-   `task_type`
-   `version`
-   `name`
-   `description`
-   `input_schema`
-   `output_schema`
-   `required_permissions`
-   retry policy metadata
-   trusted handler reference

The task type and version must be validated. A registry must reject
duplicate `(task_type, version)` pairs and provide lookup by both
fields.

The execution context must initially expose:

-   `run_id`
-   `task_run_id`
-   `project_id`
-   `actor_user_id`
-   `correlation_id`

It must not carry credentials, unrestricted database sessions, or global
application state.

Input must be validated before handler execution. Handler output must be
validated against the declared output schema. This task defines the
contract and validation boundary; it does not implement the execution
engine.

### 6.1.4 Registry requirements

-   Explicitly register trusted handlers.
-   Reject duplicate task type/version pairs.
-   Support lookup by task type and version.
-   Raise typed errors for unknown task types or versions.
-   Provide safe metadata listing.
-   Keep registry state instance-local; no global mutable singleton.
-   Never load handlers dynamically from workflow JSON, user input, or
    arbitrary filesystem paths.

### 6.1.5 Compatibility and implementation constraints

-   Implement under `src/iso_assistant/automation/`, adapting only if
    the repository's actual package layout requires it.
-   Inspect and follow the project's installed Python and Pydantic
    versions.
-   Use Pydantic v2 APIs only if compatible with the current project
    environment.
-   Follow existing naming, typing, error, and test conventions.
-   Keep the core independent of Streamlit, database models, ISO domain
    services, AI providers, and network access.
-   Do not add dependencies without a demonstrated need.
-   Do not redesign the approved architecture.

### 6.1.6 Required tests

-   successful task registration;
-   lookup by task type and version;
-   duplicate registration rejection;
-   unknown task type/version errors;
-   invalid input rejection;
-   invalid output rejection;
-   task metadata validation;
-   execution context validation;
-   isolation between two registry instances;
-   no database, Streamlit, AI-provider, or network dependency in
    registry tests.

Tests must be executed in the repository's supported environment. Report
the exact commands and results; do not claim tests passed if they were
not run.

### 6.1.7 Explicit exclusions

Do not implement any of the following in TASK 6.1.1:

-   workflow persistence;
-   SQLAlchemy automation models;
-   database migrations;
-   worker process or task queue;
-   workflow executor;
-   retry execution;
-   cancellation;
-   scheduler;
-   UI pages;
-   ISO task adapters;
-   plugin loading from filesystem or database;
-   parallel execution.

### 6.1.8 Git safety

-   Do not run destructive Git commands (`reset`, `clean`, `checkout`,
    `rebase`, force push).
-   Do not delete files.
-   Do not stage unrelated changes.
-   Do not create a commit unless explicitly requested.
-   Preserve all unrelated working-tree changes.

### 6.1.9 Required completion report

The implementation agent must report:

1.  Files created and modified.
2.  Public contracts and method signatures.
3.  Registry behavior and duplicate/unknown lookup behavior.
4.  Tests executed, exact commands, and exact results.
5.  Python/Pydantic compatibility observations.
6.  Confirmation that the explicit exclusions were not implemented.
7.  Any deviation from this specification, with the reason.

The coding agent implements code and tests only. Architecture,
sequencing, and acceptance decisions remain controlled by the project
owner and architecture lead.

------------------------------------------------------------------------

# 7. Engineering Governance and Acceptance Process

## 7.1 Roles

-   **Architecture lead:** defines architecture, contracts, module
    boundaries, implementation sequence, task specifications, and
    acceptance criteria.
-   **Coding agent:** implements only the code and tests explicitly
    requested by an approved task specification.
-   **Project owner:** supplies repository access, runs or authorizes
    local operations, reviews visible changes, and approves commits.

The coding agent must not independently redesign the architecture,
expand task scope, or introduce infrastructure not required by the
current task.

## 7.2 Task execution cycle

1.  Architecture lead issues one bounded implementation task.
2.  Coding agent inspects only the repository details needed to
    implement that task.
3.  Coding agent implements the specified scope and focused tests.
4.  Coding agent reports changed files, interfaces, test
    commands/results, and deviations.
5.  Architecture lead reviews the diff against the task and
    architecture.
6.  Defects are corrected within the same bounded scope.
7.  The task is accepted before dependent milestones begin.

## 7.3 Acceptance rules

-   A task is not accepted solely because the agent reports completion.
-   Public interfaces must be reviewed for consistency with the approved
    contracts.
-   Tests must be reproducible and their actual output reported.
-   Scope exclusions are checked explicitly.
-   Unrelated files and user changes must remain untouched.
-   A milestone may proceed only when its required predecessor contracts
    are accepted.

## 7.4 Immediate next step

Complete and review TASK 6.1.1 --- Core Contracts & Task Registry. Once
accepted, issue TASK 6.1.2 --- Workflow Definition & DAG Validation. Do
not start database persistence or worker implementation until the
workflow/task contracts are stable.
