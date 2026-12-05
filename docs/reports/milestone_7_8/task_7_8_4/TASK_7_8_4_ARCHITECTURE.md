# TASK 7.8.4 — Verification Architecture

Status: implemented
Scope: architecture + foundational implementation + focused tests
Boundary: persistent traceability, evidence storage and audit chains belong to TASK 7.8.5.

## 1. Overview

The verification architecture gives every quality gate one contract. It answers:
which gates exist, what each verifies, how it is executed, what it requires,
whether it ran, why it was blocked, what evidence supports the result, and
whether a reviewer can separate a verified result from an unexecuted check.

It is implemented as the package `src/iso_assistant/verification/` with eight
modules and a focused unit suite under `tests/unit/verification/`.

Design rules:

- The approved eight-status vocabulary is the only formal evidence status.
- Technical facts (exit code, pytest counts, exception class) are separate fields.
- Capability detection is read-only and never installs anything.
- Commands are argument vectors and are never executed through a shell.
- No persistent evidence store is introduced here.

## 2. Component responsibilities and boundaries

| Component | Module | Responsibility |
|-----------|--------|----------------|
| Status vocabulary | `status.py` | The eight `EvidenceStatus` tokens and `RootCause` categories. |
| Command representation | `commands.py` | `CommandSpec` argument vector, safe rendering, redaction. |
| Gate registry | `catalog.py` | `GateDefinition`, `CapabilityRequirement`, `GateCatalog`, G1–G9. |
| Capability detection | `capabilities.py` | Read-only probes for packages, executables, artifacts. |
| Result contract | `result.py` | `GateResult`, `TestCounts`, deterministic redacted serialization. |
| Classifier | `classifier.py` | The single status-classification policy. |
| Evaluator | `evaluator.py` | Deterministic milestone acceptance decision. |
| Regression classification | `regression.py` | Error categories, skip kinds, count reconciliation. |

Out of scope (TASK 7.8.5): database schemas for historical results, permanent
evidence repositories, hash-chained records, retention management, audit event
subsystems and reporting databases. `GateResult.to_dict()` is the integration
point; it is storage-agnostic.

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

Gate identities and commands follow `MILESTONE_7_8_VERIFICATION_STRATEGY.md`
section 2. The roadmap's one-line summary ("evidence taxonomy application,
matrix closure") is narrower than this task brief; the brief is treated as the
authoritative specification and no approved gate identity was changed.

The catalog validates itself: unique IDs, deterministic order, exactly G1–G9,
non-empty metadata, no duplicate capability requirements. Consumers receive
immutable definitions.

## 4. Capability detection model

`check_capability` probes one `CapabilityRequirement` and returns a
`CapabilityState`:

| Requirement kind | Present state | Absent state |
|------------------|---------------|--------------|
| `PYTHON_PACKAGE` | `INSTALLED` | `DECLARED_NOT_INSTALLED` (declared) or `PACKAGE_NOT_DECLARED` |
| `EXECUTABLE` | `EXECUTABLE_PRESENT` | `EXECUTABLE_MISSING` |
| `REPOSITORY_ARTIFACT` | `ARTIFACT_PRESENT` | `ARTIFACT_ABSENT` |
| unsupported | — | `UNKNOWN` |

Rules enforced by the model:

- Declaration is not installation: `httpx` in `pyproject.toml` does not imply
  `httpx` is importable.
- Playwright absence is recorded separately from Streamlit absence.
- A missing historical repository artifact is not a missing Python dependency.
- Detection never installs, downloads or mutates `os.environ` or `sys.path`.

`detect_all` returns one `CapabilityReport` per gate; `blocking_checks` lists
only required, unsatisfied requirements.

## 5. Result contract

`GateResult` separates:

- identity: `gate_id`;
- evidence: `status` (approved vocabulary) and `evidence_refs`;
- technical execution: `technical_outcome` (`EXECUTED`, `NOT_EXECUTED`,
  `CAPABILITY_CHECK_ONLY`), `exit_code`, `counts`, timestamps, duration;
- command actually used (`CommandSpec`, redacted);
- capability assessment (`CapabilityReport`);
- `root_cause` (descriptive category);
- `explanation` and `limitations`.

Validation guarantees:

- `VERIFIED` requires evidence references, an executed outcome and exit code 0.
- `VERIFIED WITH LIMITATIONS` requires evidence references.
- `BLOCKED BY ENVIRONMENT` requires a root cause.
- An executed `NOT VERIFIED` requires a root cause.
- `to_dict()` is deterministic and redacts secrets.

A capability check alone yields `IMPLEMENTED — NOT FULLY VERIFIED` or
`BLOCKED BY ENVIRONMENT`, never `VERIFIED`.

## 6. Approved status vocabulary

