# TASK 7.8.4-R6-A — T7 Integrity Verifier Remediation

## Status

**IMPLEMENTED - NOT FULLY VERIFIED.** A demonstrated PEP 440 fallback defect
was fixed and focused runtime checks now reject the invalid local-version
specifier; recursive constraint inheritance was confirmed without source
changes. The new verifier is syntax-checked and accepts both existing packages
(R6: `embedded=14 external=2`; R5: `embedded=11 external=2`). The pytest suites
were not run at the user's direction; the Ruff command is unavailable. No
independent acceptance is claimed.

## Repository state

- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` (expected)
- S1: 0 staged, 40 modified tracked entries, 1,447 untracked files,
  1,487 porcelain entries with `--untracked-files=all`; tracked diff
  40 files, +7,314/-3,812; `git diff --check` exit 0.
- S2: 0 staged, 40 modified tracked entries, 1,459 untracked files,
  1,499 porcelain entries with `--untracked-files=all`; tracked diff
  40 files, +7,314/-3,812.
- S3: 0 staged, 40 modified tracked entries, 1,480 untracked files,
  1,520 porcelain entries with `--untracked-files=all`; tracked diff
  40 files, +7,314/-3,812; `git diff --check` exit 0. S3 was captured after
  all R6-A artifact paths existed, including the initial inspection, runtime
  evidence, full capability source/test copies, and historical R5/R6 package
  evidence copies. Full lists are in `FINAL_GIT_STATE.md`.
- The existing worktree was already dirty. The capability fallback and its
  focused tests were changed only for the confirmed defect/valid-empty-extras
  correction. The T7 regression test targets the new R6-A verifier. The
  original R6 verifier and all R1-R6 package artifacts were preserved.

## Confirmed defects and remediation

1. **Path policy.** The previous resolver rejected escapes after resolution but
   allowed internal `..` and did not explicitly account for Windows drive and
   UNC forms. The R6-A resolver rejects absolute paths, drive prefixes, UNC
   paths, and every `.`/`..` component before resolving; it then checks resolved
   containment to block symlink escapes.
2. **Bundle completeness.** The old verifier accepted an artifact if its decoded
   text appeared anywhere as a substring. The R6-A bundle format uses explicit
   begin/end records and base64 payloads with declared path, byte count, and
   SHA-256. It decodes the complete section and compares exact bytes against
   disk. Missing, partial, duplicated, extra, malformed, or ambiguous sections
   fail with a specific diagnostic.
3. **Required inventory.** Required artifact sets are explicit for R5, R6, and
   R6-A manifest names. The verifier checks required paths and their expected
   embedded/external status without relying on optional `--require` flags.
4. **Previous T7 result.** A result declared by the manifest is required by
   default and checked for `problems=0`; `exit=0` is checked when present. New
   R6-A manifests also record the result's actual size and SHA-256. The
   `--allow-missing-result` flag is a bootstrap-only exception; it does not
   weaken normal verification.
5. **Self-reference.** The manifest does not hash itself. The bundle contains
   the manifest as an exact section. The bundle is excluded from its own
   manifest inventory and its actual bytes are checked by `BUNDLE_SHA256.txt`.
   The sidecar is external and deliberately uses `-` for its manifest hash and
   size because including either would create a cycle. The previous T7 result
   is external, is hash/size checked when declared, and is not included in the
   bundle. It records the previous run, never the current process output.

## Legacy compatibility

R5 and R6 use the earlier four-backtick Markdown bundle format. Their logs are
UTF-16 on disk but rendered as decoded text in the Markdown bundle. The verifier
parses exact section boundaries and compares the complete decoded text for this
legacy format; it does not use substring matching. This compatibility path
cannot attest the original UTF-16 byte representation. The new R6-A format
base64-encodes and verifies the exact original bytes.

Existing R5/R6 package files were not repaired or rewritten. Both packages pass the
new verifier against their own manifest inventories; that does not make their
inventories equivalent. R6 has three more embedded entries than R5 because its
manifest contains a different set of gate logs and its R6 verifier artifact.
The R6 package does not embed the capability source, capability tests, or T7
verifier regression tests. R6-A includes full byte-for-byte copies of the
capability source/tests and the amended T7 verifier/tests as embedded sections.

## Test status and limitations

- T1-T6: NOT RUN. The targeted pytest invocation was denied, and the user then
  directed continuation without tests. No test counts are claimed.
- T7 `git diff --check`: exit 0; Git emitted pre-existing line-ending warnings.
- T8 Ruff: BLOCKED BY ENVIRONMENT; `ruff` is not recognized. No dependency was
  installed.
- T9 R6 package verification: exit 0, `embedded=14 external=2 problems=0`.
- T10 R5 package verification: exit 0, `embedded=11 external=2 problems=0`.
- R6-A package self-verification is recorded in `T7_result.txt`; the manifest
  inventory comprises 29 embedded artifacts and two external artifacts.
- R6-01 fallback runtime checks forced the no-`packaging` branch. Invalid
  ordered/compatible local-version specifiers return UNKNOWN; valid empty
  extras and supported pre/post/dev/local equality forms are recognized.
- R6-02 runtime checks confirm the required nested constraint chain returns
  `False` (not declared); normal `-r` declarations return `True`, while cyclic,
  missing, and traversal includes return `None`. No constraint source edit was
  needed.
- Pylance AST syntax parsing succeeded for the verifier and regression test;
  Pylance diagnostics returned no items for either file.
- The first R6-A bundle bootstrap exposed a decoder call-signature mismatch.
  It was corrected before the final manifest/bundle build; the final package
  self-verification passed.
- Symlink regression was added but not executed; its current-platform result is
  NOT VERIFIED.
- No commit or push was performed. TASK 7.8.5 was not started.

## Files changed

- `docs/reports/milestone_7_8/task_7_8_4_r6_a/T7_verify_package_r6_a.py` — new
  hardened verifier; kept separate to preserve the original R6 package.
- `src/iso_assistant/verification/capabilities.py` — corrected fallback rules
  for local versions and empty extras.
- `tests/unit/verification/test_capabilities.py` — regression cases for the
  confirmed fallback defect and valid empty extras.
- `tests/unit/verification/test_t7_verifier_r6.py` — expanded negative tests and
  redirected to the R6-A verifier.
- `INITIAL_INSPECTION.md` and `R6_01_02_RUNTIME_EVIDENCE.md` — repository,
  original-package, parser, and recursive-constraint evidence.
- The complete capability source and unit test are embedded as
  `capabilities.py` and `test_capabilities.py`; all new audit records are
  listed in the R6-A manifest.
- Byte-for-byte copies of the original R5/R6 manifests, complete bundles,
  sidecars, and T7 results are embedded to make the count reconciliation
  independently reviewable without altering either prior package.

The package is offered for independent review, not as independent acceptance.
