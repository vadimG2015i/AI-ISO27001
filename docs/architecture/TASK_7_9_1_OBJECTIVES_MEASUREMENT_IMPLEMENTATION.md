# TASK 7.9.1 — ISMS Objectives & Measurement Foundation

**Milestone:** 7.9 — ISMS Governance & Continual Improvement
**Status:** Implemented on supplied source snapshot; live-checkout verification pending
**Date:** 2026-12-04
**Schema:** 16 (additive migration)

## 1. Purpose

Provide a project-scoped, auditable lifecycle for information-security objectives and their performance indicators. Objectives are human-owned, reviewed before activation, monitored through immutable measurements and evaluated using deterministic rules. This is a first operational slice of Milestone 7.9; it does not claim that internal audit, corrective action or management review is implemented.

## 2. Domain records

### 2.1 ISMSObjective

- Stable project-unique `objective_code`.
- Title, description, intended outcome and scope.
- Optional owner, validated as an active project member.
- Priority and lifecycle status: `DRAFT`, `ACTIVE`, `ON_HOLD`, `ACHIEVED`, `CANCELLED`.
- Optional start/due dates; due date cannot precede start date.
- `revision_number` and approval/closure attribution.
- Content revisions are stored in `ISMSObjectiveRevision`; old snapshots are never overwritten.

### 2.2 ISMSObjectiveRevision

Every objective is born with revision 1. Each material content update creates the next immutable revision with a canonical JSON snapshot, reason, actor and timestamp. No-op updates are rejected. Lifecycle-only transitions are captured by `AuditLog`; they do not create duplicate content revisions.

### 2.3 ISMSObjectiveMetric

A metric belongs to one objective and is project-scoped. It defines a stable code, name, unit, optional baseline, required target, target operator (`AT_LEAST`, `AT_MOST`, `EQUALS`), reporting frequency and aggregation (`LATEST`, `AVERAGE`, `SUM`, `MIN`, `MAX`).

Aggregation is applied to all independently verified measurements currently retained for that metric, ordered newest first. The selected aggregation is explicit in the metric definition; it is not inferred by AI. A future task may add bounded reporting windows and metric-definition revisions.

### 2.4 ISMSObjectiveMeasurement

Measurements are append-only events containing metric/objective/project identity, numeric value, period start/end, observation timestamp, source, notes, evidence document IDs and recorder. A measurement date must fall within its declared period. Evidence document references are validated against the same project.

`verified_by` and `verified_at` are separate from recording. Only a principal with `REVIEW_ISMS_GOVERNANCE` can verify, and self-verification is rejected even for administrators. Unverified measurements remain visible in history but are excluded from performance evaluation.

### 2.5 ISMSObjectiveLink

An objective may link to an existing project-scoped asset, risk, gap assessment, SoA item or document, or to a global ISO control. The service validates that the target exists and belongs to the requested project where applicable. The link table intentionally uses a typed target reference because the supported target entities have different parent tables; target validation is enforced at the service boundary.

## 3. Service boundary

`ISMSGovernanceService` provides:

- create, update and list objectives;
- immutable revision history;
- independent approval/activation;
- explicit lifecycle transitions;
- create and list metrics;
- record and list measurements;
- independent measurement verification;
- project-safe links to existing ISMS entities;
- metric performance and project dashboard read models.

Every service operation revalidates the trusted session, permission and project access. Every query includes `project_id`; nested objective/metric IDs are checked against that same project. Mutations flush but never commit. The caller owns the transaction, so the domain row and its `AuditLog` event commit or roll back together.

## 4. Authorization

- `MANAGE_ISMS_GOVERNANCE`: granted to `ISMS_ANALYST` and `ADMINISTRATOR`; allows objective/metric authoring, measurement recording and linking.
- `REVIEW_ISMS_GOVERNANCE`: granted to `ISMS_AUDITOR` and `ADMINISTRATOR`; allows objective approval and measurement verification.
- `VIEW_PROJECT`: required for reads.

The separation prevents the recorder from verifying their own measurement. The administrator role retains all permissions through the existing `set(Permission)` rule.

## 5. Lifecycle and evaluation rules

- New objectives start in `DRAFT`.
- Approval requires an active project-member owner, due date and at least one active metric.
- Only `DRAFT` objectives can be approved to `ACTIVE`; the approver must differ from both the objective creator and its owner.
- `ACTIVE` may move to `ON_HOLD`, `ACHIEVED` or `CANCELLED`; `ON_HOLD` may return to `ACTIVE` or be cancelled; an achieved objective may be explicitly reopened to `ACTIVE`.
- An objective can be marked `ACHIEVED` only when every active metric has independently verified data and its configured aggregate meets the target.
- Metrics can be added to draft or active objectives. Measurements can be recorded only while the objective is active and the metric is active.
- Dashboard states distinguish no verified data from off-target performance. Missing data is never silently treated as zero.
- `AT_LEAST` means aggregate >= target; `AT_MOST` means aggregate <= target; `EQUALS` uses a small floating-point tolerance.

## 6. Persistence and migration

Migration 16 creates five additive tables:

1. `isms_objectives`
2. `isms_objective_revisions`
3. `isms_objective_metrics`
4. `isms_objective_measurements`
5. `isms_objective_links`

It adds project/objective/metric foreign keys, uniqueness constraints and project-scoped indexes. It does not alter or rewrite historical rows. The migration is idempotent and uses `CREATE TABLE/INDEX IF NOT EXISTS`, consistent with the repository migration mechanism.

## 7. UI

`ui/isms_governance.py` provides a thin Streamlit workspace with:

- project objective list and summary metrics;
- draft objective creation;
- objective approval for reviewers;
- metric creation and configuration;
- measurement recording with optional evidence document IDs;
- independent measurement verification;
- objective revision and measurement history;
- links to existing ISMS records.

The page is registered in the existing navigation/dispatch boundary. Business logic, RBAC and writes remain in the service layer.

## 8. Verification scope

Targeted checks cover:

- objective creation, uniqueness, date validation and project isolation;
- revision creation, immutable history and no-op rejection;
- approval preconditions and role separation;
- metric target operators and aggregation;
- measurement period/evidence validation;
- independent verification and no self-verification;
- achievement gating and explicit reopening;
- dashboard treatment of unverified data;
- additive migration 16 and upgrade from schema 15;
- navigation mapping and project-scoped state key.

The source archive does not include `.git` metadata. The live Windows checkout, browser rendering and full project regression remain unverified until the patch is applied and checked there.

## 9. Explicit exclusions / follow-up

- Internal audit programme and engagements (TASK 7.9.2).
- Nonconformity and corrective-action workflow (TASK 7.9.3).
- Management review snapshots and decisions (TASK 7.9.4).
- Continual-improvement overview (TASK 7.9.5).
- Metric-definition revisioning, scheduled reminders, external data connectors, numerator/denominator KPI builders and bounded evaluation windows.
- Objective/metric deletion and full edit/deactivation UI for metrics.

These exclusions are intentional; no claim is made that the complete Milestone 7.9 governance cycle is already delivered.
