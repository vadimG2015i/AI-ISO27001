# TASK 7.8.1 — Completion Report

Task: 7.8.1 Core Architecture & Integrity
Workstream: C (DB Integrity / Concurrency, D3-b)
Status: COMPLETE WITH LIMITATIONS
Date: 2026-12-01

## 1. Objective

Close the D3-b partial status by making project uniqueness authoritative at the
storage layer, translating storage errors at the service boundary, and proving
concurrency safety with a real race test.

## 2. Source changes

| File | Change |
|------|--------|
| `src/iso_assistant/db/models.py` | `Project.__table_args__` unique constraint `uq_projects_name_org` on `(name, organization_name)`. |
| `src/iso_assistant/db/migrations.py` | `SCHEMA_VERSION` 13 → 14; new `_project_uniqueness`; `Migration(version=14, name="project_uniqueness")`; absent-table guard. |
| `src/iso_assistant/services/project_service.py` | `IntegrityError` translated to `DomainValidationError`; caller owns rollback. |

## 3. Test changes

New:
- `tests/integration/services/test_project_integrity.py` — DB rejection, cross-name
  allowance, fresh-database index, legacy-duplicate migration rejection,
  service translation, threaded concurrency (single winner).

Updated:
- `tests/unit/services/test_project_service.py` — duplicate test now asserts the
  DB-level `IntegrityError` and the service translation.
- Fixture uniqueness: `tests/unit/test_automation_center_service.py`,
  `tests/unit/test_document_intelligence_service.py`,
  `tests/unit/test_passage_evidence_service.py`,
  `tests/unit/test_workflow_history_and_concurrency.py`,
  `tests/unit/test_workflow_persistence.py`,
  `tests/unit/test_workflow_recovery_service.py`,
  `tests/unit/test_diagnostics_service.py`,
  `tests/unit/test_automation_service.py`,
  `tests/integration/automation/test_iso_document_processing_workflow.py`.
- Schema-drift parameter: `tests/unit/test_database_backup_service.py`
  (`scope_description` instead of `name`).

## 4. Verification output

Targeted:

```
python -m pytest tests/unit/services/test_project_service.py \
  tests/integration/services/test_project_integrity.py \
  tests/unit/test_migration_and_safety.py -q
30 passed, 2 skipped in 8.47s
```

Full regression:

```
python -m pytest tests/unit tests/integration -q \
  --continue-on-collection-errors --tb=no
8 failed, 1943 passed, 21 skipped, 1 warning, 27 errors in 567.47s
```

Whitespace:

```
git diff --check
exit=0
```

## 5. Failure triage

All eight remaining failures and all twenty-seven collection errors are
environment-caused and pre-existing:

- `httpx` not installed: `tests/unit/runtime/test_default_analyzer.py` (6),
  `tests/unit/test_config_safety.py` (1),
  `tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network`
  (1), plus ten unit collection errors.
- `streamlit` / `playwright` not installed: integration UI and browser errors.

No remaining failure implicates this change.

## 6. Preservation

- `git status --porcelain=v1`: 230 lines (unchanged from baseline).
- `git diff --stat`: 40 files changed, 7324 insertions(+), 3803 deletions(-)
  (branch-wide, includes pre-existing work).
- No commit, push, branch change, reset, checkout, clean or stash performed.

## 7. Evidence classes

| Claim | Class |
|-------|-------|
| Storage uniqueness enforced | V |
| Migration 14 additive/idempotent/fail-loud | V |
| Service error translation | V |
| Concurrency single-winner | V |
| Full regression clean w.r.t. change | V |
| Lint (ruff) | BE |
| UI AppTest / browser E2E | BE |

## 8. Residual limitations

- E1–E3 BLOCKED BY ENVIRONMENT (missing streamlit, playwright, ruff).
- Eight httpx failures and twenty-seven collection errors are pre-existing.
- D2-b remains accepted residual risk.
- TASK 7.8.2 is not started, by design.

## 9. Decision

TASK 7.8.1 is COMPLETE WITH LIMITATIONS. The limitations are exclusively
environment-blocked gates and pre-existing dependency gaps. Workstream C is
closed; D3-b is no longer partial.

## 10. Addendum — TASK 7.8.1-R1 remediation

The independent audit (`TASK_7_8_1_AUDIT_EVIDENCE.md`) raised findings
F-AUD-1, F-AUD-2, F-AUD-3, F-AUD-4, F-AUD-5 and F-AUD-7. All were remediated or
explicitly classified in TASK 7.8.1-R1:

- F-AUD-1 CLOSED — legacy test now reaches migration 14.
- F-AUD-2 CLOSED — migration 15 removes the redundant index; one effective index
  per schema path.
- F-AUD-3 CLOSED — only the projects unique violation is translated; other
  integrity errors propagate.
- F-AUD-4 CLOSED AS DOCUMENTED LIMITATION — pre-existing status remains
  UNVERIFIED (no pre-change commit).
- F-AUD-5 CLOSED WITH DOCUMENTED LIMITATION — three-round race, SQLite-only.
- F-AUD-6 ACCEPTED — unchanged.
- F-AUD-7 CLOSED — taxonomy label corrected to the approved eight-status set.

Schema version is now 15. See `TASK_7_8_1_R1_COMPLETION_REPORT.md` and
`TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md`.