# Milestone 7.9 — ISMS Governance & Continual Improvement Architecture

**Project:** AI-ISO27001
**Milestone:** 7.9 — ISMS Governance & Continual Improvement
**Architecture task:** TASK 7.9.0
**Status:** PROPOSED — architecture baseline; implementation not authorized by this document
**Date:** 2026-12-04
**Standards baseline:** ISO/IEC 27001:2022 clauses 6.2, 9.1, 9.2, 9.3, 10.1 and 10.2

---

## 1. Executive intent

Milestone 7.9 extends AI-ISO27001 from a system that supports assessment, risk treatment and control implementation into a system that supports the **ongoing operation and improvement of an Information Security Management System (ISMS)**.

The product already has substantial operational foundations: information assets and their relationships, risk governance and treatment, versioned Statement of Applicability (SoA), control implementation ownership and effectiveness reviews, compliance assessment snapshots, reports, project-scoped authorization and audit logging. The next coherent capability is to connect those foundations to the recurring governance cycle:

1. set measurable information-security objectives;
2. monitor and evaluate performance;
3. plan and conduct risk-based internal audits;
4. record nonconformities and manage corrective action through effectiveness verification;
5. prepare and preserve management-review inputs, decisions and actions;
6. use those outcomes to drive continual improvement.

This is a product milestone, not a new infrastructure or quality-only milestone. It must deliver usable domain workflows, not just more test harnesses or dashboards.

### 1.1 Intended outcome

A project owner can demonstrate a traceable, time-bounded ISMS operating cycle in which objectives, measurements, audit findings, nonconformities, corrective actions, risks, control effectiveness and management decisions are linked to their source records and retained as auditable history.

### 1.2 Explicit non-goals

Milestone 7.9 does not introduce:

- a second workflow, risk, evidence, compliance or audit-event engine;
- a general-purpose BPMN engine or external ticketing platform;
- automated certification decisions or claims of certification readiness;
- AI approval of objectives, audit conclusions, nonconformities, corrective actions or management decisions;
- automatic closure of corrective actions based only on an AI recommendation;
- a replacement for `AuditLogger` / `AuditLog`;
- external auditor portals, multi-tenant hosting or distributed deployment;
- mandatory live-LLM calls, embeddings, vector databases or new runtime dependencies;
- automatic creation or acceptance of risks;
- destructive schema migrations or rewrites of historical SoA, risk or assessment records.

---

## 2. As-built capability baseline and gap boundary

This section reflects a static inspection of the supplied `docs(3).zip` project snapshot. It is not a claim that the user's live working tree was independently inspected. The source snapshot did not include `.git` metadata.

### 2.1 Existing capabilities to reuse

| Existing capability | Source evidence in snapshot | Reuse boundary |
|---|---|---|
| Project-scoped trusted identity and permissions | `domain_config.py`, `constants.py`, project membership services | Every new read/write must revalidate trusted context and project access. |
| Append-only application audit events | `security/audit_logger.py`, `db/models.py::AuditLog`, `AuditAction` | Records who changed an application record; it is not the internal-audit program or audit engagement record. |
| Information asset inventory and relationships | `services/asset_inventory_service.py`, `InformationAsset`, `AssetRelationship`, `AssetRiskLink`, `AssetControlLink`, `AssetEvidenceLink` | Reuse asset IDs and project scope; do not duplicate asset records in governance tables. |
| Risk governance and treatment | `services/risk_governance_service.py`, `Risk`, `RiskTreatment`, review/effectiveness/acceptance models | Link governance outcomes to existing risk records; do not create a second risk lifecycle. |
| Versioned SoA | `soa/service.py::StatementOfApplicabilityService`, `SoAVersion`, `SoAVersionItem`, `StatementOfApplicabilityItem` | Treat approved SoA versions as controlled inputs and preserve version references. |
| Control implementation and effectiveness | `soa/implementation_service.py::ControlImplementationService`, `ControlImplementation`, `ControlEffectivenessReview` | Use existing owner, plan, evidence freshness, status and effectiveness data. |
| Compliance assessment history | `AssessmentSnapshot`, `ComplianceAssessmentService` | Use snapshots and fingerprints as evidence inputs; never rewrite approved snapshots. |
| Reports and immutable report snapshots | `AssessmentReport`, report services and renderers | Extend reporting through explicit, versioned snapshot contracts; reading a report must not recompute its data. |
| Evidence and passage provenance | `PassageEvidence`, `PassageEvidenceControlLink`, evidence services | Reference verified evidence using existing project-scoped services. |

