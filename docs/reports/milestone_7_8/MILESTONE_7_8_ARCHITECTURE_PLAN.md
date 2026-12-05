# Milestone 7.8 — Architecture & Execution Plan

Status: APPROVED FOR EXECUTION
Scope: Milestone 7.8 (Architecture & Execution Plan)
Supersedes: none
Related: Milestone 7.7 acceptance (ACCEPTED WITH LIMITATIONS)

## 1. Purpose

Milestone 7.7 closed with the decision ACCEPTED WITH LIMITATIONS. The residual
limitations are structural, not cosmetic: database integrity is enforced only in
the application layer, project identity is not unique at the storage layer, and
several verification gates (E1–E3) remain blocked by missing local tooling.

Milestone 7.8 converts those residual limitations into an explicit, ordered
execution plan. It does not re-litigate 7.7 findings. It defines the workstreams,
the task roadmap, the verification strategy and the risk register that govern
all 7.8 implementation tasks.

## 2. Design principles

1. Database truth over application truth. Any invariant that can be expressed as
   a storage constraint is expressed there; the application layer keeps a
   user-facing translation of the storage error.
2. Additive, idempotent, fail-loud migrations. No migration silently deletes or
   merges user data. A migration that cannot converge raises with remediation.
3. Evidence before acceptance. A task is not complete because code exists; it is
   complete when the stated verification gates have recorded output.
4. Environment honesty. Gates that cannot run locally are marked BLOCKED BY
   ENVIRONMENT and are never reported as verified.
5. Preservation. Pre-existing working-tree state is never reset, stashed or
   checked out. New work is additive.

## 3. Workstreams

| ID | Name | Theme |
|----|------|-------|
| A | UI Runtime Reliability | deterministic rendering, exception-safe UI paths |
| B | Context Isolation / State Integrity | project switch clears prior context |
| C | DB Integrity / Concurrency (D3-b) | storage-level uniqueness, race safety |
| D | Quality / Verification Architecture | test taxonomy, evidence closure |
| E | Traceability / Audit Evidence | seven-class evidence model, audit trail |

Workstream C is the first implementation workstream and is delivered by
TASK 7.8.1.

## 4. Execution order

1. TASK 7.8.0 — this documentation set (no source changes).
2. TASK 7.8.1 — Workstream C: database integrity and concurrency architecture.
3. TASK 7.8.2 and successors — Workstreams A, B, D, E, sequenced by the roadmap.

## 5. Exit criteria for the milestone

- Every workstream has a completion report with recorded verification output.
- No task reports VERIFIED for a gate that was not executed.
- Residual limitations are enumerated with an owner and a follow-up task.
- The working tree contains no destructive Git operations and no lost work.