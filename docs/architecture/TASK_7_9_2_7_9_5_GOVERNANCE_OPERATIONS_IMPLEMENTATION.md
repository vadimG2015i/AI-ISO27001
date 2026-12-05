# TASKS 7.9.2–7.9.5 — Governance Operations Implementation

**Project:** AI-ISO27001
**Milestone:** 7.9 — ISMS Governance & Continual Improvement
**Status:** Implemented and targeted-tested on the supplied source snapshot; live checkout pending
**Schema:** 17
**Date:** 2026-12-04

## 1. Purpose and integration boundary

This document records the combined implementation of the remaining Milestone 7.9 product slices. It builds on TASK 7.9.1's objectives, metrics and measurements and reuses the existing `Project`, trusted `UserContext`, `AuditLogger`, risk, SoA, asset, control implementation, evidence and assessment-snapshot domains.

The implementation adds no separate workflow engine, risk engine, evidence engine, analytics warehouse or external dependency. Service methods flush changes and audit events into the caller-owned transaction; they do not commit.

## 2. TASK 7.9.2 — Risk-Based Internal Audit

### Domain records

- `InternalAuditProgram`: period, frequency, risk-based rationale, owner, coverage, revision and approval.
- `InternalAuditEngagement`: objective, scope, criteria, method, planned/actual dates, lead auditor, lifecycle and versioned report snapshot.
- `InternalAuditAssignment`: assigned auditor, role and independence assessment.
- `InternalAuditCriterionResult`: one recorded result per criterion per engagement.
- `InternalAuditFinding`: nonconformity, observation or improvement opportunity, with evidence and disposition.
- `InternalAuditProgramCoverageLink` and `InternalAuditEngagementScopeLink`: normalized links to objectives, risks, assets, control implementations and SoA items.

### Service lifecycle

`InternalAuditService` provides programme creation/approval; engagement creation/approval/start; additional auditor assignment; criterion recording; finding creation/disposition; and report completion. Report completion increments `report_version` and freezes the engagement scope, criteria, method, criterion results and findings in `report_snapshot_json`.

Known conflicts are blocked. The lead auditor cannot be the programme owner, engagement creator or owner of a linked scope record. Additional auditors must be active project members and cannot own or have created the audited scope. The engagement approver and report reviewer must be outside the audit team; the report reviewer must also be different from criterion/finding recorders. There is no override path for a known independence conflict.

Evidence references are stored in `ISMSGovernanceEvidenceLink`, not only as JSON identifiers. Supported source types are `DOCUMENT`, `PASSAGE_EVIDENCE`, `ASSESSMENT_SNAPSHOT` and `CONTROL_EVIDENCE`; every source is resolved in the same project before insertion.

### Important semantics

- `AuditLog` is the technical application audit trail; it is not an internal audit engagement.
- Completing an audit report does not close findings.
- Nonconformity findings must be linked to a separately managed nonconformity record.
- Observation/improvement-opportunity findings require a reviewer disposition before closure.
- Changes after report completion do not rewrite the report snapshot.

## 3. TASK 7.9.3 — Nonconformity & Corrective Actions

### Domain records

- `ISMSNonconformity`: unique project code, validated source, requirement, description, objective evidence, impact, severity, owner, correction, containment, cause analysis, status and closure metadata.
- `ISMSCorrectiveAction`: one-to-many actions with owner, due date, implementation details, evidence and independent verification.
- `ISMSGovernanceEvidenceLink`: normalized evidence references for nonconformities and corrective actions.

### Supported sources

- `MANUAL` (no source ID);
- `INTERNAL_AUDIT_FINDING` (only a completed audit finding of type `NONCONFORMITY`, linked explicitly to the NC);
- `EXISTING_FINDING`;
- `ASSESSMENT_SNAPSHOT`;
- `CONTROL_EFFECTIVENESS_REVIEW`.

Every non-manual source is validated against the requested project. A unique source constraint prevents the same source record from creating multiple nonconformities in one project.

### Lifecycle and separation of duties

1. Register the NC and its requirement/evidence/source.
2. Record immediate correction and containment.
3. Record cause analysis.
4. Create one or more corrective actions with owners and due dates.
5. The assigned owner (or administrator) records implementation and evidence.
6. A different authorized verifier records whether the action is effective.
7. The NC closes only when all associated actions are independently verified effective.
8. Failed effectiveness returns the NC to action planning; reopening a closed NC requires a documented rationale.

Corrective actions are not `RiskTreatmentAction` records. A risk can be linked separately when a genuine relationship exists; the corrective-action lifecycle does not silently mutate risk state.