### 2.2 Gaps confirmed in the supplied source snapshot

A source-tree scan found no dedicated domain model/service classes named for `ISMSObjective`, `ObjectiveMeasurement`, `InternalAuditProgram`, `InternalAuditEngagement`, `Nonconformity`, `CorrectiveAction` or `ManagementReview`. The existing `AuditLog` is an application event log and must not be presented as evidence that internal audits are implemented.

The current `Permission` enum contains project, assessment, risk, SoA and asset permissions, but no dedicated permissions for objective management, internal audit execution, corrective-action verification or management-review approval.

This gap statement is intentionally narrow: it records the absence of these dedicated domain components in the inspected source snapshot, not the absence of every possible related document, manual process or future unmerged change.

### 2.3 Architectural consequence

Milestone 7.9 adds a small set of domain modules and persistence models, while reusing the existing project, asset, risk, SoA, control implementation, evidence, assessment snapshot and audit infrastructure. It must not duplicate those existing domains.

---

## 3. Standards and product scope

| ISO/IEC 27001:2022 clause | Product capability | Required outcome |
|---|---|---|
| 6.2 | Information security objectives | Objectives are measurable where practicable, owned, planned, monitored and retained with evidence of progress. |
| 9.1 | Monitoring, measurement, analysis and evaluation | Measurement definitions, periods, actual results, sources, analysis and evaluation are explicit and reproducible. |
| 9.2 | Internal audit | A risk-based audit programme and individual audit engagements have defined scope, criteria, methods, independence, results and retained records. |
| 9.3 | Management review | Management-review inputs are captured from a defined period and scope; outputs include decisions and assigned actions. |
| 10.1 | Continual improvement | Improvement opportunities are traceable to their source and progress is visible without conflating opportunity with nonconformity. |
| 10.2 | Nonconformity and corrective action | Nonconformities are corrected, causes are evaluated, actions are assigned and effectiveness is verified before closure. |

The implementation must use the current licensed standard and the organization's approved interpretation as the source of normative requirements. This architecture describes software capabilities; it does not reproduce the standard or provide legal/certification advice.

---

## 4. Domain boundaries and components

The following components are proposed. They are service-layer modules, not independent engines.

### 4.1 `ISMSObjectiveService`

Owns objective definition, ownership, target/baseline configuration, periodic measurements, progress evaluation and history.

Responsibilities:

- create and revise project-scoped objectives;
- define metric type, unit, direction, baseline, target, measurement frequency and reporting period;
- assign an active project member as owner;
- record measurements with source/evidence references and measurement provenance;
- evaluate progress deterministically against the objective's approved metric definition;
- expose overdue, off-track, achieved and not-measured states;
- preserve revisions and measurements rather than overwriting history.

It does not invent performance values, infer success from missing measurements or change risk/SoA/control status automatically.

### 4.2 `InternalAuditService`

Owns internal-audit programme planning and engagement records.

Responsibilities:

- maintain a risk-based audit programme with period, frequency, rationale and coverage;
- create audit engagements with objective, scope, criteria, method, planned dates and assigned auditor(s);
- support checklist/criterion execution and record objective evidence references;
- record findings, observations and improvement opportunities as audit outcomes;
- produce a versioned audit report/closure record;
- retain auditor, reviewer, timestamps and changes.

Independence rule: a person must not audit their own work or be assigned as the sole auditor of a control/process they own or operate. The service must detect known ownership conflicts from existing project records. Any exception requires a documented, separately authorized independence decision; the UI must not silently bypass the conflict.

### 4.3 `CorrectiveActionService`

Owns nonconformity and corrective-action lifecycle.

Responsibilities:

- register a nonconformity from an internal-audit finding, control-effectiveness review, assessment finding or authorized manual source;
- record requirement/criterion, objective evidence, impact, immediate correction/containment and accountable owner;
- record cause analysis and distinguish correction from corrective action;
- create one or more assigned actions with due dates and evidence requirements;
- verify implementation and effectiveness using an authorized reviewer;
- close, reject closure or reopen with rationale and audit history.

