# TASK 7.8.1-R1 — Architecture Decisions

Task: 7.8.1-R1 Database Integrity Hardening & Audit Remediation
Parent: TASK 7.8.1
Audit reference: `TASK_7_8_1_AUDIT_EVIDENCE.md`
Status: COMPLETE WITH LIMITATIONS

## 1. Scope

Remediate audit findings F-AUD-1, F-AUD-2, F-AUD-3, F-AUD-4, F-AUD-5 and
F-AUD-7. F-AUD-6 (downgrade unsupported) is accepted by design and unchanged.
No redesign of the database architecture or migration infrastructure.

## 2. F-AUD-3 — Precise integrity-error classification

### Decision

Classify only the `projects(name, organization_name)` unique violation as a
duplicate project. Every other `IntegrityError` is re-raised unchanged.

### Implementation

`src/iso_assistant/services/project_service.py` adds
`_is_project_duplicate_integrity_error(exc)`:

1. If the driver exposes `sqlite_errorname`, require it to be
   `SQLITE_CONSTRAINT_UNIQUE` or `SQLITE_CONSTRAINT_PRIMARYKEY`; otherwise the
   error is not a duplicate.
2. Match the constraint name `uq_projects_name_org` or the SQLite column list
   `projects.name` + `organization_name` in the combined message.
3. A unique violation on any other table therefore cannot be reported as a
   duplicate project.

The `except IntegrityError` block translates only when the helper returns True
(chaining the original via `raise ... from exc`); otherwise it re-raises.

### Rationale

SQLite reports the column list, not the constraint name, in
`UNIQUE constraint failed: ...`. Driver error names are stable across SQLite
versions and are preferred over message parsing alone; the message check adds
table/column specificity. No new exception type is introduced.

### Alternatives rejected

- Message-only matching: unstable and could misclassify other tables.
- Re-querying after the error: the session is rollback-only, so a query would
  raise `PendingRollbackError`; the service must not roll back (caller owns it).
- Translating all integrity errors to a domain error: the original defect.

## 3. F-AUD-1 — Realistic legacy migration test

### Decision

Build the legacy database by applying migrations 1–13 and then recreating
`projects` without the constraint via a temporary table, instead of
`ALTER TABLE ... RENAME`.

### Rationale

SQLite rewrites foreign-key references when a table is renamed, so the previous
fixture failed at migration 8 (`no such table: main.projects_legacy`) and never
reached migration 14. The temporary-table rebuild preserves foreign keys and
produces a genuine pre-constraint schema.

### Evidence

The test now asserts the outer error names migration 14, the chained cause
contains the actionable duplicate message, no rows were changed, migration 14 is
not recorded, and the database remains usable.

## 4. F-AUD-2 — Remove the redundant unique index

### Decision

Keep migration 14 unchanged (historical migrations are not rewritten) and add
migration 15 `project_index_dedup`, which drops the explicit
`uq_projects_name_org` index only when a unique constraint index
(`origin='u'`) on the same columns exists.

### Resulting schema paths

| Path | Indexes on (name, organization_name) |
|------|--------------------------------------|
| Fresh `create_all()` + migrations | one, `origin='u'` (constraint autoindex) |
| Legacy upgraded through 14 + 15 | one, `origin='c'` (explicit migration index) |
| Already at 14 (both indexes) | migration 15 drops the explicit one |
| Duplicates present | migration 14 fails first; 15 is not reached |

### Rationale

- Fresh databases get uniqueness from the model constraint; the explicit index
  is redundant.
- Legacy databases have no constraint, so the explicit index is the only
  protection and must be kept.
- Detection uses `PRAGMA index_list` / `PRAGMA index_info`, not table
  reconstruction, and is idempotent.

### Alternatives rejected

- Editing migration 14 to be conditional: rewrites a historical migration.
- Dropping the explicit index unconditionally: removes protection on legacy
  databases.
- Table rebuild: destructive and unnecessary.

## 5. F-AUD-4 — Regression baseline

### Decision

Retain PRE-EXISTING STATUS UNVERIFIED.

### Rationale

All TASK 7.8.1 files are untracked (`??`); there is no pre-change commit to
check out, and the task forbids rewriting the working tree. The eight failures
and twenty-seven collection errors are independently shown to be caused by
missing `httpx`/`streamlit`/`playwright` (declared in `requirements*.txt` but
not installed), which is a cause statement, not a baseline comparison.

## 6. F-AUD-5 — Concurrency evidence

### Decision

Repeat the barrier race three times with a fresh database per round, assert no
`"error"` outcome (so a lock failure cannot be mistaken for a duplicate), and
document the SQLite configuration and its limits.

### Documented boundaries

- SQLite file database, WAL, `busy_timeout=5000` (connection layer),
  `check_same_thread=False`, `timeout=10` (test).
- No PostgreSQL/MySQL, multi-process or production-load claim.

## 7. F-AUD-7 — Evidence taxonomy

### Decision

Retain the approved eight-status vocabulary from the 7.7.6 matrix and correct
only the erroneous "seven-class" label in the 7.8.0 strategy.

### Rationale

The approved matrix enumerates eight tokens (VERIFIED, VERIFIED WITH LIMITATIONS,
IMPLEMENTED — NOT FULLY VERIFIED, PARTIAL, BLOCKED BY ENVIRONMENT, NOT VERIFIED,
NOT AVAILABLE, NOT APPLICABLE). The count label was wrong; the classification
itself is unchanged.

## 8. F-AUD-6 — Downgrade

No change. Unsupported downgrade remains an explicit, actionable design decision
(`IncompatibleSchemaError`).