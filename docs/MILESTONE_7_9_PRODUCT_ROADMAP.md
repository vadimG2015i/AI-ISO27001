# Milestone 7.9 — ISMS Governance & Continual Improvement Product Roadmap

**Project:** AI-ISO27001
**Milestone:** 7.9
**Status:** PROPOSED — planning baseline only
**Date:** 2026-12-04
**Architecture:** [`architecture/MILESTONE_7_9_ISMS_GOVERNANCE_ARCHITECTURE.md`](architecture/MILESTONE_7_9_ISMS_GOVERNANCE_ARCHITECTURE.md)

---

## 1. Why 7.9 follows 7.8

Milestone 7.8 closed the current quality, integrity and traceability work with `ACCEPTED WITH LIMITATIONS`. Its residual actions are retained for risk-based release gates; they are not a reason to create another cycle of blanket audits.

The next product gap is the operational ISMS cycle. The existing product snapshot already contains Information Asset Inventory, risk governance/treatment, versioned SoA, control implementation and effectiveness monitoring, compliance assessment snapshots, evidence provenance and report snapshots. The inspected source snapshot does not contain dedicated domain components for ISMS objectives/measurements, internal-audit programme/engagements, nonconformity/corrective-action lifecycle or management reviews.

Milestone 7.9 therefore adds these capabilities as integrated domain workflows. It is not a replacement for Milestone 7.8 and does not promote its residual limitations to PASS.

## 2. Product outcome

A project can operate a recurring, auditable improvement cycle:

**Objectives → Measurements → Internal Audits → Nonconformities → Corrective Actions → Management Review → Improvement Actions**

The cycle reuses existing asset, risk, SoA, control implementation, evidence and assessment records. Every metric and decision has an explicit scope, period, owner, source and history.

## 3. Capability scope

| Capability | Current baseline in inspected snapshot | Milestone 7.9 target |
|---|---|---|
| Objectives (6.2) | No dedicated objective model/service found | Owned, measurable, versioned objectives with target, baseline and plan |
| Monitoring/measurement (9.1) | Existing control effectiveness, risk reviews and operational status data | Explicit metric definitions, periodic measurements, provenance and evaluation |
| Internal audit (9.2) | Technical `AuditLog` exists; it is not an internal audit programme | Risk-based programme, engagement planning, criteria, auditor independence, findings and report |
| Nonconformity/corrective action (10.2) | Existing findings and risk treatment are separate domains | Human-controlled nonconformity and corrective-action lifecycle with effectiveness verification |
| Management review (9.3) | Existing assessment/report snapshots, but no dedicated review record found | Immutable input snapshots, meeting record, decisions, assigned actions and revisions |
| Continual improvement (10.1) | Existing risk, effectiveness and treatment monitoring | Traceable improvement opportunities and cross-domain action overview |

## 4. Ordered implementation plan

Tasks are sequential at the contract and persistence boundaries. A dependent task starts only after its predecessor is accepted. The implementation agent must not expand a slice into the entire milestone.

### TASK 7.9.0 — Architecture & Roadmap (this task)

- Reconcile current source snapshot and product gaps.
- Define domain boundaries, lifecycle contracts, data model, security and migration constraints.
- Produce this roadmap and the architecture specification.
- **Status:** documentation patch prepared; no application source changes.

### TASK 7.9.1 — ISMS Objectives & Measurement Foundation

**Outcome:** project owners can define, approve, assign and periodically measure information-security objectives.

Scope:
- objective and objective-revision records;
- metric definition, unit, baseline, target, direction, period and frequency;
- owner assignment to active project members;
- immutable measurement records with evidence/source references;
- deterministic progress evaluation and overdue/off-track/not-measured states;
- project-scoped service, RBAC and thin UI.

Excludes: internal audits, corrective actions, management review, AI-generated performance values and external BI integrations.

**Depends on:** TASK 7.9.0 architecture approval.

### TASK 7.9.2 — Risk-Based Internal Audit Programme & Engagements

**Outcome:** audit leads can plan and execute internal audits with traceable scope, criteria, independence and results.

Scope:
- programme and engagement models/services;
- scope and criteria references to controls, SoA version, assets, risks and processes;
- auditor assignment and conflict detection against known owners/implementers;
- criterion results, objective evidence links, findings/observations/opportunities;
- report and closure record with immutable version history;
- thin UI and targeted service/UI tests.

Excludes: external auditor portal, automatic audit conclusions and automatic conversion of findings to nonconformities.

**Depends on:** TASK 7.9.1 shared project/owner/measurement conventions and TASK 7.9.0.

### TASK 7.9.3 — Nonconformity & Corrective Action Lifecycle

**Outcome:** identified nonconformities can be corrected, analyzed, assigned, implemented and independently checked for effectiveness.

Scope:
- source-linked nonconformity records;
- explicit distinction between correction, cause analysis and corrective action;
- one-to-many corrective actions with owner, due date and completion evidence;
- effectiveness verification by an authorized reviewer;
- close/reject/reopen transitions and full audit history;
- optional links to risk/SoA/control implementation without duplicating those domains.

Excludes: replacing RiskTreatmentAction, automatic closure, AI-only root-cause decisions and generic ticketing integrations.

**Depends on:** TASK 7.9.2 finding/source contracts and TASK 7.9.0.

### TASK 7.9.4 — Management Review & Decision Records

**Outcome:** management can conduct and preserve a review of ISMS performance and decisions for a defined project period.