An improvement opportunity is not automatically a nonconformity. A finding does not become a nonconformity solely because an AI model labels it as one. Classification and closure require an authorized human decision.

### 4.4 `ManagementReviewService`

Owns preparation, controlled capture and approval of management-review records.

Responsibilities:

- define a review period, project scope, attendees and chair;
- assemble a read-only input snapshot from objectives/measurements, audit programme/results, nonconformities/corrective actions, risk and treatment, SoA, control effectiveness, assessment changes, incidents or other configured inputs where supported;
- show missing, stale or unavailable inputs explicitly;
- record management decisions, resource needs, improvement opportunities and assigned actions;
- preserve meeting minutes and an immutable approved review version;
- create a new revision for corrections instead of mutating an approved record.

The service must not claim a meeting occurred merely because a snapshot was generated. `PREPARED`, `HELD` and `APPROVED` are distinct states.

### 4.5 `ISMSPerformanceService` (read model only)

Provides cross-domain, period-scoped measures and summaries for the workspace and management review. It must derive data from authoritative services and snapshots; it must not maintain a competing copy of objective, risk, audit or corrective-action state.

Every KPI must expose its definition, numerator/denominator where applicable, population/scope, time window, exclusions, source and last refresh. A percentage without a defined denominator is not an acceptable metric.

---

## 5. Proposed data model

All new entities are project-scoped and use the repository's existing SQLAlchemy conventions, UUID/string ID conventions, timestamp conventions and migration registry. Exact column types and constraints are to be finalized against the live repository during each implementation task.

### 5.1 Objectives and measurements

- `ISMSObjective`: project, code, title, description, rationale, owner, status, metric definition, unit, direction, baseline, target, start/due dates, frequency, scope and revision metadata.
- `ObjectiveMeasurement`: objective, period start/end, measured value, measurement timestamp, measured by, evidence/source references, denominator/population where relevant, commentary and source fingerprint.
- Optional relational links to controls, risks, assets or SoA items must use explicit association tables where many-to-many relationships are needed. Do not store authoritative foreign-key relationships only as JSON ID arrays.

A measurement is immutable once submitted. Corrections are new measurement revisions or explicit superseding records with actor and rationale. A missing measurement is `NOT_MEASURED`, not zero and not a pass.

### 5.2 Internal audit

- `InternalAuditProgram`: project, period, risk-based rationale, programme owner, approval state and revision.
- `InternalAuditEngagement`: programme, title, objective, scope, criteria, method, planned/actual dates, lead auditor, status and report version.
- `InternalAuditAssignment`: engagement, auditor, role and independence/conflict assessment.
- `InternalAuditCriterionResult`: engagement, criterion/control reference, result, evidence references, rationale and reviewer.
- `InternalAuditFinding`: engagement, finding type (`NONCONFORMITY`, `OBSERVATION`, `IMPROVEMENT_OPPORTUNITY`), criterion, evidence, severity/priority, disposition and optional link to a `Nonconformity`.

Audit evidence must resolve to existing project-scoped source records. The internal-audit result is not the same entity as the generic AI-generated `Finding` or the application `AuditLog`.

### 5.3 Nonconformity and corrective action

- `Nonconformity`: project, source type/reference, requirement/criterion, description, evidence references, classification, impact, detected date, owner, immediate correction/containment, cause-analysis status, lifecycle status and closure metadata.
- `CorrectiveAction`: nonconformity, action description, owner, due date, implementation status, completion evidence, verification result, verifier, verification date and reopen rationale.
- If a nonconformity requires several actions, use one-to-many records. Do not overload the existing `RiskTreatmentAction` model: risk treatment and corrective action have different triggers, acceptance criteria and closure semantics.

### 5.4 Management review

- `ManagementReview`: project, period, scope, meeting metadata, chair, status, current version, superseded version and approval metadata.
- `ManagementReviewSnapshot`: schema version, captured-at timestamp, source IDs/versions/fingerprints, input completeness and serialized immutable input payload.
- `ManagementReviewDecision`: review, decision category, rationale, owner, due date, status and links to source objectives, risks, audits or corrective actions.

