# TASK 7.8.4-R7 — Source Changes

Only new R7 evidence files were added. No tracked product source, historical
R5/R6/R6-A artifact, dependency manifest, or dependency version was changed.

## T7 path-read race

Historical implementation in
[`T7_verify_package_r6_a.py`](../task_7_8_4_r6_a/T7_verify_package_r6_a.py#L449):

```python
if not path.is_file():
    problems.append(f"MISMATCH missing {entry.kind.lower()} file: {entry.name}")
    continue
data = path.read_bytes()
```

The path was resolved and checked for containment earlier, but a concurrent
replacement could change it before the later read.

R7 implementation in
[`T7_verify_package_r7.py`](./T7_verify_package_r7.py#L185):

```python
fd = os.open(path, flags)
if not stat.S_ISREG(os.fstat(fd).st_mode):
    return None, "not a regular file"
if not _fd_is_within_root(root, fd):
    return None, "path escapes package root"
with os.fdopen(fd, "rb") as stream:
    fd = -1
    return stream.read(), ""
```

`_fd_is_within_root()` checks the path of the already-open descriptor using
`GetFinalPathNameByHandleW` on Windows and `/proc/self/fd` on POSIX before any
bytes are read. Unsupported descriptor-path resolution fails closed. All
manifest, bundle, sidecar, previous-result, and manifest-entry reads use this
helper. The R6-A verifier is untouched.

## Regression coverage added (not executed)

[`test_t7_verifier_r7_security.py`](../../../../tests/unit/verification/test_t7_verifier_r7_security.py):

- `test_r7_rejects_file_symlink_escape` checks a file symlink outside the root.
- `test_r7_rejects_directory_symlink_escape` checks a directory symlink outside
  the root.
- `test_r7_rejects_symlink_swap_after_path_resolution` deterministically swaps
  the validated file for an outside symlink immediately before `os.open`.

The tests skip with an explicit reason if the platform denies symlink creation.
They were not run; see [`TASK_7_8_4_R7_TESTS.md`](./TASK_7_8_4_R7_TESTS.md).

## Preserved files

- The R6-A verifier's SHA-256 before and after the R7 copy was
  `29AD0BC113231884940FA99F5B2E2861B4277A5B9DC20E38D0EF646807DD2984`.
- No edits were made to `capabilities.py`, `test_capabilities.py`, or the
  historical `test_t7_verifier_r6.py`.
- The package copy of the R7 regression test is byte-identical to the test
  under `tests/unit/verification/`.
