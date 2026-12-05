# TASK 7.8.4-R2 - Completion Report

| Field | Value |
|-------|-------|
| Project | AI-ISO27001 |
| Milestone | 7.8 - Product Acceptance and Quality |
| Task | 7.8.4-R2 - Verification Architecture Integrity Remediation and Independent Re-verification |
| Branch | `feature/document-ingestion` |
| Initial HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Final HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Mode | Implementation + Verification + Audit Evidence |
| Task status | VERIFIED WITH LIMITATIONS |
| Acceptance | No independent acceptance decision is claimed by the implementer |

## 1. Summary

TASK 7.8.4-R2 remediates the Verification Architecture defects identified by the
TASK 7.8.4-R1 component review. Five source modules and four test modules were
changed. All five findings (F-784-01 to F-784-05) are closed and verified by
targeted tests. One residual limitation remains for declaration parsing of
non-TOML, non-requirements formats (F-784-06). Environment-blocked checks are
listed in section 8.

No commit, push, branch switch, reset, clean, checkout, restore, stash or
dependency installation was performed.

## 2. Workstream A - Regression classification and reconciliation

### A1. ErrorCategory normalization

Root cause: `RegressionSummary.collection_errors` and `setup_errors` compared
`error.category` with `is`, so the valid string values `"COLLECTION_ERROR"` and
`"SETUP_ERROR"` passed validation but were classified into neither group.

Changed behaviour: `normalize_error_category()` maps `ErrorCategory` members and
their exact string values to the corresponding member. `None`, unknown strings
and unsupported types normalize to `None` and produce an `invalid_category`
diagnostic. No unknown category is silently reclassified.

Changed files: `src/iso_assistant/verification/regression.py`,
`src/iso_assistant/verification/__init__.py`.

Tests: `tests/unit/verification/test_regression.py`
(`test_string_collection_category_classifies_like_enum`,
`test_string_setup_category_classifies_like_enum`,
`test_normalize_error_category_accepts_enum_and_exact_strings`,
`test_normalize_error_category_rejects_unknown_and_unsupported`,
`test_unknown_category_is_reported_and_not_reclassified`,
`test_missing_category_is_reported_and_not_reclassified`,
`test_unsupported_category_type_is_reported`).

Command: `python -m pytest tests/unit/verification -q --tb=short`
Exit code: 0. Result: 117 passed, 1 skipped.

### A2. Reconciliation invariants

`validate()` now enforces `counts.errors == len(collection_errors) + len(setup_errors)`
in addition to the existing record-count, skip-count and collected-count
invariants. A record with an invalid category therefore produces both
`invalid_category` and `category_count_mismatch` and is never dropped silently.

`reconcile()` continues to reject a `collected` argument that contradicts
`counts.collected` (`collected_argument_mismatch`) and never repairs input.

### A3. Test coverage

Added tests for string categories, normalization, duplicate node ids across
categories, duplicate skip ids across module-level and in-test groups, unknown,
missing and unsupported categories, and a string-category variant of the
historical fixture. The historical fixture still reconciles with 2030 collected,
1996 passed, 8 failed, 22 skipped, 27 errors, 19 collection errors, 8 setup
errors, 4 module-level skips and 18 in-test skips. The fixture validates the
arithmetic model only; it is not claimed to be an original pytest log.

## 3. Workstream B - Command serialization and secret redaction

Root cause: `CommandSpec.redact()` redacted only `argv`, while `render()`
includes `workdir`, so a secret in `workdir` survived serialization.

Changed behaviour: `redact()` now redacts every string field that participates in
`render()` (`argv` and `workdir`). The original frozen instance is not mutated.
`contains()` covers both fields. The argument-vector representation is preserved
and no shell execution was introduced.

Changed files: `src/iso_assistant/verification/commands.py`.
`result.py` already serialized the redacted command and redacted `workdir`,
`explanation`, `evidence_refs`, `limitations` and capability details; it was
re-verified without modification.

Tests: `tests/unit/verification/test_result.py`
(`test_secret_in_every_field_is_absent_from_whole_payload`,
`test_secret_only_in_workdir_is_redacted_in_command_and_workdir`,
`test_command_spec_redact_covers_workdir_without_mutating_original`,
`test_multiple_secrets_are_all_redacted`,
`test_empty_secret_list_leaves_payload_unchanged`,
`test_strings_without_secrets_are_not_redacted`).