A management-review snapshot is reproducible from retained source references and its schema version. If a source changes after preparation, the review is marked stale and must be refreshed before approval. Approval never rewrites the source records it summarizes.

### 5.5 Referential integrity and retention

- Use foreign keys and explicit association tables for authoritative relationships.
- Enforce project consistency for every linked record; cross-project references are rejected.
- Preserve approved review/audit/measurement history when source records are archived or superseded, using the repository's established retention and snapshot conventions.
- Avoid cascading deletion of governance history. Deletion/retention behavior must be explicitly designed and tested before implementation.
- Use additive migrations only. No destructive migration is permitted in Milestone 7.9.

---

## 6. Lifecycle contracts

### 6.1 Objective lifecycle

Proposed states: `DRAFT → ACTIVE → UNDER_REVIEW → ACHIEVED | OFF_TRACK | CLOSED`; `ON_HOLD` may be used only with a reason. A revision of an approved objective creates a new revision; it does not silently rewrite historical measurements.

Objective progress is computed from the metric definition and submitted measurements. State transitions are explicit and audited. `NOT_MEASURED` is a measurement coverage state, not an objective success state.

### 6.2 Internal audit lifecycle

Proposed engagement states: `DRAFT → APPROVED → PLANNED → IN_PROGRESS → REPORT_DRAFT → COMPLETED → CLOSED`; `CANCELLED` requires rationale. Programme approval and engagement approval are distinct. Findings remain open until disposition is recorded; completion of an engagement does not imply closure of its nonconformities.

### 6.3 Corrective-action lifecycle

Proposed nonconformity states:

`OPEN → CONTAINED → CAUSE_ANALYSIS → ACTION_PLANNED → IMPLEMENTING → EFFECTIVENESS_REVIEW → CLOSED`

A failed effectiveness review returns the record to `ACTION_PLANNED` or `IMPLEMENTING` with rationale. A closed record can be reopened only through an explicit authorized transition. Corrections, corrective actions and effectiveness verification are separate facts.

### 6.4 Management-review lifecycle

Proposed states: `DRAFT → PREPARED → HELD → APPROVED → SUPERSEDED`. A meeting record cannot move to `HELD` without meeting metadata; it cannot move to `APPROVED` without a chair/approver, date and retained minutes/decision record. Approved versions are immutable.

---

## 7. Security, authorization and audit

### 7.1 Security invariants

- Every service call obtains a trusted `UserContext`, checks the specific permission and validates project access.
- Every linked source record is loaded through a project-scoped query; caller-supplied project IDs do not establish authority.
- Assignment requires an active project membership and active user.
- Auditor independence is validated by the service, not only by UI controls.
- Approval/verification permissions are separated from authoring and execution permissions.
- AI-generated suggestions remain drafts and cannot satisfy human approval requirements.
- User-visible errors are sanitized; sensitive data and credentials are excluded from logs and snapshots.

### 7.2 Proposed permission families

The implementation tasks must add only the permissions needed by their vertical slice and update the role/permission matrix explicitly. Candidate permission names:

- `MANAGE_ISMS_OBJECTIVES`, `RECORD_OBJECTIVE_MEASUREMENT`;
- `MANAGE_INTERNAL_AUDITS`, `CONDUCT_INTERNAL_AUDIT`, `APPROVE_INTERNAL_AUDIT`;
- `MANAGE_NONCONFORMITIES`, `MANAGE_CORRECTIVE_ACTIONS`, `VERIFY_CORRECTIVE_ACTION`;
- `PREPARE_MANAGEMENT_REVIEW`, `APPROVE_MANAGEMENT_REVIEW`.

These are proposals, not pre-approved role assignments. The implementation must not grant them broadly by default without a documented role matrix and negative tests.

### 7.3 Audit event semantics

Use the existing `AuditLogger` and `AuditLog` for application events, with typed actions for create/update/submit/approve/assign/measure/record finding/close/reopen/verify. Audit events and domain changes must share the caller-owned transaction. The logger must not commit independently.

Internal audit programme/engagement/finding records are domain records; they are not substitutes for the technical audit trail that records who changed those records.

---

## 8. Integration with existing domains

