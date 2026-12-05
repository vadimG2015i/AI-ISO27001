# Milestone 7.8 — Task Roadmap

Ordered task sequence for Milestone 7.8. Each task lists its workstream, its
deliverable and its verification gate. A task may not start before its
predecessor is closed.

## TASK 7.8.0 — Architecture & Execution Plan (documentation only)

Workstream: all (planning)
Deliverables:
- `MILESTONE_7_8_ARCHITECTURE_PLAN.md`
- `MILESTONE_7_8_WORKSTREAMS.md`
- `MILESTONE_7_8_TASK_ROADMAP.md`
- `MILESTONE_7_8_VERIFICATION_STRATEGY.md`
- `MILESTONE_7_8_RISK_REGISTER.md`
- `TASK_7_8_0_COMPLETION_REPORT.md`
Gate: documentation review; no source or test changes.
Status: COMPLETE.

## TASK 7.8.1 — Core Architecture & Integrity (Workstream C)

Deliverables:
- Migration 14 `project_uniqueness` (additive, idempotent, fail-loud).
- `Project` model `UniqueConstraint(name, organization_name)`.
- `ProjectService` translation of `IntegrityError` to `DomainValidationError`.
- `tests/integration/services/test_project_integrity.py` (DB, migration,
  concurrency).
- `TASK_7_8_1_ARCHITECTURE_DECISIONS.md`
- `TASK_7_8_1_COMPLETION_REPORT.md`
Gates: targeted tests; full unit + integration regression; `git diff --check`.
Status: COMPLETE WITH LIMITATIONS (environment-blocked gates only).

## TASK 7.8.2 — UI Runtime Reliability (Workstream A)

Deliverables: renderer execution guard, fallback tests.
Gate: unit tests; UI smoke (blocked locally).
Status: NOT STARTED.

## TASK 7.8.3 — Context Isolation (Workstream B)

Deliverables: project-switch context clear, isolation tests.
Gate: unit tests; UI AppTest (blocked locally).
Status: NOT STARTED.

## TASK 7.8.4 — Verification Architecture (Workstream D)

Deliverables: evidence taxonomy application, matrix closure.
Gate: no placeholder references; class mapping complete.
Status: NOT STARTED.

## TASK 7.8.5 — Traceability & Audit Evidence (Workstream E)

Deliverables: audit coverage for new transitions, rollback test.
Gate: audit emission tests.
Status: NOT STARTED.

## Sequencing rules

1. 7.8.0 must close before any 7.8 implementation task.
2. 7.8.1 must close before 7.8.4 (evidence depends on C output).
3. 7.8.2 and 7.8.3 may run in parallel.
4. 7.8.5 starts only after 7.8.4.
5. No task may report a gate as VERIFIED when the gate was not executed.