Residual limitation: redaction applies only to the secrets explicitly supplied by
the caller. It is not a universal secret detector.

## 4. Workstream C - Capability detection and filesystem boundary

### C1. Declaration state model

Root cause: `DECLARED_NOT_INSTALLED` was returned whenever `declared_in` was set,
even when the declaration source was read and did not contain the package, and
even when the declaration could not be read at all.

Changed behaviour:

- `INSTALLED` - import spec found.
- `DECLARED_NOT_INSTALLED` - declaration confirmed, package not importable.
- `PACKAGE_NOT_DECLARED` - declaration source checked, package not found, or no
  declaration source specified.
- `UNKNOWN` - declaration could not be verified (no root, missing or unreadable
  file) or the capability kind is unsupported.

`declaration_verified` is `True` only for a confirmed declaration, `False` when a
source was checked and the package is absent, and `None` when verification was
impossible. A non-empty `declared_in` is never treated as proof.

### C2. Declaration parsing quality

`pyproject.toml` is parsed with the standard-library `tomllib` and dependency
names are extracted from `[project].dependencies`,
`[project].optional-dependencies`, `[dependency-groups]`,
`[tool.poetry].dependencies` and `[build-system].requires`, with PEP 503 name
normalization. `requirements*.txt` files are parsed line by line. Other formats
fall back to substring matching, which is documented as a residual limitation.
No dependency was added.

### C3. Path containment

`_artifact_candidate()` resolves both the project root and the candidate path
(following existing symlinks) and rejects any candidate that is not relative to
the root. Absolute paths outside the root and `..` traversals are rejected with
`UNKNOWN` and an explanatory detail. No current-working-directory fallback is
used and no filesystem mutation is performed.

### C4. Filesystem error classification

Artifact inspection uses `stat()` by default so that permission and access errors
are not silently converted to "absent". `FileNotFoundError` maps to
`ARTIFACT_ABSENT`; other `OSError` values map to `UNKNOWN`.

Changed files: `src/iso_assistant/verification/capabilities.py`.

Tests: `tests/unit/verification/test_capabilities.py` (declaration states,
missing/unreadable declaration, absolute inside/outside root, relative inside
root, `../` and `../../`, symlink escape when supported, access error, unknown
kind).

Residual limitation: the symlink escape test is skipped when the platform does
not support symlink creation (1 skipped in the targeted run).

## 5. Workstream D - Acceptance evaluator integrity

Root cause: a missing optional gate result was appended to `not_applicable`,
which asserted an explicit `NOT_APPLICABLE` that had not been established.

Changed behaviour: `AcceptanceDecision` gains `missing_optional`. A missing
optional result is reported there, never in `not_applicable`, and produces
`VERIFIED WITH LIMITATIONS` because optional coverage is incomplete. Explicit
`NOT_APPLICABLE` remains a distinct, reported state. Any non-satisfying optional
status (BLOCKED, NOT VERIFIED, PARTIAL, NOT AVAILABLE,
IMPLEMENTED - NOT FULLY VERIFIED, VERIFIED WITH LIMITATIONS) also yields
`VERIFIED WITH LIMITATIONS` and is listed with a reason. A mandatory
`NOT_APPLICABLE` still yields `NOT_VERIFIED`. Defensive invariants reject a
satisfying overall status that hides a missing or non-satisfying result.

Changed files: `src/iso_assistant/verification/evaluator.py`.

Tests: `tests/unit/verification/test_evaluator.py` (all eight optional statuses,
missing optional, explicit optional NOT_APPLICABLE, mandatory NOT_APPLICABLE,
unknown and duplicate gate ids, determinism, catalog ordering).

## 6. Workstream E - Cross-component contract review

Verified contracts:

1. All statuses come from the approved eight-token vocabulary.
2. `NOT_APPLICABLE` is never treated as successful execution.
3. Capability detection never promotes a gate to `VERIFIED`.
4. An exit code alone is never sufficient evidence.
5. `VERIFIED` requires execution, exit code 0 and evidence.
6. `VERIFIED WITH LIMITATIONS` requires execution, exit code 0, evidence and a
   concrete limitation.
