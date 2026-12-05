# TASK 7.8.4-R3 - Architecture Delta

Changes relative to TASK 7.8.4-R2. No approved semantics were changed beyond the
four remediations.

## 1. Declaration path isolation (R3-01)

- `_resolve_within_root()` is the single containment helper for both declaration
  files and repository artifacts.
- The root and candidate are resolved (following existing symlinks) before the
  containment check.
- Absolute paths outside the root and `..` traversals are rejected.
- A rejected declaration path is never read.
- No current-working-directory fallback is used.
- Outcomes: confirmed declaration, checked absence, missing/unreadable file, and
  escaping path are distinct. Unverifiable cases return `UNKNOWN`.

## 2. TOML structure validation (R3-02)

- `_toml_declares()` validates the type of `project`, `project.dependencies`,
  `project.optional-dependencies`, `dependency-groups`,
  `tool.poetry.dependencies` and `build-system.requires`.
- Structurally invalid documents return `None`, which maps to `UNKNOWN`.
- Invalid structure is never treated as proven absence.
- `check_capability()` does not raise on malformed structures.
- No new runtime dependency was added (`tomllib` is standard library).

## 3. Redaction completeness (R3-03)

- `GateResult.to_dict()` redacts `capability.checks[].name` in addition to
  command argv, command workdir, top-level workdir, explanation, evidence refs,
  limitations and capability details.
- Redaction applies only to caller-supplied secrets; this boundary is documented.
- Serialization does not mutate the source objects.

## 4. Inventory accuracy (R3-04)

- Line counts are recomputed from final file bytes.
- R2 line counts were not reproducible and are recorded as a discrepancy.
- Size and SHA-256 values for files unchanged since R2 match the R2 records.

## 5. Regression

R1/R2 contracts (regression reconciliation, GateResult validation, evaluator
policy, catalog, redaction) are covered by the existing tests, which pass in the
targeted run.