| New governance capability | Existing authoritative source | Integration rule |
|---|---|---|
| Objective planning | Project, assets, risks, controls, SoA | Objectives may reference these records; they do not duplicate or mutate them. |
| Measurement | Control effectiveness reviews, risk reviews, treatment actions, assessment snapshots and explicit objective measurements | Each measure declares source, period, scope and calculation; unavailable data is shown as unavailable. |
| Internal audit | ISO control catalog, SoA version, control implementation, evidence and project membership | Engagement records freeze criteria/scope references; evidence links remain project-scoped. |
| Nonconformity | Internal audit finding, existing Finding, control-effectiveness review, assessment decision or authorized manual source | Store source type and exact source ID; never rely on an unvalidated JSON ID list. |
| Corrective action | Nonconformity and existing evidence services | Corrective action is distinct from risk treatment; link to a risk only where a real relationship exists. |
| Management review | Objectives, measurements, audit results, nonconformities, risks, SoA, control implementation/effectiveness, assessment snapshots and reports | Capture immutable input snapshots with source versions/fingerprints and explicit completeness. |
| Continual improvement | Management decisions, improvement opportunities and corrective actions | Every action has owner, due date, state and closure evidence. |

---

## 9. UI and user journey

Add an **ISMS Governance** workspace using the existing navigation and page composition conventions. Do not replace the current document workspace, Risk Register, SoA or Automation Center.

Target navigation areas:

1. Objectives & Metrics;
2. Internal Audit Programme;
3. Audit Engagements;
4. Nonconformities & Corrective Actions;
5. Management Reviews;
6. Improvement Overview.

The UI is a thin presentation layer. Queries, state transitions, RBAC, metric calculations and snapshot creation remain in services. Each page must show project scope and the source records behind a metric or decision.

### Reference journey

1. Project owner creates an objective, assigns an owner and approves its metric definition.
2. Owner records a measurement with period, denominator/scope and evidence.
3. Audit lead approves a risk-based audit programme and creates an engagement.
4. Auditor completes criteria, records evidence and findings; independence conflicts are blocked or explicitly dispositioned.
5. An authorized reviewer classifies a finding as a nonconformity or other outcome.
6. Owner records correction, cause analysis and corrective actions.
7. Independent verifier checks completion evidence and effectiveness; ineffective actions are reopened.
8. Management prepares a review snapshot, sees missing/stale inputs, holds the review and records decisions/actions.
9. Improvement overview shows open actions, overdue objectives, audit coverage and effectiveness without inventing aggregate scores.

---

## 10. Reporting and reproducibility

- Management-review inputs are frozen into a versioned snapshot; later source changes do not mutate an approved review.
- Audit reports preserve the exact programme, engagement scope, criteria, evidence references and finding disposition used at completion.
- Objective measurements preserve metric-definition revision, period, value, unit, denominator/scope and evidence source.
- Corrective-action closure preserves cause analysis, implementation evidence, verifier and effectiveness result.
- Exported reports use existing snapshot-only export architecture. Rendering must not query live services to reconstruct old report content.
- All reports must identify the applicable project, period, schema version, generated-at time and limitations.

---

## 11. Migration and implementation constraints

1. Inspect the live migration registry, current schema version, naming conventions and model relationships before every schema change.
2. Add new tables and indexes only; preserve all existing rows and historical versions.
3. Make migrations idempotent according to repository conventions and test upgrade from the current supported schema.
4. Do not infer or backfill historical internal audits, objective measurements, nonconformities or management reviews from generic `AuditLog` rows.
5. Do not convert `Finding`, `RiskTreatmentAction`, `ControlEffectivenessReview` or `AuditLog` into new domain entities by renaming or destructive migration.
6. Do not add a new dependency unless a specific requirement cannot be met by the current stack and the project owner approves it.
7. Do not add asynchronous workers, schedules, external integrations or parallel execution as a prerequisite for the first governance slices.

---

## 12. Testing and acceptance strategy

Tests are part of each vertical slice; they are not a separate milestone-sized substitute for product functionality.

### Required test layers

