# TASK 7.7.6-I — Evidence Taxonomy & Git Preservation Clarification — Completion Report

**Milestone:** 7.7 — Product Acceptance & Quality
**Branch:** `feature/document-ingestion`
**Type:** Documentation-only audit correction
**Date:** 2026-11-30
**Final status:** COMPLETE WITH LIMITATIONS

## 1. Executive summary

Corrected the three findings from the review of TASK 7.7.6-H. I-1: replaced the
ambiguous scheme with seven explicit classes (SOURCE-VERIFIED, TEST-COVERAGE PRESENT,
EXECUTION-REPORT-BASED, EXECUTION-INDEPENDENTLY-VERIFIED, RUNTIME-VERIFIED,
NOT EXECUTED, NOT VERIFIED); no deprecated combined label remains. I-2: renamed the D2
matrix row to "Static project-scoped key inventory" and separated it from actual state
clearing (NOT VERIFIED). I-3: Git preservation restated as PRESERVED WITH LIMITATIONS —
matching status hash and diffstat prove the compared representations were identical but
not that an already-untracked directory's contents were unchanged. No product status
upgraded; no tests rerun; no source/test/schema/config/dependency change; no commit/push.

## 2. Scope and allowed files

Modified:
- `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md`
- `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_H_COMPLETION_REPORT.md`
Created:
- `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_I_COMPLETION_REPORT.md`
No other file modified or created.

## 3. I-1 evidence taxonomy changes

Seven classes defined and applied throughout the H evidence document. TEST-COVERAGE
PRESENT and EXECUTION-REPORT-BASED are distinct. No deprecated combined label remains.
Historical counts (10 nav, 7 project, 17 unique) preserved as EXECUTION-REPORT-BASED.

## 4. D1–D4 classification results

- D1: renderer-resolution tests TEST-COVERAGE PRESENT + EXECUTION-REPORT-BASED; generic
  UI message and logging SOURCE-VERIFIED (runtime NOT VERIFIED); execution exceptions
  NOT VERIFIED.
- D2: static key inventory TEST-COVERAGE PRESENT + EXECUTION-REPORT-BASED;
  `_clear_document_context()` SOURCE-VERIFIED; actual clearing NOT VERIFIED;
  project-switch clearing NOT VERIFIED; dynamic widget cleanup NOT VERIFIED (D2-b).
- D3: service tests TEST-COVERAGE PRESENT + EXECUTION-REPORT-BASED; DB uniqueness NOT
  VERIFIED; concurrent integrity NOT VERIFIED (D3-b open).
- D4: service tests TEST-COVERAGE PRESENT + EXECUTION-REPORT-BASED; UI flow NOT EXECUTED;
  service-level acceptance retained, not runtime UI acceptance.

## 5. I-2 D2 matrix correction

Row renamed to "Static project-scoped key inventory" with source
`PROJECT_SCOPED_STATE_KEYS`, three membership/preservation tests, EXECUTION-REPORT-BASED,
runtime NOT VERIFIED, limitation H-1 and D2-b. Separate "Actual state clearing" row:
NOT VERIFIED; no behavioural test establishes `_clear_document_context()` removal or
project-switch cleanup. Implementation and tests unchanged.

## 6. I-3 Git preservation correction

Both H documents now state PRESERVED WITH LIMITATIONS with the five precise points:
(1) matching hashes show identical compared porcelain representations; (2) matching
diffstat shows identical compared tracked diff summaries; (3) neither proves untracked
directory contents unchanged; (4) an untracked parent may appear as one `??` entry
without exposing internal changes; (5) therefore exact pre/post contents of the untracked
report directory are not independently proven. No corruption claimed; no new hash
invented; no new comparison implied.

## 7. Reconciliation with Master Acceptance Matrix and Sign-Off

Consistent with D1–D4 reconciliation, F/G reports, Matrix and Sign-Off. Terminology
synchronization gap: Matrix and Sign-Off do not use the seven-class taxonomy; recorded
here. Matrix and Sign-Off unchanged. Overall Milestone 7.7 remains ACCEPTED WITH
LIMITATIONS.

## 8. Residual risks and unresolved limitations

D2-b; D3-b; F20 aspects 4 & 6; H-1 (no behavioural session-state test);
EXECUTION-INDEPENDENTLY-VERIFIED absent; untracked-directory contents not proven.

## 9. Files created/modified

- `EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md` (modified)
- `TASK_7_7_6_H_COMPLETION_REPORT.md` (modified)
- `TASK_7_7_6_I_COMPLETION_REPORT.md` (created)

## 10. Git before/after evidence and comparison

- Branch: `feature/document-ingestion`.
- BEFORE: 229 porcelain lines; SHA256 `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`; diffstat 40 files, +7320/−3803.
- AFTER: 229 porcelain lines; SHA256 `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`; diffstat 40 files, +7320/−3803.
- Comparison: identical → compared representations identical; untracked-directory
  contents not proven (PRESERVED WITH LIMITATIONS).

## 11. Tests and verification performed/not performed

