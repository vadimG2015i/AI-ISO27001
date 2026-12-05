# TASK 7.8.4-R1 — Verification Architecture (Remediated)

Status: implemented
Supersedes: `TASK_7_8_4_ARCHITECTURE.md` for the corrected components.
Boundary: persistent traceability and evidence storage remain TASK 7.8.5.

## 1. Overview

The verification architecture gives every quality gate one contract. The R1
remediation corrects integrity defects found by independent audit while
preserving the public API. All changes are backward compatible: new parameters
are keyword-only with defaults, and `Reconciliation.balanced` remains as an
alias for `Reconciliation.ok`.

## 2. Component responsibilities and boundaries

| Component | Module | Responsibility |
|-----------|--------|----------------|
| Status vocabulary | `status.py` | Eight `EvidenceStatus` tokens and `RootCause` categories. |
| Command representation | `commands.py` | `CommandSpec` argument vector, safe rendering, redaction. |
| Gate registry | `catalog.py` | `GateDefinition`, `CapabilityRequirement` (with rationale), G1–G9. |
| Capability detection | `capabilities.py` | Read-only probes anchored to an explicit project root. |
| Result contract | `result.py` | `GateResult`, `TestCounts`, strict validation, full redaction. |
| Classifier | `classifier.py` | The single status-classification policy. |
| Evaluator | `evaluator.py` | Deterministic acceptance decision. |
| Regression classification | `regression.py` | Explicit count semantics, invariants, diagnostics. |

Out of scope (TASK 7.8.5): persistent evidence stores, audit chains, retention.

## 3. Gate catalog G1–G9

| Gate | Name | Procedure | Mandatory | Environment-sensitive |
|------|------|-----------|-----------|-----------------------|
| G1 | Unit tests | `python -m pytest tests/unit` | yes | no |
| G2 | Integration tests | `python -m pytest tests/integration` | yes | no |
| G3 | Migration tests | `python -m pytest tests/unit/test_migrations.py` | yes | no |
| G4 | Concurrency / project integrity | `python -m pytest tests/integration/services/test_project_integrity.py` | yes | no |
| G5 | Whitespace / patch integrity | `git diff --check` | yes | no |
| G6 | Lint | `ruff check .` | yes | yes |
| G7 | UI AppTest | `python -m pytest tests/integration/ui` | yes | yes |
| G8 | Browser E2E | `python -m pytest tests/integration/browser` | yes | yes |
| G9 | HTTP-related verification | `python -m pytest tests/unit/llm tests/unit/test_ollama_provider.py` | yes | yes |

R1 corrections:

- G8 Playwright is now **required** (was `required=False`). A mandatory browser
  E2E gate can no longer be satisfied when Playwright is absent.
- G7, G8 and G9 now declare the required `pytest` capability.
- Every required capability carries a `rationale` explaining why it is required.

## 4. Capability detection model

`check_capability` probes one requirement and returns `CapabilityState`:

| Requirement kind | Present | Absent |
|------------------|---------|--------|
| `PYTHON_PACKAGE` | `INSTALLED` | `DECLARED_NOT_INSTALLED` or `PACKAGE_NOT_DECLARED` |
| `EXECUTABLE` | `EXECUTABLE_PRESENT` | `EXECUTABLE_MISSING` |
| `REPOSITORY_ARTIFACT` | `ARTIFACT_PRESENT` | `ARTIFACT_ABSENT` or `UNKNOWN` |
| unsupported | — | `UNKNOWN` |

R1 corrections:

- Filesystem checks require an explicit `project_root`; without it, artifact
  checks return `UNKNOWN` and never fall back to the process CWD.
- Missing paths (`ARTIFACT_ABSENT`) are distinguished from inaccessible paths
  (`UNKNOWN` with an `OSError` detail).
- `declared_in` is not proof of declaration. When a root is supplied, the
  declaration source is read and `declaration_verified` is `True`/`False`;
  otherwise it is `None` (unverified).
- Detection remains read-only: no installation, no filesystem mutation.

## 5. Result contract

`GateResult` separates evidence status from technical outcome. R1 strengthens
validation:

- `VERIFIED`: executed, exit code 0, non-empty evidence, valid gate identity.
- `VERIFIED WITH LIMITATIONS`: executed, exit code 0, non-empty evidence, and
  **at least one concrete limitation**. A missing dependency or an unexecuted
  gate cannot use this status.
- `NOT APPLICABLE`: not executed and root cause `OUT_OF_SCOPE`.
- `BLOCKED BY ENVIRONMENT`: requires a root cause.
- Executed `NOT VERIFIED`: requires a root cause.

Serialization is deterministic and redacts secrets in every string field:
command, workdir, explanation, evidence references, limitations and capability
details.

## 6. Approved status vocabulary

