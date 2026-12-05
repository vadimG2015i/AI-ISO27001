# TASK 7.8.4-R6-A — Diff Evidence

The original `task_7_8_4_r6/T7_verify_package_r6.py` is unchanged to preserve
the previous R6 package. The repaired implementation is
`T7_verify_package_r6_a.py` in this directory.

## R6-01 fallback requirement parser

Before, the fallback put the optional local-version suffix into one version
pattern used by every operator:

```python
_FALLBACK_VERSION = (
    r"(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*"
    r"(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?"
    r"(?:\.dev[0-9]+)?"
    r"(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?"
)
...
rf"|~=\s*{_FALLBACK_TILDE}"
rf"|(?:<=|>=|<|>)\s*{_FALLBACK_VERSION})"
```

That accepted `demo>1.0+local.1`, although PEP 440 forbids local labels with
ordered and compatible-release operators. After, the fallback separates
public versions from versions with local labels:

```python
_FALLBACK_PUBLIC_VERSION = (
    r"(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*"
    r"(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?"
    r"(?:\.dev[0-9]+)?"
)
_FALLBACK_VERSION = rf"{_FALLBACK_PUBLIC_VERSION}(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?"
...
rf"|~=\s*(?:{_FALLBACK_TILDE}|{_FALLBACK_PUBLIC_VERSION})"
rf"|(?:<=|>=|<|>)\s*{_FALLBACK_PUBLIC_VERSION})"
```

The fallback also accepts an empty extras list (`demo[]`), which the installed
`packaging.Requirement` parser accepts. Regression coverage was changed so that
`[]` is no longer incorrectly classified as malformed; malformed separators
and whitespace inside extras remain `UNKNOWN`.

R6-02 required no source change. Runtime checks confirm the constraint flag
remains true through nested `-r` and `-c` includes, including the required
`requirements -> -c constraints -> -r nested -> synthetic==1.0` chain.

Changed implementation locations: `resolve_entry` (line 127),
`parse_manifest` (158), `required_entries` (202), modern bundle decoder (212),
legacy bundle decoder (284), sidecar verifier (346), previous-result verifier
(379), and package orchestration (393). The old substring check is at line 150
in the unchanged R6 verifier.

## Path containment

Before, original R6 verifier (`resolve_entry`):

```python
raw = Path(name)
if raw.is_absolute():
    return None, "absolute path"
candidate = (root / raw).resolve(strict=False)
candidate.relative_to(root)
```

This allowed an internal `subdir/../file` path and relied on host `Path` rules
for recognizing Windows drive and UNC paths.

After, R6-A verifier (`resolve_entry`):

```python
posix = PurePosixPath(name.replace("\\", "/"))
windows = PureWindowsPath(name)
if posix.is_absolute() or windows.is_absolute() or windows.drive:
    return None, "absolute path"
raw_parts = re.split(r"[\\/]+", name)
if any(part in {"..", "."} for part in raw_parts):
    return None, "path contains dot traversal"
candidate = (resolved_root / Path(*raw_parts)).resolve(strict=False)
candidate.relative_to(resolved_root)
```

## Bundle section integrity

Before, original R6 verifier (`main`) accepted a section on substring presence:

```python
if read_text(root / name) not in bundle_text:
    problems.append(f"MISMATCH not embedded verbatim: {name}")
```

After, R6-A writes framed base64 sections with byte length and digest and
requires decoded section bytes to equal the file bytes. Legacy R5/R6 parsing is
bounded by exact artifact headings and four-backtick fences and compares the
whole decoded text, including duplicate/missing/extra section checks.

## Manifest and previous result

Before, unknown manifest kinds fell through to the external-file branch,
required entries were checked only when `--require` was supplied, and a missing
result was accepted unless `--require-result` was passed.

After, `required_entries()` enforces R5/R6/R6-A profiles, `parse_manifest()`
validates entry shape/status/hash/size, and missing prior results fail by
default. Only explicit `--allow-missing-result` permits bootstrap before the
first result is generated. The sidecar is required external and cannot be
self-hashed; the result's declared digest/size is checked when provided.

## Regression test changes

The test runner previously targeted the verifier inside the immutable R6
package. It now targets `task_7_8_4_r6_a/T7_verify_package_r6_a.py`. The
expanded tests cover legacy and modern package acceptance, missing files and
sections, tampering, malformed hashes/sizes/entries, Windows absolute paths,
traversal, symlink escape, duplicate/extra sections and entries, external
artifacts, sidecar and previous-result integrity, and substring substitution.
The cases are in `tests/unit/verification/test_t7_verifier_r6.py`, beginning at
`test_t7_accepts_legacy_r5_package` (line 140); Windows paths, traversal,
symlink, embedded-section, external-result, substring, and malformed-manifest
cases are at lines 203, 212, 220, 257, 326-361, 371, and 383 respectively.

The regression tests have not been executed in this session; see
`TASK_7_8_4_R6_A_TESTS.md`.
