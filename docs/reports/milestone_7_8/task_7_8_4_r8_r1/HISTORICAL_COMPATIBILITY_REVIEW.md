# Historical Compatibility Review (R5-R7)

Read-only review for TASK 7.8.4-R8-R1. No source artifact, test or verifier was modified or executed.

## A. R5-R7 evidence table

| Stage | Found artifacts (path) | Manifest bytes / SHA-256 | Bundle bytes / SHA-256 | Sidecar bytes / SHA-256 | T7 result bytes / SHA-256 | Completeness | What is confirmed |
|---|---|---|---|---|---|---|---|
| R5 | manifest, bundle, sidecar, result, report, verifier, log | 1,244 / `9D779B06…E206A6` | 74,684 / `E9BED4F5…F26E51` | 136 / `4E55EDF3…406E77` | 72 / `7B718CF3…4F0B81` | VERIFIED WITH LIMITATIONS | Real R5 package is structurally readable by R8-R1; historical result is not hash-bound. |
| R6 | manifest, bundle, sidecar, result, report, verifier, test, log | 1,819 / `206FF06A…6C9FCE4` | 69,163 / `47E9054B…948A6E1` | 124 / `8F4FF754…7409A8A` | 41 / `E6FCF149…3D45532` | VERIFIED WITH LIMITATIONS | Real R6 package is structurally readable; result has counts/exit but no manifest/bundle hashes. |
| R6-A | manifest, bundle, sidecar, result, reports, verifier, test, logs | 3,458 / `E741A91D…D17268E2E` | 729,889 / `78952271…CDD31653B` | 127 / `79345632…6016A4140` | 260 / `75EF3F19…A6FB55EA1` | VERIFIED WITH LIMITATIONS | Real R6-A package is structurally readable; result has command/counts/exit, no hashes. |
| R7 | manifest, bundle, sidecar, result, reports, verifier, test, logs | 3,282 / `AFC8008B…7E7288CEC` | 1,083,814 / `66E50ECD…2D0BFE` | 126 / `69D28B26…0BBAD09A` | 348 / `5CA913FC…6D6E392CE5` | NOT VERIFIED | R7 result is `STATUS=NOT RUN`; no successful historical verification exists. |

Paths are under `docs/reports/milestone_7_8/`: R5 `task_7_8_4_r5/`, R6 `task_7_8_4_r6/`, R6-A `task_7_8_4_r6_a/`, R7 `task_7_8_4_r7/`. Full hashes are recorded in `HISTORICAL_T7_AUDIT_PACKAGE.md`.

## B. Technical findings

- R8-R1 dispatches on manifest name (`docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`, `LEGACY_RESULT_FORMATS`, line 51) and validates R5/R6/R6-A/R7 result grammars (line 538). It does not apply R8-only fields to legacy results.
- R8-R1 checks the historical package structure, not only the result: `required_entries()` (line 347) selects stage-specific manifest inventories, and `decode_bundle()` (line 475) accepts both the modern T7-A container and the legacy four-backtick Markdown sections.
- Real-package runs are recorded in `task_7_8_4_r8_r1/T7_r5.log`, `T7_r6.log`, `T7_r6a.log` (exit 0) and `T7_r7.log` (exit 1, `STATUS=NOT RUN` cannot establish provenance).
- Historical results R5/R6/R6-A contain counts (and exit for R6/R6-A) but no manifest/bundle SHA-256, so they cannot be cryptographically bound to a specific package build.
- R7 has a well-formed non-execution record but no successful verification evidence.

## C. Classification

`VERIFIED WITH LIMITATIONS`

Compatibility with real R5, R6 and R6-A packages is demonstrated at the structural and result-grammar level. It is not `VERIFIED` because historical results are not hash-bound and R7 has no successful run. TASK 7.8.4 is not declared accepted.

## D. Missing evidence to close gaps

1. A historical R5/R6/R6-A result that records the manifest and bundle SHA-256, or an independent recomputation log binding the existing result to those exact bytes.
2. A successful R7 verification record (or an explicit statement that R7 compatibility is limited to non-execution records).
3. Independent acceptance of the R8-R1 package by the auditor.