No tests rerun. No formatters/linters run. Verification limited to reading files and
capturing git status/diffstat. No source/test/schema/config/dependency change.

## 12. Final task status

COMPLETE WITH LIMITATIONS.

## 13. Recommendations

Add an AppTest that switches projects and asserts `st.session_state` cleanup (requires
Streamlit; blocked by E1). Do not start Milestone 7.8 without authorization.

## Appendix A — Full H_FINAL_EVIDENCE_CLASSIFICATION.md

# H — Final Evidence Classification & Session-State Verification

**Milestone:** 7.7 — Product Acceptance & Quality
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Mode:** Documentation-only evidence audit. No source/test/schema/config change. No tests rerun.
**Revision:** Corrected by TASK 7.7.6-I (evidence taxonomy, D2 wording, Git preservation wording).

## 1. Purpose and scope

Close four evidence-quality findings (H-1…H-4) after TASK 7.7.6-G, and apply the
corrected evidence taxonomy from TASK 7.7.6-I:

- H-1: determine whether existing tests exercise the real behaviour of
  `_clear_document_context()` and state clearing on project switch, or only the
  composition of `PROJECT_SCOPED_STATE_KEYS`.
- H-2: remove ambiguity in evidence classification.
- H-3: describe precisely what Git preservation evidence proves and does not prove.
- H-4: reconcile with the D1–D4 reconciliation, TASK 7.7.6-F/G, the Master Acceptance
  Matrix and the Milestone Sign-Off.

Guiding rule: absence of evidence is not proof of a defect, but it also does not
permit declaring the behaviour verified.

## 2. Inspected files and evidence sources

- Tests (full bodies read): `tests/unit/ui/test_navigation_targets.py` (10 functions),
  `tests/unit/services/test_project_service.py` (7 functions).
- UI AppTests (existence only; NOT EXECUTED):
  `tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui`,
  `tests/integration/ui/test_navigation_ui.py::test_sidebar_navigation_opens_real_pages`.
- Source: `ui/navigation.py` (`NavigationTargetError` L12, `PROJECT_SCOPED_STATE_KEYS`
  L19, `resolve_renderer` L67); `ui/auth.py` (`_clear_document_context` L343, called at
  L359/369/480/522, `render_create_project_form` L484, `run_app` L768,
  `resolve_renderer` call L869, `GENERIC_UNAVAILABLE` L74/872);
  `src/iso_assistant/services/project_service.py::create_project` L43;
  `src/iso_assistant/db/models.py::Project` (no `__table_args__`);
  `src/iso_assistant/db/migrations.py` (no projects unique index).
- Reports: `EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md`, `EVIDENCE/D1_D4_FINAL_RECONCILIATION.md`,
  `TASK_7_7_6_B/C/D/E/F/G_COMPLETION_REPORT.md`, `MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md`.

## 3. Corrected evidence taxonomy

- **SOURCE-VERIFIED** — the implementation, model, schema or migration was inspected
  directly. Confirms what the inspected source contains; does not establish runtime
  behaviour.
- **TEST-COVERAGE PRESENT** — a test exists and its actual body was inspected; the test
  checks the stated condition. Does not establish that the test was executed or passed.
- **EXECUTION-REPORT-BASED** — a previous completion report states that a test or suite
  passed. No independent primary execution output is available in the current evidence
  package.
- **EXECUTION-INDEPENDENTLY-VERIFIED** — a primary execution result is available and
  sufficiently identifies command, scope, result and environment. A prior report merely
  repeating a count is insufficient.
- **RUNTIME-VERIFIED** — behaviour confirmed through appropriate runtime or
  integration/UI execution. Static inspection and unit-test existence alone are
  insufficient.
- **NOT EXECUTED** — the relevant test exists but was not executed in the assessed scope.
- **NOT VERIFIED** — available evidence is insufficient to establish the claim.

Mandatory rules: never use the deprecated combined label (the former unqualified
combined term); never infer execution from test
existence; never infer runtime behaviour from source inspection; never promote
report-based evidence to independently verified execution. Where a body was inspected but
execution is only documented in a prior report, record both `TEST-COVERAGE PRESENT` and
`EXECUTION-REPORT-BASED`. Where execution was not performed, record `NOT EXECUTED`
separately. Historical test counts are preserved as reported values and identified as
report-based.

## 4. D2 session-state analysis

`_clear_document_context()` (ui/auth.py:343) pops `PROJECT_SCOPED_STATE_KEYS` and is
invoked on project change (L359/369), on create (L480) and in `run_app` (L522).

