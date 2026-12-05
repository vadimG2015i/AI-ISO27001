# R8-R2 Final Audit Supplement (Read-Only)

Read-only supplement. No source, test, log or report was modified; no pytest, Ruff, T7 or generation command was run.

## A. `--manifest-format` review

Implementation: `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`.

1. **Unknown name with explicit override:** yes. Lines 351-362:

```python
def resolve_result_format(manifest_name: str, override: str = "auto") -> str | None:
    if override != "auto":
        return override if override in SUPPORTED_RESULT_FORMATS else None
    name = Path(manifest_name).name
    if name in LEGACY_RESULT_FORMATS:
        return LEGACY_RESULT_FORMATS[name]
    if name == R8_MANIFEST_NAME:
        return "r8"
    return None
```

Line 730 calls it; lines 731-734 return `MISMATCH unsupported manifest format` when it returns `None`. Line 944 defines `--manifest-format` with choices `auto,r5,r6,r6a,r7,r8`.

2. **Intentional custom-name support:** yes for explicit override. `auto` accepts only the four historical names and `TASK_7_8_4_R8_MANIFEST.txt`; any other name requires an explicit grammar. This is deliberate, not an implicit fallback.

3. **Content checked independently of name:** yes. `required_entries()` (line 338) selects the R8 inventory `{BUNDLE_SHA256.txt, T7_result.txt}`; manifest entries, embedded section hashes, bundle/sidecar hashes and the strict R8 result schema are validated regardless of the manifest file name.

4. **Override cannot turn legacy into R8 or reverse:** a legacy result under `r8` fails `unknown previous T7 result field`; an R8 result under `r5/r6/r6a` fails `malformed legacy T7 result counts`. Tests: `test_r8_manifest_with_legacy_result_rejected`, `test_legacy_manifest_with_r8_result_rejected`.

5. **Override tests:** all 28 existing R8 tests in `tests/unit/verification/test_t7_verifier_r8_provenance.py` and `test_t7_verifier_r8_r1.py` pass `--manifest-format r8` with the non-legacy name `manifest.txt`; T2 = 42 passed. `test_unknown_manifest_rejected` proves `auto` rejects an unknown name.

**Conclusion:** VERIFIED - explicit override is intentional, content remains strictly validated, and no format confusion was found.

## B. Backup/rollback review

Generation code: lines 1009-1066.

1. Previous result read as raw bytes: line 1009 `backup = target.read_bytes() if target.is_file() else None`.
2. `backup.decode("utf-8")` is re-encoded by `_atomic_write_result` as UTF-8. For valid UTF-8 this round-trips byte-exactly (including BOM and CRLF); for invalid UTF-8 rollback raises `UnicodeError` and is reported. Byte-exact recovery is therefore conditional, not unconditional.
3. Final failure: lines 1048-1066 restore the backup or unlink a newly created target, print `final_result=ROLLED_BACK`, exit 1.
4. Rollback failure: prints `MISMATCH rollback failed: ...`, still exits 1; the old result may be lost, but no PASS is printed.
5. No false PASS: `final_result=PASS` is printed only after the final check returns no problems.
6. Previous correct result preserved: `test_final_failure_rolls_back_previous_result` compares bytes and passes.
7. Temp files: `_atomic_write_result` (lines 894-910) unlinks the temporary file on any exception.
8. Diagnostics differ: write failure prints `result write failed`; final failure prints verifier mismatches plus `final_result=ROLLED_BACK`.

**Conclusion:** VERIFIED WITH LIMITATIONS - rollback is byte-exact for valid UTF-8 and covered by test; invalid-UTF-8 rollback is not tested.

## C. T3/T4/T5/T8 evidence

| Log | Path | Bytes | SHA-256 | Exit | Errors |
|---|---|---:|---|---:|---:|
| T3 | `docs/reports/milestone_7_8/task_7_8_4_r8_r2/T3_unit.log` | 3,542 | `B399C2CE7B755A748EB43BB611A34F2ADDAF4C6F72FD6478B0E2E7A264491EC8` | 2 | 4 |
| T4 | `…/T4_integration.log` | 921 | `89723502A80E7FEF385C60E55F6BFC283B25CBCE06752B1C0656A0A42C353C93` | 2 | 1 |
| T5 | `…/T5_full.log` | 20,341 | `01851E63EE701ACDDC049F07215EE5EAAAD2ED2ADDA628300AA72E2D9F1691A9` | 1 | 5 errors, 9 failures |
| T8 | `…/T8_ruff.log` | 18,532 | `58787134BD52EA0CDE0ECB5766A6697543CFCD8B14D93FCB9E5270074B86B679` | 1 | 20 findings |

Commands: T3 `.venv\Scripts\python.exe -m pytest tests/unit -q --tb=short -p no:cacheprovider`; T4 same for `tests/integration`; T5 same for both with `--continue-on-collection-errors`; T8 `.venv\Scripts\ruff.exe check src/iso_assistant/verification tests/unit/verification`.

