# TASK 7.9.0 — ISMS Governance & Continual Improvement Architecture Roadmap

**Project:** AI-ISO27001
**Milestone:** 7.9 — ISMS Governance & Continual Improvement
**Task:** 7.9.0
**Status:** COMPLETE — PLANNING BASELINE PROPOSED
**Type:** Architecture discovery, product-gap definition and implementation roadmap
**Date:** 2026-12-04

---

## 1. Executive summary

Prepared the architecture baseline for the next product stage: ISMS Governance & Continual Improvement. The objective is to move beyond one-time compliance assessment and support the recurring governance activities of an operating ISMS: objectives and measurement, internal audits, nonconformities/corrective actions, management review and continual improvement.

The proposed scope follows ISO/IEC 27001:2022 clauses 6.2, 9.1, 9.2, 9.3, 10.1 and 10.2. It reuses existing asset inventory, risk governance, versioned SoA, control implementation/effectiveness, assessment snapshots, evidence provenance, project security and report snapshots.

This task is planning-only. It does not implement source code, tests, migrations, UI, dependencies or configuration.

## 2. Source snapshot and evidence boundary

Architecture discovery used the user-provided `docs(3).zip` Library artifact (15,457,104 bytes, uploaded 2026-12-04). The archive contains `src/`, `tests/`, `ui/`, `docs/` and historical reports, but no `.git` directory. The branch and HEAD were supplied by the current project context (`feature/document-ingestion`, `66c94f8d1721abc62bd17c7ed06cdea723ffe7ad`) and were not independently verified from this archive.

A static source scan confirmed these existing components:

- `InformationAsset` and asset relationship/link models, plus `AssetInventoryService`;
- `Risk`, `RiskTreatment` and risk review/treatment/governance models, plus `RiskGovernanceService`;
- `SoAVersion`, `SoAVersionItem`, `StatementOfApplicabilityItem` and `StatementOfApplicabilityService`;
- `ControlImplementation`, `ControlEffectivenessReview` and `ControlImplementationService`;
- `AssessmentSnapshot`, `PassageEvidence`, `PassageEvidenceControlLink`, `AssessmentReport` and `AuditLog`;
- project-scoped permissions and trusted `UserContext` enforcement.

A source-tree search found no dedicated classes/modules for `ISMSObjective`, `ObjectiveMeasurement`, `InternalAuditProgram`, `InternalAuditEngagement`, `Nonconformity`, `CorrectiveAction` or `ManagementReview` in the inspected `src/iso_assistant` snapshot. Existing `AuditLog` is a technical application event log and is not an internal-audit programme or engagement. Existing `RiskTreatmentAction` is risk treatment and must not be repurposed as a generic corrective-action entity.

This is a snapshot-based discovery, not a claim that the live working tree has no later changes.

## 3. Architecture decision

Use a small set of project-scoped domain services over existing foundations:

- `ISMSObjectiveService`;
- `InternalAuditService`;
- `CorrectiveActionService`;
- `ManagementReviewService`;
- `ISMSPerformanceService` as a derived read model.

No new general-purpose engine is proposed. Services reuse trusted context, project access, AuditLogger, existing evidence and risk/SoA/control services, and immutable report snapshot conventions.

The technical audit trail and internal-audit domain records remain distinct. AI may draft suggestions but cannot approve, classify or close governance records. Authoritative links use foreign keys/association tables rather than JSON-only IDs.

## 4. Proposed delivery sequence

| Task | Scope | Dependency |
|---|---|---|
| 7.9.0 | Architecture and roadmap | Current task |
| 7.9.1 | Objectives and measurement | 7.9.0 approval |
| 7.9.2 | Risk-based internal audit programme and engagements | 7.9.1 contracts |
| 7.9.3 | Nonconformity and corrective-action lifecycle | 7.9.2 finding/source contracts |
| 7.9.4 | Management review and immutable input/decision snapshots | 7.9.1–7.9.3 |
| 7.9.5 | Continual-improvement overview and cross-domain integration | 7.9.1–7.9.4 |
| 7.9.6 | End-to-end acceptance and milestone closure | 7.9.5 |

## 5. Key design controls

- All new records are project-scoped and all service operations revalidate trusted context and permissions.
- Auditor independence is checked by the service against known ownership/implementation assignments.
- Corrective-action effectiveness is verified by an authorized reviewer; the action owner cannot silently self-approve.
- Management-review snapshots capture source versions/fingerprints and expose missing/stale inputs.
- Approved objective revisions, audit reports and management reviews are immutable; corrections create revisions.
- Migrations are additive only; no historical audit/SoA/risk/assessment data is rewritten.
- KPI definitions expose period, population, numerator/denominator, exclusions and source. Missing data is not zero.
- Full regression is reserved for the agreed milestone/release gate; no repeated blanket audit cycle is introduced.

## 6. Deliverables

1. `docs/architecture/MILESTONE_7_9_ISMS_GOVERNANCE_ARCHITECTURE.md`
2. `docs/MILESTONE_7_9_PRODUCT_ROADMAP.md`
3. `docs/reports/TASK_7_9_0_ARCHITECTURE_ROADMAP.md`
4. `docs/DOCUMENTATION_INDEX.md` — links to the new architecture, roadmap and task report.

## 7. Verification and limitations

- Source archive inventory: completed.
- Existing model/service symbol scan: completed.
- Documentation scope and cross-links: checked in the delivery patch.
- Application tests: NOT RUN — no application code changed.
- Ruff/formatters: NOT RUN — no Python code changed.
- Live Git status/branch/HEAD: NOT independently verified because the source archive contains no `.git` metadata.
- Existing user working-tree preservation: cannot be proven from the archive; patch is additive except for a documentation-index link insertion.

## 8. Git and safety disposition

No commit, push, reset, clean, checkout, stash, rebase or branch switch was performed. No dependency, database, source, test, UI or configuration file was modified while preparing this patch. The patch must be checked with `git apply --check` in the user's live working tree before application. No commit or push is authorized.

## 9. Final disposition

**TASK 7.9.0: COMPLETE — PLANNING BASELINE PROPOSED.**

The next implementation task is TASK 7.9.1 — ISMS Objectives & Measurement Foundation. It must be separately authorized and begin with read-only inspection of the live repository; this architecture patch itself does not authorize implementation.