`VERIFIED`, `VERIFIED WITH LIMITATIONS`, `IMPLEMENTED — NOT FULLY VERIFIED`,
`PARTIAL`, `BLOCKED BY ENVIRONMENT`, `NOT VERIFIED`, `NOT AVAILABLE`,
`NOT APPLICABLE`.

Technical outcomes and root causes are separate fields and never statuses.

## 7. Status classification rules

| Facts | Status |
|-------|--------|
| out of scope | `NOT APPLICABLE` |
| not executed, capability blocked | `BLOCKED BY ENVIRONMENT` |
| not executed, evidence unavailable | `NOT AVAILABLE` |
| not executed, otherwise | `NOT VERIFIED` |
| executed, acceptance not met, partial | `PARTIAL` |
| executed, acceptance not met | `NOT VERIFIED` |
| executed, acceptance met, no evidence | `IMPLEMENTED — NOT FULLY VERIFIED` |
| executed, acceptance met, evidence, exit ≠ 0 | `NOT VERIFIED` |
| executed, acceptance met, evidence, limitations | `VERIFIED WITH LIMITATIONS` |
| executed, acceptance met, evidence, exit 0 | `VERIFIED` |

The classifier never produces a state the result contract rejects.

## 8. Milestone acceptance evaluation

`evaluate` reports an overall status without hiding individual gates:

- Missing mandatory result → `NOT VERIFIED`.
- Any mandatory `NOT VERIFIED`, `PARTIAL`, `NOT_AVAILABLE` or
  `IMPLEMENTED — NOT FULLY VERIFIED` → `NOT VERIFIED`.
- Otherwise any mandatory `BLOCKED BY ENVIRONMENT` → `BLOCKED BY ENVIRONMENT`.
- Otherwise all mandatory satisfied with limitations or blocked optional gates →
  `VERIFIED WITH LIMITATIONS`.
- Otherwise `VERIFIED`.

A mandatory `NOT APPLICABLE` gate is treated as not verified: a mandatory gate
cannot be out of scope. Optional `NOT APPLICABLE` gates do not block. No numeric
score is produced.

## 9. Full regression and error-classification policy

Full regression command:
`python -m pytest tests/unit tests/integration --continue-on-collection-errors`.

Count semantics:

- `passed`, `failed`: collected items with those outcomes.
- `skipped`: in-test skips plus one outcome per module-level skipped module.
- `errors`: collection errors plus setup/runtime errors.
- `collected`: collected items. A collection error is not a collected item; a
  setup error is associated with a collected item.

Enforced invariants:

```
counts.errors    == len(collection_errors) + len(setup_errors)
counts.skipped   == len(module_level_skips) + len(in_test_skips)
counts.collected == counts.passed + counts.failed
                    + len(in_test_skips) + len(setup_errors)
```

Also enforced: no duplicate error/skip identifiers, valid categories, no
unexpected records when a count is zero, and no silent repair. Violations
produce a failed reconciliation with explicit diagnostics (for example
`error_count_mismatch: declared=27 records=8`).

Historical TASK 7.8.3 fixture: 2030 collected, 1996 passed, 8 failed,
22 skipped (4 module + 18 in-test), 27 errors (19 collection + 8 setup). The
fixture contains all 27 error records and all 22 skip records.

## 10. Security constraints

- No secrets in results; all string fields are redacted.
- Commands are argument vectors; no shell execution.
- Capability detection is read-only and project-root anchored.
- No production database access; no auth/authorization/domain changes.
- Unknown causes remain `UNKNOWN`; exceptions are not swallowed.

## 11. Consuming results in TASK 7.8.5

`GateResult.to_dict()` is deterministic and storage-agnostic. TASK 7.8.5 can
persist it without coupling to a backend. No schema is defined here.

## 12. Worked example (illustrative)

| Gate | Status | Root cause |
|------|--------|------------|
| G1–G5 | `VERIFIED` | `NONE` |
| G6 | `BLOCKED BY ENVIRONMENT` | `MISSING_EXECUTABLE` (ruff) |
| G7 | `BLOCKED BY ENVIRONMENT` | `MISSING_REQUIRED_DEPENDENCY` (streamlit) |
| G8 | `BLOCKED BY ENVIRONMENT` | `MISSING_REQUIRED_DEPENDENCY` (playwright, streamlit) |
| G9 | `BLOCKED BY ENVIRONMENT` | `MISSING_REQUIRED_DEPENDENCY` (httpx) |

Overall: `BLOCKED BY ENVIRONMENT`; not reported as fully verified.

## 13. Known limitations

- G6–G9 are blocked in the current environment.
- G1–G4 full runs are not executed by this task.
- Persistent evidence storage is intentionally absent (TASK 7.8.5).
- Git provenance remains `NOT VERIFIED` (no pre-task baseline commit).