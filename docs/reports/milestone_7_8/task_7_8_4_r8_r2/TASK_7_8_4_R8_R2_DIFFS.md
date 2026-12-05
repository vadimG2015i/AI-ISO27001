# TASK 7.8.4-R8-R2 Diffs

Only changed fragments are shown.

## A. Explicit format dispatch

File `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`.

BEFORE (line 715, implicit fallback):

```python
result_format = LEGACY_RESULT_FORMATS.get(Path(manifest_name).name, "r8")
```

AFTER (lines 351-362, 730-734):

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

resolved_format = resolve_result_format(manifest_name, manifest_format or "auto")
if resolved_format is None:
    return [f"MISMATCH unsupported manifest format: {manifest_name}"], 0, 0, False
```

## B. `--result` support

`_atomic_write_result` (lines 894-910) now resolves the requested name, creates the
temporary file in the target directory and replaces that target. The required-entry
set substitutes the requested result name for `T7_result.txt` (lines 778-781), and
the expected external kind uses the resolved result key.

## C. Safe generation

Lines 1009-1066: the previous result is read as a backup before writing; write errors
print `result write failed`; final-verification problems restore the backup (or remove
a newly created file), print `final_result=ROLLED_BACK` and exit 1. Success prints
`final_result=PASS`.

## D. Tests

`tests/unit/verification/test_t7_verifier_r8_r2.py` (16 tests) covers R5/R6/R6-A/R7
legacy handling, R8 generation, unknown manifest rejection, mixed format rejection,
custom `--result`, bootstrap/write/final failure, rollback, stale hashes and repeat
generation. Existing R8 tests now pass `--manifest-format r8` explicitly.