**T3:** `test_e2e08_cleanup_helpers.py`, `test_e2e08_runtime_context.py`, `test_e2e08_smoke.py` fail with `ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'`; `test_e2e_harness_integrity.py` fails with `ModuleNotFoundError: No module named 'sqlite_evidence'`.

**T4:** `test_task_05_6b_e2e_08c2_valid_pdf.py` raises `FileNotFoundError` for `docs\reports\evidence_05_6b_e2e_stabilization\harness.py`. The file does not exist in the working tree (`Test-Path` = False); `git status --short` for that directory is empty. NOT VERIFIED as a Git-tracked deletion.

**T5 failures:**
- `test_task_05_4_ai_integrity.py::…test_gap_prompt_contains_untrusted_markers_and_injection_text_not_executed` - `Insufficient Evidence` vs `Partially Compliant`.
- `test_capabilities.py::test_missing_declared_dependency_is_verified_against_declaration_source` - `httpx` is INSTALLED in `.venv`, expected DECLARED_NOT_INSTALLED.
- `test_capabilities.py::test_declaration_is_not_proof_without_project_root` - INSTALLED vs UNKNOWN.
- `test_capabilities.py::test_declaration_is_not_installation` - INSTALLED vs INSTALLED (negative assertion).
- `test_t7_verifier_r6.py::test_t7_missing_embedded_section` - lower-cased section name in diagnostic.
- `test_t7_verifier_r6.py::test_t7_previous_result_is_required_by_default` - missing-result diagnostic wording.
- `test_t7_verifier_r6.py::test_t7_substring_cannot_stand_in_for_full_artifact` - lower-cased section name.
- `test_create_project_ui.py::test_create_project_from_ui` - `tests/ui/app.py` not found.
- `test_navigation_ui.py::test_sidebar_navigation_opens_real_pages` - `tests/ui/app.py` not found.

T5 errors are the same four T3 collection errors plus the T4 harness error. No baseline exists; pre-existing/unrelated status is NOT VERIFIED.

**T8:** 20 findings: 5 I001, 4 C408, 3 RUF013, 2 TRY004, and one each UP012, PLW1510, ISC004, BLE001, RUF022, SIM102. Files: `src/iso_assistant/verification/{__init__,capabilities,evaluator,result}.py` and pre-existing tests (`test_capabilities`, `test_catalog`, `test_classifier`, `test_evaluator`, `test_result`, `test_t7_verifier_r6`, `test_t7_verifier_r8_provenance`). Changed-file check `T8_changed_files.log` (23 bytes, SHA-256 `E0AF5E08A7EF46DA5421B01A4EF0562A8B8873EA00D36522B4C928B565EEF4DD`) reports `All checks passed!` for the verifier and new R8-R2 test. The modified `test_t7_verifier_r8_provenance.py` has one ISC004 finding at line 58 in an untracked earlier file; no baseline, so pre-existing status NOT VERIFIED.

## D. Final table

| Question | Result | Evidence | Limitation |
|---|---|---|---|
| Unknown manifest auto-accepted? | No | lines 351-362, 730-734; `test_unknown_manifest_rejected` | none |
| Explicit override intentional? | Yes | line 944; 42 R8 tests pass with `manifest.txt` + `r8` | custom names require explicit grammar |
| Content checked despite name? | Yes | `required_entries` line 338; strict R8 schema | none |
| Override confuses formats? | No | mixed-format tests | none |
| Rollback preserves previous result? | Yes | line 1009, 1048-1066; test 13 | invalid UTF-8 not tested |
| No false PASS after final failure? | Yes | return before PASS; test 13 | none |
| Temp cleanup? | Yes | lines 894-910 | none |
| T3/T4/T5 errors classified? | Yes | logs above | no baseline |
| T8 findings classified? | Yes | 20 findings listed | one in modified untracked test, no baseline |

**VERIFIED:** A1-A5, rollback for valid UTF-8, no false PASS, temp cleanup, T3/T4/T5/T8 classification.
**VERIFIED WITH LIMITATIONS:** byte-exact rollback (valid UTF-8 only), T8 changed-file scope.
**NOT VERIFIED:** pre-existing status of T5 failures/errors, harness deletion provenance, invalid-UTF-8 rollback.
**NOT AVAILABLE:** `TASK_7_8_4_R8_R2_COMPLETION_REPORT.md`, independent acceptance.

TASK 7.8.4 is not declared accepted.

## Integrity

- Path: `docs/reports/milestone_7_8/task_7_8_4_r8_r2/R8_R2_FINAL_AUDIT_SUPPLEMENT.md`
- Branch: `feature/document-ingestion`; HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Read-only: no source/test/log/report modified; no commit/push; no branch switch.
- Sources: verifier source, R8-R2 logs T1-T8, R8-R1/R8-R2 tests, historical T7 logs, Git status/Test-Path.