Scope:
- review period, scope, chair, attendees and meeting metadata;
- configurable inputs from objectives, measurements, audit results, nonconformities, corrective actions, risks, SoA, control effectiveness and assessment snapshots;
- immutable input snapshot with schema/source versions and completeness state;
- decisions, resource needs, improvement actions, owners and due dates;
- prepared/held/approved/superseded lifecycle and revision support.

Excludes: automatic meeting creation, inferred management approval and mutation of source domain records.

**Depends on:** TASKS 7.9.1, 7.9.2 and 7.9.3.

### TASK 7.9.5 — Continual Improvement Overview & Cross-Domain Integration

**Outcome:** project users can see the status of the improvement cycle and act on overdue or ineffective items.

Scope:
- read-model/dashboard over authoritative services;
- traceable objective progress, audit coverage, open nonconformities, corrective-action effectiveness and management decisions;
- explicit denominators, periods, exclusions, source and freshness for every KPI;
- navigation from every aggregate to its source records;
- integration with existing workspace and report snapshot/export architecture.

Excludes: a new analytics warehouse, opaque composite compliance scores and duplicate persistence of domain status.

**Depends on:** TASKS 7.9.1–7.9.4.

### TASK 7.9.6 — End-to-End Acceptance & Milestone Closure

**Outcome:** the governance journey is accepted on real service/UI paths and remaining limitations are explicit.

Scope:
- targeted end-to-end journey from objective to management-review action;
- project isolation, RBAC, auditor independence, approval separation and transaction tests;
- migration and snapshot reproducibility checks;
- risk-based browser acceptance;
- residual-action register and final acceptance matrix.

Full regression is run only at the agreed milestone/release gate, not after every small change.

**Depends on:** TASK 7.9.5.

## 5. Dependency graph

```text
7.9.0 Architecture & Roadmap
        |
        v
7.9.1 Objectives & Measurement
        |
        v
7.9.2 Internal Audit Programme & Engagements
        |
        v
7.9.3 Nonconformity & Corrective Action
        |
        v
7.9.4 Management Review
        |
        v
7.9.5 Continual Improvement Overview
        |
        v
7.9.6 End-to-End Acceptance & Closure
```

The sequence is intentionally conservative. Some implementation work may be parallelized only after shared contracts and schema boundaries are accepted; no parallel work is assumed in this plan.

## 6. Architecture and delivery rules

1. Reuse `Project`, trusted `UserContext`, `AuditLogger`, existing risk/SoA/asset/control/evidence services and report snapshot architecture.
2. Do not create another risk, evidence, compliance or workflow engine.
3. Distinguish technical audit events (`AuditLog`) from internal audit domain records.
4. Distinguish corrective actions from risk-treatment actions.
5. Keep AI outputs as proposals; human decisions remain explicit and attributable.
6. Use project-scoped foreign keys/association tables for authoritative links; do not rely on JSON-only identifiers.
7. Use additive migrations only; preserve all historical snapshots and records.
8. No dependency additions, deployment changes, external integrations or destructive Git operations without explicit approval.
9. Each task is one-pass implementation + focused verification + completion report; no separate preparation/review/commit loop unless a material defect requires it.
10. Every Kilo report must include complete contents of created/modified source and relevant test files, or named complete appendices with an inventory, sizes and SHA-256 values. Never truncate.
11. Reports should target 10–20 KB and stay below 30 KB; split logs above 20 KB. Exclude reports/temp artifacts from checkpoint commits unless explicitly required.
12. No commit or push without explicit project-owner authorization.

## 7. Milestone acceptance criteria

- **AC-01 Objectives:** objective definitions, owners, metric versions and measurement periods are explicit and reproducible.
- **AC-02 Measurement:** values have sources, denominators/scope and time windows; missing data is not interpreted as zero or success.
- **AC-03 Internal audit:** programmes and engagements preserve scope, criteria, methods, auditors, independence decisions and results.
- **AC-04 Nonconformity:** source, requirement, evidence, classification and immediate correction are retained.
- **AC-05 Corrective action:** cause analysis, assigned actions, due dates, completion evidence and independent effectiveness verification are preserved.
- **AC-06 Management review:** input snapshots are versioned; held/approved decisions and resulting actions are attributable and immutable.
- **AC-07 Integration:** links to assets, risks, SoA, control implementation, evidence and assessment snapshots resolve within the same project.
- **AC-08 Security:** all operations enforce trusted context, least privilege, project isolation and transactionally consistent audit events.
- **AC-09 Reporting:** every report identifies scope, period, schema version, source records and limitations.
- **AC-10 Acceptance:** agreed targeted service/UI journey passes; unexecuted checks are not represented as verified.

## 8. Milestone 7.8 residual actions carried forward

The following remain governed by the existing `MILESTONE_7_8_RESIDUAL_ACTIONS.md`; they are not silently closed by 7.9 planning:

- runtime audit evidence across the 99 `AuditLogger` call sites remains risk-based and trigger-driven;
- full regression after the final 7.8.5 patch is run at the next justified release gate;
- browser/UI acceptance is performed where a release or changed UI path requires it;
- historical overwritten browser artifacts are not reconstructed;
- pre-task Git provenance limitations remain historical and do not justify rewriting history.

## 9. First implementation task

The first implementation slice is **TASK 7.9.1 — ISMS Objectives & Measurement Foundation**. It is the smallest useful foundation for the recurring governance cycle and establishes common project ownership, metric versioning and measurement provenance before internal audit and management-review snapshots depend on them.

TASK 7.9.1 must begin with a read-only inspection of the live repository's models, migrations, RBAC matrix, project membership and UI conventions. The implementation must not assume the source archive is identical to the live working tree.
