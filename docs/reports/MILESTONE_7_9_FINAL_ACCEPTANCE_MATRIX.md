# Milestone 7.9 — Final Acceptance Matrix

**Date:** 2026-12-04
**Evidence basis:** supplied source snapshot plus combined TASK 7.9.1–7.9.6 implementation
**Overall disposition:** IMPLEMENTED / PASS WITH LIMITATIONS ON SNAPSHOT — LIVE CHECKOUT PENDING

| ID | Acceptance criterion | Evidence | Snapshot result | Limitation |
|---|---|---|---|---|
| AC-01 | Objectives are owned, measurable, versioned and reproducible. | TASK 7.9.1 service tests; objective revisions and metric/measurement records. | PASS | Live checkout not yet applied. |
| AC-02 | Measurements preserve source, period, verification and deterministic evaluation; missing data is not zero. | Objective measurement tests; dashboard null semantics. | PASS | No configurable rolling aggregation window. |
| AC-03 | Internal audits preserve programme, period, rationale, scope, criteria, method, auditors, independence, results and report. | Internal audit service and end-to-end journey tests; migration 17. | PASS | No independence exception workflow, scheduled recurrence or browser acceptance. |
| AC-04 | Nonconformities preserve source, requirement, evidence, correction and containment. | NC source validation, normalized evidence links and end-to-end audit-finding-to-NC test. | PASS | Supported sources are limited to manual, audit finding, existing Finding, AssessmentSnapshot and ControlEffectivenessReview. |
| AC-05 | Corrective actions preserve cause analysis, owner, due date, implementation evidence and independent effectiveness. | CAPA lifecycle tests; failed/effective verification paths; automatic closure and transaction tests. | PASS | No external ticketing integration. |
| AC-06 | Management-review snapshots are versioned, stale-aware and decisions are attributable. | Snapshot freshness, partial acknowledgement, held/approved lifecycle, decision-link tests. | PASS | Fixed schema-v1 input set; no custom input checklist. |
| AC-07 | New governance domains link to existing ISMS records without duplicating risk/evidence state. | Normalized audit scope/coverage, evidence links, decision links, source-validated NC records. | PASS | Dashboard does not yet provide deep-link navigation for every aggregate. |
| AC-08 | Trusted context, least privilege, project isolation, independence and transactionally consistent audit events are enforced. | Permission matrix, cross-project source checks, reviewer/self-verification tests and rollback test. | PASS | No separate penetration test or full browser security run. |
| AC-09 | Audit reports and management-review snapshots preserve source versions/fingerprints and limitations. | Immutable report snapshot test; management-review SHA-256 fingerprint and stale-source test. | PASS | Export/render integration with existing report export service is not implemented in this slice. |
| AC-10 | Agreed end-to-end journey and regression checks pass; unexecuted checks are not represented as verified. | Final targeted suite: 122 passed; Python compilation passed; migration 17 fresh/upgrade tests passed. | PASS WITH LIMITATIONS | Full suite timed out on an earlier intermediate build; Streamlit/browser/Ruff/live-checkout checks remain pending. |

## Release gate decision

The integrated implementation is accepted as a complete source-snapshot delivery with limitations. It is **not yet accepted on the live Windows working tree**. The combined patch must pass `git apply --check` in the user's actual checkout, targeted tests must pass there, the application must start and apply migration 17 successfully against a backed-up database, and the UI journey must be exercised before live acceptance or commit/push.
