# Milestone 7.10 — Architecture Design

## 1. Current and target boundaries

### Governance

Before: UI modules imported `ISMSGovernanceService`, `InternalAuditService`, `CorrectiveActionService`, `ManagementReviewService` and `GovernanceDashboardService` from separate internal modules.

After:

```text
Streamlit governance pages
        |
        v
services.governance_facade.governance_services
        |
        +-- objectives -------- ISMSGovernanceService
        +-- internal_audits --- InternalAuditService
        +-- corrective_actions CorrectiveActionService
        +-- management_reviews ManagementReviewService
        +-- dashboard --------- GovernanceDashboardService
        |
        v
existing ORM / caller-owned Session / AuditLogger
```

The facade is immutable and explicit. It is a service-resolution seam, not a dependency-injection framework. The existing services retain validation, RBAC, project checks, audit events and transaction ownership. Legacy service imports remain available for compatibility.

### Document intelligence

```text
DocumentPipelineRequest (contract v1.0)
        |
        v
DocumentPipelineService.run
        |
        +--> DocumentService.ingest_document
        |       secure validation, extraction, persistence, audit
        |
        +--> DocumentIntelligenceService.process_document
        |       classification, section detection, passage segmentation/indexing
        |
        +--> PipelineExecutionResult
                 COMPLETED / PARTIAL / FAILED

Existing passage ID + project context
        |
        v
DocumentPipelineService.create_evidence
        |
        v
PassageEvidenceService.create_from_passage
        provenance-backed evidence + optional control associations
```

The adapter does not create a new persistence subsystem. It preserves the existing per-stage commits. A successful ingestion followed by a failed indexing stage returns `PARTIAL` and the persisted `document_id`; callers can retry indexing using `DocumentIndexRequest` without re-uploading the document. Evidence creation remains explicit and uses stored passage provenance; caller-supplied text, offsets or hashes are not accepted.

## 2. Contract versioning

`DOCUMENT_PIPELINE_CONTRACT_VERSION = "1.0"` identifies the external pipeline contract. It is not the database schema version, segmentation algorithm version or application release version. Breaking contract changes require a new contract version and a compatibility decision. Existing segmentation and classifier version fields remain independently authoritative.

## 3. Error and partial-completion semantics

A stage result contains contract version, stage, status, document identifier where known, safe output metadata and an optional structured error. Error messages are deliberately generic and do not echo file paths, document content, provider response bodies or secrets. Provider failures are marked retryable; validation, duplicate, authorization and provenance errors are not automatically retried.

The adapter never silently retries ingestion. Duplicate upload protection remains owned by `DocumentService`. Retrying indexing is an explicit operation on an existing document. Evidence creation retains the existing service's idempotency and caller-selected commit behavior.

## 4. Workflow coverage model

The workflow contract suite inventories twelve named workflows and binds each to (a) a service method and (b) a real page module/registry label where one exists. It tests callable service boundaries and module/registry presence. If Streamlit is installed, it additionally resolves actual page renderers. It does not claim browser interaction, authenticated UI journey or full workflow persistence coverage. Those require the project's Streamlit runtime and dedicated browser acceptance environment.

## 5. Security and data boundaries

- No trusted context is constructed from UI values by the facade or pipeline adapter.
- Existing service methods continue to enforce permissions and project scope.
- The facade does not own or create DB sessions.
- Pipeline result payloads contain identifiers/counts/status only.
- Document bytes are excluded from Pydantic serialization and representation.
- No document content, credentials or provider payloads are copied into pipeline errors.
- No schema migration or production database modification is required.

## 6. Explicit exclusions

No general-purpose application service locator, event bus, workflow engine, async worker, distributed queue, AI-provider replacement, new analytics store, schema consolidation or UI redesign is introduced.
