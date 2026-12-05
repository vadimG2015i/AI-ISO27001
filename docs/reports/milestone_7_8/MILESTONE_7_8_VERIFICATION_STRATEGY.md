# Milestone 7.8 — Verification Strategy

## 1. Evidence classes

Every verification claim is assigned exactly one status from the approved
Milestone 7.7.6 vocabulary
(`docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md`):

| Status | Meaning |
|--------|---------|
| VERIFIED | gate executed, output recorded |
| VERIFIED WITH LIMITATIONS | executed, bounded scope |
| IMPLEMENTED — NOT FULLY VERIFIED | code exists, runtime not verified |
| PARTIAL | some aspects executed, others not |
| BLOCKED BY ENVIRONMENT | gate could not run locally |
| NOT VERIFIED | no supporting evidence |
| NOT AVAILABLE | artefact/spec not available |
| NOT APPLICABLE | out of scope |

Correction (TASK 7.8.1-R1, F-AUD-7): earlier 7.8.0 text labelled this a
"seven-class" taxonomy while the approved matrix enumerates eight status tokens.
The approved eight-status vocabulary is retained unchanged; only the incorrect
count label is corrected. Historical audit records are preserved.

A claim may not be promoted to a higher status without new recorded output.

## 2. Gate inventory

| Gate | Command / method | Local availability |
|------|------------------|--------------------|
| G1 unit | `pytest tests/unit` | available |
| G2 integration | `pytest tests/integration` | available |
| G3 migration | `pytest tests/unit/test_migrations.py` | available |
| G4 concurrency | `pytest tests/integration/services/test_project_integrity.py` | available |
| G5 whitespace | `git diff --check` | available |
| G6 lint | `ruff` | BLOCKED (not installed) |
| G7 UI AppTest | streamlit AppTest | BLOCKED (streamlit not installed) |
| G8 browser E2E | playwright | BLOCKED (not installed) |
| G9 HTTP | httpx | BLOCKED (not installed) |

## 3. Environment gates E1–E3

- E1: UI AppTest execution.
- E2: browser end-to-end journeys.
- E3: lint (ruff).

E1–E3 are recorded separately from functional gates and never counted as
VERIFIED.

## 4. Regression policy

- Targeted tests must pass before the full regression is run.
- Full regression is `pytest tests/unit tests/integration --continue-on-collection-errors`.
- Collection errors caused by missing optional dependencies are recorded as BE,
  not as failures of the change under test.
- Any failure whose traceback implicates the change under test blocks closure.

## 5. Acceptance rule

A task is COMPLETE only when:
1. all targeted gates pass;
2. the full regression shows no failure attributable to the change;
3. `git diff --check` is clean;
4. every unexecuted gate is listed as BE with the missing dependency named.

Otherwise the status is COMPLETE WITH LIMITATIONS or BLOCKED.