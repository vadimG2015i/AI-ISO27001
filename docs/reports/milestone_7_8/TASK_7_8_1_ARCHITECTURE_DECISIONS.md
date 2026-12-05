# TASK 7.8.1 — Architecture Decisions

Task: 7.8.1 Core Architecture & Integrity
Workstream: C (DB Integrity / Concurrency, D3-b)
Status: COMPLETE WITH LIMITATIONS
Change class: source + tests + documentation

## 1. Problem statement

Project identity was enforced only in `ProjectService`. Two concurrent callers
could both pass the application pre-check and both insert a project with the same
`(name, organization_name)`. D3-b was therefore PARTIAL: the invariant existed but
was not authoritative.

## 2. Decision summary

| WP | Decision |
|----|----------|
| A | Enforce uniqueness at the storage layer with a `UniqueConstraint` and a unique index. |
| B | Add the constraint through an additive, idempotent, fail-loud migration. |
| C | Translate the storage `IntegrityError` into a domain error at the service boundary. |
| D | Prove race safety with a barrier-synchronised two-thread test. |
| E | Make every test fixture create collision-free project names. |
| F | Keep schema-drift tests valid by dropping a non-indexed column. |
| G | Record decisions, evidence and residual limitations in this document set. |

## 3. WP A — Storage-level uniqueness

`Project` now declares:

```
__table_args__ = (UniqueConstraint("name", "organization_name", name="uq_projects_name_org"),)
```

The database, not the application, is the authority. The application pre-check is
retained for a fast, friendly failure but is no longer relied upon for
correctness.

## 4. WP B — Migration 14 `project_uniqueness`

- `SCHEMA_VERSION` is bumped 13 → 14.
- `_project_uniqueness(conn)`:
  1. returns immediately when the `projects` table is absent
     (`conn.dialect.has_table`), so minimal test databases converge;
  2. groups by `(name, organization_name)` and fails loud with a sampled,
     actionable remediation message when duplicates exist;
  3. otherwise issues `CREATE UNIQUE INDEX IF NOT EXISTS uq_projects_name_org`,
     which is idempotent.
- The function is defined above the `MIGRATIONS` tuple and registered as
  `Migration(version=14, name="project_uniqueness", func=_project_uniqueness)`.

No user data is deleted or merged. A legacy database with duplicates cannot
migrate until an operator resolves them.

## 5. WP C — Service translation

`ProjectService.create_project` wraps the add/flush/membership/audit sequence in
`try/except IntegrityError` and raises
`DomainValidationError("A project with this name and organization already exists.")`.
The caller owns rollback; the service does not commit.

## 6. WP D — Concurrency verification

`tests/integration/services/test_project_integrity.py` includes a threaded test
that:

- creates a file-backed SQLite database with the migration applied;
- seeds one project for foreign-key satisfaction;
- synchronises two threads on a `threading.Barrier(2)`;
- has both call `ProjectService.create_project` with identical name/org;
- asserts exactly one winner, one `DomainValidationError`, and a final row count
  of one.

## 7. WP E — Fixture isolation

The new constraint exposed fixtures that reused a constant project name. Each
helper now derives a unique name from the project id (or a UUID), preserving the
intent of multi-project isolation tests.

## 8. WP F — Schema-drift compatibility

The backup schema-mismatch test dropped `projects.name`, which the new index
prevents. The drift statement now drops the non-indexed `scope_description`
column, preserving the test's intent (detect schema drift).

## 9. WP G — Documentation and evidence

This document plus `TASK_7_8_1_COMPLETION_REPORT.md` record the decisions, the
exact test output and the residual limitations.

## 10. Alternatives rejected

- Application-only locking: does not survive multi-process writers.
- Silent deduplication in the migration: destroys user data.
- Non-unique index: does not enforce the invariant.
- Rejecting the migration when `projects` is absent: breaks minimal test
  databases that never create the table.

## 11. Residual limitations

- E1–E3 (UI AppTest, browser E2E, ruff) remain BLOCKED BY ENVIRONMENT.
- Eight pre-existing failures and twenty-seven collection errors are caused by
  the missing `httpx` dependency and are unrelated to this change.
- D2-b remains an accepted residual risk from Milestone 7.7.