- **Unit:** metric evaluation, legal state transitions, date/period validation, stale-snapshot detection, independence rules, cause/action/effectiveness contracts.
- **Service integration:** real SQLite fixtures, caller-owned transactions, audit atomicity, project scoping, foreign-key integrity, revision immutability.
- **Security:** missing permission, forged identity, inactive membership, cross-project source references, self-audit conflict, unauthorized approval/verification, stale/revoked session.
- **Migration:** fresh database, upgrade from supported prior schema, idempotent rerun where supported, rollback on migration failure.
- **UI acceptance:** objective create/measure, audit plan/engagement, finding disposition, corrective-action verification, management-review preparation/approval, project switch isolation.
- **Snapshot/export:** approved review/audit/report content remains stable after source changes; stale inputs are visible before approval.

### Run policy

Run focused tests after a change and component-level unit/integration tests at each slice boundary. Full regression is reserved for milestone acceptance or a justified release gate. Historical test counts are not evidence for changed code. Do not create repeated audit-only tasks without a concrete risk or release trigger.

### Milestone-level acceptance

Milestone 7.9 is acceptable only when:

- objectives and measurements are usable and reproducible;
- internal audits can be planned and executed with independence controls;
- nonconformities and corrective actions have a complete, human-controlled lifecycle;
- management-review inputs and outputs are versioned and attributable;
- improvement actions are traceable to their origin and owner;
- all operations enforce project scope, RBAC and atomic audit logging;
- reports preserve source versions and explicit limitations;
- the end-to-end governance journey passes the agreed targeted UI/service acceptance suite;
- remaining gaps are listed with owners and triggers, not hidden behind an overall percentage.

---

## 13. Proposed architecture decisions

| ID | Decision | Proposed disposition |
|---|---|---|
| M79-ADR-01 | Governance is a set of domain services over existing project/security/audit infrastructure, not a new engine. | ACCEPT for implementation planning |
| M79-ADR-02 | Internal audit records are distinct from `AuditLog` technical events. | ACCEPT |
| M79-ADR-03 | Corrective actions are distinct from risk-treatment actions. | ACCEPT |
| M79-ADR-04 | Approved objective revisions, audit reports and management reviews are immutable; corrections create revisions. | ACCEPT |
| M79-ADR-05 | Human authorization is required for classification, approval and closure; AI can only prepare drafts. | ACCEPT |
| M79-ADR-06 | All authoritative relationships use project-scoped foreign keys/association tables, not JSON-only IDs. | ACCEPT |
| M79-ADR-07 | First release remains synchronous/in-process and uses the existing service/UI architecture. | ACCEPT |
| M79-ADR-08 | No external dependencies, distributed workers or integrations are required for Milestone 7.9. | ACCEPT |

These are architecture proposals for owner review. They do not authorize implementation or change the existing approved architecture until accepted.

---

## 14. Open decisions before implementation

The following must be resolved in TASK 7.9.1 or the relevant slice, not hidden as defaults:

1. Objective metric types supported in the first release (numeric only vs numeric + Boolean/qualitative).
2. Organization-specific objective status thresholds and who approves metric definitions.
3. Audit-program approval authority and the required independence exception process.
4. Which source finding categories may be converted to a nonconformity and who may authorize conversion.
5. Whether corrective-action effectiveness verification requires a different person from the action owner (recommended: yes).
6. Management-review approval role and minimum required attendees/meeting metadata.
7. Retention and deletion policy for governance records under the project's data-retention policy.
8. Which management-review input categories are mandatory vs configurable, and how unavailable inputs are represented.
9. Whether objective/management-review exports require a new report type or an extension of the existing report snapshot contract.

---

## 15. Definition of Done for TASK 7.9.0

- The current product baseline and the specific missing governance capabilities are documented.
- Domain boundaries, data contracts, lifecycles, security, migration and snapshot rules are specified.
- The milestone is split into ordered implementation slices with explicit dependencies and exclusions.
- Existing Risk, SoA, Asset Inventory, Control Implementation, Evidence, Assessment Snapshot and AuditLog services are reused rather than duplicated.
- No application source, tests, migrations, dependencies or configuration are changed.
- The roadmap and documentation index point to this architecture.
- A completion report records source-snapshot provenance and verification limits.

**TASK 7.9.0 is planning-only.** The first code task is TASK 7.9.1 and requires a separate implementation authorization.
