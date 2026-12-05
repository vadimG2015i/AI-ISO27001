# TASK 7.8.4-R6 Remediation Report

## Status

| Item | Status |
|------|--------|
| R6-01 strict fallback validation | VERIFIED |
| R6-02 constraint context propagation | VERIFIED |
| R6-03 hardened T7 verifier | VERIFIED WITH LIMITATIONS (symlink case skipped) |
| R6-04 final Git evidence | VERIFIED WITH LIMITATIONS (S3 precedes manifest/bundle) |
| R6 audit package | VERIFIED WITH LIMITATIONS |
| Overall TASK 7.8.4 | BLOCKED BY ENVIRONMENT (G1/G2/G6/G7/G8/G9) |

## R6-01 - strict fallback requirement validation

File `src/iso_assistant/verification/capabilities.py`, lines 110-141 (new
`_FALLBACK_NAME`, `_FALLBACK_EXTRAS`, `_FALLBACK_VERSION`, `_FALLBACK_WILDCARD`,
`_FALLBACK_TILDE`, `_FALLBACK_SPECIFIER`, `_FALLBACK_REQUIREMENT`) and 143-160
(`_fallback_requirement_name`, `_requirement_name`).

The fallback now accepts only a conservative PEP 508/440 subset: strict name,
extras, release/pre/post/dev/local versions, `==`/`!=` wildcards, `~=`, and the
existing marker grammar. `===`, parentheses, empty markers, malformed extras and
trailing text are rejected and reported as `UNKNOWN`. `packaging` is still used
when importable; no dependency is installed.

## R6-02 - constraint context propagation

File `src/iso_assistant/verification/capabilities.py`, line 329 in
`_requirements_declares`: `constraint=constraint or option in {"-c", "--constraint"}`.
Constraint context is inherited by nested `-r`/`-c` includes at any depth, while
cycle, missing-file and project-root containment checks are unchanged.

## R6-03 - hardened T7 verifier

New file `docs/reports/milestone_7_8/task_7_8_4_r6/T7_verify_package_r6.py` (187 lines).
It recomputes SHA-256 and size from disk, resolves and confines every manifest path
to the package root, rejects absolute and `..` paths, detects duplicate and missing
entries, verifies embedded inventory verbatim in the bundle, recomputes bundle
SHA-256/size against the sidecar, and handles the previous T7 result explicitly.
The R5 verifier and R5 package are unchanged.

## R6-04 - Git evidence

`TASK_7_8_4_R6_GIT_STATE.md` records S1 (before R6), S2 (after code/tests) and S3
(after reports/logs, before manifest/bundle). HEAD is unchanged at
`6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.

## Gates

| Gate | Exit | Result |
|------|-----:|--------|
| T1 | 0 | 213 passed, 3 skipped |
| T2 | 0 | 100 passed, 2 skipped |
| T3 | 2 | 10 collection errors |
| T4 | 2 | 4 skipped, 9 collection errors |
| T5 | 1 | 8 failed, 2209 passed, 25 skipped, 1 warning, 27 errors |
| T6 | 0 | clean |
| T7 | 0 | embedded=11 external=2 problems=0 |
| T8 | 0 | 12 passed, 1 skipped |
| T9 | - | BLOCKED BY ENVIRONMENT |

## New tests

R6-01: 11 tests in `tests/unit/verification/test_capabilities.py`.
R6-02: 11 tests in the same file, including the nested constraint chain
`requirements -> -c constraints -> -r nested -> synthetic==1.0`.
R6-03: 13 tests in `tests/unit/verification/test_t7_verifier_r6.py`.

## Environment limitations

`httpx`, `streamlit`, `playwright` and `ruff` are absent. UI AppTest, browser E2E
and lint were not executed. Missing repository artifacts cause the remaining
collection/setup errors. No baseline exists, so pre-existing status is NOT VERIFIED.
The symlink escape negative test is skipped because the platform does not permit
symlink creation. No independent acceptance is claimed.

## Bundle

The complete bundle is `TASK_7_8_4_R6_COMPLETE_BUNDLE.md`; its exact size and
SHA-256 are recorded in `BUNDLE_SHA256.txt`. They are not repeated here because the
bundle embeds this report, so embedding its own hash would be recursive.

## S3 Git snapshot

Branch `feature/document-ingestion`, HEAD `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`,
staged 0, modified tracked 40, untracked 1,441, status lines 229,
`git diff --stat` 40 files +7,314/-3,812, `git diff --check` exit 0. The manifest,
bundle, sidecar, this report, the Git-state report and the T7 result are created
after S3 and add six untracked files.