**Test bodies inspected (full):**
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_cover_stale_selections`
  — asserts six stale-selection keys are members of `PROJECT_SCOPED_STATE_KEYS`.
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_preserve_auth_and_nav`
  — asserts five auth/nav keys are NOT members.
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle`
  — asserts eight record-widget/`show_create_project` keys are members.

**Finding H-1:** none of these tests import `ui.auth`, call
`_clear_document_context`, or touch `st.session_state`. They verify only the static
tuple composition. No test in the repository references `_clear_document_context` or
`session_state` (grep across `tests/`, `ui/`, `src/`). The only test that could exercise
real clearing is the AppTest
`tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui`, which is
NOT EXECUTED (E1). There is **no** real project-switch state-clearing test.

**Conclusion:** actual `_clear_document_context()` behaviour and project-switch state
clearing are **NOT VERIFIED**. Only `PROJECT_SCOPED_STATE_KEYS` composition has
`TEST-COVERAGE PRESENT` with `EXECUTION-REPORT-BASED` results. D2-b (dynamic record-ID
widget keys) remains a residual risk and is not represented as fixed.

## 5. D1 classification

- Renderer-resolution tests (5 primary + 2 supporting mapping node IDs): bodies inspected
  → `TEST-COVERAGE PRESENT`; historical successful execution → `EXECUTION-REPORT-BASED`.
- Generic UI message (`GENERIC_UNAVAILABLE`) and administrative logging: `SOURCE-VERIFIED`
  only; runtime presentation `NOT VERIFIED` (AppTest `NOT EXECUTED`, E1).
- Renderer execution exception handling: `NOT VERIFIED` (renderer called outside try,
  L869).

## 6. D3 classification

- Application-level duplicate rejection / pre-existing duplicates / no-commit / rollback:
  bodies inspected → `TEST-COVERAGE PRESENT`; historical results → `EXECUTION-REPORT-BASED`.
- Database-enforced uniqueness: `NOT VERIFIED` (no constraint; D3-b open).
- Concurrent creation integrity: `NOT VERIFIED` (`.first()` is not a guarantee).

## 7. D4 classification

- Service-level membership/audit, authorization, validation, transaction ownership,
  rollback: bodies inspected → `TEST-COVERAGE PRESENT`; historical results →
  `EXECUTION-REPORT-BASED`.
- UI create-project flow: `NOT EXECUTED` (AppTest, E1); not runtime-verified UI acceptance.

## 8. Test inventory and execution evidence

- `tests/unit/ui/test_navigation_targets.py` — 10 unique node IDs; bodies inspected;
  results `EXECUTION-REPORT-BASED` (not rerun).
- `tests/unit/services/test_project_service.py` — 7 unique node IDs; bodies inspected;
  results `EXECUTION-REPORT-BASED`.
- UI AppTests (2) — `NOT EXECUTED` (E1).
- Total unique node IDs: 17. No test exercises `_clear_document_context` behaviour.
- No `EXECUTION-INDEPENDENTLY-VERIFIED` result exists in the current evidence package.

## 9. Git preservation evidence with limitations

- Branch: `feature/document-ingestion`.
- BEFORE: `git status --porcelain=v1` = 229 lines; SHA256 of sorted status =
  `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`;
  `git diff --stat` = 40 files changed, 7320 insertions(+), 3803 deletions(-).
- AFTER: recorded in the H Completion Report and the I Completion Report; compared by full
  status hash and diffstat, not by entry count alone.
- **Conclusion: PRESERVED WITH LIMITATIONS.** Matching status hashes show the compared
  porcelain status representations were identical; matching diffstat shows the compared
  tracked diff summaries were identical. Neither comparison establishes that the contents
  of an already-untracked directory remained unchanged: an untracked parent directory may
  appear as one `??` entry without exposing internal file-level changes in ordinary
  porcelain output. Therefore the previous evidence does not independently prove the exact
  contents of the entire untracked report directory before and after the task. No corruption
  or unauthorized modification is claimed; this is a limitation of the evidence only.

## 10. Residual risk register

- **D2-b** — dynamic record-ID widget keys not cleared on project switch (NOT VERIFIED).
- **D3-b** — no DB unique constraint on `(name, organization_name)` (open).
- **F20 aspect 4** — UI runtime NOT VERIFIED (Streamlit unavailable).
- **F20 aspect 6** — renderer execution exception handling NOT VERIFIED.
- **H-1** — no behavioural test for `_clear_document_context` / project-switch clearing.
- **EXECUTION-INDEPENDENTLY-VERIFIED** — absent for all areas in the current package.

## 11. Reconciliation with Master Acceptance Matrix

D1 → F2 VERIFIED, F20 VERIFIED WITH LIMITATIONS (aspects 4 & 6 NOT VERIFIED);
D2 → VERIFIED WITH LIMITATIONS (D2-b; actual clearing NOT VERIFIED); D3 → PARTIAL (D3-b);
D4 → VERIFIED service-level; F18/F19 EXECUTION-REPORT-BASED. Consistent with the Matrix;
Matrix unchanged. Terminology synchronization gap: the Matrix does not use the seven-class
taxonomy; recorded in the I Completion Report.

## 12. Reconciliation with Milestone Sign-Off

Overall ACCEPTED WITH LIMITATIONS; 22-vs-20 identity gap remains OPEN; D2-b/D3-b
documented. Consistent with the Sign-Off; Sign-Off unchanged.

## 13. Final findings and recommendations

- H-1: actual session-state cleanup is NOT VERIFIED; only key composition has
  `TEST-COVERAGE PRESENT`. Recommend an AppTest that switches projects and asserts
  `st.session_state` cleanup (requires Streamlit; blocked by E1).
- H-2: taxonomy corrected; no deprecated combined label remains.
- H-3: preservation is PRESERVED WITH LIMITATIONS; hash/diffstat do not prove untracked
  directory contents.
- H-4: consistent with Matrix and Sign-Off; no status upgraded.

## 14. Evidence matrix

| Area | Requirement | Source evidence | Test coverage | Execution evidence | Runtime evidence | Final status | Limitation |
|---|---|---|---|---|---|---|---|
| D1 | Safe renderer resolution | ui/navigation.py:67; ui/auth.py:768/869 | 5 primary + 2 mapping node IDs (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | NOT VERIFIED | VERIFIED (resolution, source+coverage) | F20 aspects 4 & 6 |
| D1 | Generic UI error | ui/auth.py:74/872 | AppTest NOT EXECUTED | NOT EXECUTED | NOT VERIFIED | SOURCE-VERIFIED | E1 |
| D2 | Static project-scoped key inventory | ui/navigation.py:19 (PROJECT_SCOPED_STATE_KEYS) | 3 node IDs checking key membership/preservation (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | NOT VERIFIED | Static inventory covered by tests; actual cleanup NOT VERIFIED | H-1; D2-b |
| D2 | Actual state clearing | ui/auth.py:343/359/369/480/522 | none | none | NOT VERIFIED | NOT VERIFIED | H-1 |
| D3 | Duplicate validation | project_service.py:43 | 4 node IDs (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | N/A | VERIFIED (app-level, source+coverage) | D3-b |
| D3 | DB uniqueness | models.py Project; migrations.py | none | none | N/A | NOT VERIFIED / PARTIAL | D3-b |
| D4 | Creation lifecycle | project_service.py:43 | 5 node IDs (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | NOT VERIFIED | VERIFIED (service-level) | E1 |
| D4 | UI create flow | ui/auth.py:484 | AppTest NOT EXECUTED | NOT EXECUTED | NOT VERIFIED | NOT EXECUTED | E1 |

## Appendix B — Full TASK 7.7.6-H Completion Report

# TASK 7.7.6-H — Final Evidence Classification & Session-State Verification — Completion Report

**Milestone:** 7.7 — Product Acceptance & Quality
**Branch:** `feature/document-ingestion`
**Type:** Documentation-only evidence audit
**Date:** 2026-11-30
**Final status:** COMPLETE WITH LIMITATIONS
**Revision:** Corrected by TASK 7.7.6-I (evidence taxonomy, D2 matrix wording, Git preservation wording).

## 1. Executive summary

Closed H-1…H-4. H-1: no test exercises the real `_clear_document_context()` behaviour
or project-switch state clearing; only `PROJECT_SCOPED_STATE_KEYS` composition has
test coverage, so actual cleanup is NOT VERIFIED. H-2: evidence taxonomy corrected by
TASK 7.7.6-I into seven explicit classes; no deprecated combined label remains. H-3:
Git preservation is PRESERVED WITH LIMITATIONS — matching status hash and diffstat show
the compared representations were identical but do not prove the contents of an
already-untracked directory. H-4: consistent with Matrix and Sign-Off; no status
upgraded. No source/test/schema/config change, no test rerun, no commit/push.

## 2. Completed scope

All four findings addressed; two allowed files updated by TASK 7.7.6-I; full appendices
included. Original H scope and findings retained.

## 3. All inspected files

Tests: `tests/unit/ui/test_navigation_targets.py`, `tests/unit/services/test_project_service.py`,
`tests/integration/ui/test_create_project_ui.py`, `tests/integration/ui/test_navigation_ui.py`.
Source: `ui/navigation.py`, `ui/auth.py`, `src/iso_assistant/services/project_service.py`,
`src/iso_assistant/db/models.py`, `src/iso_assistant/db/migrations.py`.
Reports: `EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md`, `EVIDENCE/D1_D4_FINAL_RECONCILIATION.md`,
`TASK_7_7_6_B/C/D/E/F/G_COMPLETION_REPORT.md`, `MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md`.

## 4. H-1 actual D2 findings

No test references `_clear_document_context` or `session_state`. The three D2 tests
assert only membership/composition of `PROJECT_SCOPED_STATE_KEYS` (TEST-COVERAGE PRESENT;
EXECUTION-REPORT-BASED). The only behavioural candidate,
`tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui`, is
NOT EXECUTED (E1). No real project-switch test exists. Actual cleanup: NOT VERIFIED.
D2-b remains open and is not represented as fixed.

## 5. H-2 evidence classification

TASK 7.7.6-I replaced the ambiguous scheme with seven classes: SOURCE-VERIFIED,
TEST-COVERAGE PRESENT, EXECUTION-REPORT-BASED, EXECUTION-INDEPENDENTLY-VERIFIED,
RUNTIME-VERIFIED, NOT EXECUTED, NOT VERIFIED. D1–D4 classifications updated
consistently; no deprecated combined label remains. Historical test counts (10 nav,
7 project, 17 unique) are preserved as EXECUTION-REPORT-BASED values.

## 6. H-3 complete Git before/after results and comparison

- Branch: `feature/document-ingestion`.
- BEFORE: 229 porcelain lines; SHA256 `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`; diffstat 40 files, +7320/−3803.
- AFTER: 229 porcelain lines; SHA256 `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`; diffstat 40 files, +7320/−3803.
- Comparison: identical hash and diffstat → the compared porcelain status representations
  and tracked diff summaries were identical. This does NOT establish that the contents of
  the already-untracked `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/` were unchanged.
- **Conclusion: PRESERVED WITH LIMITATIONS.** No corruption or unauthorized modification
  is claimed; this is a limitation of the evidence only.

## 7. H-4 document reconciliation

Consistent with D1–D4 reconciliation, F/G reports, Master Acceptance Matrix and
Sign-Off. D1 resolution VERIFIED / UI+execution NOT VERIFIED; F20 VERIFIED WITH
LIMITATIONS (aspects 4 & 6); D2 VERIFIED WITH LIMITATIONS (D2-b; actual clearing NOT
VERIFIED); D3 PARTIAL (D3-b); D4 VERIFIED service-level; F18/F19 EXECUTION-REPORT-BASED;
overall ACCEPTED WITH LIMITATIONS. Matrix and Sign-Off unchanged. Terminology
synchronization gap recorded in the I Completion Report.

## 8. All discrepancies found

- Prior D2 "static cleanup VERIFIED" wording implied behavioural verification; tests
  verify composition only → reclassified (H-1/H-2).
- Equal entry count/hash alone is insufficient to prove untracked-directory contents →
  preservation stated as PRESERVED WITH LIMITATIONS (H-3).
- Matrix/Sign-Off do not use the seven-class taxonomy → synchronization gap recorded.
- No other discrepancies.

## 9. Residual risks

D2-b; D3-b; F20 aspects 4 & 6; H-1 (no behavioural session-state test);
EXECUTION-INDEPENDENTLY-VERIFIED absent.

## 10. Final task status

COMPLETE WITH LIMITATIONS.

## 11. Complete list of created/modified files

- `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md` (modified by I)
- `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_H_COMPLETION_REPORT.md` (modified by I)

## 12. Git preservation statement

PRESERVED WITH LIMITATIONS: before/after status hash and diffstat identical; all
pre-existing changes preserved; no commit/push or destructive Git. Hash/diffstat do not
prove untracked-directory contents.

## 13. Recommendations for the next stage

Add an AppTest that switches projects and asserts `st.session_state` cleanup
(requires Streamlit; blocked by E1). Do not start Milestone 7.8 without authorization.

## Appendix A — Full H_FINAL_EVIDENCE_CLASSIFICATION.md

# H — Final Evidence Classification & Session-State Verification

**Milestone:** 7.7 — Product Acceptance & Quality
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Mode:** Documentation-only evidence audit. No source/test/schema/config change. No tests rerun.
**Revision:** Corrected by TASK 7.7.6-I (evidence taxonomy, D2 wording, Git preservation wording).

## 1. Purpose and scope

Close four evidence-quality findings (H-1…H-4) after TASK 7.7.6-G, and apply the
corrected evidence taxonomy from TASK 7.7.6-I:

- H-1: determine whether existing tests exercise the real behaviour of
  `_clear_document_context()` and state clearing on project switch, or only the
  composition of `PROJECT_SCOPED_STATE_KEYS`.
- H-2: remove ambiguity in evidence classification.
- H-3: describe precisely what Git preservation evidence proves and does not prove.
- H-4: reconcile with the D1–D4 reconciliation, TASK 7.7.6-F/G, the Master Acceptance
  Matrix and the Milestone Sign-Off.

Guiding rule: absence of evidence is not proof of a defect, but it also does not
permit declaring the behaviour verified.

## 2. Inspected files and evidence sources

- Tests (full bodies read): `tests/unit/ui/test_navigation_targets.py` (10 functions),
  `tests/unit/services/test_project_service.py` (7 functions).
- UI AppTests (existence only; NOT EXECUTED):
  `tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui`,
  `tests/integration/ui/test_navigation_ui.py::test_sidebar_navigation_opens_real_pages`.
- Source: `ui/navigation.py` (`NavigationTargetError` L12, `PROJECT_SCOPED_STATE_KEYS`
  L19, `resolve_renderer` L67); `ui/auth.py` (`_clear_document_context` L343, called at
  L359/369/480/522, `render_create_project_form` L484, `run_app` L768,
  `resolve_renderer` call L869, `GENERIC_UNAVAILABLE` L74/872);
  `src/iso_assistant/services/project_service.py::create_project` L43;
  `src/iso_assistant/db/models.py::Project` (no `__table_args__`);
  `src/iso_assistant/db/migrations.py` (no projects unique index).
- Reports: `EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md`, `EVIDENCE/D1_D4_FINAL_RECONCILIATION.md`,
  `TASK_7_7_6_B/C/D/E/F/G_COMPLETION_REPORT.md`, `MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md`.

## 3. Corrected evidence taxonomy

- **SOURCE-VERIFIED** — the implementation, model, schema or migration was inspected
  directly. Confirms what the inspected source contains; does not establish runtime
  behaviour.
- **TEST-COVERAGE PRESENT** — a test exists and its actual body was inspected; the test
  checks the stated condition. Does not establish that the test was executed or passed.
- **EXECUTION-REPORT-BASED** — a previous completion report states that a test or suite
  passed. No independent primary execution output is available in the current evidence
  package.
- **EXECUTION-INDEPENDENTLY-VERIFIED** — a primary execution result is available and
  sufficiently identifies command, scope, result and environment. A prior report merely
  repeating a count is insufficient.
- **RUNTIME-VERIFIED** — behaviour confirmed through appropriate runtime or
  integration/UI execution. Static inspection and unit-test existence alone are
  insufficient.
- **NOT EXECUTED** — the relevant test exists but was not executed in the assessed scope.
- **NOT VERIFIED** — available evidence is insufficient to establish the claim.

Mandatory rules: never use the deprecated combined label (the former unqualified
combined term); never infer execution from test
existence; never infer runtime behaviour from source inspection; never promote
report-based evidence to independently verified execution. Where a body was inspected but
execution is only documented in a prior report, record both `TEST-COVERAGE PRESENT` and
`EXECUTION-REPORT-BASED`. Where execution was not performed, record `NOT EXECUTED`
separately. Historical test counts are preserved as reported values and identified as
report-based.

## 4. D2 session-state analysis

`_clear_document_context()` (ui/auth.py:343) pops `PROJECT_SCOPED_STATE_KEYS` and is
invoked on project change (L359/369), on create (L480) and in `run_app` (L522).

**Test bodies inspected (full):**
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_cover_stale_selections`
  — asserts six stale-selection keys are members of `PROJECT_SCOPED_STATE_KEYS`.
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_preserve_auth_and_nav`
  — asserts five auth/nav keys are NOT members.
- `tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle`
  — asserts eight record-widget/`show_create_project` keys are members.

**Finding H-1:** none of these tests import `ui.auth`, call
`_clear_document_context`, or touch `st.session_state`. They verify only the static
tuple composition. No test in the repository references `_clear_document_context` or
`session_state` (grep across `tests/`, `ui/`, `src/`). The only test that could exercise
real clearing is the AppTest
`tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui`, which is
NOT EXECUTED (E1). There is **no** real project-switch state-clearing test.

**Conclusion:** actual `_clear_document_context()` behaviour and project-switch state
clearing are **NOT VERIFIED**. Only `PROJECT_SCOPED_STATE_KEYS` composition has
`TEST-COVERAGE PRESENT` with `EXECUTION-REPORT-BASED` results. D2-b (dynamic record-ID
widget keys) remains a residual risk and is not represented as fixed.

## 5. D1 classification

- Renderer-resolution tests (5 primary + 2 supporting mapping node IDs): bodies inspected
  → `TEST-COVERAGE PRESENT`; historical successful execution → `EXECUTION-REPORT-BASED`.
- Generic UI message (`GENERIC_UNAVAILABLE`) and administrative logging: `SOURCE-VERIFIED`
  only; runtime presentation `NOT VERIFIED` (AppTest `NOT EXECUTED`, E1).
- Renderer execution exception handling: `NOT VERIFIED` (renderer called outside try,
  L869).

## 6. D3 classification

- Application-level duplicate rejection / pre-existing duplicates / no-commit / rollback:
  bodies inspected → `TEST-COVERAGE PRESENT`; historical results → `EXECUTION-REPORT-BASED`.
- Database-enforced uniqueness: `NOT VERIFIED` (no constraint; D3-b open).
- Concurrent creation integrity: `NOT VERIFIED` (`.first()` is not a guarantee).

## 7. D4 classification

- Service-level membership/audit, authorization, validation, transaction ownership,
  rollback: bodies inspected → `TEST-COVERAGE PRESENT`; historical results →
  `EXECUTION-REPORT-BASED`.
- UI create-project flow: `NOT EXECUTED` (AppTest, E1); not runtime-verified UI acceptance.

## 8. Test inventory and execution evidence

- `tests/unit/ui/test_navigation_targets.py` — 10 unique node IDs; bodies inspected;
  results `EXECUTION-REPORT-BASED` (not rerun).
- `tests/unit/services/test_project_service.py` — 7 unique node IDs; bodies inspected;
  results `EXECUTION-REPORT-BASED`.
- UI AppTests (2) — `NOT EXECUTED` (E1).
- Total unique node IDs: 17. No test exercises `_clear_document_context` behaviour.
- No `EXECUTION-INDEPENDENTLY-VERIFIED` result exists in the current evidence package.

## 9. Git preservation evidence with limitations

- Branch: `feature/document-ingestion`.
- BEFORE: `git status --porcelain=v1` = 229 lines; SHA256 of sorted status =
  `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`;
  `git diff --stat` = 40 files changed, 7320 insertions(+), 3803 deletions(-).
- AFTER: recorded in the H Completion Report and the I Completion Report; compared by full
  status hash and diffstat, not by entry count alone.
- **Conclusion: PRESERVED WITH LIMITATIONS.** Matching status hashes show the compared
  porcelain status representations were identical; matching diffstat shows the compared
  tracked diff summaries were identical. Neither comparison establishes that the contents
  of an already-untracked directory remained unchanged: an untracked parent directory may
  appear as one `??` entry without exposing internal file-level changes in ordinary
  porcelain output. Therefore the previous evidence does not independently prove the exact
  contents of the entire untracked report directory before and after the task. No corruption
  or unauthorized modification is claimed; this is a limitation of the evidence only.

## 10. Residual risk register

- **D2-b** — dynamic record-ID widget keys not cleared on project switch (NOT VERIFIED).
- **D3-b** — no DB unique constraint on `(name, organization_name)` (open).
- **F20 aspect 4** — UI runtime NOT VERIFIED (Streamlit unavailable).
- **F20 aspect 6** — renderer execution exception handling NOT VERIFIED.
- **H-1** — no behavioural test for `_clear_document_context` / project-switch clearing.
- **EXECUTION-INDEPENDENTLY-VERIFIED** — absent for all areas in the current package.

## 11. Reconciliation with Master Acceptance Matrix

D1 → F2 VERIFIED, F20 VERIFIED WITH LIMITATIONS (aspects 4 & 6 NOT VERIFIED);
D2 → VERIFIED WITH LIMITATIONS (D2-b; actual clearing NOT VERIFIED); D3 → PARTIAL (D3-b);
D4 → VERIFIED service-level; F18/F19 EXECUTION-REPORT-BASED. Consistent with the Matrix;
Matrix unchanged. Terminology synchronization gap: the Matrix does not use the seven-class
taxonomy; recorded in the I Completion Report.

## 12. Reconciliation with Milestone Sign-Off

Overall ACCEPTED WITH LIMITATIONS; 22-vs-20 identity gap remains OPEN; D2-b/D3-b
documented. Consistent with the Sign-Off; Sign-Off unchanged.

## 13. Final findings and recommendations

- H-1: actual session-state cleanup is NOT VERIFIED; only key composition has
  `TEST-COVERAGE PRESENT`. Recommend an AppTest that switches projects and asserts
  `st.session_state` cleanup (requires Streamlit; blocked by E1).
- H-2: taxonomy corrected; no deprecated combined label remains.
- H-3: preservation is PRESERVED WITH LIMITATIONS; hash/diffstat do not prove untracked
  directory contents.
- H-4: consistent with Matrix and Sign-Off; no status upgraded.

## 14. Evidence matrix

| Area | Requirement | Source evidence | Test coverage | Execution evidence | Runtime evidence | Final status | Limitation |
|---|---|---|---|---|---|---|---|
| D1 | Safe renderer resolution | ui/navigation.py:67; ui/auth.py:768/869 | 5 primary + 2 mapping node IDs (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | NOT VERIFIED | VERIFIED (resolution, source+coverage) | F20 aspects 4 & 6 |
| D1 | Generic UI error | ui/auth.py:74/872 | AppTest NOT EXECUTED | NOT EXECUTED | NOT VERIFIED | SOURCE-VERIFIED | E1 |
| D2 | Static project-scoped key inventory | ui/navigation.py:19 (PROJECT_SCOPED_STATE_KEYS) | 3 node IDs checking key membership/preservation (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | NOT VERIFIED | Static inventory covered by tests; actual cleanup NOT VERIFIED | H-1; D2-b |
| D2 | Actual state clearing | ui/auth.py:343/359/369/480/522 | none | none | NOT VERIFIED | NOT VERIFIED | H-1 |
| D3 | Duplicate validation | project_service.py:43 | 4 node IDs (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | N/A | VERIFIED (app-level, source+coverage) | D3-b |
| D3 | DB uniqueness | models.py Project; migrations.py | none | none | N/A | NOT VERIFIED / PARTIAL | D3-b |
| D4 | Creation lifecycle | project_service.py:43 | 5 node IDs (TEST-COVERAGE PRESENT) | EXECUTION-REPORT-BASED | NOT VERIFIED | VERIFIED (service-level) | E1 |
| D4 | UI create flow | ui/auth.py:484 | AppTest NOT EXECUTED | NOT EXECUTED | NOT VERIFIED | NOT EXECUTED | E1 |

## Appendix B — Full TASK 7.7.6-H Completion Report body

# TASK 7.7.6-H — Final Evidence Classification & Session-State Verification — Completion Report

**Milestone:** 7.7 — Product Acceptance & Quality
**Branch:** `feature/document-ingestion`
**Type:** Documentation-only evidence audit
**Date:** 2026-11-30
**Final status:** COMPLETE WITH LIMITATIONS
**Revision:** Corrected by TASK 7.7.6-I (evidence taxonomy, D2 matrix wording, Git preservation wording).

## 1. Executive summary

Closed H-1…H-4. H-1: no test exercises the real `_clear_document_context()` behaviour
or project-switch state clearing; only `PROJECT_SCOPED_STATE_KEYS` composition has
test coverage, so actual cleanup is NOT VERIFIED. H-2: evidence taxonomy corrected by
TASK 7.7.6-I into seven explicit classes; no deprecated combined label remains. H-3:
Git preservation is PRESERVED WITH LIMITATIONS — matching status hash and diffstat show
the compared representations were identical but do not prove the contents of an
already-untracked directory. H-4: consistent with Matrix and Sign-Off; no status
upgraded. No source/test/schema/config change, no test rerun, no commit/push.

## 2. Completed scope

All four findings addressed; two allowed files updated by TASK 7.7.6-I; full appendices
included. Original H scope and findings retained.

## 3. All inspected files

Tests: `tests/unit/ui/test_navigation_targets.py`, `tests/unit/services/test_project_service.py`,
`tests/integration/ui/test_create_project_ui.py`, `tests/integration/ui/test_navigation_ui.py`.
Source: `ui/navigation.py`, `ui/auth.py`, `src/iso_assistant/services/project_service.py`,
`src/iso_assistant/db/models.py`, `src/iso_assistant/db/migrations.py`.
Reports: `EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md`, `EVIDENCE/D1_D4_FINAL_RECONCILIATION.md`,
`TASK_7_7_6_B/C/D/E/F/G_COMPLETION_REPORT.md`, `MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md`.

## 4. H-1 actual D2 findings

No test references `_clear_document_context` or `session_state`. The three D2 tests
assert only membership/composition of `PROJECT_SCOPED_STATE_KEYS` (TEST-COVERAGE PRESENT;
EXECUTION-REPORT-BASED). The only behavioural candidate,
`tests/integration/ui/test_create_project_ui.py::test_create_project_from_ui`, is
NOT EXECUTED (E1). No real project-switch test exists. Actual cleanup: NOT VERIFIED.
D2-b remains open and is not represented as fixed.

## 5. H-2 evidence classification

TASK 7.7.6-I replaced the ambiguous scheme with seven classes: SOURCE-VERIFIED,
TEST-COVERAGE PRESENT, EXECUTION-REPORT-BASED, EXECUTION-INDEPENDENTLY-VERIFIED,
RUNTIME-VERIFIED, NOT EXECUTED, NOT VERIFIED. D1–D4 classifications updated
consistently; no deprecated combined label remains. Historical test counts (10 nav,
7 project, 17 unique) are preserved as EXECUTION-REPORT-BASED values.

## 6. H-3 complete Git before/after results and comparison

- Branch: `feature/document-ingestion`.
- BEFORE: 229 porcelain lines; SHA256 `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`; diffstat 40 files, +7320/−3803.
- AFTER: 229 porcelain lines; SHA256 `2082271DC3FA812743C6111CB1FA68361611C861FCD453E3CE57D096017CB639`; diffstat 40 files, +7320/−3803.
- Comparison: identical hash and diffstat → the compared porcelain status representations
  and tracked diff summaries were identical. This does NOT establish that the contents of
  the already-untracked `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/` were unchanged.
- **Conclusion: PRESERVED WITH LIMITATIONS.** No corruption or unauthorized modification
  is claimed; this is a limitation of the evidence only.

## 7. H-4 document reconciliation

Consistent with D1–D4 reconciliation, F/G reports, Master Acceptance Matrix and
Sign-Off. D1 resolution VERIFIED / UI+execution NOT VERIFIED; F20 VERIFIED WITH
LIMITATIONS (aspects 4 & 6); D2 VERIFIED WITH LIMITATIONS (D2-b; actual clearing NOT
VERIFIED); D3 PARTIAL (D3-b); D4 VERIFIED service-level; F18/F19 EXECUTION-REPORT-BASED;
overall ACCEPTED WITH LIMITATIONS. Matrix and Sign-Off unchanged. Terminology
synchronization gap recorded in the I Completion Report.

## 8. All discrepancies found

- Prior D2 "static cleanup VERIFIED" wording implied behavioural verification; tests
  verify composition only → reclassified (H-1/H-2).
- Equal entry count/hash alone is insufficient to prove untracked-directory contents →
  preservation stated as PRESERVED WITH LIMITATIONS (H-3).
- Matrix/Sign-Off do not use the seven-class taxonomy → synchronization gap recorded.
- No other discrepancies.

## 9. Residual risks

D2-b; D3-b; F20 aspects 4 & 6; H-1 (no behavioural session-state test);
EXECUTION-INDEPENDENTLY-VERIFIED absent.

## 10. Final task status

COMPLETE WITH LIMITATIONS.

## 11. Complete list of created/modified files

- `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md` (modified by I)
- `docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_H_COMPLETION_REPORT.md` (modified by I)

## 12. Git preservation statement

PRESERVED WITH LIMITATIONS: before/after status hash and diffstat identical; all
pre-existing changes preserved; no commit/push or destructive Git. Hash/diffstat do not
prove untracked-directory contents.

## 13. Recommendations for the next stage

Add an AppTest that switches projects and asserts `st.session_state` cleanup
(requires Streamlit; blocked by E1). Do not start Milestone 7.8 without authorization.