7. `BLOCKED BY ENVIRONMENT` requires a root cause.
8. `NOT_APPLICABLE` requires `OUT_OF_SCOPE` and cannot be executed.
9. `NOT_VERIFIED` after execution requires a root cause.
10. Serialization does not disclose supplied secrets.
11. Regression counters cannot reconcile with incomplete records.
12. The evaluator cannot hide a negative mandatory result.
13. A missing result is not `NOT_APPLICABLE`.
14. Public exports match the implemented contracts (`normalize_error_category`
    added).

No unrelated subsystem was changed.

## 7. Verification results

| Gate | Command | Exit | Result |
|------|---------|------|--------|
| Targeted | `python -m pytest tests/unit/verification -q --tb=short` | 0 | 117 passed, 1 skipped |
| Unit | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider --continue-on-collection-errors` | 1 | 8 failed, 1701 passed, 12 skipped, 10 errors |
| Integration | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider --continue-on-collection-errors` | 1 | 412 passed, 11 skipped, 17 errors |
| Migrations | `python -m pytest tests/unit/test_migrations.py -q --tb=short` | 0 | 10 passed |
| Concurrency | `python -m pytest tests/integration/services/test_project_integrity.py -q --tb=short` | 0 | 7 passed |
| Full | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2113 passed, 23 skipped, 27 errors |
| Diff check | `git diff --check` | 0 | no whitespace errors |
| Ruff | `python -m ruff check ...` | 1 | BLOCKED BY ENVIRONMENT (`No module named ruff`) |

All 8 failures and all 27 errors are environment-caused: 8 failures and 19
collection errors are `ModuleNotFoundError: httpx`; 8 collection/setup errors are
`ModuleNotFoundError: streamlit`; 1 collection error is a missing repository
artifact (`docs/reports/evidence_05_6b_e2e_stabilization/harness.py`); 2
collection errors are missing repository modules
(`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`). No
Verification Architecture test failed.

## 8. Environment blockers

- `httpx` is not installed although it is a declared runtime dependency.
- `streamlit` is not installed although it is a declared dependency.
- `ruff` is not installed.
- `docs/reports/evidence_05_6b_e2e_stabilization/` and `sqlite_evidence` are
  absent from the working tree.
- Browser E2E and UI AppTest execution are therefore BLOCKED BY ENVIRONMENT.
- BASELINE NOT AVAILABLE - attribution of the 8 failures and 27 errors to
  pre-existing conditions cannot be established from a controlled baseline; the
  classification above is based on the observed tracebacks only.

## 9. Git integrity

- Initial branch: `feature/document-ingestion`.
- Final branch: `feature/document-ingestion`.
- Initial HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.
- Final HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.
- No commit, push, branch switch or forbidden Git operation was performed.
- Tracked diff remains the pre-existing 40-file, +7314/-3812 working-tree change.
- New untracked files are the TASK 7.8.4-R2 report directory and its artifacts.

## 10. Appendix inventory

| Appendix | Contents |
|----------|----------|
| `SOURCE_APPENDIX_01.md` | Full text of the five changed source modules |
| `TEST_APPENDIX_01.md` | Full text of the four changed test modules |
| `TASK_7_8_4_R2_FINDINGS_REGISTER.md` | Findings, status and evidence |
| `TASK_7_8_4_R2_TEST_EVIDENCE.md` | Commands, exit codes and counters |
| `TASK_7_8_4_R2_GIT_STATE.md` | Initial and final Git state |
| `TASK_7_8_4_R2_SOURCE_INVENTORY.md` | Path, size, SHA-256 and change status |
| `TASK_7_8_4_R2_ARCHITECTURE_DELTA.md` | Contract changes |
| `SHA256_MANIFEST.txt` | SHA-256 for every artifact except the manifest and bundle |
| `TASK_7_8_4_R2_COMPLETE_AUDIT_BUNDLE.md` | Full audit bundle |

## 11. Residual limitations

- Declaration parsing for formats other than `pyproject.toml` and
  `requirements*.txt` uses substring matching.
- Redaction covers only caller-supplied secrets.
- The symlink containment test is skipped where symlinks are unsupported.
- Ruff, UI AppTest and browser E2E remain BLOCKED BY ENVIRONMENT.
- No independent acceptance decision is made in this report.