`VERIFIED`, `VERIFIED WITH LIMITATIONS`, `IMPLEMENTED — NOT FULLY VERIFIED`,
`PARTIAL`, `BLOCKED BY ENVIRONMENT`, `NOT VERIFIED`, `NOT AVAILABLE`,
`NOT APPLICABLE`.

`PASS`, `SUCCESS`, `FAILED`, `DEPENDENCY_MISSING`, `SKIPPED` and `UNKNOWN` are
not statuses. They may appear only as technical outcomes or root-cause
categories.

## 7. Status classification rules

`classify` is the only mapping from facts to status:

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

Missing dependencies, skips and collection errors can never produce `VERIFIED`.

## 8. Milestone acceptance evaluation

`evaluate` maps results to an `AcceptanceDecision`:

- Missing mandatory result → `NOT VERIFIED`.
- Any mandatory `NOT VERIFIED`, `PARTIAL`, `NOT_AVAILABLE` or
  `IMPLEMENTED — NOT FULLY VERIFIED` → overall `NOT VERIFIED`.
- Otherwise any mandatory `BLOCKED BY ENVIRONMENT` → overall
  `BLOCKED BY ENVIRONMENT`.
- Otherwise all mandatory satisfied, with limitations or blocked optional gates
  → `VERIFIED WITH LIMITATIONS`.
- Otherwise `VERIFIED`.

There is no numeric score or average. A critical failed or unverified mandatory
gate cannot be hidden by successful gates. Optional `NOT APPLICABLE` gates do
not block.

This is the conservative reading of the strategy's acceptance rule (section 5):
a task is complete only when targeted gates pass, no failure is attributable to
the change, `git diff --check` is clean, and every unexecuted gate is recorded
as blocked with the missing prerequisite named.

## 9. Full regression and error-classification policy

The full regression command remains
`python -m pytest tests/unit tests/integration --continue-on-collection-errors`.

`regression.py` distinguishes:

- passed, failed, skipped, errors, deselected, collected;
- `COLLECTION_ERROR` vs `SETUP_ERROR`;
- `MODULE_LEVEL` vs `IN_TEST` skips;
- missing dependency vs missing repository artifact (as cause text).

Reconciliation is arithmetic:

```
accounted = passed + failed + in_test_skips + setup_errors
difference = collected - outcomes
expected_difference = setup_errors - module_level_skips
balanced = accounted == collected and difference == expected_difference
```

This preserves the TASK 7.8.3-R2 lesson: `collected = passed + skipped + failed +
errors` is not assumed. Module-level skips and setup errors are accounted for
explicitly. Test identity is never inferred from dots or percentages.

## 10. Security constraints

- No secrets, tokens, passwords or connection strings are stored in results.
- `CommandSpec.redact` and `redact_text` replace sensitive substrings.
- Commands are argument vectors; no shell or user-controlled command string.
- Detection is read-only; no package or browser installation.
- Verification does not modify production databases.
- Exceptions are not silently swallowed; unknown causes remain `UNKNOWN`.
- No authentication, authorization, project isolation or domain logic is changed.

## 11. Consuming results in TASK 7.8.5

TASK 7.8.5 can persist `GateResult.to_dict()` without coupling to a backend.
The dictionary is deterministic and contains gate identity, status, technical
outcome, capability state, root cause, evidence references and limitations.
No storage schema is defined here.

## 12. Worked example (illustrative)

The following is illustrative and not generated by an execution in this task.

| Gate | Status | Root cause |
|------|--------|------------|
| G1 | `VERIFIED` | `NONE` |
| G2 | `VERIFIED` | `NONE` |
| G3 | `VERIFIED` | `NONE` |
| G4 | `VERIFIED` | `NONE` |
| G5 | `VERIFIED` | `NONE` |
| G6 | `BLOCKED BY ENVIRONMENT` | `MISSING_EXECUTABLE` (ruff) |
| G7 | `BLOCKED BY ENVIRONMENT` | `MISSING_REQUIRED_DEPENDENCY` (streamlit) |
| G8 | `BLOCKED BY ENVIRONMENT` | `MISSING_REQUIRED_DEPENDENCY` (playwright, streamlit) |
| G9 | `BLOCKED BY ENVIRONMENT` | `MISSING_REQUIRED_DEPENDENCY` (httpx) |

Overall: `BLOCKED BY ENVIRONMENT`. The result is not reported as fully
verified because a mandatory gate is blocked.

## 13. Known limitations

- G6–G9 are blocked in the current environment; no AppTest or browser runtime
  behaviour is verified.
- Full regression is a milestone gate and was not rerun during this task.
- Persistent evidence storage is intentionally absent (TASK 7.8.5).
- The catalog is static; availability is re-evaluated by capability detection,
  not by rewriting gate identities.