# TASK 7.8.4-R7 — Completion Report

## Status: INCOMPLETE

This package records a focused T7 path-read remediation and static checks. It
does **not** close TASK 7.8.4: pytest, symlink regressions, full regression, and
final T7 package verification were not run. No independent acceptance is
claimed.

## Changes

- Added an R7 verifier copy with descriptor-based reads. Before reading, it
  checks the path of the open file descriptor against the resolved package
  root. Windows uses the final path returned for the handle; POSIX uses
  `/proc/self/fd`. It rejects non-regular files and fails closed where the
  descriptor path cannot be resolved.
- Added file-symlink, directory-symlink, and deterministic symlink-swap
  regression tests. They are present in the workspace and in the bundle, but
  were not executed.
- No application source or historical audit package was edited. The original
  R6-A verifier hash remained
  `29AD0BC113231884940FA99F5B2E2861B4277A5B9DC20E38D0EF646807DD2984`.

Detailed before/after fragments are in
[`TASK_7_8_4_R7_DIFFS.md`](./TASK_7_8_4_R7_DIFFS.md); full changed source and test
contents are separate bundle sections.

## Checks and limitations

- Pytest counts: **none**. No R7 pytest process was started.
- Full regression: **NOT RUN**; therefore there are no current failures,
  errors, or tracebacks to classify. Historical R6-A figures are not treated
  as R7 results or baseline evidence.
- Symlink regression: **NOT RUN**. The Windows handle-path code and link
  creation behavior are unverified at runtime.
- Ruff `check .`: exit 1, 464 findings (276 marked fixable, 79 unsafe fixes).
  Targeted Ruff on the R7 verifier/test files: exit 0, all checks passed. No
  unrelated fixes were applied.
- Pylance syntax checks: no syntax errors in the R7 verifier and both test
  copies.
- `git diff --check`: exit 0; line-ending warnings were emitted. Untracked
  files are outside that command's coverage.
- A separate read-only assembly consistency check compares manifest entry
  hashes/sizes, exact bundle section bytes, and sidecar hash/size. It is not a
  T7 verifier run and cannot produce a T7 success result.
- Final R7 T7 verification: **NOT RUN**. `T7_result.txt` explicitly records
  that no verifier output or exit code exists. It is not a successful or
  reconstructed result.
- T7 result-to-final-manifest/bundle provenance is **NOT VERIFIED**. The
  current verifier validates previous result status but does not bind that
  record to manifest and bundle digests.

Exact commands and complete logs are in
[`TASK_7_8_4_R7_TESTS.md`](./TASK_7_8_4_R7_TESTS.md) and `./logs/`.

## Package integrity and repository state

The manifest, byte-framed bundle, and bundle sidecar are generated as separate
R7 artifacts. The manifest excludes itself and the bundle; the sidecar is
external and un-hashed to avoid a cycle. `T7_result.txt` is an explicit NOT RUN
record and is not included in the bundle. This is an incomplete evidence
package, not a passing T7 verification.

The final branch and HEAD remain
`feature/document-ingestion` /
`6616788c5d4cd59bc9c989ad10a8fcd5c7157354`. Final staged, modified, and
staged, modified, and untracked counts after package assembly are 0, 40, and 1,510 respectively
(1,550 porcelain entries total). The initial untracked count was 1,481.
Details are in [`TASK_7_8_4_R7_GIT_STATE.md`](./TASK_7_8_4_R7_GIT_STATE.md).
No commit or push was made, and TASK 7.8.5 was not started.
