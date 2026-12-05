# Milestone 7.8 — Workstreams

This document defines the five 7.8 workstreams, their scope, their deliverables
and their verification gates. It is the authoritative decomposition referenced by
the architecture plan and the task roadmap.

## Workstream A — UI Runtime Reliability

Objective: make UI rendering deterministic and exception-safe.

Scope:
- Remove non-deterministic render paths.
- Wrap renderer execution so a single failing renderer cannot abort a page.
- Replace generic error surfaces with actionable messages.

Deliverables:
- Renderer execution guard with recorded fallback behaviour.
- Tests that force a renderer exception and assert page survival.

Verification gates:
- Unit tests for the guard.
- UI smoke test (blocked locally: streamlit unavailable).

## Workstream B — Context Isolation / State Integrity

Objective: guarantee that switching projects clears all prior context.

Scope:
- `_clear_document_context()` must drop document and evidence selection.
- Project switch must invoke the clear path.
- No residual selection may leak across projects.

Deliverables:
- Explicit clear function invoked on project change.
- Tests asserting selection keys are absent after switch.

Verification gates:
- Unit tests for the clear path.
- UI AppTest (blocked locally: streamlit unavailable).

## Workstream C — DB Integrity / Concurrency (D3-b)

Objective: enforce project identity and concurrent-write safety at the storage
layer, closing the D3-b partial status.

Scope:
- Unique constraint on `projects(name, organization_name)`.
- Migration that adds the constraint additively and fails loud on legacy
  duplicates.
- Service-layer translation of the storage error into a domain error.
- Concurrency tests that race two creators and assert exactly one winner.

Deliverables:
- Migration 14 (`project_uniqueness`).
- Model-level `UniqueConstraint`.
- `ProjectService` integrity translation.
- Integration tests for DB, migration and concurrency behaviour.

Verification gates:
- Targeted tests (service, migration, integrity, concurrency).
- Full unit + integration regression.
- `git diff --check`.

## Workstream D — Quality / Verification Architecture

Objective: make verification claims auditable.

Scope:
- Seven-class evidence taxonomy.
- Exact test node identifiers in acceptance matrices.
- Separation of environment-blocked gates from functional gates.

Deliverables:
- Verification strategy document.
- Evidence closure appendices.

Verification gates:
- Matrix contains no placeholder references.
- Every claim maps to a class.

## Workstream E — Traceability / Audit Evidence

Objective: ensure every state change is traceable.

Scope:
- Audit action coverage for new state transitions.
- Previous-state folding into `new_state` where `old_state` is unavailable.
- Append-only audit semantics.

Deliverables:
- Audit action constants for new transitions.
- Tests asserting audit rows for each transition.

Verification gates:
- Unit tests for audit emission.
- Rollback-on-audit-failure test.

## Dependency graph

```
A ──┐
B ──┼──> D ──> E
C ──┘
```

C is independent and is delivered first (TASK 7.8.1). A and B are independent of
each other. D consumes evidence from A, B and C. E consumes D.