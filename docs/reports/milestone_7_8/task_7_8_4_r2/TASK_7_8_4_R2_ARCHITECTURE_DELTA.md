# TASK 7.8.4-R2 - Verification Architecture Delta

This document records contract changes relative to TASK 7.8.4 / 7.8.4-R1. It does
not replace the existing architecture document.

## 1. Error classification

- `normalize_error_category(value)` is the single normalization entry point.
- `ErrorCategory` members and their exact string values are valid.
- `None`, unknown strings and unsupported types are invalid and produce
  `invalid_category`; they are never reclassified.
- `RegressionSummary.collection_errors`, `setup_errors` and
  `uncategorized_errors` partition the error records.
- `validate()` enforces `errors == collection + setup` in addition to the
  record-count invariant.

## 2. Command redaction

- Redaction covers every string field that appears in `render()`: `argv` and
  `workdir`.
- `CommandSpec` remains an immutable argument vector; no shell is used.
- Redaction applies only to caller-supplied secrets.

## 3. Capability detection

### Declaration states

| State | Meaning | `declaration_verified` |
|-------|---------|------------------------|
| `INSTALLED` | import spec found | not applicable |
| `DECLARED_NOT_INSTALLED` | declaration confirmed, not importable | `True` |
| `PACKAGE_NOT_DECLARED` | source checked and package absent, or no source | `False` |
| `UNKNOWN` | declaration unverifiable or unsupported kind | `None` |

### Declaration parsing

- `pyproject.toml`: `tomllib` with PEP 503 normalization.
- `requirements*.txt`: line parser.
- Other formats: substring fallback (documented residual risk).

### Artifact paths

- Root and candidate are resolved before a containment check.
- Absolute paths and `..` outside the root are rejected with `UNKNOWN`.
- No current-working-directory fallback.
- `stat()` is used so access errors are not reported as absence.

## 4. Acceptance evaluation

- `AcceptanceDecision.missing_optional` lists optional gates with no result.
- A missing optional result is never `NOT_APPLICABLE`.
- Missing optional results and non-satisfying optional statuses produce
  `VERIFIED WITH LIMITATIONS`.
- Mandatory `NOT_APPLICABLE` produces `NOT_VERIFIED`.
- Defensive invariants reject a satisfying overall status that hides a missing or
  non-satisfying result.

## 5. Public exports

`iso_assistant.verification` additionally exports `normalize_error_category`.