## 4. TASK 7.9.4 — Management Review

### Domain records

- `ManagementReview`: period, scope, chair, meeting details, status, version and supersession link.
- `ManagementReviewSnapshot`: schema version, capture timestamp, source fingerprint, immutable payload and completeness state.
- `ManagementReviewDecision`: category, description, rationale, owner, due date and action status.
- `ManagementReviewDecisionLink`: normalized links to objectives, risks, audit engagements, nonconformities and corrective actions.

### Snapshot input set

Schema version 1 captures project records for the selected review period:

- objectives and their current revision/status;
- objective measurements and verification state;
- audit engagements and their report versions;
- audit findings and dispositions;
- nonconformities and corrective actions;
- current risks;
- latest SoA version and fingerprint;
- control-effectiveness reviews;
- assessment snapshots and their approval/effectiveness state.

The canonical JSON payload is hashed with SHA-256. A later change to a source row or the selected review scope/period changes the fingerprint. Stale inputs block the hold/approval path until a new append-only snapshot is captured. Approved snapshots are never rewritten.

Missing input categories are explicit. A partial snapshot can be approved only when the independent approver explicitly acknowledges the limitations; the acknowledgement is stored on the review and in its audit event. This does not silently convert missing inputs to zero or to a complete state.

A review is prepared, held with meeting date/attendees/minutes, then approved by someone other than its creator and chair. At least one attributable decision/action is required. Decisions require an active project-member owner and due date and may be linked to source records before approval.

## 5. TASK 7.9.5 — Continual Improvement Dashboard

`GovernanceDashboardService` is a read-only aggregation over authoritative records and the existing objective dashboard. It returns:

- objective status and metric performance;
- audit programme/engagement counts, completion numerator/denominator and open improvement opportunities;
- nonconformity status, corrective-action effectiveness numerator/denominator and overdue actions;
- management-review counts, open decisions and overdue decisions;
- source counts, as-of date and data-quality flags.

Rates are `null` when no denominator exists. The dashboard does not report a zero-percent success rate when no actions/audits exist, and it does not calculate a composite compliance score or persist duplicate status.

The Streamlit `ISMS Governance` page now contains operational sections for objectives, internal audit, nonconformity/CAPA, management review and improvement overview. Backend services remain authoritative for access checks and state transitions.

## 6. Schema migration 17

Migration 17 is additive and creates 14 tables:

1. `internal_audit_programs`
2. `internal_audit_engagements`
3. `internal_audit_assignments`
4. `internal_audit_criterion_results`
5. `internal_audit_findings`
6. `internal_audit_program_coverage_links`
7. `internal_audit_engagement_scope_links`
8. `isms_nonconformities`
9. `isms_corrective_actions`
10. `isms_management_reviews`
11. `isms_management_review_snapshots`
12. `isms_management_review_decisions`
13. `isms_management_review_decision_links`
14. `isms_governance_evidence_links`

The migration includes project and parent foreign keys, unique constraints, lifecycle/type check constraints and query indexes. It does not rewrite existing risk, SoA, finding, audit-log or assessment records.

## 7. Authorization matrix

| Role | Manage audits / NC / CAPA / prepare review | Conduct audit | Approve audit / management review | Verify corrective action |
|---|---:|---:|---:|---:|
| ISMS Analyst | Yes | No | No | No |
| ISMS Auditor | No | Yes | Yes | Yes |
| Risk Owner | No | No | No | No |
| Administrator | Yes | Yes | Yes | Yes |

Assignment, ownership and four-eyes checks are additional to the role permission. Administrator permissions do not bypass the explicit self-review/self-verification rules.

## 8. Deliberate limitations

- No exception/bypass workflow for auditor-independence conflicts.
- No automated audit scheduling, sampling engine, external auditor portal or AI audit conclusions.
- No external ticketing integration or AI-only root-cause/closure decision.
- The management-review input schema is fixed at version 1; arbitrary custom input definitions and external data sources are not supported.
- No user-configurable rolling windows for dashboard rates.
- Dashboard aggregates are visible in the workspace, but deep-link navigation from every KPI to its source record is not yet implemented.
- Real Streamlit/browser acceptance is pending because Streamlit/browser tooling was not available in the preparation environment.

## 9. Verification boundary

Final targeted service/migration/authentication/project/navigation suite: **120 passed**. Python compilation passed. Full repository regression, Ruff and browser/Streamlit runtime acceptance were not completed. The combined patch was validated against a reconstructed source snapshot, not the live Windows checkout. See the completion report, test evidence, final acceptance matrix and residual-action register.
