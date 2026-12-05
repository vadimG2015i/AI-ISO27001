# TASK 7.8.4-R8-R1 Remediation Diffs

Only changed fragments are shown; no full project source is reproduced.

## A. Legacy result dispatch

File `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`.

BEFORE (single strict schema for every manifest, lines 50-52 and 608-616):

```python
RESULT_FORMAT = "TASK_7_8_4_R8_T7_RESULT_V1"
...
# no manifest-name dispatch; _validate_r8_result applied to all inputs
```

AFTER (lines 51-58, 538-590, 715, 854-866):

```python
LEGACY_RESULT_FORMATS = {
    "TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt": "r5",
    "TASK_7_8_4_R6_MANIFEST.txt": "r6",
    "TASK_7_8_4_R6_A_MANIFEST.txt": "r6a",
    "TASK_7_8_4_R7_MANIFEST.txt": "r7",
}
SUPPORTED_RESULT_FORMATS = ("r5", "r6", "r6a", "r7", "r8")
...
result_format = LEGACY_RESULT_FORMATS.get(Path(manifest_name).name, "r8")
...
if result_format == "r8":
    problems.extend(_validate_r8_result(...))
else:
    legacy_errors, _ = _validate_legacy_result(result_data, result_format)
    problems.extend(legacy_errors)
```

`_validate_legacy_result` (lines 538-590) validates the historical R5/R6/R6-A
count/exit records and the R7 `STATUS=NOT RUN` record. R7 is well-formed but never
a PASS. R8 self-reference prohibitions apply only when `result_format == "r8"`
(lines 787-798), so the historical R6-A manifest that hashes its result remains
readable.

## B. Standard result generation

AFTER (lines 869-901, 927-989):

```python
def _atomic_write_result(root: Path, text: str) -> None:
    descriptor, temporary = tempfile.mkstemp(dir=root, prefix=".T7_result.", suffix=".tmp")
    ...
    os.replace(temporary, root / RESULT_NAME)

def _render_r8_result(manifest_sha256: str, bundle_sha256: str, command: str) -> str:
    ...
```

CLI `--generate-result` performs: bootstrap verification with
`allow_missing_result=True`; on any problem prints `result_written=NO` and exits 1;
otherwise writes the result atomically with the actual manifest/bundle SHA-256,
then runs final verification with `allow_missing_result=False` and prints
`mode=FINAL` or `mode=BOOTSTRAP_ONLY`. Bootstrap is never reported as final PASS.

## C. Display-name fix

`_bundle_display_names` (lines 475-497) restores original section spelling in
`unaccounted bundle section` diagnostics while duplicate detection stays
case-insensitive on Windows.