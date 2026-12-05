# TASK 7.8.4-R1 — Complete Audit Bundle

## PART 1 — Audit Index

| Field | Value |
|-------|-------|
| Task | TASK 7.8.4-R1 — Verification Architecture Integrity Remediation |
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Generated (UTC) | 2026-12-01T18:01:23.535704+00:00 |
| Task status | VERIFIED WITH LIMITATIONS |
| Purpose | Self-contained audit evidence for independent review without repository access |
| Source artifacts discovered | 27 |
| Source files included | 9 |
| Test files included | 6 |
| Log files included | 4 |
| Git evidence files included | 5 |
| Documents included | 2 (Completion Report, Architecture Specification) |
| Manifest included | 1 (SHA256_MANIFEST.txt) |

Included sections:

1. PART 1 — Audit Index
2. PART 2 — Completion Report
3. PART 3 — Architecture Specification
4. PART 4 — Complete Source Code (S1–S9)
5. PART 5 — Complete Test Code (T1–T6)
6. PART 6 — Verification Evidence (C1–C4)
7. PART 7 — Git Evidence (B1–B5)
8. PART 8 — SHA-256 Manifest
9. PART 9 — Consolidation Integrity Report
10. PART 10 — Consolidation Completion Report

## PART 2 — Completion Report

Source: `TASK_7_8_4_R1_COMPLETION_REPORT.md`

````
# TASK 7.8.4-R1 — Completion Report

Task: 7.8.4-R1 Verification Architecture Integrity Remediation
Branch: `feature/document-ingestion`
Base HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
Final status: **VERIFIED WITH LIMITATIONS**

## 1. Executive summary

All nine audit findings are remediated in the implementation, with tests that
prove the invariants rather than merely adding coverage. Focused tests: **78 passed**.
`git diff --check`: exit 0. Ruff: **BLOCKED BY ENVIRONMENT** (not installed).

The architecture can no longer declare balanced regression statistics with
missing error records, verify a gate without execution evidence, satisfy a
mandatory gate with unavailable capabilities, leak secrets through serialized
results, accept inconsistent counts, or produce non-deterministic decisions.

## 2. Findings resolution

| Finding | Resolution | Proof |
|---------|------------|-------|
| F-784-01 Critical | `RegressionSummary.validate` enforces the three count invariants, duplicate detection, category validity and unexpected-record checks; `reconcile` returns diagnostics and never repairs. | `test_regression.py` positive + 12 negative cases |
| F-784-02 High | G8 Playwright is required; absence blocks the gate. | `test_catalog.py::test_g8_playwright_is_required` |
| F-784-03 High | Historical fixture replaced with all 27 error records and all 22 skip records (4 module + 18 in-test). | `test_historical_fixture_reconciles` |
| F-784-04 High | `VERIFIED WITH LIMITATIONS` requires execution, exit 0, evidence and a concrete limitation. | `test_result.py` 4 cases |
| F-784-05 High | Redaction covers command, workdir, explanation, evidence refs, limitations and capability details. | `test_serialized_sensitive_fields_are_redacted` |
| F-784-06 Medium | G7, G8, G9 declare required `pytest` (G1–G4 already did). | `test_pytest_is_declared_for_every_pytest_gate` |
| F-784-07 Medium | `NOT APPLICABLE` requires non-execution and `OUT_OF_SCOPE`; mandatory NOT_APPLICABLE is not verified. | `test_result.py`, `test_evaluator.py` |
| F-784-08 Medium | Artifact checks require an explicit `project_root`; no CWD fallback; missing vs inaccessible distinguished; declaration verified against source. | `test_capabilities.py` 6 cases |
| F-784-09 Medium | All serialized string fields are redacted. | `test_serialized_sensitive_fields_are_redacted` |

## 3. Source files changed

| Path | Change |
|------|--------|
| `src/iso_assistant/verification/regression.py` | Explicit semantics, invariants, diagnostics, no repair. |
| `src/iso_assistant/verification/catalog.py` | Capability rationale; G8 Playwright required; pytest for G7–G9. |
| `src/iso_assistant/verification/capabilities.py` | Project-root anchoring, declaration verification, missing vs inaccessible. |
| `src/iso_assistant/verification/result.py` | Strict VWL/NOT_APPLICABLE validation; full redaction. |
| `src/iso_assistant/verification/classifier.py` | Documentation consistency with the result contract. |
| `src/iso_assistant/verification/evaluator.py` | Mandatory NOT_APPLICABLE handling documented and tested. |

No public API was removed. New parameters are keyword-only with defaults;
`Reconciliation.balanced` remains as an alias for `ok`.

## 4. Test files changed

| Path | Change |
|------|--------|
| `tests/unit/verification/test_regression.py` | Full historical fixture + negative cases. |
| `tests/unit/verification/test_capabilities.py` | Project root, declaration, CWD independence. |
| `tests/unit/verification/test_result.py` | VWL and NOT_APPLICABLE validation, redaction. |
| `tests/unit/verification/test_catalog.py` | G8 required, pytest coverage, rationale. |
| `tests/unit/verification/test_evaluator.py` | Mandatory NOT_APPLICABLE case. |

## 5. Targeted verification

```
python -m pytest tests/unit/verification -q -p no:cacheprovider
78 passed in 1.32s
```

## 6. Command evidence

| Command | Exit | Result |
|---------|------|--------|
| `pytest tests/unit/verification -q -p no:cacheprovider` | 0 | 78 passed |
| `git diff --check` | 0 | clean |
| `python -m ruff --version` | 1 | BLOCKED (not installed) |
| actual evaluator (project-root anchored) | 0 | overall `NOT VERIFIED`; G5 verified; G6–G9 blocked; G1–G4 unverified |

Raw outputs: `appendices/C1…C4`.

## 7. Environment blockers

| Blocker | Evidence |
|---------|----------|
| Ruff not installed | `appendices/C3_ruff_attempt.txt` |
| Streamlit not installed | capability probe |
| Playwright not installed | capability probe (now required for G8) |
| `httpx` not installed | capability probe |

No dependency was installed.

## 8. Security review

- No secrets in serialized results; all string fields redacted.
- Commands are argument vectors; no shell.
- Capability detection is read-only and project-root anchored.
- No production database, auth or domain changes.
- Contradictory evidence is rejected, never normalized.

## 9. Deviations from scope

- The brief was truncated at section 6.3; remediation covered all findings
  F-784-01…09 and the explicit requirements in sections 1–6.
- No new gate identities or commands were introduced.

## 10. Known limitations

- G6–G9 blocked; no UI/browser runtime behaviour verified.
- G1–G4 full runs not executed.
- Git provenance `NOT VERIFIED`.
- Persistent evidence storage remains TASK 7.8.5.

## 11. Final acceptance recommendation

Recommended task status: **VERIFIED WITH LIMITATIONS**. The integrity defects
are corrected and demonstrated by tests. Milestone-level acceptance remains
`NOT VERIFIED` on this environment because G1–G4 lack execution evidence and
G6–G9 are environment-blocked. The final decision belongs to the independent
reviewer.

## 12. Artifacts

- `TASK_7_8_4_R1_ARCHITECTURE.md`
- `appendices/S1…S9` (source), `T1…T6` (tests), `C1…C4` (commands), `B1…B5` (git)
- `TASK_7_8_4_R1_COMPLETE_AUDIT_BUNDLE.md`
- `SHA256_MANIFEST.txt`

Full source/test contents are in the appendices and the consolidated bundle.
See `SHA256_MANIFEST.txt` for hashes and verification result.

## 13. Git before/after

| Item | Before (7.8.4) | After (R1) |
|------|----------------|------------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c…` | `6616788c…` |
| Status lines | 231 | 231 |
| Untracked | 1293 | 1336 |
| Diffstat | 40 files, +7314/−3812 | 40 files, +7314/−3812 |

No commit, push, branch switch, reset, clean, checkout, restore or stash.
Provenance: `NOT VERIFIED`.
````

## PART 3 — Architecture Specification

Source: `TASK_7_8_4_R1_ARCHITECTURE.md`

````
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
````

## PART 4 — Complete Source Code

### Artifact S1 — src/iso_assistant/verification/__init__.py

- Repository-relative path: `src/iso_assistant/verification/__init__.py`
- SHA-256: `2D481AF400E20790A253C9D2CB9522867F97036AB96B2CF4EE9460DA5F4C1420`
- Size: 2437 bytes

```python
"""Unified verification architecture for AI-ISO27001.

Components:

- :mod:`status` — the eight approved evidence statuses and root causes.
- :mod:`commands` — safe, non-shell command representation.
- :mod:`catalog` — the canonical G1–G9 gate registry.
- :mod:`capabilities` — read-only environment capability detection.
- :mod:`result` — the structured gate result contract.
- :mod:`classifier` — the central status-classification policy.
- :mod:`evaluator` — deterministic milestone acceptance evaluation.
- :mod:`regression` — full-regression classification and reconciliation.

The architecture produces structured, serializable results. Persistent
traceability and audit storage are out of scope and belong to TASK 7.8.5.
"""

from __future__ import annotations

from iso_assistant.verification.capabilities import (
    CapabilityCheck,
    CapabilityReport,
    CapabilityState,
    check_capability,
    detect_all,
    detect_gate_capability,
)
from iso_assistant.verification.catalog import (
    DEFAULT_CATALOG,
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
    build_default_catalog,
)
from iso_assistant.verification.classifier import (
    classify,
    classify_capability_only,
    infer_root_cause,
)
from iso_assistant.verification.commands import CommandSpec
from iso_assistant.verification.evaluator import AcceptanceDecision, evaluate
from iso_assistant.verification.regression import (
    ErrorCategory,
    ErrorRecord,
    Reconciliation,
    RegressionSummary,
    SkipKind,
    classify_error,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import GateResult, TestCounts
from iso_assistant.verification.status import EvidenceStatus, RootCause

__all__ = [
    "AcceptanceDecision",
    "CapabilityCheck",
    "CapabilityKind",
    "CapabilityReport",
    "CapabilityRequirement",
    "CapabilityState",
    "CommandSpec",
    "DEFAULT_CATALOG",
    "ErrorCategory",
    "ErrorRecord",
    "EvidenceStatus",
    "GateCatalog",
    "GateDefinition",
    "GateResult",
    "Reconciliation",
    "RegressionSummary",
    "RootCause",
    "SkipKind",
    "TestCounts",
    "build_default_catalog",
    "check_capability",
    "classify",
    "classify_capability_only",
    "classify_error",
    "detect_all",
    "detect_gate_capability",
    "evaluate",
    "infer_root_cause",
    "parse_summary_line",
    "reconcile",
]
```python

### Artifact S2 — src/iso_assistant/verification/status.py

- Repository-relative path: `src/iso_assistant/verification/status.py`
- SHA-256: `2C3077EC734A7FF929613B1CEE575090EBD03FF34241BBBFA6CF696CA1FF603B`
- Size: 2239 bytes

```python
"""Approved evidence status vocabulary and root-cause categories.

The eight status tokens are the Milestone 7.7.6 / 7.8 vocabulary. They are the
only formal evidence statuses; technical execution results (exit codes, pytest
counts, exception classes) are represented separately and never replace them.

Root-cause categories are descriptive and deliberately separate from status.
"""

from __future__ import annotations

from enum import Enum


class EvidenceStatus(str, Enum):
    """The eight approved evidence statuses."""

    VERIFIED = "VERIFIED"
    VERIFIED_WITH_LIMITATIONS = "VERIFIED WITH LIMITATIONS"
    IMPLEMENTED_NOT_FULLY_VERIFIED = "IMPLEMENTED — NOT FULLY VERIFIED"
    PARTIAL = "PARTIAL"
    BLOCKED_BY_ENVIRONMENT = "BLOCKED BY ENVIRONMENT"
    NOT_VERIFIED = "NOT VERIFIED"
    NOT_AVAILABLE = "NOT AVAILABLE"
    NOT_APPLICABLE = "NOT APPLICABLE"

    @classmethod
    def values(cls) -> tuple[str, ...]:
        return tuple(member.value for member in cls)


class RootCause(str, Enum):
    """Descriptive root-cause categories, separate from evidence status."""

    NONE = "NONE"
    MISSING_REQUIRED_DEPENDENCY = "MISSING_REQUIRED_DEPENDENCY"
    MISSING_OPTIONAL_DEPENDENCY = "MISSING_OPTIONAL_DEPENDENCY"
    MISSING_EXECUTABLE = "MISSING_EXECUTABLE"
    MISSING_REPOSITORY_ARTIFACT = "MISSING_REPOSITORY_ARTIFACT"
    NO_EXECUTION_EVIDENCE = "NO_EXECUTION_EVIDENCE"
    PARTIAL_GATE_COVERAGE = "PARTIAL_GATE_COVERAGE"
    ACCEPTED_LIMITATION = "ACCEPTED_LIMITATION"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    TEST_FAILURE = "TEST_FAILURE"
    UNKNOWN = "UNKNOWN"


APPROVED_STATUSES: frozenset[str] = frozenset(EvidenceStatus.values())

# Statuses that never satisfy a mandatory gate.
NON_SATISFYING_STATUSES: frozenset[EvidenceStatus] = frozenset(
    {
        EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED,
        EvidenceStatus.PARTIAL,
        EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
        EvidenceStatus.NOT_VERIFIED,
        EvidenceStatus.NOT_AVAILABLE,
    }
)

# Statuses that satisfy a mandatory gate.
SATISFYING_STATUSES: frozenset[EvidenceStatus] = frozenset(
    {
        EvidenceStatus.VERIFIED,
        EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        EvidenceStatus.NOT_APPLICABLE,
    }
)
```python

### Artifact S3 — src/iso_assistant/verification/commands.py

- Repository-relative path: `src/iso_assistant/verification/commands.py`
- SHA-256: `C3B3CA62DDC798054D9E9CE4EB3717B526CF768608322227332DF37F663547E6`
- Size: 1831 bytes

```python
"""Safe, non-shell command representation for verification gates.

Commands are stored as an argument vector and are never executed through a
shell. This prevents user-controlled command construction and makes redaction
of sensitive arguments deterministic.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable
from dataclasses import dataclass, replace

REDACTED = "***REDACTED***"


@dataclass(frozen=True)
class CommandSpec:
    """An executable invocation represented as an argument vector."""

    argv: tuple[str, ...]
    workdir: str | None = None

    def __post_init__(self) -> None:
        if not self.argv:
            raise ValueError("CommandSpec requires at least one argument")
        if any(not isinstance(part, str) or part == "" for part in self.argv):
            raise ValueError("CommandSpec arguments must be non-empty strings")
        if self.workdir is not None and self.workdir == "":
            raise ValueError("CommandSpec workdir must be non-empty when provided")

    def render(self) -> str:
        """Return a human-readable, shell-quoted rendering (never executed)."""

        rendered = shlex.join(self.argv)
        if self.workdir:
            return f"{rendered} (workdir={self.workdir})"
        return rendered

    def redact(self, secrets: Iterable[str]) -> CommandSpec:
        """Return a copy with sensitive argument values replaced."""

        needles = tuple(secret for secret in secrets if secret)
        if not needles:
            return self
        redacted = tuple(
            REDACTED if any(needle in part for needle in needles) else part
            for part in self.argv
        )
        return replace(self, argv=redacted)

    def contains(self, needle: str) -> bool:
        return any(needle in part for part in self.argv)
```python

### Artifact S4 — src/iso_assistant/verification/catalog.py

- Repository-relative path: `src/iso_assistant/verification/catalog.py`
- SHA-256: `C4CFAF58BBA0DD1674375ADF08C9C91D70822C79C23EDC0A40615386BBD137C4`
- Size: 15081 bytes

```python
"""Canonical registry of the nine verification gates (G1–G9).

The catalog is the single authoritative definition. It is immutable, validates
its own consistency and never executes anything. Availability is decided by the
capability layer, not by this module.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum

from iso_assistant.verification.commands import CommandSpec

GATE_ID_PATTERN = re.compile(r"^G[1-9]$")


class CapabilityKind(str, Enum):
    """Kinds of prerequisite a gate may require."""

    PYTHON_PACKAGE = "PYTHON_PACKAGE"
    EXECUTABLE = "EXECUTABLE"
    REPOSITORY_ARTIFACT = "REPOSITORY_ARTIFACT"


@dataclass(frozen=True)
class CapabilityRequirement:
    """A single prerequisite required to execute a gate."""

    kind: CapabilityKind
    name: str
    required: bool = True
    declared_in: str | None = None
    detail: str = ""
    rationale: str = ""

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("CapabilityRequirement requires a name")
        if self.declared_in is not None and not self.declared_in:
            raise ValueError("declared_in must be non-empty when provided")

    @property
    def key(self) -> tuple[str, str]:
        return (self.kind.value, self.name)


@dataclass(frozen=True)
class GateDefinition:
    """Immutable metadata for one verification gate."""

    gate_id: str
    name: str
    purpose: str
    procedure: str
    command: CommandSpec
    acceptance_criteria: tuple[str, ...]
    required_capabilities: tuple[CapabilityRequirement, ...] = ()
    workdir: str | None = None
    mandatory: bool = True
    environment_sensitive: bool = False
    test_paths: tuple[str, ...] = ()
    expected_evidence: tuple[str, ...] = ()
    known_limitations: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        if not GATE_ID_PATTERN.match(self.gate_id):
            raise ValueError(f"Invalid gate id: {self.gate_id!r}")
        for label, value in (
            ("name", self.name),
            ("purpose", self.purpose),
            ("procedure", self.procedure),
        ):
            if not value.strip():
                raise ValueError(f"Gate {self.gate_id} requires a non-empty {label}")
        if not self.acceptance_criteria:
            raise ValueError(f"Gate {self.gate_id} requires acceptance criteria")
        if not self.command.argv:
            raise ValueError(f"Gate {self.gate_id} requires a command")
        seen: set[tuple[str, str]] = set()
        for requirement in self.required_capabilities:
            if requirement.key in seen:
                raise ValueError(
                    f"Gate {self.gate_id} has duplicate capability {requirement.key}"
                )
            seen.add(requirement.key)

    @property
    def is_environment_sensitive(self) -> bool:
        return self.environment_sensitive


@dataclass(frozen=True)
class GateCatalog:
    """Immutable, deterministically ordered collection of gate definitions."""

    gates: tuple[GateDefinition, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "gates", tuple(self.gates))
        self.validate()

    def validate(self) -> None:
        ids = [gate.gate_id for gate in self.gates]
        if len(ids) != len(set(ids)):
            raise ValueError("Gate catalog contains duplicate gate ids")
        if ids != sorted(ids, key=lambda value: int(value[1:])):
            raise ValueError("Gate catalog is not in deterministic order")
        if set(ids) != {f"G{index}" for index in range(1, 10)}:
            raise ValueError("Gate catalog must contain exactly G1 through G9")

    def get(self, gate_id: str) -> GateDefinition:
        for gate in self.gates:
            if gate.gate_id == gate_id:
                return gate
        raise KeyError(gate_id)

    def ids(self) -> tuple[str, ...]:
        return tuple(gate.gate_id for gate in self.gates)

    def __iter__(self) -> Iterator[GateDefinition]:
        return iter(self.gates)

    def __len__(self) -> int:
        return len(self.gates)


def _package(
    name: str,
    *,
    declared_in: str | None = None,
    required: bool = True,
    rationale: str = "",
) -> CapabilityRequirement:
    return CapabilityRequirement(
        kind=CapabilityKind.PYTHON_PACKAGE,
        name=name,
        required=required,
        declared_in=declared_in,
        rationale=rationale,
    )


def _executable(
    name: str, *, declared_in: str | None = None, rationale: str = ""
) -> CapabilityRequirement:
    return CapabilityRequirement(
        kind=CapabilityKind.EXECUTABLE,
        name=name,
        declared_in=declared_in,
        rationale=rationale,
    )


def _artifact(name: str, *, rationale: str = "") -> CapabilityRequirement:
    return CapabilityRequirement(
        kind=CapabilityKind.REPOSITORY_ARTIFACT,
        name=name,
        rationale=rationale,
    )


def build_default_catalog() -> GateCatalog:
    """Build the canonical G1–G9 catalog.

    Gate identities and commands follow MILESTONE_7_8_VERIFICATION_STRATEGY.md
    section 2. Commands are argument vectors and are never run through a shell.
    """

    gates = (
        GateDefinition(
            gate_id="G1",
            name="Unit tests",
            purpose="Verify unit-level behaviour of application modules.",
            procedure="python -m pytest tests/unit",
            command=CommandSpec(("python", "-m", "pytest", "tests/unit")),
            acceptance_criteria=("All collected unit tests pass; no failures or errors.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/unit.",
                ),
                _artifact(
                    "tests/unit",
                    rationale="The gate executes the unit test tree at this path.",
                ),
            ),
            test_paths=("tests/unit",),
            expected_evidence=("pytest summary line", "exit code"),
        ),
        GateDefinition(
            gate_id="G2",
            name="Integration tests",
            purpose="Verify component interaction against temporary SQLite databases.",
            procedure="python -m pytest tests/integration",
            command=CommandSpec(("python", "-m", "pytest", "tests/integration")),
            acceptance_criteria=("All collected integration tests pass; no failures or errors.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/integration.",
                ),
                _artifact(
                    "tests/integration",
                    rationale="The gate executes the integration test tree at this path.",
                ),
            ),
            test_paths=("tests/integration",),
            expected_evidence=("pytest summary line", "exit code"),
            known_limitations=("Subject to optional UI dependencies being installed.",),
        ),
        GateDefinition(
            gate_id="G3",
            name="Migration tests",
            purpose="Verify schema migrations are additive and idempotent.",
            procedure="python -m pytest tests/unit/test_migrations.py",
            command=CommandSpec(("python", "-m", "pytest", "tests/unit/test_migrations.py")),
            acceptance_criteria=("All migration tests pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/unit/test_migrations.py.",
                ),
                _artifact(
                    "tests/unit/test_migrations.py",
                    rationale="The gate executes this migration test module.",
                ),
            ),
            test_paths=("tests/unit/test_migrations.py",),
            expected_evidence=("pytest summary line", "exit code"),
        ),
        GateDefinition(
            gate_id="G4",
            name="Concurrency / project integrity",
            purpose="Verify project uniqueness and integrity under concurrent access.",
            procedure="python -m pytest tests/integration/services/test_project_integrity.py",
            command=CommandSpec(
                ("python", "-m", "pytest", "tests/integration/services/test_project_integrity.py")
            ),
            acceptance_criteria=("All project integrity tests pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest.",
                ),
                _package(
                    "sqlalchemy",
                    declared_in="pyproject.toml",
                    rationale="The integrity tests use SQLAlchemy sessions and engines.",
                ),
                _artifact(
                    "tests/integration/services/test_project_integrity.py",
                    rationale="The gate executes this project integrity test module.",
                ),
            ),
            test_paths=("tests/integration/services/test_project_integrity.py",),
            expected_evidence=("pytest summary line", "exit code"),
        ),
        GateDefinition(
            gate_id="G5",
            name="Whitespace / patch integrity",
            purpose="Detect whitespace errors and conflict markers in the working tree.",
            procedure="git diff --check",
            command=CommandSpec(("git", "diff", "--check")),
            acceptance_criteria=("No whitespace errors are reported.",),
            required_capabilities=(
                _executable("git", rationale="The gate command is git diff --check."),
            ),
            expected_evidence=("git output", "exit code"),
        ),
        GateDefinition(
            gate_id="G6",
            name="Lint",
            purpose="Static analysis with Ruff.",
            procedure="ruff check .",
            command=CommandSpec(("ruff", "check", ".")),
            acceptance_criteria=("Ruff reports no violations.",),
            required_capabilities=(
                _executable(
                    "ruff",
                    declared_in="pyproject.toml",
                    rationale="The gate command is ruff check .",
                ),
            ),
            environment_sensitive=True,
            expected_evidence=("ruff output", "exit code"),
            known_limitations=("Ruff is a declared development dependency, not a runtime one.",),
        ),
        GateDefinition(
            gate_id="G7",
            name="UI AppTest",
            purpose="Exercise Streamlit pages through the AppTest harness.",
            procedure="python -m pytest tests/integration/ui",
            command=CommandSpec(("python", "-m", "pytest", "tests/integration/ui")),
            acceptance_criteria=("All AppTest cases execute and pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/integration/ui.",
                ),
                _package(
                    "streamlit",
                    declared_in="pyproject.toml",
                    rationale="AppTest requires the Streamlit runtime and its testing harness.",
                ),
                _artifact(
                    "tests/integration/ui",
                    rationale="The gate executes the UI test tree at this path.",
                ),
            ),
            environment_sensitive=True,
            test_paths=("tests/integration/ui",),
            expected_evidence=("pytest summary line", "exit code"),
            known_limitations=("Module-level skips are not evidence of runtime success.",),
        ),
        GateDefinition(
            gate_id="G8",
            name="Browser E2E",
            purpose="Run Playwright-based browser journeys.",
            procedure="python -m pytest tests/integration/browser",
            command=CommandSpec(("python", "-m", "pytest", "tests/integration/browser")),
            acceptance_criteria=("All browser journeys execute and pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest tests/integration/browser.",
                ),
                _package(
                    "playwright",
                    rationale=(
                        "Mandatory browser E2E gate: Playwright drives the browser journeys. "
                        "Absence blocks the gate and must never make it satisfiable."
                    ),
                ),
                _package(
                    "streamlit",
                    declared_in="pyproject.toml",
                    rationale="The browser journeys start the Streamlit application under test.",
                ),
                _artifact(
                    "tests/integration/browser",
                    rationale="The gate executes the browser test tree at this path.",
                ),
            ),
            environment_sensitive=True,
            test_paths=("tests/integration/browser",),
            expected_evidence=("pytest summary line", "exit code"),
            known_limitations=("Playwright is not declared in pyproject.toml.",),
        ),
        GateDefinition(
            gate_id="G9",
            name="HTTP-related verification",
            purpose="Verify HTTP client behaviour used by AI providers.",
            procedure="python -m pytest tests/unit/llm tests/unit/test_ollama_provider.py",
            command=CommandSpec(
                ("python", "-m", "pytest", "tests/unit/llm", "tests/unit/test_ollama_provider.py")
            ),
            acceptance_criteria=("All HTTP-related tests pass.",),
            required_capabilities=(
                _package(
                    "pytest",
                    declared_in="pyproject.toml",
                    rationale="The gate command is python -m pytest.",
                ),
                _package(
                    "httpx",
                    declared_in="pyproject.toml",
                    rationale="The Ollama adapter and provider tests import httpx at module load.",
                ),
            ),
            environment_sensitive=True,
            test_paths=("tests/unit/llm", "tests/unit/test_ollama_provider.py"),
            expected_evidence=("pytest summary line", "exit code"),
        ),
    )
    return GateCatalog(gates=gates)


DEFAULT_CATALOG = build_default_catalog()
```python

### Artifact S5 — src/iso_assistant/verification/capabilities.py

- Repository-relative path: `src/iso_assistant/verification/capabilities.py`
- SHA-256: `8BF2C738E220A2B74A1BB85C8375AEAE9D5B58A466D9569FACCDB6DC977F458C`
- Size: 7886 bytes

```python
"""Environment capability detection for verification gates.

Detection is strictly read-only: it inspects import specs, executable lookup and
file existence. It never installs packages, downloads browsers or mutates the
environment. Package declaration is never treated as package installation, and
a non-empty ``declared_in`` string is never treated as proof of declaration.

Filesystem checks are anchored to an explicit ``project_root``. When no root is
supplied, artifact checks return ``UNKNOWN`` instead of falling back to the
process current working directory.
"""

from __future__ import annotations

import importlib.util
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from iso_assistant.verification.catalog import (
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
    DEFAULT_CATALOG,
)


class CapabilityState(str, Enum):
    """Outcome of a single capability probe."""

    INSTALLED = "INSTALLED"
    DECLARED_NOT_INSTALLED = "DECLARED_NOT_INSTALLED"
    PACKAGE_NOT_DECLARED = "PACKAGE_NOT_DECLARED"
    EXECUTABLE_PRESENT = "EXECUTABLE_PRESENT"
    EXECUTABLE_MISSING = "EXECUTABLE_MISSING"
    ARTIFACT_PRESENT = "ARTIFACT_PRESENT"
    ARTIFACT_ABSENT = "ARTIFACT_ABSENT"
    UNKNOWN = "UNKNOWN"


SATISFIED_STATES: frozenset[CapabilityState] = frozenset(
    {
        CapabilityState.INSTALLED,
        CapabilityState.EXECUTABLE_PRESENT,
        CapabilityState.ARTIFACT_PRESENT,
    }
)


@dataclass(frozen=True)
class CapabilityCheck:
    """Result of probing one requirement.

    ``declaration_verified`` is ``True`` when the declaration source was read
    and mentions the requirement, ``False`` when it was read and does not, and
    ``None`` when declaration could not be verified.
    """

    requirement: CapabilityRequirement
    state: CapabilityState
    detail: str = ""
    declaration_verified: bool | None = None

    @property
    def satisfied(self) -> bool:
        return self.state in SATISFIED_STATES

    @property
    def blocking(self) -> bool:
        return self.requirement.required and not self.satisfied


@dataclass(frozen=True)
class CapabilityReport:
    """Capability assessment for one gate."""

    gate_id: str
    checks: tuple[CapabilityCheck, ...]

    @property
    def all_satisfied(self) -> bool:
        return all(check.satisfied for check in self.checks if check.requirement.required)

    @property
    def blocking_checks(self) -> tuple[CapabilityCheck, ...]:
        return tuple(check for check in self.checks if check.blocking)

    @property
    def is_blocked(self) -> bool:
        return bool(self.blocking_checks)


def _declaration_mentions(
    project_root: Path | None, declared_in: str | None, name: str
) -> bool | None:
    """Return whether the declaration source mentions ``name``.

    Returns ``None`` when declaration cannot be verified (no root, missing or
    unreadable file). A non-empty ``declared_in`` alone is never proof.
    """

    if not declared_in or project_root is None:
        return None
    candidate = project_root / declared_in
    try:
        if not candidate.is_file():
            return None
        text = candidate.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return name in text


def check_capability(
    requirement: CapabilityRequirement,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> CapabilityCheck:
    """Probe one requirement without modifying the environment."""

    find_spec = finder or importlib.util.find_spec
    which_path = which or shutil.which
    path_exists = exists or (lambda value: Path(value).exists())

    if requirement.kind is CapabilityKind.PYTHON_PACKAGE:
        try:
            spec = find_spec(requirement.name)
        except (ImportError, ValueError):
            spec = None
        if spec is not None:
            return CapabilityCheck(requirement, CapabilityState.INSTALLED, "import spec found")
        verified = _declaration_mentions(project_root, requirement.declared_in, requirement.name)
        if requirement.declared_in:
            detail = f"declared in {requirement.declared_in} but not importable"
            if verified is False:
                detail += "; declaration source does not mention the package"
            elif verified is None:
                detail += "; declaration not independently verified"
            return CapabilityCheck(
                requirement,
                CapabilityState.DECLARED_NOT_INSTALLED,
                detail,
                declaration_verified=verified,
            )
        return CapabilityCheck(
            requirement,
            CapabilityState.PACKAGE_NOT_DECLARED,
            "not importable and not declared",
            declaration_verified=False,
        )

    if requirement.kind is CapabilityKind.EXECUTABLE:
        if which_path(requirement.name):
            return CapabilityCheck(
                requirement, CapabilityState.EXECUTABLE_PRESENT, "found on PATH"
            )
        return CapabilityCheck(
            requirement, CapabilityState.EXECUTABLE_MISSING, "not found on PATH"
        )

    if requirement.kind is CapabilityKind.REPOSITORY_ARTIFACT:
        if project_root is None:
            return CapabilityCheck(
                requirement,
                CapabilityState.UNKNOWN,
                "project root not provided; refusing current-working-directory fallback",
            )
        candidate = project_root / requirement.name
        try:
            if path_exists(str(candidate)):
                return CapabilityCheck(
                    requirement, CapabilityState.ARTIFACT_PRESENT, "path exists"
                )
            return CapabilityCheck(
                requirement, CapabilityState.ARTIFACT_ABSENT, "path does not exist"
            )
        except OSError as exc:
            return CapabilityCheck(
                requirement,
                CapabilityState.UNKNOWN,
                f"path could not be inspected: {type(exc).__name__}",
            )

    return CapabilityCheck(requirement, CapabilityState.UNKNOWN, "unsupported kind")


def detect_gate_capability(
    gate: GateDefinition,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> CapabilityReport:
    checks = tuple(
        check_capability(
            requirement,
            project_root=project_root,
            finder=finder,
            which=which,
            exists=exists,
        )
        for requirement in gate.required_capabilities
    )
    return CapabilityReport(gate_id=gate.gate_id, checks=checks)


def detect_all(
    catalog: GateCatalog = DEFAULT_CATALOG,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> tuple[CapabilityReport, ...]:
    return tuple(
        detect_gate_capability(
            gate,
            project_root=project_root,
            finder=finder,
            which=which,
            exists=exists,
        )
        for gate in catalog
    )


def blocking_summary(reports: Iterable[CapabilityReport]) -> tuple[str, ...]:
    """Return human-readable blocking reasons across reports."""

    reasons: list[str] = []
    for report in reports:
        for check in report.blocking_checks:
            reasons.append(
                f"{report.gate_id}: {check.requirement.name} -> {check.state.value}"
            )
    return tuple(reasons)
```python

### Artifact S6 — src/iso_assistant/verification/result.py

- Repository-relative path: `src/iso_assistant/verification/result.py`
- SHA-256: `8CB3631BCBA4D43D2D2319D40B45258C680D0163C9A7E2F9E3203694EAEAFB5A`
- Size: 7267 bytes

```python
"""Structured gate result contract.

A result separates the approved evidence status from the technical execution
outcome. Capability checks and exit codes never promote a result to VERIFIED.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from iso_assistant.verification.capabilities import CapabilityReport
from iso_assistant.verification.commands import REDACTED, CommandSpec
from iso_assistant.verification.status import EvidenceStatus, RootCause

OUTCOME_EXECUTED = "EXECUTED"
OUTCOME_NOT_EXECUTED = "NOT_EXECUTED"
OUTCOME_CAPABILITY_CHECK_ONLY = "CAPABILITY_CHECK_ONLY"

_EXECUTED_OUTCOMES = frozenset({OUTCOME_EXECUTED})


@dataclass(frozen=True)
class TestCounts:
    """Technical pytest-style counts, never an evidence status."""

    __test__ = False

    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    deselected: int = 0
    collected: int = 0

    def __post_init__(self) -> None:
        for name in ("passed", "failed", "skipped", "errors", "deselected", "collected"):
            value = getattr(self, name)
            if value < 0:
                raise ValueError(f"TestCounts.{name} must be non-negative")

    @property
    def outcomes(self) -> int:
        return self.passed + self.failed + self.skipped

    def to_dict(self) -> dict[str, int]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "errors": self.errors,
            "deselected": self.deselected,
            "collected": self.collected,
            "outcomes": self.outcomes,
        }


def redact_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    """Replace sensitive substrings in a human-readable string."""

    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, REDACTED)
    return redacted


@dataclass(frozen=True)
class GateResult:
    """Immutable result for one gate execution or assessment."""

    gate_id: str
    status: EvidenceStatus
    technical_outcome: str
    root_cause: RootCause
    explanation: str
    command: CommandSpec | None = None
    workdir: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    duration_seconds: float | None = None
    exit_code: int | None = None
    counts: TestCounts | None = None
    capability: CapabilityReport | None = None
    evidence_refs: tuple[str, ...] = field(default=())
    limitations: tuple[str, ...] = field(default=())
    secrets: tuple[str, ...] = field(default=(), compare=False, repr=False)

    def __post_init__(self) -> None:
        if not self.gate_id:
            raise ValueError("GateResult requires a gate_id")
        if not isinstance(self.status, EvidenceStatus):
            raise ValueError("GateResult status must be an EvidenceStatus")
        if not isinstance(self.root_cause, RootCause):
            raise ValueError("GateResult root_cause must be a RootCause")
        if self.technical_outcome not in {
            OUTCOME_EXECUTED,
            OUTCOME_NOT_EXECUTED,
            OUTCOME_CAPABILITY_CHECK_ONLY,
        }:
            raise ValueError(f"Unsupported technical outcome: {self.technical_outcome}")
        if self.status is EvidenceStatus.VERIFIED:
            if not self.evidence_refs:
                raise ValueError("VERIFIED requires evidence references")
            if self.technical_outcome not in _EXECUTED_OUTCOMES:
                raise ValueError("VERIFIED requires an executed technical outcome")
            if self.exit_code != 0:
                raise ValueError("VERIFIED requires exit code 0")
        if self.status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
            if self.technical_outcome not in _EXECUTED_OUTCOMES:
                raise ValueError(
                    "VERIFIED WITH LIMITATIONS requires an executed technical outcome"
                )
            if self.exit_code != 0:
                raise ValueError("VERIFIED WITH LIMITATIONS requires exit code 0")
            if not self.evidence_refs:
                raise ValueError("VERIFIED WITH LIMITATIONS requires evidence references")
            if not self.limitations:
                raise ValueError(
                    "VERIFIED WITH LIMITATIONS requires at least one concrete limitation"
                )
        if self.status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT and self.root_cause is RootCause.NONE:
            raise ValueError("BLOCKED BY ENVIRONMENT requires a root cause")
        if self.status is EvidenceStatus.NOT_APPLICABLE:
            if self.technical_outcome in _EXECUTED_OUTCOMES:
                raise ValueError("NOT APPLICABLE cannot be an executed outcome")
            if self.root_cause is not RootCause.OUT_OF_SCOPE:
                raise ValueError("NOT APPLICABLE requires root cause OUT_OF_SCOPE")
        if self.status is EvidenceStatus.NOT_VERIFIED and self.technical_outcome in _EXECUTED_OUTCOMES:
            if self.root_cause is RootCause.NONE:
                raise ValueError("Executed but NOT VERIFIED requires a root cause")

    @property
    def executed(self) -> bool:
        return self.technical_outcome in _EXECUTED_OUTCOMES

    def to_dict(self) -> dict[str, Any]:
        """Deterministic, redacted serialization suitable for tests and reports."""

        payload: dict[str, Any] = {
            "gate_id": self.gate_id,
            "status": self.status.value,
            "technical_outcome": self.technical_outcome,
            "root_cause": self.root_cause.value,
            "explanation": redact_text(self.explanation, self.secrets),
            "command": self.command.redact(self.secrets).render() if self.command else None,
            "workdir": redact_text(self.workdir, self.secrets) if self.workdir else None,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": self.duration_seconds,
            "exit_code": self.exit_code,
            "counts": self.counts.to_dict() if self.counts else None,
            "capability": (
                {
                    "gate_id": self.capability.gate_id,
                    "is_blocked": self.capability.is_blocked,
                    "checks": [
                        {
                            "kind": check.requirement.kind.value,
                            "name": check.requirement.name,
                            "state": check.state.value,
                            "required": check.requirement.required,
                            "detail": redact_text(
                                check.detail, self.secrets
                            ),
                            "declaration_verified": check.declaration_verified,
                        }
                        for check in self.capability.checks
                    ],
                }
                if self.capability
                else None
            ),
            "evidence_refs": [redact_text(ref, self.secrets) for ref in self.evidence_refs],
            "limitations": [
                redact_text(item, self.secrets) for item in self.limitations
            ],
        }
        return payload
```python

### Artifact S7 — src/iso_assistant/verification/classifier.py

- Repository-relative path: `src/iso_assistant/verification/classifier.py`
- SHA-256: `E6B6395C5012EF0C1DA4095303BD0D481E1DBBB4B11FBC713CEBCB1CF19E1B94`
- Size: 3458 bytes

```python
"""Central, deterministic status-classification policy.

The classifier is the only place that maps technical facts to the approved
evidence vocabulary. It can never turn a missing dependency, a skipped
execution, a collection error or missing evidence into VERIFIED.
"""

from __future__ import annotations

from iso_assistant.verification.capabilities import CapabilityReport
from iso_assistant.verification.status import EvidenceStatus, RootCause


def classify(
    *,
    executed: bool,
    exit_code: int | None,
    acceptance_met: bool,
    has_evidence: bool,
    capability_blocked: bool = False,
    partial: bool = False,
    out_of_scope: bool = False,
    evidence_available: bool = True,
    limitations: bool = False,
) -> EvidenceStatus:
    """Return the approved status for a gate.

    ``executed`` means a real execution procedure ran. ``acceptance_met`` means
    the gate's acceptance criteria were satisfied. ``has_evidence`` means
    recorded output supports the claim.
    """

    if out_of_scope:
        return EvidenceStatus.NOT_APPLICABLE

    if not executed:
        if capability_blocked:
            return EvidenceStatus.BLOCKED_BY_ENVIRONMENT
        if not evidence_available:
            return EvidenceStatus.NOT_AVAILABLE
        return EvidenceStatus.NOT_VERIFIED

    if not acceptance_met:
        if partial:
            return EvidenceStatus.PARTIAL
        return EvidenceStatus.NOT_VERIFIED

    if not has_evidence:
        return EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED

    if exit_code != 0:
        return EvidenceStatus.NOT_VERIFIED

    if limitations or partial:
        return EvidenceStatus.VERIFIED_WITH_LIMITATIONS

    return EvidenceStatus.VERIFIED


def classify_capability_only(report: CapabilityReport) -> EvidenceStatus:
    """Classify a capability assessment without any execution evidence."""

    if report.is_blocked:
        return EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    return EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED


def infer_root_cause(
    *,
    status: EvidenceStatus,
    capability_blocked: bool = False,
    missing_artifact: bool = False,
    missing_executable: bool = False,
    executed: bool = False,
    acceptance_met: bool = True,
    has_evidence: bool = True,
) -> RootCause:
    """Infer a descriptive root cause consistent with the status."""

    if status is EvidenceStatus.NOT_APPLICABLE:
        return RootCause.OUT_OF_SCOPE
    if status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
        if missing_artifact:
            return RootCause.MISSING_REPOSITORY_ARTIFACT
        if missing_executable:
            return RootCause.MISSING_EXECUTABLE
        return RootCause.MISSING_REQUIRED_DEPENDENCY
    if status is EvidenceStatus.NOT_AVAILABLE:
        return RootCause.NO_EXECUTION_EVIDENCE
    if status is EvidenceStatus.NOT_VERIFIED:
        if not executed:
            return RootCause.NO_EXECUTION_EVIDENCE
        return RootCause.TEST_FAILURE
    if status is EvidenceStatus.PARTIAL:
        return RootCause.PARTIAL_GATE_COVERAGE
    if status is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED:
        return RootCause.NO_EXECUTION_EVIDENCE
    if status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
        return RootCause.ACCEPTED_LIMITATION
    if capability_blocked:
        return RootCause.MISSING_REQUIRED_DEPENDENCY
    if not acceptance_met or not has_evidence:
        return RootCause.UNKNOWN
    return RootCause.NONE
```python

### Artifact S8 — src/iso_assistant/verification/evaluator.py

- Repository-relative path: `src/iso_assistant/verification/evaluator.py`
- SHA-256: `23498703E9CED28981B3CE3C99A9BF31D1134B3B277334A63D9771A434E3B6DC`
- Size: 5545 bytes

```python
"""Deterministic milestone acceptance evaluation.

The evaluator reports an overall status without hiding individual gate
statuses. It never invents a numeric score and never treats an unexecuted
mandatory gate as passed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from iso_assistant.verification.catalog import DEFAULT_CATALOG, GateCatalog
from iso_assistant.verification.result import GateResult
from iso_assistant.verification.status import (
    EvidenceStatus,
    NON_SATISFYING_STATUSES,
    SATISFYING_STATUSES,
)


@dataclass(frozen=True)
class AcceptanceDecision:
    """Overall decision plus the per-status gate breakdown."""

    overall: EvidenceStatus
    verified: tuple[str, ...]
    verified_with_limitations: tuple[str, ...]
    blocked: tuple[str, ...]
    unverified: tuple[str, ...]
    partial: tuple[str, ...]
    not_applicable: tuple[str, ...]
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "overall": self.overall.value,
            "verified": list(self.verified),
            "verified_with_limitations": list(self.verified_with_limitations),
            "blocked": list(self.blocked),
            "unverified": list(self.unverified),
            "partial": list(self.partial),
            "not_applicable": list(self.not_applicable),
            "reasons": list(self.reasons),
        }


def evaluate(
    results: Iterable[GateResult],
    catalog: GateCatalog = DEFAULT_CATALOG,
) -> AcceptanceDecision:
    """Evaluate a set of gate results against the catalog."""

    by_id: dict[str, GateResult] = {}
    for result in results:
        if result.gate_id in by_id:
            raise ValueError(f"Duplicate gate result: {result.gate_id}")
        if result.gate_id not in set(catalog.ids()):
            raise ValueError(f"Unknown gate id: {result.gate_id}")
        by_id[result.gate_id] = result

    verified: list[str] = []
    verified_with_limitations: list[str] = []
    blocked: list[str] = []
    unverified: list[str] = []
    partial: list[str] = []
    not_applicable: list[str] = []
    reasons: list[str] = []

    for gate in catalog:
        result = by_id.get(gate.gate_id)
        if result is None:
            if gate.mandatory:
                unverified.append(gate.gate_id)
                reasons.append(f"{gate.gate_id}: no execution evidence (mandatory)")
            else:
                not_applicable.append(gate.gate_id)
                reasons.append(f"{gate.gate_id}: no result (optional)")
            continue

        status = result.status
        if status is EvidenceStatus.VERIFIED:
            verified.append(gate.gate_id)
        elif status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
            verified_with_limitations.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: verified with limitations")
        elif status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
            blocked.append(gate.gate_id)
            reasons.append(
                f"{gate.gate_id}: blocked by environment ({result.root_cause.value})"
            )
        elif status is EvidenceStatus.PARTIAL:
            partial.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: partial coverage")
        elif status is EvidenceStatus.NOT_APPLICABLE:
            not_applicable.append(gate.gate_id)
        else:
            unverified.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: {status.value}")

    mandatory_ids = [gate.gate_id for gate in catalog if gate.mandatory]
    mandatory_unverified = [gid for gid in unverified if gid in mandatory_ids]
    mandatory_partial = [gid for gid in partial if gid in mandatory_ids]
    mandatory_blocked = [gid for gid in blocked if gid in mandatory_ids]
    mandatory_not_applicable = [gid for gid in not_applicable if gid in mandatory_ids]

    if mandatory_unverified or mandatory_partial or mandatory_not_applicable:
        overall = EvidenceStatus.NOT_VERIFIED
        reasons.append("overall: mandatory gate(s) not verified")
    elif mandatory_blocked:
        overall = EvidenceStatus.BLOCKED_BY_ENVIRONMENT
        reasons.append("overall: mandatory gate(s) blocked by environment")
    elif verified_with_limitations or blocked:
        overall = EvidenceStatus.VERIFIED_WITH_LIMITATIONS
        reasons.append("overall: all mandatory gates satisfied with limitations")
    else:
        overall = EvidenceStatus.VERIFIED
        reasons.append("overall: all mandatory gates verified")

    # Defensive invariant: a satisfying status is never produced while a
    # mandatory gate is in a non-satisfying state.
    if overall in SATISFYING_STATUSES and overall is not EvidenceStatus.NOT_APPLICABLE:
        if mandatory_unverified or mandatory_partial:
            raise AssertionError("evaluator produced a satisfying status incorrectly")
    if overall is EvidenceStatus.VERIFIED and mandatory_blocked:
        raise AssertionError("evaluator hid a blocked mandatory gate")
    if mandatory_unverified and overall is EvidenceStatus.VERIFIED:
        raise AssertionError("evaluator hid an unverified mandatory gate")

    return AcceptanceDecision(
        overall=overall,
        verified=tuple(verified),
        verified_with_limitations=tuple(verified_with_limitations),
        blocked=tuple(blocked),
        unverified=tuple(unverified),
        partial=tuple(partial),
        not_applicable=tuple(not_applicable),
        reasons=tuple(reasons),
    )
```python

### Artifact S9 — src/iso_assistant/verification/regression.py

- Repository-relative path: `src/iso_assistant/verification/regression.py`
- SHA-256: `446078A135DEF0238AF9200D65C9E297744D33B43642DC177323388D5A69D7E8`
- Size: 8845 bytes

```python
"""Full-regression result classification and count reconciliation.

Count semantics (all fields are technical counts, never evidence statuses):

- ``passed``: collected test items that passed.
- ``failed``: collected test items that failed.
- ``skipped``: collected test items skipped in-test, plus module-level skipped
  modules (each module-level skip contributes exactly one skipped outcome).
- ``errors``: collection errors plus setup/runtime errors.
- ``deselected``: collected items removed by selection options.
- ``collected``: collected test items. A collection error is not a collected
  item; a setup error is associated with a collected item.

Required invariants, enforced by :meth:`RegressionSummary.validate` and
:func:`reconcile`::

    counts.errors   == len(collection_errors) + len(setup_errors)
    counts.skipped  == len(module_level_skips) + len(in_test_skips)
    counts.collected == counts.passed + counts.failed
                        + len(in_test_skips) + len(setup_errors)

Contradictory or incomplete input is never repaired. It produces an explicit
failed reconciliation with diagnostic details.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from iso_assistant.verification.result import TestCounts

_SUMMARY_PATTERNS = {
    "passed": re.compile(r"(\d+) passed"),
    "failed": re.compile(r"(\d+) failed"),
    "skipped": re.compile(r"(\d+) skipped"),
    "errors": re.compile(r"(\d+) errors?"),
    "deselected": re.compile(r"(\d+) deselected"),
}


class ErrorCategory(str, Enum):
    """Category of a pytest error entry."""

    COLLECTION_ERROR = "COLLECTION_ERROR"
    SETUP_ERROR = "SETUP_ERROR"


class SkipKind(str, Enum):
    """Kind of skip."""

    MODULE_LEVEL = "MODULE_LEVEL"
    IN_TEST = "IN_TEST"


@dataclass(frozen=True)
class ErrorRecord:
    """One error entry with its category and cause.

    Construction is permissive so that callers can build an inconsistent
    summary and have :func:`reconcile` reject it with diagnostics.
    """

    node_id: str
    category: ErrorCategory | str | None
    cause: str

    def to_dict(self) -> dict[str, str]:
        category = self.category.value if isinstance(self.category, ErrorCategory) else str(self.category)
        return {"node_id": self.node_id, "category": category, "cause": self.cause}


@dataclass(frozen=True)
class RegressionSummary:
    """Technical regression counts plus classified errors and skips."""

    counts: TestCounts
    errors: tuple[ErrorRecord, ...] = ()
    module_level_skips: tuple[str, ...] = ()
    in_test_skips: tuple[str, ...] = ()

    @property
    def collection_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(e for e in self.errors if e.category is ErrorCategory.COLLECTION_ERROR)

    @property
    def setup_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(e for e in self.errors if e.category is ErrorCategory.SETUP_ERROR)

    def validate(self) -> tuple[str, ...]:
        """Return diagnostics for every violated invariant (empty when valid)."""

        diagnostics: list[str] = []
        counts = self.counts

        if counts.errors != len(self.errors):
            diagnostics.append(
                f"error_count_mismatch: declared={counts.errors} records={len(self.errors)}"
            )
        if counts.skipped != len(self.module_level_skips) + len(self.in_test_skips):
            diagnostics.append(
                "skip_count_mismatch: "
                f"declared={counts.skipped} "
                f"module={len(self.module_level_skips)} "
                f"in_test={len(self.in_test_skips)}"
            )

        setup = len(self.setup_errors)
        in_test = len(self.in_test_skips)
        expected_collected = counts.passed + counts.failed + in_test + setup
        if counts.collected != expected_collected:
            diagnostics.append(
                "collected_count_mismatch: "
                f"declared={counts.collected} expected={expected_collected}"
            )

        seen_errors: set[str] = set()
        for error in self.errors:
            if not error.node_id:
                diagnostics.append("invalid_error: empty node_id")
            if error.category not in set(ErrorCategory):
                diagnostics.append(
                    f"invalid_category: {error.node_id!r} -> {error.category!r}"
                )
            if error.node_id in seen_errors:
                diagnostics.append(f"duplicate_error_id: {error.node_id}")
            seen_errors.add(error.node_id)

        seen_skips: set[str] = set()
        for skip in (*self.module_level_skips, *self.in_test_skips):
            if not skip:
                diagnostics.append("invalid_skip: empty identifier")
            if skip in seen_skips:
                diagnostics.append(f"duplicate_skip_id: {skip}")
            seen_skips.add(skip)

        if counts.errors == 0 and self.errors:
            diagnostics.append("unexpected_error_records: declared zero errors")
        if counts.skipped == 0 and (self.module_level_skips or self.in_test_skips):
            diagnostics.append("unexpected_skip_records: declared zero skips")

        return tuple(diagnostics)

    def to_dict(self) -> dict[str, object]:
        return {
            "counts": self.counts.to_dict(),
            "collection_errors": len(self.collection_errors),
            "setup_errors": len(self.setup_errors),
            "module_level_skips": len(self.module_level_skips),
            "in_test_skips": len(self.in_test_skips),
            "errors": [error.to_dict() for error in self.errors],
            "diagnostics": list(self.validate()),
        }


@dataclass(frozen=True)
class Reconciliation:
    """Arithmetic reconciliation of collected items and outcomes."""

    collected: int
    outcomes: int
    module_level_skips: int
    setup_errors: int
    collection_errors: int
    accounted: int
    difference: int
    expected_difference: int
    diagnostics: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return (
            not self.diagnostics
            and self.accounted == self.collected
            and self.difference == self.expected_difference
        )

    @property
    def balanced(self) -> bool:
        """Backward-compatible alias for :attr:`ok`."""

        return self.ok

    def to_dict(self) -> dict[str, object]:
        return {
            "collected": self.collected,
            "outcomes": self.outcomes,
            "module_level_skips": self.module_level_skips,
            "setup_errors": self.setup_errors,
            "collection_errors": self.collection_errors,
            "accounted": self.accounted,
            "difference": self.difference,
            "expected_difference": self.expected_difference,
            "diagnostics": list(self.diagnostics),
            "ok": self.ok,
        }


def parse_summary_line(line: str) -> TestCounts | None:
    """Parse a pytest summary line into technical counts."""

    if not any(token in line for token in ("passed", "failed", "error", "skipped")):
        return None
    counts = {}
    for field, pattern in _SUMMARY_PATTERNS.items():
        match = pattern.search(line)
        counts[field] = int(match.group(1)) if match else 0
    if not any(counts.values()):
        return None
    return TestCounts(**counts)


def classify_error(
    node_id: str,
    cause: str,
    *,
    category: ErrorCategory | str | None = ErrorCategory.COLLECTION_ERROR,
) -> ErrorRecord:
    return ErrorRecord(node_id=node_id, category=category, cause=cause)


def reconcile(summary: RegressionSummary, *, collected: int | None = None) -> Reconciliation:
    """Reconcile collected items against outcomes, skips and setup errors.

    Never repairs contradictory input; returns diagnostics instead.
    """

    counts = summary.counts
    diagnostics = list(summary.validate())

    declared_collected = counts.collected if collected is None else collected
    if collected is not None and collected != counts.collected:
        diagnostics.append(
            f"collected_argument_mismatch: argument={collected} counts={counts.collected}"
        )

    in_test = len(summary.in_test_skips)
    setup = len(summary.setup_errors)
    module = len(summary.module_level_skips)
    accounted = counts.passed + counts.failed + in_test + setup
    difference = declared_collected - counts.outcomes
    expected = setup - module

    return Reconciliation(
        collected=declared_collected,
        outcomes=counts.outcomes,
        module_level_skips=module,
        setup_errors=setup,
        collection_errors=len(summary.collection_errors),
        accounted=accounted,
        difference=difference,
        expected_difference=expected,
        diagnostics=tuple(diagnostics),
    )
```python

## PART 5 — Complete Test Code

### Artifact T1 — tests/unit/verification/test_catalog.py

- Repository-relative path: `tests/unit/verification/test_catalog.py`
- SHA-256: `B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4`
- Size: 3267 bytes

```python
"""Tests for the canonical gate catalog (TASK 7.8.4)."""

from __future__ import annotations

import dataclasses

import pytest

from iso_assistant.verification.catalog import (
    DEFAULT_CATALOG,
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
    build_default_catalog,
)
from iso_assistant.verification.commands import CommandSpec


def test_all_nine_gate_ids_present() -> None:
    assert DEFAULT_CATALOG.ids() == tuple(f"G{index}" for index in range(1, 10))


def test_ids_are_unique_and_deterministic() -> None:
    ids = DEFAULT_CATALOG.ids()
    assert len(ids) == len(set(ids))
    assert build_default_catalog().ids() == ids


def test_definitions_are_not_mutated_by_consumers() -> None:
    gate = DEFAULT_CATALOG.get("G1")
    with pytest.raises(dataclasses.FrozenInstanceError):
        gate.name = "changed"  # type: ignore[misc]


def test_get_unknown_gate_raises() -> None:
    with pytest.raises(KeyError):
        DEFAULT_CATALOG.get("G10")


def _definition(**overrides: object) -> GateDefinition:
    base = dict(
        gate_id="G1",
        name="Unit tests",
        purpose="Verify units",
        procedure="pytest tests/unit",
        command=CommandSpec(("python", "-m", "pytest", "tests/unit")),
        acceptance_criteria=("All pass",),
    )
    base.update(overrides)
    return GateDefinition(**base)  # type: ignore[arg-type]


def test_invalid_gate_id_rejected() -> None:
    with pytest.raises(ValueError):
        _definition(gate_id="G0")


def test_empty_acceptance_criteria_rejected() -> None:
    with pytest.raises(ValueError):
        _definition(acceptance_criteria=())


def test_duplicate_capability_rejected() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "git")
    with pytest.raises(ValueError):
        _definition(required_capabilities=(requirement, requirement))


def test_catalog_rejects_duplicate_ids() -> None:
    gate = _definition()
    with pytest.raises(ValueError):
        GateCatalog(gates=(gate, gate))


def test_catalog_rejects_wrong_id_set() -> None:
    gates = tuple(_definition(gate_id=f"G{index}") for index in range(1, 9))
    with pytest.raises(ValueError):
        GateCatalog(gates=gates)


def test_catalog_rejects_out_of_order_ids() -> None:
    gates = tuple(_definition(gate_id=f"G{index}") for index in range(9, 0, -1))
    with pytest.raises(ValueError):
        GateCatalog(gates=gates)


def test_g8_playwright_is_required() -> None:
    g8 = DEFAULT_CATALOG.get("G8")
    playwright = [c for c in g8.required_capabilities if c.name == "playwright"]
    assert len(playwright) == 1
    assert playwright[0].required is True
    assert playwright[0].rationale


def test_pytest_is_declared_for_every_pytest_gate() -> None:
    for gate_id in ("G1", "G2", "G3", "G4", "G7", "G8", "G9"):
        gate = DEFAULT_CATALOG.get(gate_id)
        assert any(
            c.name == "pytest" and c.required for c in gate.required_capabilities
        ), gate_id


def test_every_required_capability_has_a_rationale() -> None:
    for gate in DEFAULT_CATALOG:
        for capability in gate.required_capabilities:
            if capability.required:
                assert capability.rationale, (gate.gate_id, capability.name)
```python

### Artifact T2 — tests/unit/verification/test_capabilities.py

- Repository-relative path: `tests/unit/verification/test_capabilities.py`
- SHA-256: `7B28A79CE8F31F362F3CDA85FF3CCAB7F595B662DB1373128E85F8694D8C5C79`
- Size: 3789 bytes

```python
"""Tests for read-only capability detection (TASK 7.8.4-R1)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from iso_assistant.verification.capabilities import (
    CapabilityState,
    check_capability,
    detect_all,
)
from iso_assistant.verification.catalog import (
    CapabilityKind,
    CapabilityRequirement,
    DEFAULT_CATALOG,
)

ROOT = Path(__file__).resolve().parents[3]


def _package(name: str, declared_in: str | None = None) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.PYTHON_PACKAGE, name, declared_in=declared_in)


def test_installed_dependency() -> None:
    check = check_capability(_package("pytest"))
    assert check.state is CapabilityState.INSTALLED
    assert check.satisfied


def test_missing_declared_dependency_is_verified_against_declaration_source() -> None:
    check = check_capability(
        _package("httpx", declared_in="pyproject.toml"), project_root=ROOT
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True
    assert check.blocking


def test_declaration_is_not_proof_without_project_root() -> None:
    check = check_capability(_package("httpx", declared_in="pyproject.toml"))
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is None


def test_declaration_source_without_mention_is_reported() -> None:
    check = check_capability(
        _package("definitely-not-declared", declared_in="pyproject.toml"),
        project_root=ROOT,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is False


def test_missing_executable() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "definitely-not-real-exe")
    check = check_capability(requirement)
    assert check.state is CapabilityState.EXECUTABLE_MISSING


def test_missing_repository_artifact_with_root() -> None:
    requirement = CapabilityRequirement(
        CapabilityKind.REPOSITORY_ARTIFACT, "docs/reports/does-not-exist-7-8-4-r1"
    )
    check = check_capability(requirement, project_root=ROOT)
    assert check.state is CapabilityState.ARTIFACT_ABSENT


def test_repository_artifact_without_root_is_unknown() -> None:
    requirement = CapabilityRequirement(
        CapabilityKind.REPOSITORY_ARTIFACT, "docs/reports/anything"
    )
    check = check_capability(requirement)
    assert check.state is CapabilityState.UNKNOWN
    assert "project root" in check.detail


def test_unknown_capability_kind() -> None:
    requirement = CapabilityRequirement("UNKNOWN_KIND", "mystery")  # type: ignore[arg-type]
    check = check_capability(requirement)
    assert check.state is CapabilityState.UNKNOWN


def test_detection_does_not_modify_environment() -> None:
    env_before = dict(os.environ)
    path_before = list(sys.path)
    detect_all(DEFAULT_CATALOG, project_root=ROOT)
    assert dict(os.environ) == env_before
    assert list(sys.path) == path_before


def test_same_root_is_stable_across_working_directories(tmp_path, monkeypatch) -> None:
    requirement = CapabilityRequirement(
        CapabilityKind.REPOSITORY_ARTIFACT, "docs/reports/anything"
    )
    first = check_capability(requirement, project_root=ROOT)
    monkeypatch.chdir(tmp_path)
    second = check_capability(requirement, project_root=ROOT)
    assert first.state is second.state is CapabilityState.ARTIFACT_ABSENT


def test_declaration_is_not_installation() -> None:
    declared = check_capability(_package("httpx", declared_in="pyproject.toml"))
    installed = check_capability(_package("httpx"))
    assert declared.state is not CapabilityState.INSTALLED
    assert installed.state is CapabilityState.PACKAGE_NOT_DECLARED
```python

### Artifact T3 — tests/unit/verification/test_result.py

- Repository-relative path: `tests/unit/verification/test_result.py`
- SHA-256: `E2D4C44F6C72922D875C82C7A72D15E2A350AA0764F6B46C0CF8A89F0F89F1BD`
- Size: 4763 bytes

```python
"""Tests for the gate result contract (TASK 7.8.4)."""

from __future__ import annotations

import pytest

from iso_assistant.verification.commands import CommandSpec
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
    TestCounts,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause


def _result(**overrides: object) -> GateResult:
    base = dict(
        gate_id="G1",
        status=EvidenceStatus.VERIFIED,
        technical_outcome=OUTCOME_EXECUTED,
        root_cause=RootCause.NONE,
        explanation="all unit tests passed",
        exit_code=0,
        evidence_refs=("appendices/C1.txt",),
    )
    base.update(overrides)
    return GateResult(**base)  # type: ignore[arg-type]


def test_valid_result_construction() -> None:
    result = _result()
    assert result.status is EvidenceStatus.VERIFIED
    assert result.executed


def test_invalid_status_rejected() -> None:
    with pytest.raises(ValueError):
        _result(status="PASS")


def test_missing_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=())


def test_zero_exit_without_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=(), technical_outcome=OUTCOME_NOT_EXECUTED)


def test_nonzero_exit_cannot_be_verified() -> None:
    with pytest.raises(ValueError):
        _result(exit_code=1)


def test_blocked_requires_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialization_is_deterministic() -> None:
    first = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    second = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    assert first == second
    assert list(first) == list(second)


def test_sensitive_values_are_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest", "--token", "sk-secret")),
        explanation="failed with sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["command"]
    assert "sk-secret" not in payload["explanation"]
    assert "***REDACTED***" in payload["command"]


def test_verified_with_limitations_requires_execution() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            exit_code=None,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_zero_exit() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            exit_code=1,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_concrete_limitation() -> None:
    with pytest.raises(ValueError):
        _result(status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS, limitations=())


def test_verified_with_limitations_valid() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("browser E2E not executed",),
    )
    assert result.status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_not_applicable_cannot_be_executed() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            root_cause=RootCause.OUT_OF_SCOPE,
            evidence_refs=(),
        )


def test_not_applicable_requires_out_of_scope_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialized_sensitive_fields_are_redacted() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("token sk-secret leaked",),
        evidence_refs=("appendices/sk-secret.txt",),
        workdir="C:\\users\\sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["workdir"]
    assert all("sk-secret" not in ref for ref in payload["evidence_refs"])
    assert all("sk-secret" not in item for item in payload["limitations"])

def test_counts_reject_negative_values() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)
```python

### Artifact T4 — tests/unit/verification/test_classifier.py

- Repository-relative path: `tests/unit/verification/test_classifier.py`
- SHA-256: `DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248`
- Size: 3175 bytes

```python
"""Tests for the central status classifier (TASK 7.8.4)."""

from __future__ import annotations

from iso_assistant.verification.classifier import classify, classify_capability_only
from iso_assistant.verification.capabilities import (
    CapabilityCheck,
    CapabilityReport,
    CapabilityState,
)
from iso_assistant.verification.catalog import CapabilityKind, CapabilityRequirement
from iso_assistant.verification.status import EvidenceStatus


def _classify(**overrides: object) -> EvidenceStatus:
    base = dict(
        executed=True,
        exit_code=0,
        acceptance_met=True,
        has_evidence=True,
    )
    base.update(overrides)
    return classify(**base)  # type: ignore[arg-type]


def test_verified_path() -> None:
    assert _classify() is EvidenceStatus.VERIFIED


def test_verified_with_limitations_path() -> None:
    assert _classify(limitations=True) is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_implemented_not_fully_verified_path() -> None:
    assert _classify(has_evidence=False) is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED


def test_partial_path() -> None:
    assert _classify(acceptance_met=False, partial=True) is EvidenceStatus.PARTIAL


def test_blocked_by_environment_path() -> None:
    assert (
        _classify(executed=False, capability_blocked=True)
        is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    )


def test_not_verified_path_without_execution() -> None:
    assert _classify(executed=False) is EvidenceStatus.NOT_VERIFIED


def test_not_available_path() -> None:
    assert (
        _classify(executed=False, evidence_available=False) is EvidenceStatus.NOT_AVAILABLE
    )


def test_not_applicable_path() -> None:
    assert _classify(out_of_scope=True) is EvidenceStatus.NOT_APPLICABLE


def test_missing_dependency_cannot_become_verified() -> None:
    status = _classify(executed=False, capability_blocked=True, has_evidence=False)
    assert status is not EvidenceStatus.VERIFIED
    assert status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT


def test_skipped_gate_cannot_become_verified() -> None:
    status = _classify(executed=False, exit_code=None)
    assert status is not EvidenceStatus.VERIFIED


def test_zero_exit_without_acceptance_evidence_cannot_be_verified() -> None:
    status = _classify(exit_code=0, acceptance_met=False, has_evidence=False)
    assert status is not EvidenceStatus.VERIFIED
    assert status is EvidenceStatus.NOT_VERIFIED


def test_partial_execution_represented() -> None:
    assert _classify(acceptance_met=False, partial=True) is EvidenceStatus.PARTIAL


def test_capability_only_is_never_verified() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "git")
    blocked = CapabilityReport(
        gate_id="G6",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING),),
    )
    satisfied = CapabilityReport(
        gate_id="G6",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_PRESENT),),
    )
    assert classify_capability_only(blocked) is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    assert classify_capability_only(satisfied) is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED
```python

### Artifact T5 — tests/unit/verification/test_evaluator.py

- Repository-relative path: `tests/unit/verification/test_evaluator.py`
- SHA-256: `271DD7C88A12EADEA9C96F7536F51C53DEDAB835D6164EE425DCECF00FE87809`
- Size: 4882 bytes

```python
"""Tests for milestone acceptance evaluation (TASK 7.8.4)."""

from __future__ import annotations

import dataclasses

from iso_assistant.verification.catalog import DEFAULT_CATALOG
from iso_assistant.verification.evaluator import evaluate
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause

VERIFIED = dict(
    technical_outcome=OUTCOME_EXECUTED,
    root_cause=RootCause.NONE,
    explanation="ok",
    exit_code=0,
    evidence_refs=("appendices/C1.txt",),
)


def _verified(gate_id: str) -> GateResult:
    return GateResult(gate_id=gate_id, status=EvidenceStatus.VERIFIED, **VERIFIED)  # type: ignore[arg-type]


def _blocked(gate_id: str) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
        technical_outcome=OUTCOME_NOT_EXECUTED,
        root_cause=RootCause.MISSING_EXECUTABLE,
        explanation="ruff not installed",
        exit_code=None,
        evidence_refs=(),
    )


def _unverified(gate_id: str) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=EvidenceStatus.NOT_VERIFIED,
        technical_outcome=OUTCOME_EXECUTED,
        root_cause=RootCause.TEST_FAILURE,
        explanation="assertion failed",
        exit_code=1,
        evidence_refs=("appendices/C1.txt",),
    )


def _all_verified() -> list[GateResult]:
    return [_verified(gate.gate_id) for gate in DEFAULT_CATALOG]


def test_all_mandatory_verified() -> None:
    decision = evaluate(_all_verified())
    assert decision.overall is EvidenceStatus.VERIFIED
    assert decision.verified == DEFAULT_CATALOG.ids()


def test_mandatory_gate_blocked() -> None:
    results = _all_verified()
    results[5] = _blocked("G6")
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    assert "G6" in decision.blocked


def test_mandatory_gate_not_verified() -> None:
    results = _all_verified()
    results[0] = _unverified("G1")
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.unverified


def test_optional_gate_not_applicable() -> None:
    catalog = DEFAULT_CATALOG
    optional = dataclasses.replace(catalog.get("G9"), mandatory=False)
    catalog = dataclasses.replace(catalog, gates=tuple(optional if g.gate_id == "G9" else g for g in catalog))
    results = [_verified(gate.gate_id) for gate in catalog if gate.gate_id != "G9"]
    results.append(
        GateResult(
            gate_id="G9",
            status=EvidenceStatus.NOT_APPLICABLE,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.OUT_OF_SCOPE,
            explanation="out of scope",
            exit_code=None,
            evidence_refs=(),
        )
    )
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED
    assert "G9" in decision.not_applicable


def test_mixed_verified_and_optional_blocked() -> None:
    catalog = dataclasses.replace(
        DEFAULT_CATALOG,
        gates=tuple(
            dataclasses.replace(g, mandatory=False) if g.gate_id == "G9" else g
            for g in DEFAULT_CATALOG
        ),
    )
    results = [_verified(gate.gate_id) for gate in catalog if gate.gate_id != "G9"]
    results.append(_blocked("G9"))
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS
    assert "G9" in decision.blocked


def test_critical_failure_cannot_be_hidden() -> None:
    results = _all_verified()
    results[0] = _unverified("G1")
    for index in range(1, len(results)):
        results[index] = _verified(results[index].gate_id)
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert decision.verified == tuple(f"G{index}" for index in range(2, 10))


def test_missing_mandatory_result_is_not_verified() -> None:
    results = _all_verified()[:-1]
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G9" in decision.unverified


def test_decision_is_deterministic() -> None:
    first = evaluate(_all_verified()).to_dict()
    second = evaluate(_all_verified()).to_dict()
    assert first == second


def test_mandatory_not_applicable_is_not_verified() -> None:
    results = _all_verified()
    results[0] = GateResult(
        gate_id="G1",
        status=EvidenceStatus.NOT_APPLICABLE,
        technical_outcome=OUTCOME_NOT_EXECUTED,
        root_cause=RootCause.OUT_OF_SCOPE,
        explanation="out of scope",
        exit_code=None,
        evidence_refs=(),
    )
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.not_applicable
```python

### Artifact T6 — tests/unit/verification/test_regression.py

- Repository-relative path: `tests/unit/verification/test_regression.py`
- SHA-256: `EE606D675D1DC5D0959441ABCB641BC74C701C5EE38494E17FB4FEC5086C4D4F`
- Size: 9851 bytes

```python
"""Tests for regression classification and reconciliation (TASK 7.8.4-R1)."""

from __future__ import annotations

import pytest

from iso_assistant.verification.regression import (
    ErrorCategory,
    RegressionSummary,
    SkipKind,
    classify_error,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import TestCounts

COLLECTION_FILES = [
    "tests/unit/llm/test_ollama_adapter.py",
    "tests/unit/test_ai_provider_selection.py",
    "tests/unit/test_config.py",
    "tests/unit/test_e2e08_cleanup_helpers.py",
    "tests/unit/test_e2e08_runtime_context.py",
    "tests/unit/test_e2e08_smoke.py",
    "tests/unit/test_e2e_harness_integrity.py",
    "tests/unit/test_ollama_provider.py",
    "tests/unit/test_task_05_4_ai_integrity.py",
    "tests/unit/test_workflow_correlation.py",
    "tests/integration/test_assessment_reports_ui.py",
    "tests/integration/test_backup_restore_ui.py",
    "tests/integration/test_data_integrity_ui.py",
    "tests/integration/test_findings_review_ui.py",
    "tests/integration/test_risk_register_ui.py",
    "tests/integration/test_task_05_6a_streamlit_shell.py",
    "tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py",
    "tests/integration/test_task_05_6b_evidence_ui.py",
    "tests/integration/test_ui_rbac.py",
]

SETUP_NODES = [
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey",
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls",
    "tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios",
]

MODULE_SKIPS = [
    "tests/integration/ui/test_compliance_workspace.py",
    "tests/integration/ui/test_create_project_ui.py",
    "tests/integration/ui/test_navigation_ui.py",
    "tests/integration/ui/test_project_switch_isolation_apptest.py",
]

IN_TEST_SKIPS = [f"tests/unit/test_skip_{index}.py::test_case" for index in range(18)]


def _historical_summary() -> RegressionSummary:
    errors = tuple(
        classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
        for node in COLLECTION_FILES
    ) + tuple(
        classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
        for node in SETUP_NODES
    )
    return RegressionSummary(
        counts=TestCounts(
            passed=1996, failed=8, skipped=22, errors=27, collected=2030
        ),
        errors=errors,
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )


def test_historical_fixture_reconciles() -> None:
    summary = _historical_summary()
    assert len(summary.errors) == 27
    assert len(summary.collection_errors) == 19
    assert len(summary.setup_errors) == 8
    assert len(summary.module_level_skips) == 4
    assert len(summary.in_test_skips) == 18

    result = reconcile(summary, collected=2030)
    assert result.ok
    assert result.diagnostics == ()
    assert result.collection_errors == 19
    assert result.setup_errors == 8
    assert result.module_level_skips == 4
    assert result.accounted == 2030
    assert result.difference == 4
    assert result.expected_difference == 4


def test_declared_errors_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "error_count_mismatch" in item and "declared=27" in item and "records=8" in item
        for item in result.diagnostics
    )


def test_declared_skips_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES
        )
        + tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS[:14]),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "skip_count_mismatch" in item
        and "declared=22" in item
        and "module=4" in item
        and "in_test=14" in item
        for item in result.diagnostics
    )


def test_collection_errors_represented_as_setup_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 0
    assert result.setup_errors == 27
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_setup_errors_represented_as_collection_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 27
    assert result.setup_errors == 0
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_incorrect_collected_argument_rejected() -> None:
    result = reconcile(_historical_summary(), collected=2031)
    assert not result.ok
    assert any(
        "collected_argument_mismatch" in item and "argument=2031" in item
        for item in result.diagnostics
    )


def test_duplicate_error_ids_rejected() -> None:
    summary = _historical_summary()
    duplicate = summary.errors[0]
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors + (duplicate,),
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips,
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_error_id" in item for item in result.diagnostics)


def test_duplicate_skip_ids_rejected() -> None:
    summary = _historical_summary()
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors,
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips + (summary.in_test_skips[0],),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_skip_id" in item for item in result.diagnostics)


def test_missing_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=None),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_contradictory_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="BOGUS"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_negative_counts_rejected() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)


def test_zero_error_and_zero_skip_scenario() -> None:
    summary = RegressionSummary(counts=TestCounts(collected=0))
    result = reconcile(summary)
    assert result.ok
    assert result.diagnostics == ()


def test_zero_declared_errors_with_records_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("unexpected_error_records" in item for item in result.diagnostics)


def test_skip_kind_values_are_distinct() -> None:
    assert SkipKind.MODULE_LEVEL.value == "MODULE_LEVEL"
    assert SkipKind.IN_TEST.value == "IN_TEST"


def test_parse_summary_line() -> None:
    counts = parse_summary_line(
        "8 failed, 1996 passed, 22 skipped, 1 warning, 27 errors in 582.79s"
    )
    assert counts is not None
    assert counts.failed == 8
    assert counts.passed == 1996
    assert counts.skipped == 22
    assert counts.errors == 27


def test_parse_summary_line_returns_none_without_counts() -> None:
    assert parse_summary_line("no tests ran in 0.01s") is None
```python

## PART 6 — Verification Evidence

All C-series artifacts present for TASK 7.8.4-R1 are included verbatim.
C2 is the `git diff --check` output; no additional test-result C artifact exists.

### Artifact C1 — appendices/C1_targeted_tests.txt

- Description: Focused test results (tests/unit/verification)
- SHA-256: `084072F18185C66A35692FA2F1D66CC79DE52E9130039597D7FAF284AFB41B7D`
- Size: 185 bytes

```text
........................................................................ [ 92%]
......                                                                   [100%]
78 passed in 0.36s
```text

### Artifact C2 — appendices/C2_git_diff_check.txt

- Description: git diff --check output
- SHA-256: `2A76B3875214EF2D1B52EAFD1E8AC6B6028601F5986EF298E2F542ECCB72269D`
- Size: 1830 bytes

```text
git : warning: in the working copy of '.env.example', LF will be replaced by CRLF the next time Git touches it
At line:4 char:567
+ ... ests.txt"); "tests_exit=$LASTEXITCODE"; git diff --check 2>&1 | Out-F ...
+                                             ~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (warning: in the... Git touches it:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
warning: in the working copy of 'README.md', CRLF will be replaced by LF the next time Git touches it
warning: in the working copy of 'src/iso_assistant/constants.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/__init__.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/connection.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/models.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/repository.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/domain_config.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/services/document_service.py', CRLF will be replaced by LF the next 
time Git touches it
warning: in the working copy of 'src/iso_assistant/services/gap_analysis.py', CRLF will be replaced by LF the next 
time Git touches it
warning: in the working copy of 'tests/unit/test_risk_service.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'ui/auth.py', CRLF will be replaced by LF the next time Git touches it
```text

### Artifact C3 — appendices/C3_ruff_attempt.txt

- Description: Ruff availability attempt
- SHA-256: `40C724437AD774D2CAEBCA781A87FEB06158DEFEDFA4ABBD0830AC6539B4E062`
- Size: 431 bytes

```text
python : C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
At line:4 char:688
+ ... "diffcheck_exit=$LASTEXITCODE"; python -m ruff --version 2>&1 | Out-F ...
+                                     ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (C:\Users\home\A...dule named ruff:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
```text

### Artifact C4 — appendices/C4_actual_evaluation.txt

- Description: Actual G1-G9 evaluation output (project-root anchored)
- SHA-256: `9F4CE94BD4C05301AE049D355E338B010F23208AF763BD4C1CA3928068249CCC`
- Size: 803 bytes

```text
{
  "overall": "NOT VERIFIED",
  "verified": [
    "G5"
  ],
  "verified_with_limitations": [],
  "blocked": [
    "G6",
    "G7",
    "G8",
    "G9"
  ],
  "unverified": [
    "G1",
    "G2",
    "G3",
    "G4"
  ],
  "partial": [],
  "not_applicable": [],
  "reasons": [
    "G1: IMPLEMENTED \u2014 NOT FULLY VERIFIED",
    "G2: IMPLEMENTED \u2014 NOT FULLY VERIFIED",
    "G3: IMPLEMENTED \u2014 NOT FULLY VERIFIED",
    "G4: IMPLEMENTED \u2014 NOT FULLY VERIFIED",
    "G6: blocked by environment (MISSING_EXECUTABLE)",
    "G7: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G8: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G9: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "overall: mandatory gate(s) not verified"
  ]
}
```text

## PART 7 — Git Evidence

All B-series Git evidence artifacts present for TASK 7.8.4-R1 are included verbatim.

### Artifact B1 — appendices/B1_git_status_before.txt

- Description: git status --short (before)
- SHA-256: `1D39C18CDE9E2CD7B352E3DFA338DF2C98351CA7E9DC5FA884322DDE86174EC3`
- Size: 9130 bytes

```text
 M .env.example
 M README.md
 D docs/AI_PIPELINE.md
 D docs/ARCHITECTURE.md
 D docs/AUTOMATION_ENGINE_SPECIFICATION.md
 D docs/DATABASE.md
 D docs/PHASE1_SPECIFICATION.md
 D docs/PHASE2_SPECIFICATION.md
 D docs/PHASE3_SPECIFICATION.md
 D docs/SECURITY.md
 D docs/TESTING.md
 M pyproject.toml
 M src/iso_assistant/cli.py
 M src/iso_assistant/config.py
 M src/iso_assistant/constants.py
 M src/iso_assistant/db/__init__.py
 M src/iso_assistant/db/connection.py
 M src/iso_assistant/db/models.py
 M src/iso_assistant/db/repository.py
 M src/iso_assistant/domain_config.py
 M src/iso_assistant/extractors/base.py
 M src/iso_assistant/extractors/docx_extractor.py
 M src/iso_assistant/extractors/pdf_extractor.py
 M src/iso_assistant/extractors/xlsx_extractor.py
 M src/iso_assistant/security/authentication.py
 M src/iso_assistant/services/__init__.py
 M src/iso_assistant/services/document_service.py
 M src/iso_assistant/services/gap_analysis.py
 M src/iso_assistant/soa/models.py
 M src/iso_assistant/soa/service.py
 M src/iso_assistant/utils/logger.py
 M tests/conftest.py
 M tests/unit/test_document_pipeline.py
 M tests/unit/test_migration_and_safety.py
 M tests/unit/test_risk_service.py
 M tests/unit/test_security.py
 M ui/app.py
 M ui/auth.py
 M ui/evidence.py
 M "ui/pages/4_\360\237\223\213_Statement_of_Applicability.py"
?? .kilo/
?? TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
?? TASK_6.6.1_SOURCE_DELIVERY.md
?? TASK_6.6.3_SOURCE_PRODUCTION.md
?? _evidence_05_6a_final/
?? _evidence_06_2_7/
?? data.zip
?? data/exports/
?? docs/ACCEPTANCE_MATRIX.md
?? docs/CLI_BACKUP_RESTORE.md
?? docs/DATABASE_MIGRATIONS.md
?? docs/DEPLOYMENT.md
?? docs/DOCUMENTATION_INDEX.md
?? docs/IMPLEMENTATION_STATUS.md
?? docs/INSTALLATION.md
?? docs/MASTER_ROADMAP.md
?? docs/MILESTONE_7_PRODUCT_ROADMAP.md
?? docs/OPERATIONS_RUNBOOK.md
?? docs/RECOVERY.md
?? docs/REQUIREMENTS_TRACEABILITY.md
?? docs/SUPPORTED_ENVIRONMENTS.md
?? docs/UPGRADE.md
?? docs/USER_GUIDE_BACKUP_RESTORE.md
?? docs/architecture/
?? docs/deployment/
?? docs/guides/
?? docs/operations/
?? docs/reports/
?? isolation_test.py
?? src.zip
?? src/iso_assistant/analysis/
?? src/iso_assistant/asset/
?? src/iso_assistant/automation/
?? src/iso_assistant/backup_cli.py
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/db/workflow_repository.py
?? src/iso_assistant/journey/
?? src/iso_assistant/llm/
?? src/iso_assistant/reports/
?? src/iso_assistant/risk/
?? src/iso_assistant/runtime/
?? src/iso_assistant/services/assessment_report_export_service.py
?? src/iso_assistant/services/assessment_report_service.py
?? src/iso_assistant/services/asset_inventory_service.py
?? src/iso_assistant/services/automation_center_service.py
?? src/iso_assistant/services/automation_service.py
?? src/iso_assistant/services/backup_operations_service.py
?? src/iso_assistant/services/backup_restore_app_service.py
?? src/iso_assistant/services/backup_set_service.py
?? src/iso_assistant/services/compliance_assessment_service.py
?? src/iso_assistant/services/data_integrity_app_service.py
?? src/iso_assistant/services/data_integrity_service.py
?? src/iso_assistant/services/data_lifecycle_service.py
?? src/iso_assistant/services/database_backup_service.py
?? src/iso_assistant/services/diagnostics_service.py
?? src/iso_assistant/services/document_intelligence_service.py
?? src/iso_assistant/services/document_taxonomy.py
?? src/iso_assistant/services/document_workspace_service.py
?? src/iso_assistant/services/findings_service.py
?? src/iso_assistant/services/journey_orchestrator_service.py
?? src/iso_assistant/services/passage_evidence_service.py
?? src/iso_assistant/services/project_service.py
?? src/iso_assistant/services/readiness_service.py
?? src/iso_assistant/services/restore_activation_service.py
?? src/iso_assistant/services/restore_staging_service.py
?? src/iso_assistant/services/risk_assessment_service.py
?? src/iso_assistant/services/risk_governance_service.py
?? src/iso_assistant/services/upgrade_service.py
?? src/iso_assistant/services/workflow_history_service.py
?? src/iso_assistant/services/workflow_persistence_observer.py
?? src/iso_assistant/services/workflow_recovery_service.py
?? src/iso_assistant/soa/implementation_service.py
?? src/iso_assistant/utils/correlation.py
?? src/iso_assistant/verification/
?? tasks/
?? tests/fixtures/
?? tests/integration/analysis/
?? tests/integration/automation/
?? tests/integration/browser/
?? tests/integration/compliance_workspace/
?? tests/integration/llm/
?? tests/integration/llm_live/
?? tests/integration/services/
?? tests/integration/test_assessment_reports_ui.py
?? tests/integration/test_backup_cli.py
?? tests/integration/test_backup_operations_service.py
?? tests/integration/test_backup_restore_ui.py
?? tests/integration/test_backup_restore_workspace.py
?? tests/integration/test_backup_set_service.py
?? tests/integration/test_compliance_assessment_e2e.py
?? tests/integration/test_control_implementation_chain.py
?? tests/integration/test_criterion_provenance_e2e.py
?? tests/integration/test_data_integrity_ui.py
?? tests/integration/test_data_integrity_workspace.py
?? tests/integration/test_deployment_upgrade.py
?? tests/integration/test_e2e_assessment_pipeline.py
?? tests/integration/test_findings_review_ui.py
?? tests/integration/test_operational_acceptance.py
?? tests/integration/test_restore_activation_service.py
?? tests/integration/test_restore_staging_service.py
?? tests/integration/test_risk_e2e_journey.py
?? tests/integration/test_risk_register_ui.py
?? tests/integration/test_soa_assessment_integration.py
?? tests/integration/test_task_05_6a_streamlit_shell.py
?? tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
?? tests/integration/test_task_05_6b_evidence_ui.py
?? tests/integration/test_task_6_3_8_operator_journey.py
?? tests/integration/test_ui_rbac.py
?? tests/integration/ui/
?? tests/unit/analysis/
?? tests/unit/automation/
?? tests/unit/journey/
?? tests/unit/llm/
?? tests/unit/reports/
?? tests/unit/risk/
?? tests/unit/runtime/
?? tests/unit/services/
?? tests/unit/test_ai_provider_selection.py
?? tests/unit/test_ai_schema_migration.py
?? tests/unit/test_authentication.py
?? tests/unit/test_automation_center_service.py
?? tests/unit/test_automation_service.py
?? tests/unit/test_backup_cli.py
?? tests/unit/test_backup_operations_service.py
?? tests/unit/test_backup_restore_app_service.py
?? tests/unit/test_backup_set_service.py
?? tests/unit/test_bootstrap.py
?? tests/unit/test_cli_startup.py
?? tests/unit/test_config.py
?? tests/unit/test_config_safety.py
?? tests/unit/test_control_implementation_migration.py
?? tests/unit/test_control_implementation_service.py
?? tests/unit/test_control_mapping.py
?? tests/unit/test_control_monitoring_service.py
?? tests/unit/test_correlation.py
?? tests/unit/test_data_integrity_app_service.py
?? tests/unit/test_data_integrity_service.py
?? tests/unit/test_data_lifecycle_service.py
?? tests/unit/test_database_backup_service.py
?? tests/unit/test_diagnostics_cli.py
?? tests/unit/test_diagnostics_runtime_smoke.py
?? tests/unit/test_diagnostics_service.py
?? tests/unit/test_document_intelligence_service.py
?? tests/unit/test_domain_config.py
?? tests/unit/test_e2e08_cleanup_helpers.py
?? tests/unit/test_e2e08_runtime_context.py
?? tests/unit/test_e2e08_smoke.py
?? tests/unit/test_e2e_harness_integrity.py
?? tests/unit/test_export_download_path.py
?? tests/unit/test_gap_analysis_service.py
?? tests/unit/test_helpers.py
?? tests/unit/test_identity_models.py
?? tests/unit/test_logging.py
?? tests/unit/test_migrations.py
?? tests/unit/test_ollama_provider.py
?? tests/unit/test_passage_evidence_service.py
?? tests/unit/test_provenance_extraction.py
?? tests/unit/test_readiness_service.py
?? tests/unit/test_restore_activation_service.py
?? tests/unit/test_restore_staging_service.py
?? tests/unit/test_risk_treatment_migration.py
?? tests/unit/test_security_regression.py
?? tests/unit/test_soa_lifecycle.py
?? tests/unit/test_task_05_4_ai_integrity.py
?? tests/unit/test_task_05_5_db_integrity.py
?? tests/unit/test_task_05_6b_e2e_34_session_revocation.py
?? tests/unit/test_upgrade_service.py
?? tests/unit/test_user_context_factory.py
?? tests/unit/test_user_management.py
?? tests/unit/test_user_management_cli.py
?? tests/unit/test_workflow_correlation.py
?? tests/unit/test_workflow_history_and_concurrency.py
?? tests/unit/test_workflow_persistence.py
?? tests/unit/test_workflow_recovery_service.py
?? tests/unit/ui/
?? tests/unit/verification/
?? ui/assessment_reports.py
?? ui/asset_inventory.py
?? ui/automation_center.py
?? ui/backup_restore.py
?? ui/compliance_workspace.py
?? ui/compliance_workspace_helpers.py
?? ui/context.py
?? ui/control_monitoring.py
?? ui/control_monitoring_contracts.py
?? ui/data_integrity.py
?? ui/document_workspace.py
?? ui/findings_review.py
?? ui/navigation.py
?? ui/risk_register.py
?? ui/runtime.py
```text

### Artifact B2 — appendices/B2_git_status_after.txt

- Description: git status --short (after)
- SHA-256: `1D39C18CDE9E2CD7B352E3DFA338DF2C98351CA7E9DC5FA884322DDE86174EC3`
- Size: 9130 bytes

```text
 M .env.example
 M README.md
 D docs/AI_PIPELINE.md
 D docs/ARCHITECTURE.md
 D docs/AUTOMATION_ENGINE_SPECIFICATION.md
 D docs/DATABASE.md
 D docs/PHASE1_SPECIFICATION.md
 D docs/PHASE2_SPECIFICATION.md
 D docs/PHASE3_SPECIFICATION.md
 D docs/SECURITY.md
 D docs/TESTING.md
 M pyproject.toml
 M src/iso_assistant/cli.py
 M src/iso_assistant/config.py
 M src/iso_assistant/constants.py
 M src/iso_assistant/db/__init__.py
 M src/iso_assistant/db/connection.py
 M src/iso_assistant/db/models.py
 M src/iso_assistant/db/repository.py
 M src/iso_assistant/domain_config.py
 M src/iso_assistant/extractors/base.py
 M src/iso_assistant/extractors/docx_extractor.py
 M src/iso_assistant/extractors/pdf_extractor.py
 M src/iso_assistant/extractors/xlsx_extractor.py
 M src/iso_assistant/security/authentication.py
 M src/iso_assistant/services/__init__.py
 M src/iso_assistant/services/document_service.py
 M src/iso_assistant/services/gap_analysis.py
 M src/iso_assistant/soa/models.py
 M src/iso_assistant/soa/service.py
 M src/iso_assistant/utils/logger.py
 M tests/conftest.py
 M tests/unit/test_document_pipeline.py
 M tests/unit/test_migration_and_safety.py
 M tests/unit/test_risk_service.py
 M tests/unit/test_security.py
 M ui/app.py
 M ui/auth.py
 M ui/evidence.py
 M "ui/pages/4_\360\237\223\213_Statement_of_Applicability.py"
?? .kilo/
?? TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
?? TASK_6.6.1_SOURCE_DELIVERY.md
?? TASK_6.6.3_SOURCE_PRODUCTION.md
?? _evidence_05_6a_final/
?? _evidence_06_2_7/
?? data.zip
?? data/exports/
?? docs/ACCEPTANCE_MATRIX.md
?? docs/CLI_BACKUP_RESTORE.md
?? docs/DATABASE_MIGRATIONS.md
?? docs/DEPLOYMENT.md
?? docs/DOCUMENTATION_INDEX.md
?? docs/IMPLEMENTATION_STATUS.md
?? docs/INSTALLATION.md
?? docs/MASTER_ROADMAP.md
?? docs/MILESTONE_7_PRODUCT_ROADMAP.md
?? docs/OPERATIONS_RUNBOOK.md
?? docs/RECOVERY.md
?? docs/REQUIREMENTS_TRACEABILITY.md
?? docs/SUPPORTED_ENVIRONMENTS.md
?? docs/UPGRADE.md
?? docs/USER_GUIDE_BACKUP_RESTORE.md
?? docs/architecture/
?? docs/deployment/
?? docs/guides/
?? docs/operations/
?? docs/reports/
?? isolation_test.py
?? src.zip
?? src/iso_assistant/analysis/
?? src/iso_assistant/asset/
?? src/iso_assistant/automation/
?? src/iso_assistant/backup_cli.py
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/db/workflow_repository.py
?? src/iso_assistant/journey/
?? src/iso_assistant/llm/
?? src/iso_assistant/reports/
?? src/iso_assistant/risk/
?? src/iso_assistant/runtime/
?? src/iso_assistant/services/assessment_report_export_service.py
?? src/iso_assistant/services/assessment_report_service.py
?? src/iso_assistant/services/asset_inventory_service.py
?? src/iso_assistant/services/automation_center_service.py
?? src/iso_assistant/services/automation_service.py
?? src/iso_assistant/services/backup_operations_service.py
?? src/iso_assistant/services/backup_restore_app_service.py
?? src/iso_assistant/services/backup_set_service.py
?? src/iso_assistant/services/compliance_assessment_service.py
?? src/iso_assistant/services/data_integrity_app_service.py
?? src/iso_assistant/services/data_integrity_service.py
?? src/iso_assistant/services/data_lifecycle_service.py
?? src/iso_assistant/services/database_backup_service.py
?? src/iso_assistant/services/diagnostics_service.py
?? src/iso_assistant/services/document_intelligence_service.py
?? src/iso_assistant/services/document_taxonomy.py
?? src/iso_assistant/services/document_workspace_service.py
?? src/iso_assistant/services/findings_service.py
?? src/iso_assistant/services/journey_orchestrator_service.py
?? src/iso_assistant/services/passage_evidence_service.py
?? src/iso_assistant/services/project_service.py
?? src/iso_assistant/services/readiness_service.py
?? src/iso_assistant/services/restore_activation_service.py
?? src/iso_assistant/services/restore_staging_service.py
?? src/iso_assistant/services/risk_assessment_service.py
?? src/iso_assistant/services/risk_governance_service.py
?? src/iso_assistant/services/upgrade_service.py
?? src/iso_assistant/services/workflow_history_service.py
?? src/iso_assistant/services/workflow_persistence_observer.py
?? src/iso_assistant/services/workflow_recovery_service.py
?? src/iso_assistant/soa/implementation_service.py
?? src/iso_assistant/utils/correlation.py
?? src/iso_assistant/verification/
?? tasks/
?? tests/fixtures/
?? tests/integration/analysis/
?? tests/integration/automation/
?? tests/integration/browser/
?? tests/integration/compliance_workspace/
?? tests/integration/llm/
?? tests/integration/llm_live/
?? tests/integration/services/
?? tests/integration/test_assessment_reports_ui.py
?? tests/integration/test_backup_cli.py
?? tests/integration/test_backup_operations_service.py
?? tests/integration/test_backup_restore_ui.py
?? tests/integration/test_backup_restore_workspace.py
?? tests/integration/test_backup_set_service.py
?? tests/integration/test_compliance_assessment_e2e.py
?? tests/integration/test_control_implementation_chain.py
?? tests/integration/test_criterion_provenance_e2e.py
?? tests/integration/test_data_integrity_ui.py
?? tests/integration/test_data_integrity_workspace.py
?? tests/integration/test_deployment_upgrade.py
?? tests/integration/test_e2e_assessment_pipeline.py
?? tests/integration/test_findings_review_ui.py
?? tests/integration/test_operational_acceptance.py
?? tests/integration/test_restore_activation_service.py
?? tests/integration/test_restore_staging_service.py
?? tests/integration/test_risk_e2e_journey.py
?? tests/integration/test_risk_register_ui.py
?? tests/integration/test_soa_assessment_integration.py
?? tests/integration/test_task_05_6a_streamlit_shell.py
?? tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
?? tests/integration/test_task_05_6b_evidence_ui.py
?? tests/integration/test_task_6_3_8_operator_journey.py
?? tests/integration/test_ui_rbac.py
?? tests/integration/ui/
?? tests/unit/analysis/
?? tests/unit/automation/
?? tests/unit/journey/
?? tests/unit/llm/
?? tests/unit/reports/
?? tests/unit/risk/
?? tests/unit/runtime/
?? tests/unit/services/
?? tests/unit/test_ai_provider_selection.py
?? tests/unit/test_ai_schema_migration.py
?? tests/unit/test_authentication.py
?? tests/unit/test_automation_center_service.py
?? tests/unit/test_automation_service.py
?? tests/unit/test_backup_cli.py
?? tests/unit/test_backup_operations_service.py
?? tests/unit/test_backup_restore_app_service.py
?? tests/unit/test_backup_set_service.py
?? tests/unit/test_bootstrap.py
?? tests/unit/test_cli_startup.py
?? tests/unit/test_config.py
?? tests/unit/test_config_safety.py
?? tests/unit/test_control_implementation_migration.py
?? tests/unit/test_control_implementation_service.py
?? tests/unit/test_control_mapping.py
?? tests/unit/test_control_monitoring_service.py
?? tests/unit/test_correlation.py
?? tests/unit/test_data_integrity_app_service.py
?? tests/unit/test_data_integrity_service.py
?? tests/unit/test_data_lifecycle_service.py
?? tests/unit/test_database_backup_service.py
?? tests/unit/test_diagnostics_cli.py
?? tests/unit/test_diagnostics_runtime_smoke.py
?? tests/unit/test_diagnostics_service.py
?? tests/unit/test_document_intelligence_service.py
?? tests/unit/test_domain_config.py
?? tests/unit/test_e2e08_cleanup_helpers.py
?? tests/unit/test_e2e08_runtime_context.py
?? tests/unit/test_e2e08_smoke.py
?? tests/unit/test_e2e_harness_integrity.py
?? tests/unit/test_export_download_path.py
?? tests/unit/test_gap_analysis_service.py
?? tests/unit/test_helpers.py
?? tests/unit/test_identity_models.py
?? tests/unit/test_logging.py
?? tests/unit/test_migrations.py
?? tests/unit/test_ollama_provider.py
?? tests/unit/test_passage_evidence_service.py
?? tests/unit/test_provenance_extraction.py
?? tests/unit/test_readiness_service.py
?? tests/unit/test_restore_activation_service.py
?? tests/unit/test_restore_staging_service.py
?? tests/unit/test_risk_treatment_migration.py
?? tests/unit/test_security_regression.py
?? tests/unit/test_soa_lifecycle.py
?? tests/unit/test_task_05_4_ai_integrity.py
?? tests/unit/test_task_05_5_db_integrity.py
?? tests/unit/test_task_05_6b_e2e_34_session_revocation.py
?? tests/unit/test_upgrade_service.py
?? tests/unit/test_user_context_factory.py
?? tests/unit/test_user_management.py
?? tests/unit/test_user_management_cli.py
?? tests/unit/test_workflow_correlation.py
?? tests/unit/test_workflow_history_and_concurrency.py
?? tests/unit/test_workflow_persistence.py
?? tests/unit/test_workflow_recovery_service.py
?? tests/unit/ui/
?? tests/unit/verification/
?? ui/assessment_reports.py
?? ui/asset_inventory.py
?? ui/automation_center.py
?? ui/backup_restore.py
?? ui/compliance_workspace.py
?? ui/compliance_workspace_helpers.py
?? ui/context.py
?? ui/control_monitoring.py
?? ui/control_monitoring_contracts.py
?? ui/data_integrity.py
?? ui/document_workspace.py
?? ui/findings_review.py
?? ui/navigation.py
?? ui/risk_register.py
?? ui/runtime.py
```text

### Artifact B3 — appendices/B3_git_diffstat_after.txt

- Description: git diff --stat (after)
- SHA-256: `1ABBC408B84C00476F240E3244A80C001C21885C580DC8686DAFD574BD86577A`
- Size: 2630 bytes

```text
 .env.example                                       |   74 +-
 README.md                                          |   78 +-
 docs/AI_PIPELINE.md                                |  402 ----
 docs/ARCHITECTURE.md                               |  192 --
 docs/AUTOMATION_ENGINE_SPECIFICATION.md            | 1055 ---------
 docs/DATABASE.md                                   |  267 ---
 docs/PHASE1_SPECIFICATION.md                       |  392 ----
 docs/PHASE2_SPECIFICATION.md                       |  378 ----
 docs/PHASE3_SPECIFICATION.md                       |  332 ---
 docs/SECURITY.md                                   |  126 --
 docs/TESTING.md                                    |  192 --
 pyproject.toml                                     |    5 +-
 src/iso_assistant/cli.py                           |  334 ++-
 src/iso_assistant/config.py                        |  238 +-
 src/iso_assistant/constants.py                     |  177 +-
 src/iso_assistant/db/__init__.py                   |   10 +
 src/iso_assistant/db/connection.py                 |  119 +-
 src/iso_assistant/db/models.py                     | 2352 ++++++++++++++++++--
 src/iso_assistant/db/repository.py                 |  322 +++
 src/iso_assistant/domain_config.py                 |   91 +-
 src/iso_assistant/extractors/base.py               |   26 +
 src/iso_assistant/extractors/docx_extractor.py     |   69 +-
 src/iso_assistant/extractors/pdf_extractor.py      |   38 +-
 src/iso_assistant/extractors/xlsx_extractor.py     |   73 +-
 src/iso_assistant/security/authentication.py       |   28 +-
 src/iso_assistant/services/__init__.py             |   80 +-
 src/iso_assistant/services/document_service.py     |   42 +
 src/iso_assistant/services/gap_analysis.py         |  115 +-
 src/iso_assistant/soa/models.py                    |   18 +-
 src/iso_assistant/soa/service.py                   | 1008 ++++++++-
 src/iso_assistant/utils/logger.py                  |  176 +-
 tests/conftest.py                                  |  141 +-
 tests/unit/test_document_pipeline.py               |  439 +++-
 tests/unit/test_migration_and_safety.py            |   64 +-
 tests/unit/test_risk_service.py                    | 1012 ++++++++-
 tests/unit/test_security.py                        |    7 +-
 ui/app.py                                          |   13 +-
 ui/auth.py                                         |  319 ++-
 ui/evidence.py                                     |  146 +-
 ...\360\237\223\213_Statement_of_Applicability.py" |  176 +-
 40 files changed, 7314 insertions(+), 3812 deletions(-)
```text

### Artifact B4 — appendices/B4_git_name_status_after.txt

- Description: git diff --name-status (after)
- SHA-256: `D263EAD9B4F8EBE87EF14E0B07FD6B23574DDDF7616507B9D1D222872B9CF86E`
- Size: 1333 bytes

```text
M	.env.example
M	README.md
D	docs/AI_PIPELINE.md
D	docs/ARCHITECTURE.md
D	docs/AUTOMATION_ENGINE_SPECIFICATION.md
D	docs/DATABASE.md
D	docs/PHASE1_SPECIFICATION.md
D	docs/PHASE2_SPECIFICATION.md
D	docs/PHASE3_SPECIFICATION.md
D	docs/SECURITY.md
D	docs/TESTING.md
M	pyproject.toml
M	src/iso_assistant/cli.py
M	src/iso_assistant/config.py
M	src/iso_assistant/constants.py
M	src/iso_assistant/db/__init__.py
M	src/iso_assistant/db/connection.py
M	src/iso_assistant/db/models.py
M	src/iso_assistant/db/repository.py
M	src/iso_assistant/domain_config.py
M	src/iso_assistant/extractors/base.py
M	src/iso_assistant/extractors/docx_extractor.py
M	src/iso_assistant/extractors/pdf_extractor.py
M	src/iso_assistant/extractors/xlsx_extractor.py
M	src/iso_assistant/security/authentication.py
M	src/iso_assistant/services/__init__.py
M	src/iso_assistant/services/document_service.py
M	src/iso_assistant/services/gap_analysis.py
M	src/iso_assistant/soa/models.py
M	src/iso_assistant/soa/service.py
M	src/iso_assistant/utils/logger.py
M	tests/conftest.py
M	tests/unit/test_document_pipeline.py
M	tests/unit/test_migration_and_safety.py
M	tests/unit/test_risk_service.py
M	tests/unit/test_security.py
M	ui/app.py
M	ui/auth.py
M	ui/evidence.py
M	"ui/pages/4_\360\237\223\213_Statement_of_Applicability.py"
```text

### Artifact B5 — appendices/B5_untracked_after.txt

- Description: untracked file inventory (after)
- SHA-256: `54E878E20C4D06F407EF307E5B9C1F222DB1413DF95A6066011B59454F698E29`
- Size: 74010 bytes

```text
.kilo/kilo.jsonc
TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
TASK_6.6.1_SOURCE_DELIVERY.md
TASK_6.6.3_SOURCE_PRODUCTION.md
_evidence_05_6a_final/A1_bootstrap_initial.png
_evidence_05_6a_final/A1_direct_Document_Upload_unauth.png
_evidence_05_6a_final/A1_initial.png
_evidence_05_6a_final/A1b_direct_protected.png
_evidence_05_6a_final/A2_after_bootstrap.png
_evidence_05_6a_final/A3_restart.png
_evidence_05_6a_final/A3_restart_no_bootstrap.png
_evidence_05_6a_final/A_bootstrap_restart_streamlit.log
_evidence_05_6a_final/A_bootstrap_streamlit.log
_evidence_05_6a_final/A_full.streamlit.log
_evidence_05_6a_final/A_restart.streamlit.log
_evidence_05_6a_final/B1.png
_evidence_05_6a_final/B2.png
_evidence_05_6a_final/B3.png
_evidence_05_6a_final/B4.png
_evidence_05_6a_final/B5_streamlit.log
_evidence_05_6a_final/B5_success.png
_evidence_05_6a_final/B5_success_login.png
_evidence_05_6a_final/BC_full.streamlit.log
_evidence_05_6a_final/BC_streamlit.log
_evidence_05_6a_final/B_inactive.png
_evidence_05_6a_final/B_invalid_password.png
_evidence_05_6a_final/B_locked.png
_evidence_05_6a_final/B_nonexistent.png
_evidence_05_6a_final/C3_final.png
_evidence_05_6a_final/C3_tail.txt
_evidence_05_6a_final/C3_wrong_current_fix.png
_evidence_05_6a_final/C4_check.json
_evidence_05_6a_final/C4_check.png
_evidence_05_6a_final/C4_debug_after_mismatch.png
_evidence_05_6a_final/C4_mismatch_fix.png
_evidence_05_6a_final/C4_tail.txt
_evidence_05_6a_final/C4chk.log
_evidence_05_6a_final/C5_final.png
_evidence_05_6a_final/C5_tail.txt
_evidence_05_6a_final/C6_tail.txt
_evidence_05_6a_final/C_after_login_must_change.png
_evidence_05_6a_final/C_debug_streamlit.log
_evidence_05_6a_final/C_direct_Document_Upload.png
_evidence_05_6a_final/C_direct_Gap_Analysis.png
_evidence_05_6a_final/C_direct_Settings.png
_evidence_05_6a_final/C_finish2_streamlit.log
_evidence_05_6a_final/C_fix_streamlit.log
_evidence_05_6a_final/C_remain.streamlit.log
_evidence_05_6a_final/D0_baseline.png
_evidence_05_6a_final/D0_baseline_fix.png
_evidence_05_6a_final/D1_logout.png
_evidence_05_6a_final/D1_logout_direct.png
_evidence_05_6a_final/D1_logout_direct_fix.png
_evidence_05_6a_final/D1_logout_fix.png
_evidence_05_6a_final/D1_logout_refresh.png
_evidence_05_6a_final/D1_logout_refresh_fix.png
_evidence_05_6a_final/D2_revoked.png
_evidence_05_6a_final/D2_revoked_fix.png
_evidence_05_6a_final/D3_expired.png
_evidence_05_6a_final/D_fix_streamlit.log
_evidence_05_6a_final/D_session2_streamlit.log
_evidence_05_6a_final/closure/C3_attempt.png
_evidence_05_6a_final/closure/C4b_attempt.png
_evidence_05_6a_final/closure/C5b_attempt.png
_evidence_05_6a_final/closure/C_3.log
_evidence_05_6a_final/closure/C_4b.log
_evidence_05_6a_final/closure/C_5b.log
_evidence_05_6a_final/closure/D.log
_evidence_05_6a_final/closure/D0.png
_evidence_05_6a_final/closure/D1_direct.png
_evidence_05_6a_final/closure/D1_logout.png
_evidence_05_6a_final/closure/D1_refresh.png
_evidence_05_6a_final/closure/D2.png
_evidence_05_6a_final/closure/closure_results.json
_evidence_05_6a_final/e2e_final_results.json
_evidence_05_6a_final/e2e_full_results.json
_evidence_05_6a_final/e2e_results.json
_evidence_05_6a_final/full_run/A.log
_evidence_05_6a_final/full_run/A1.png
_evidence_05_6a_final/full_run/A1_direct.png
_evidence_05_6a_final/full_run/A2_post.png
_evidence_05_6a_final/full_run/A2r.log
_evidence_05_6a_final/full_run/A3_restart.png
_evidence_05_6a_final/full_run/B1.png
_evidence_05_6a_final/full_run/B2.png
_evidence_05_6a_final/full_run/B3.png
_evidence_05_6a_final/full_run/B4.png
_evidence_05_6a_final/full_run/B5.png
_evidence_05_6a_final/full_run/BC.log
_evidence_05_6a_final/full_run/C1.png
_evidence_05_6a_final/full_run/C2a.png
_evidence_05_6a_final/full_run/C2b.png
_evidence_05_6a_final/full_run/C2c.png
_evidence_05_6a_final/full_run/C2d.png
_evidence_05_6a_final/full_run/C2e.png
_evidence_05_6a_final/full_run/C2f.png
_evidence_05_6a_final/full_run/C3.png
_evidence_05_6a_final/full_run/C4.png
_evidence_05_6a_final/full_run/C5.png
_evidence_05_6a_final/full_run/C6.png
_evidence_05_6a_final/full_run/C7_direct.png
_evidence_05_6a_final/full_run/C7_gate.png
_evidence_05_6a_final/full_run/results.json
_evidence_05_6a_final/full_run/results_efg.json
_evidence_05_6a_final/partial_A.json
_evidence_05_6a_final/run_abc.err.log
_evidence_05_6a_final/run_abc.out.log
_evidence_05_6a_final/run_d.err.log
_evidence_05_6a_final/run_d.out.log
_evidence_05_6a_final/run_efg.err.log
_evidence_05_6a_final/run_efg.out.log
_evidence_06_2_7/sample_report.docx
_evidence_06_2_7/sample_report.pdf
_evidence_06_2_7/sample_report.xlsx
_evidence_06_2_7/sha256.json
data.zip
data/exports/002fde9b-31d5-41c6-9ee2-ced5b4d1a652.pdf
data/exports/026dc439-a1ee-4d2b-ad3b-6e58f9a87ae3.pdf
data/exports/03d885fe-fee4-4708-9dd5-b62ec10ce22e.pdf
data/exports/03ec24bd-eba5-47ed-b062-c7fdc18ec3c6.pdf
data/exports/093c87d1-0a4f-4412-bf50-ca390fb87f3b.pdf
data/exports/0b0c33e5-559d-4020-b54c-8b2b0bcb591f.pdf
data/exports/0b20c9be-9927-4610-a28c-f9796bcaa07d.pdf
data/exports/0c860336-ab19-43fb-8c3d-afa739847d1a.pdf
data/exports/0c9fb33a-69f6-440d-9bb0-497c759ebd59.pdf
data/exports/0f70d1a5-93ea-40a4-ad76-c198347a1116.pdf
data/exports/10e4aed3-c3a6-4e61-b052-63db6ccc57ba.pdf
data/exports/119a9707-0131-4dea-9e34-5912b29f8584.pdf
data/exports/12c4fcc7-4522-4a6b-b466-865718fb740d.pdf
data/exports/134788d0-43b8-4f06-8f9b-f9bcab00a9f5.pdf
data/exports/13da3867-efd5-4f7c-a6e9-a5296f523133.pdf
data/exports/183569ee-0f35-483a-b4af-e2653609678d.pdf
data/exports/195c19b0-ed24-49ef-b77c-e26188ae9f51.pdf
data/exports/21dd8de8-0863-447b-8ff5-821feec4ad84.pdf
data/exports/26300489-ef35-4cae-8b4a-c8130e8f12b3.pdf
data/exports/2704dc3a-9863-4bda-8d53-bf68e83d7090.pdf
data/exports/2a1d991b-9bb3-4fb3-89ce-5119c7712e79.pdf
data/exports/2f05171b-2219-422a-9cb1-06d7bda919af.pdf
data/exports/32fd91d3-db0f-4db1-b3f4-677391a16ca9.pdf
data/exports/340c2c8d-6465-4665-ad98-29c1bb4df141.pdf
data/exports/374cb74e-0d5c-48e0-a5d1-46e4a5420609.pdf
data/exports/37e81dd2-b4b9-4c2f-bdfc-7dff08a9eb53.pdf
data/exports/3c476ddc-1ecb-42ba-aabc-ad01477ac723.pdf
data/exports/41878581-e67b-4789-b24b-5a2fc504e3e1.pdf
data/exports/4192fce9-73fe-4cb2-9150-d8b3539c172b.pdf
data/exports/43e72d0e-2ea8-4689-bc51-ddf046021727.pdf
data/exports/445a3f2e-91d7-4b18-838b-629b7652aef4.pdf
data/exports/47a30a7c-b86a-4c79-bdab-4ef8aa36c565.pdf
data/exports/4ae25c84-b0b9-4f6b-80ef-32982b3e307e.pdf
data/exports/4f428cb6-8933-44f2-9f2d-0a7de231ad2b.pdf
data/exports/521ab758-4c02-41aa-8ebb-a035d0c95d9f.pdf
data/exports/566681eb-2c77-4319-b7c0-a9b256a96ad9.pdf
data/exports/575ec5cc-7993-4798-a0f3-cb07c4b063a0.pdf
data/exports/593c9b1a-1728-473e-8e89-08c8a878122b.pdf
data/exports/5a47d44b-9523-4b7f-9de6-3322b062268f.pdf
data/exports/5b6b7aca-32b6-4fb6-ae49-6a5e9cd907d4.pdf
data/exports/5e106503-a365-4306-b2b3-de4add96597e.pdf
data/exports/63b47aa2-9dea-403f-88ca-b7c85624caa1.pdf
data/exports/67f58043-be7d-4c72-b69d-4230ad624c7d.pdf
data/exports/69ce10c4-ce34-4378-8e64-821320b254cd.pdf
data/exports/6adbe997-6ee6-4e1f-b7b2-caf6d431a763.pdf
data/exports/6adca8ba-5dc8-4191-b88d-a42e1686fe46.pdf
data/exports/6bcec538-0f1b-41ad-9e66-7d232dfbcefc.pdf
data/exports/6d66046d-a7fd-4cf1-8e75-4a6d37ac15c3.pdf
data/exports/6def902a-fa27-4d9c-9817-82a9d51c6940.pdf
data/exports/6f891bd7-b1e3-4d96-9ffd-6ebe0856d2d5.pdf
data/exports/70758fa7-2965-469a-a6b6-2018f67ab795.pdf
data/exports/70e790c4-7190-4863-a09d-22d5e542f97d.pdf
data/exports/71bb5a97-ff47-44c9-b3d2-ec3aec14ff20.pdf
data/exports/75ebaf40-7459-41d8-beae-901d0b362aeb.pdf
data/exports/775cfbe3-641c-435d-9216-7ed891802498.pdf
data/exports/7850e61a-bf5a-43ff-bec9-56e858074be6.pdf
data/exports/7bd94d60-d103-48b6-9db7-fe6ddf0e9214.pdf
data/exports/7daa47b6-efda-4a38-8274-f74892187a27.pdf
data/exports/7e329f21-b86e-4ad6-948a-e545443daeb4.pdf
data/exports/7f1db348-9777-4c09-80c1-307fa867ac47.pdf
data/exports/8218e08b-3611-41c3-b084-7126a95de518.pdf
data/exports/8347929a-257f-4ecf-9588-5047a2209569.pdf
data/exports/8431f73b-b5f3-482f-8046-709683aabdb4.pdf
data/exports/8489990e-d10a-4300-97a4-7c09f90d4912.pdf
data/exports/85add5d0-50a2-45f2-9a77-3d41e59ff898.pdf
data/exports/87bf811e-34be-4ce6-bac0-a86693c574c8.pdf
data/exports/88a35518-bd15-435a-82e8-9487844c2e52.pdf
data/exports/8b7d95ac-7e44-4765-9b7b-f1abd0dcd5e6.pdf
data/exports/8d2ecff5-736c-4710-a308-cc7dd16c4209.pdf
data/exports/8e05396f-afe5-478c-9dc4-9c835e3bf9e2.pdf
data/exports/8f634c6f-3735-4d85-b9b0-dc2bccf46ac0.pdf
data/exports/908b5e0d-4443-43d9-8d35-c1d5b1f688d5.pdf
data/exports/95f30f10-de78-4c7b-bb12-b56e158ddaf3.pdf
data/exports/99000162-93c1-4abe-b20f-53371e2fabfd.pdf
data/exports/9982ed3a-9bcc-41ad-a00b-c5082d4b0f7f.pdf
data/exports/99f1a52f-fbd0-47e6-8333-c0088ca99eaa.pdf
data/exports/9a46ab8d-0878-418f-8c71-01306870ac84.pdf
data/exports/9a5ac948-b0f0-4ed8-b32b-90c0340267d3.pdf
data/exports/a05b82db-0e4f-4f3d-b285-146c6c8bcc79.pdf
data/exports/a2b69c65-000d-462d-9a94-bbfda5602c47.pdf
data/exports/a2e90c2b-7f2b-498c-be7a-eafb5597fe86.pdf
data/exports/a41ca988-08c2-4d24-a2cb-92e5291f7385.pdf
data/exports/a46bf3c9-5730-4265-8967-f672990b19e7.pdf
data/exports/a4fc55fb-8664-42a1-8f8d-53f4f29487ac.pdf
data/exports/a6c65f7e-f5af-41b4-9002-c363236c05af.pdf
data/exports/a9cff384-d840-4dbe-8d25-006f63d6a6ef.pdf
data/exports/acd21bc6-3a6e-4876-a7ae-792017a493da.pdf
data/exports/ad77aae8-db6c-4cea-94df-af6efe2ce6bc.pdf
data/exports/aeae8945-4f16-4c11-b513-23790ea957ca.pdf
data/exports/af3b98f3-9e3a-43bb-9520-978d71636692.pdf
data/exports/b1c7cb06-691f-4870-a958-a75150933e3b.pdf
data/exports/b2738423-8b1b-46b9-9569-9d7de228b5cf.pdf
data/exports/b5d41cda-56ba-46b8-970f-c33f3d846ea1.pdf
data/exports/b647a08d-21ac-4cc7-b5d0-980c82324b0d.pdf
data/exports/b67afe9b-5622-4b7e-a980-198b12c6030a.pdf
data/exports/b82b2e35-23a0-472d-8c08-f50f45df95a1.pdf
data/exports/b85f8628-ab6f-4294-8880-7bfb136271bd.pdf
data/exports/b8c4717d-cc11-4c6f-a07e-ad0ff6cbf398.pdf
data/exports/bab67a00-979a-483f-90b3-7f3d65d8f862.pdf
data/exports/bc7038f1-0ffe-4b11-ac75-4a61c42fce23.pdf
data/exports/beecd88f-d0a2-486d-997d-bd77e289e821.pdf
data/exports/c0d678a3-5623-410f-8e86-bccf576852f8.pdf
data/exports/c2b0e796-d027-4b06-b0b5-da1966ec3812.pdf
data/exports/c4eb651d-070e-4f3c-9da2-079616b7be03.pdf
data/exports/c545f43e-1226-4636-906c-3b074ea8e69d.pdf
data/exports/c574277d-9834-4dbd-9f7e-69daaa3e9f15.pdf
data/exports/c5ec321a-e83d-4312-998f-cf42dfef8e2c.pdf
data/exports/c6557482-c291-4e92-8391-304c88908040.pdf
data/exports/c8e54ac5-f8a3-4cae-98e0-cfc1718d2494.pdf
data/exports/c957f3f2-854c-42f0-9eca-3fef5542e94a.pdf
data/exports/ca0fbedf-82c6-4b34-99ce-54e84eea1787.pdf
data/exports/cabc90ab-b85f-474e-a022-6d905895c868.pdf
data/exports/cc4943b6-a288-4ccc-8718-963b98121013.pdf
data/exports/cd7ca4cb-8223-4750-b094-10f9d20cd1c4.pdf
data/exports/cef6a5d5-4f39-48b6-b4f9-482efdf5a676.pdf
data/exports/d02056d9-e88c-4ced-8a02-4cbfdac928ce.pdf
data/exports/d0fcb660-cca8-4117-be55-697f058de1ea.pdf
data/exports/d7b724aa-a3bd-450d-b77d-3f51c298e662.pdf
data/exports/d837e4ed-5f94-4a03-843d-a78d916b24e8.pdf
data/exports/d95034d7-8214-4dc6-942a-be753ed3fd52.pdf
data/exports/db841000-4b3d-44b3-a989-add4086205a8.pdf
data/exports/dfdaf202-bbb2-41b1-b71d-7f29913b68a9.pdf
data/exports/e082eea1-78b6-449a-a3c5-94496deb72b4.pdf
data/exports/e2039995-e794-44e2-8940-b29748375b96.pdf
data/exports/e2f15b51-23c8-42cb-b44c-79151af0fba9.pdf
data/exports/e3e4ef49-53a3-4bd8-ad09-109dc2961ca5.pdf
data/exports/e55b0581-fc1d-47bc-ae88-8a8daa9735c6.pdf
data/exports/e5775a0c-a0de-45b4-ae4c-f086b6c59e57.pdf
data/exports/e5d036f3-55c6-433e-99d6-ebea0d7c23e5.pdf
data/exports/e5f5d7e8-f7ab-4200-a1fa-076107cf5bc1.pdf
data/exports/e943365e-91df-4c51-95fc-834dd706a83d.pdf
data/exports/eaef7710-1a3c-4d79-b270-2ad0db76cfcb.pdf
data/exports/eb8caccd-00ba-4f8f-a98f-ade087e113e4.pdf
data/exports/ebc3bd59-5f21-4be6-bbd3-cd2d7f56f82a.pdf
data/exports/ed96abce-2bfe-4242-aabc-c0d1e30386e8.pdf
data/exports/eda6b310-e9b3-46e7-9923-f692de1f48c2.pdf
data/exports/edb2f5ac-4926-45e5-975e-03f39d39c94f.pdf
data/exports/ede78d6e-c80e-4fa4-8575-6baf9ae15e2d.pdf
data/exports/f0ddb925-bd2f-4ebe-8f92-5b094165e7e5.pdf
data/exports/f105bb24-fb93-47e4-a794-337a3485071e.pdf
data/exports/f2316ca5-b8be-425a-83b2-8cdebf7f9296.pdf
data/exports/f7521f42-d16c-4a42-84f4-4916120f5e66.pdf
data/exports/f813998b-ca71-4528-8800-c0ef7dcfa225.pdf
data/exports/f940c9bd-2a49-40df-8308-7acba2308a36.pdf
data/exports/fa52183a-ccbd-4eb4-af48-b377527a545e.pdf
data/exports/fbeeb46d-e2e3-4426-bc8d-a0155aaf17c6.pdf
data/exports/ffb3c0dc-ff5d-4380-8df2-fd62b42537aa.pdf
docs/ACCEPTANCE_MATRIX.md
docs/CLI_BACKUP_RESTORE.md
docs/DATABASE_MIGRATIONS.md
docs/DEPLOYMENT.md
docs/DOCUMENTATION_INDEX.md
docs/IMPLEMENTATION_STATUS.md
docs/INSTALLATION.md
docs/MASTER_ROADMAP.md
docs/MILESTONE_7_PRODUCT_ROADMAP.md
docs/OPERATIONS_RUNBOOK.md
docs/RECOVERY.md
docs/REQUIREMENTS_TRACEABILITY.md
docs/SUPPORTED_ENVIRONMENTS.md
docs/UPGRADE.md
docs/USER_GUIDE_BACKUP_RESTORE.md
docs/architecture/AI-ISO27001_System_Architecture_Milestone_6.md
docs/architecture/AI_PIPELINE.md
docs/architecture/ARCHITECTURE.md
docs/architecture/ASSESSMENT_SNAPSHOT_EXPORT_ARCHITECTURE.md
docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md
docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md
docs/architecture/DATABASE.md
docs/architecture/DOCUMENT_CLASSIFICATION.md
docs/architecture/MILESTONE_7_AI_PIPELINE.md
docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md
docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md
docs/architecture/PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE_DESIGN.md
docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md
docs/architecture/PASSAGE_RETRIEVAL.md
docs/architecture/PHASE1_SPECIFICATION.md
docs/architecture/PHASE2_SPECIFICATION.md
docs/architecture/PHASE3_SPECIFICATION.md
docs/architecture/PHASE6_OVERVIEW.md
docs/architecture/PHASE6_OVERVIEW_R2_VALIDATION_REPORT.md
docs/architecture/SECURITY.md
docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md
docs/architecture/TASK_6.6.2_R1_CORRECTION_REPORT.md
docs/architecture/TASK_7_2_IMPLEMENTATION_PLAN.md
docs/architecture/TESTING.md
docs/architecture/WORKSPACE_JOURNEY_ARCHITECTURE.md
docs/architecture/WORKSPACE_JOURNEY_CONTRACTS.md
docs/architecture/decisions/0001-python-native-automation-core.md
docs/architecture/decisions/0002-core-service-layer-separation.md
docs/architecture/decisions/0003-rbac-outside-generic-core.md
docs/architecture/decisions/0004-sequential-execution.md
docs/architecture/decisions/0005-persistence-observer.md
docs/architecture/decisions/0006-executor-per-run.md
docs/architecture/decisions/0007-transactional-persistence-observer.md
docs/architecture/decisions/0008-observer-error-isolation.md
docs/architecture/decisions/0009-recovery-without-reexecution.md
docs/architecture/decisions/README.md
docs/deployment/BACKUP_RESTORE_POLICY.md
docs/deployment/CONFIGURATION.md
docs/deployment/OPERATIONAL_DIAGNOSTICS.md
docs/guides/AUTOMATION_CENTER_GUIDE.md
docs/guides/WORKFLOW_EXECUTION.md
docs/guides/WORKFLOW_HISTORY_AND_RECOVERY.md
docs/operations/BACKUP_RESTORE_RUNBOOK.md
docs/reports/MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md
docs/reports/TASK_6.2.1_SEMANTIC_ANALYSIS_ENGINE_REPORT.md
docs/reports/TASK_6.2.2_FINDINGS_EVIDENCE_ENGINE_REPORT.md
docs/reports/TASK_6.2.3_HUMAN_REVIEW_REPORT.md
docs/reports/TASK_6.2.4_DOCUMENT_PROVENANCE_REPORT.md
docs/reports/TASK_6.2.5_ASSESSMENT_REPORT_ENGINE_REPORT.md
docs/reports/TASK_6.2.6_ASSESSMENT_REPORT_EXPORT_ENGINE_REPORT.md
docs/reports/TASK_6.2.7_END_TO_END_ASSESSMENT_PIPELINE_VALIDATION_REPORT.md
docs/reports/TASK_6.3.1_RISK_ASSESSMENT_TREATMENT_ENGINE_REPORT.md
docs/reports/TASK_6.3.2_RISK_TREATMENT_MONITORING_REPORT.md
docs/reports/TASK_6.3.3_TEST_INFRASTRUCTURE_STABILIZATION_REPORT.md
docs/reports/TASK_6.3.4_PRODUCT_UI_BROWSER_E2E_EXPORT_REPORT.md
docs/reports/TASK_6_3_8_STAGE_3_FINAL_E2E_VERIFICATION_AND_CLOSURE.md
docs/reports/TASK_6_4_1_STAGE_1_CONFIGURATION_RECONCILIATION.md
docs/reports/TASK_6_4_1_STAGE_2_CONFIGURATION_SAFETY_VALIDATION.md
docs/reports/TASK_6_4_1_STAGE_3_RUNTIME_CONFIGURATION_STARTUP_VERIFICATION.md
docs/reports/TASK_6_4_1_STAGE_4_FINAL_CONFIGURATION_CLOSURE.md
docs/reports/TASK_6_4_2_STAGE_0_OPERATIONAL_DIAGNOSTICS_OBSERVABILITY_DISCOVERY.md
docs/reports/TASK_6_4_2_STAGE_1_OPERATIONAL_LOGGING_BASELINE.md
docs/reports/TASK_6_4_2_STAGE_2_END_TO_END_CORRELATION.md
docs/reports/TASK_6_4_2_STAGE_3_OPERATIONAL_DIAGNOSTICS.md
docs/reports/TASK_6_4_2_STAGE_4_FINAL_VERIFICATION_AND_CLOSURE.md
docs/reports/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_RECOVERY_DISCOVERY.md
docs/reports/TASK_6_4_3_STAGE_1_BACKUP_RESTORE_DESIGN.md
docs/reports/TASK_6_4_3_STAGE_2_1_ATOMIC_PUBLICATION_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_2_2_ATOMIC_PUBLICATION_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_2_SQLITE_DATABASE_BACKUP.md
docs/reports/TASK_6_4_3_STAGE_3_1_BACKUP_SET_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_3_COMPLETE_BACKUP_SET.md
docs/reports/TASK_6_4_3_STAGE_4_1_RESTORE_STAGING.md
docs/reports/TASK_6_4_3_STAGE_4_2_1_JOURNAL_ROLLBACK_RELIABILITY.md
docs/reports/TASK_6_4_3_STAGE_4_2_2_FAIL_CLOSED_RENAME_INTENT.md
docs/reports/TASK_6_4_3_STAGE_4_2_CONTROLLED_ACTIVATION.md
docs/reports/TASK_6_4_3_STAGE_4_2_HARDENING.md
docs/reports/TASK_6_4_3_STAGE_5_1_ADMIN_BACKUP_RESTORE_CLI.md
docs/reports/TASK_6_4_3_STAGE_5_2_BACKUP_RESTORE_WEB_WORKSPACE.md
docs/reports/TASK_6_4_3_STAGE_5_3_BACKUP_RESTORE_OPERATIONAL_READINESS.md
docs/reports/TASK_6_4_4_DATA_INTEGRITY_LIFECYCLE.md
docs/reports/TASK_6_4_5_SECURITY_HARDENING_ACCESS_REVIEW.md
docs/reports/TASK_6_4_6_DEPLOYMENT_UPGRADE_READINESS.md
docs/reports/TASK_6_4_7_OPERATIONAL_RUNBOOKS_ACCEPTANCE.md
docs/reports/TASK_7_0_0_ARCHITECTURE_ROADMAP.md
docs/reports/TASK_7_1_2_DOCUMENT_CLASSIFICATION_RETRIEVAL.md
docs/reports/TASK_7_2_1_7_2_2_PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE.md
docs/reports/TASK_7_2_1_EVIDENCE_TO_CONTROL_TRACEABILITY.md
docs/reports/TASK_7_2_2_D_DISCOVERY_REPORT.md
docs/reports/TASK_7_3_1_COMPLIANCE_ASSESSMENT_ENGINE.md
docs/reports/TASK_7_3_2_ASSESSMENT_DECISION_LOGIC.md
docs/reports/TASK_7_3_3_CRITERION_PROVENANCE_AND_COVERAGE.md
docs/reports/TASK_7_4_1_SOA_LIFECYCLE.md
docs/reports/TASK_7_6_1_1_PRE_IMPLEMENTATION_ANALYSIS.md
docs/reports/TASK_7_6_1_2_APPENDICES/A1_src_iso_assistant_services_asset_inventory_service.py
docs/reports/TASK_7_6_1_2_APPENDICES/A2_src_iso_assistant_db_models.py
docs/reports/TASK_7_6_1_2_APPENDICES/A3_ui_asset_inventory.py
docs/reports/TASK_7_6_1_2_APPENDICES/T1_tests_integration_services_test_asset_transaction_integrity.py
docs/reports/TASK_7_6_1_2_APPENDICES/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
docs/reports/TASK_7_6_1_2_COMPLETION_REPORT.md
docs/reports/TASK_7_6_1_2_PRE_IMPLEMENTATION_ANALYSIS.md
docs/reports/TASK_7_6_2_1_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_1_IMPLEMENTATION_PLAN.md
docs/reports/TASK_7_6_2_1_WORKSPACE_DISCOVERY_REPORT.md
docs/reports/TASK_7_6_2_2_A_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_2_A_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_2_B_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_2_B_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_2_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_3_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_3_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_4_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_4_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_2_5_COMPLETION_REPORT.md
docs/reports/TASK_7_6_2_5_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES.zip
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A10_ui_auth.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A1_src_iso_assistant_asset___init__.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A2_src_iso_assistant_asset_contracts.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A3_src_iso_assistant_services_asset_inventory_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A4_ui_asset_inventory.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A5_src_iso_assistant_constants.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A6_src_iso_assistant_db_models.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A7_src_iso_assistant_reports_contracts.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A8_src_iso_assistant_reports_export_renderers.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A9_src_iso_assistant_services_assessment_report_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/M1_src_iso_assistant_db_migrations.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T1_tests_integration_services_test_asset_inventory_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T2_tests_integration_services_test_asset_remediation_service.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T3_tests_unit_reports_test_report_snapshot_7_6_1.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T4_tests_unit_test_migrations.py
docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T5_tests_unit_test_migration_and_safety.py
docs/reports/TASK_7_6_CONSOLIDATED_AUDIT_REPORT.md
docs/reports/TASK_7_7_1_COMPLETION_REPORT.md
docs/reports/TASK_7_7_1_PRE_IMPLEMENTATION_AUDIT.md
docs/reports/TASK_7_7_2_COMPLETION_REPORT.md
docs/reports/TASK_7_7_3_AUDIT_REPORT.md
docs/reports/TASK_7_7_4/APPENDICES/git_verification.md
docs/reports/TASK_7_7_4/APPENDICES/session_state_inventory.md
docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_2_COMPLETION_REPORT.md
docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_3_AUDIT_REPORT.md
docs/reports/TASK_7_7_4/SOURCE_CODE/project_service.py
docs/reports/TASK_7_7_4/SOURCE_CODE/ui_auth.py
docs/reports/TASK_7_7_4/SOURCE_CODE/ui_navigation.py
docs/reports/TASK_7_7_4/TASK_7_7_4_COMPLETION_REPORT.md
docs/reports/TASK_7_7_4/TESTS/test_navigation_targets.py
docs/reports/TASK_7_7_4/TESTS/test_project_service.py
docs/reports/TASK_7_7_4/TEST_RESULTS/test_run.md
docs/reports/TASK_7_7_4_COMPLETION_REPORT.md
docs/reports/TASK_7_7_4_SOURCE_CODE_AND_AUDIT_PACKAGE.md
docs/reports/TASK_7_7_5_FINAL_ACCEPTANCE_AUDIT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/DOCUMENT_SOURCE_INDEX.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/GIT_WORKING_TREE_VERIFICATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/SOURCE_AND_TEST_INVENTORY.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/AUDIT_PACKAGE_COMPLETENESS.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D1_D4_FINAL_RECONCILIATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D2_B_RESIDUAL_RISK.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D3_B_RESIDUAL_RISK.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/ENVIRONMENT_LIMITATIONS.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/TEST_EVIDENCE_RECONCILIATION.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_B_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_C_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_D_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_E_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_F_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_G_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_H_COMPLETION_REPORT.md
docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_I_COMPLETION_REPORT.md
docs/reports/milestone_7_8/MILESTONE_7_8_ARCHITECTURE_PLAN.md
docs/reports/milestone_7_8/MILESTONE_7_8_RISK_REGISTER.md
docs/reports/milestone_7_8/MILESTONE_7_8_TASK_ROADMAP.md
docs/reports/milestone_7_8/MILESTONE_7_8_VERIFICATION_STRATEGY.md
docs/reports/milestone_7_8/MILESTONE_7_8_WORKSTREAMS.md
docs/reports/milestone_7_8/TASK_7_8_0_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_ARCHITECTURE_DECISIONS.md
docs/reports/milestone_7_8/TASK_7_8_1_AUDIT_EVIDENCE.md
docs/reports/milestone_7_8/TASK_7_8_1_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_MIGRATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_MIGRATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_TEST_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_TEST_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_1_R1_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_2_AUDIT_BUNDLE_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_2_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/TASK_7_8_2_COMPLETION_REPORT.md
docs/reports/milestone_7_8/TASK_7_8_2_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_2_TEST_APPENDIX.md
docs/reports/milestone_7_8/TASK_7_8_2_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/audit_appendices/A10_test_workflow_persistence.py
docs/reports/milestone_7_8/audit_appendices/A11_test_workflow_recovery_service.py
docs/reports/milestone_7_8/audit_appendices/A12_test_diagnostics_service.py
docs/reports/milestone_7_8/audit_appendices/A13_test_automation_service.py
docs/reports/milestone_7_8/audit_appendices/A14_test_iso_document_processing_workflow.py
docs/reports/milestone_7_8/audit_appendices/A15_test_database_backup_service.py
docs/reports/milestone_7_8/audit_appendices/A1_db_models.py
docs/reports/milestone_7_8/audit_appendices/A2_db_migrations.py
docs/reports/milestone_7_8/audit_appendices/A3_project_service.py
docs/reports/milestone_7_8/audit_appendices/A4_test_project_integrity.py
docs/reports/milestone_7_8/audit_appendices/A5_test_project_service.py
docs/reports/milestone_7_8/audit_appendices/A6_test_automation_center_service.py
docs/reports/milestone_7_8/audit_appendices/A7_test_document_intelligence_service.py
docs/reports/milestone_7_8/audit_appendices/A8_test_passage_evidence_service.py
docs/reports/milestone_7_8/audit_appendices/A9_test_workflow_history_and_concurrency.py
docs/reports/milestone_7_8/audit_appendices/B1_git_status.txt
docs/reports/milestone_7_8/audit_appendices/B2_git_diffstat.txt
docs/reports/milestone_7_8/audit_appendices/C1_targeted_tests.txt
docs/reports/milestone_7_8/audit_appendices/C2_full_regression.txt
docs/reports/milestone_7_8/audit_appendices/C3_env_failures.txt
docs/reports/milestone_7_8/audit_appendices/D1_inspection.txt
docs/reports/milestone_7_8/audit_appendices/D2_classification.txt
docs/reports/milestone_7_8/r1_appendices/B1_git_status.txt
docs/reports/milestone_7_8/r1_appendices/B2_git_diffstat.txt
docs/reports/milestone_7_8/r1_appendices/C1_targeted.txt
docs/reports/milestone_7_8/r1_appendices/C2_full.txt
docs/reports/milestone_7_8/r1_appendices/D1_migration_index.txt
docs/reports/milestone_7_8/r1_appendices/D2_classification.txt
docs/reports/milestone_7_8/r1_appendices/D3_baseline.txt
docs/reports/milestone_7_8/r1_appendices/R1_A1_project_service.py
docs/reports/milestone_7_8/r1_appendices/R1_A2_db_migrations.py
docs/reports/milestone_7_8/r1_appendices/R1_A3_test_project_service.py
docs/reports/milestone_7_8/r1_appendices/R1_A4_test_project_integrity.py
docs/reports/milestone_7_8/r1_appendices/R1_A5_verification_strategy.md
docs/reports/milestone_7_8/r1_appendices/R1_A6_r1_architecture_decisions.md
docs/reports/milestone_7_8/r1_appendices/R1_A7_r1_completion_report.md
docs/reports/milestone_7_8/reconciliation_appendices/REC_A1_db_models.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A2_db_migrations.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A3_project_service.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A4_test_project_service.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_A5_test_project_integrity.py
docs/reports/milestone_7_8/reconciliation_appendices/REC_B1_git_status_before.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_B2_git_status_after.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_B3_git_status_final.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_C1_targeted_rerun.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D1_archive_inventory.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D2_archive_hashes.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D3_migration_index.txt
docs/reports/milestone_7_8/reconciliation_appendices/REC_D4_classification.txt
docs/reports/milestone_7_8/task_7_8_2_appendices/A1_ui_runtime.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A2_ui_context.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A3_ui_auth.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A4_test_runtime.py
docs/reports/milestone_7_8/task_7_8_2_appendices/A5_test_context.py
docs/reports/milestone_7_8/task_7_8_2_appendices/B1_git_status_final.txt
docs/reports/milestone_7_8/task_7_8_2_appendices/B2_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_2_appendices/C1_full_regression.txt
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_GIT_PRESERVATION.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_TEST_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_2_r1/TASK_7_8_2_R1_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A1_ui_runtime.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A2_ui_context.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A3_ui_auth.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A4_ui_navigation.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A5_test_runtime.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A6_test_context.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/A7_test_navigation_targets.py
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C1_targeted.txt
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C2_full_regression.txt
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C3_failure_details.txt
docs/reports/milestone_7_8/task_7_8_2_r1/appendices/C4_collect_only.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_name_status.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_2_r1/baseline_untracked.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_git_name_status.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_2_r1/final_untracked.txt
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_SOURCE_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_TEST_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_3/TASK_7_8_3_VERIFICATION_APPENDIX.md
docs/reports/milestone_7_8/task_7_8_3/appendices/A1_test_context_isolation.py
docs/reports/milestone_7_8/task_7_8_3/appendices/A2_test_project_switch_isolation_apptest.py
docs/reports/milestone_7_8/task_7_8_3/appendices/C1_full_regression.txt
docs/reports/milestone_7_8/task_7_8_3/appendices/C2_targeted.txt
docs/reports/milestone_7_8/task_7_8_3/appendices/C3_apptest.txt
docs/reports/milestone_7_8/task_7_8_3/final_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_3/final_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C1_git_status_short.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C2_git_diffstat.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C3_git_name_status.txt
docs/reports/milestone_7_8/task_7_8_3_r1/C4_untracked.txt
docs/reports/milestone_7_8/task_7_8_3_r1/TASK_7_8_3_R1_RECONCILIATION_REPORT.md
docs/reports/milestone_7_8/task_7_8_3_r1/TASK_7_8_3_R1_SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A1_collect_only.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/A2_new_tests_collect.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B1_TASK_7_8_2_R1_full_regression.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B2_TASK_7_8_2_R1_failure_details.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B3_TASK_7_8_2_R1_collect_only.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B4_TASK_7_8_3_full_regression.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B5_TASK_7_8_3_targeted.txt
docs/reports/milestone_7_8/task_7_8_3_r1/appendices/B6_TASK_7_8_3_apptest.txt
docs/reports/milestone_7_8/task_7_8_3_r2/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_3_r2/TASK_7_8_3_R2_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A1_COLLECTED_NODE_IDS.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A2_FULL_REGRESSION_NODE_IDS.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A3_NODE_ID_COMPARISON.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A4_DISCREPANCY_ANALYSIS.md
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/A5_RAW_EVIDENCE_REFERENCES.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B1_git_status_before.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B2_git_diffstat_before.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B3_untracked_before.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B5_git_status_after.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B6_git_diffstat_after.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/B7_untracked_after.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C1_collect_verbose.txt
docs/reports/milestone_7_8/task_7_8_3_r2/appendices/C2_module_level_skips.txt
docs/reports/milestone_7_8/task_7_8_4/SHA256_MANIFEST.txt
docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_ARCHITECTURE.md
docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_COMPLETE_AUDIT_BUNDLE.md
docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_COMPLETION_REPORT.md
docs/reports/milestone_7_8/task_7_8_4/appendices/B1_git_status_before.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B2_git_status_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B3_git_diffstat_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B4_git_name_status_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/B5_untracked_after.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C1_targeted_tests.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C2_git_diff_check.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C3_ruff_attempt.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/C4_actual_evaluation.txt
docs/reports/milestone_7_8/task_7_8_4/appendices/S1_verification___init__.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S2_verification_status.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S3_verification_commands.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S4_verification_catalog.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S5_verification_capabilities.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S6_verification_result.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S7_verification_classifier.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S8_verification_evaluator.py
docs/reports/milestone_7_8/task_7_8_4/appendices/S9_verification_regression.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T1_test_catalog.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T2_test_capabilities.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T3_test_result.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T4_test_classifier.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T5_test_evaluator.py
docs/reports/milestone_7_8/task_7_8_4/appendices/T6_test_regression.py
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B1_git_status_before.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B2_git_status_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B3_git_diffstat_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B4_git_name_status_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/B5_untracked_after.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C1_targeted_tests.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C2_git_diff_check.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C3_ruff_attempt.txt
docs/reports/milestone_7_8/task_7_8_4_r1/appendices/C4_actual_evaluation.txt
docs/reports/task_05_6b_evidence_ui_root_cause_report.md
docs/reports/task_05_6b_stabilization_report.md
docs/reports/task_6_3_3/01_python_version.txt
docs/reports/task_6_3_3/02_pytest_version.txt
docs/reports/task_6_3_3/03_pip_list.txt
docs/reports/task_6_3_3/04_collect_exit.txt
docs/reports/task_6_3_3/04_collect_only.txt
docs/reports/task_6_3_3/05_full_exit.txt
docs/reports/task_6_3_3/05_full_run.txt
docs/reports/task_6_3_3/06_failed_tests.txt
docs/reports/task_6_3_3/07_test_files.txt
docs/reports/task_6_3_3/08_test_counts_by_file.txt
docs/reports/task_6_3_3/09_targeted_after_fixes.txt
docs/reports/task_6_3_3/09_targeted_exit.txt
docs/reports/task_6_3_3/10_targeted_after_fixes_2.txt
docs/reports/task_6_3_3/10_targeted_exit.txt
docs/reports/task_6_3_3/11_iso_exit.txt
docs/reports/task_6_3_3/11_iso_workflow.txt
docs/reports/task_6_3_3/12_iso_exit.txt
docs/reports/task_6_3_3/12_iso_workflow_2.txt
docs/reports/task_6_3_3/13_ruff_after_fixes.txt
docs/reports/task_6_3_3/13_ruff_exit.txt
docs/reports/task_6_3_3/14_full_after_fixes.txt
docs/reports/task_6_3_3/14_full_exit.txt
docs/reports/task_6_3_3/15_isolation_forward.txt
docs/reports/task_6_3_3/15_isolation_forward_exit.txt
docs/reports/task_6_3_3/16_isolation_reverse.txt
docs/reports/task_6_3_3/16_isolation_reverse_exit.txt
docs/reports/task_6_3_3/17_isolation_individual.txt
docs/reports/task_6_3_3/17_isolation_individual_exit.txt
docs/reports/task_6_3_3/18_isolation_repeat.txt
docs/reports/task_6_3_3/18_isolation_repeat_exit.txt
docs/reports/task_6_3_3/19_git_status.txt
docs/reports/task_6_3_3/20_gate1_exit.txt
docs/reports/task_6_3_3/20_gate1_unit.txt
docs/reports/task_6_3_3/21_gate2_exit.txt
docs/reports/task_6_3_3/21_gate2_services.txt
docs/reports/task_6_3_3/22_gate3_analysis_automation.txt
docs/reports/task_6_3_3/22_gate3_exit.txt
docs/reports/task_6_3_3/23_gate4_exit.txt
docs/reports/task_6_3_3/23_gate4_reports_risk.txt
docs/reports/task_6_3_3/24_gate5_e2e.txt
docs/reports/task_6_3_3/24_gate5_exit.txt
docs/reports/task_6_3_3/25_full_skip_exit.txt
docs/reports/task_6_3_3/25_full_with_skip_reasons.txt
docs/reports/task_6_3_3/26_failures_by_file.txt
docs/reports/task_6_3_3/27_coverage_exit.txt
docs/reports/task_6_3_3/27_full_coverage.txt
docs/reports/task_6_3_3/28_failure_classification.csv
docs/reports/task_6_3_3/29_ui_rbac.txt
docs/reports/task_6_3_3/29_ui_rbac_exit.txt
docs/reports/task_6_3_3/30_browser_exit.txt
docs/reports/task_6_3_3/30_browser_smoke.txt
docs/reports/task_6_3_3/31_e2e_ui_browser.txt
docs/reports/task_6_3_3/31_e2e_ui_browser_exit.txt
docs/reports/task_6_3_3/32_risk_journey.txt
docs/reports/task_6_3_3/32_risk_journey_exit.txt
docs/reports/task_6_3_3/33_full_after_6_3_4.txt
docs/reports/task_6_3_3/33_full_exit.txt
docs/reports/task_6_3_3/34_gate5_e2e_ui.txt
docs/reports/task_6_3_3/34_gate5_exit.txt
docs/reports/task_6_3_3/35_git_status_6_3_5_baseline.txt
docs/reports/task_6_3_3/36_browser_smoke_baseline_6_3_5.txt
docs/reports/task_6_3_3/36_browser_smoke_exit.txt
docs/reports/task_6_3_5/TASK_6_3_5_BROWSER_USER_JOURNEYS_RBAC_VISUAL_QA_REPORT.md
docs/reports/task_6_3_5/screenshots/01_dashboard.png
docs/reports/task_6_3_5/screenshots/02_evidence_upload.png
docs/reports/task_6_3_5/screenshots/03_workflow_success.png
docs/reports/task_6_3_5/screenshots/04_run_detail.png
docs/reports/task_6_3_5/screenshots/05_finding_review.png
docs/reports/task_6_3_5/screenshots/06_report_detail.png
docs/reports/task_6_3_5/screenshots/07_report_exports.png
docs/reports/task_6_3_5/screenshots/08_risk_created.png
docs/reports/task_6_3_5/screenshots/09_risk_accepted.png
docs/reports/task_6_3_5/screenshots/10_invalid_login.png
docs/reports/task_6_3_5/screenshots/11_auditor_no_upload.png
docs/reports/task_6_3_5/screenshots/12_auditor_risk_denied.png
docs/reports/task_6_3_5/screenshots/13_invalid_workflow_input.png
docs/reports/task_6_3_5/screenshots/20_persisted_document_selected.png
docs/reports/task_6_3_5/screenshots/21_persisted_document_success.png
docs/reports/task_6_3_5/screenshots/22_persisted_document_run_detail.png
docs/reports/task_6_3_5/screenshots/23_persisted_document_finding.png
docs/reports/task_6_3_5/screenshots/24_persisted_document_report.png
docs/reports/task_6_3_5/screenshots/30_document_workspace.png
docs/reports/task_6_3_5/screenshots/31_workspace_to_finding.png
docs/reports/task_6_3_5/screenshots/32_workspace_to_report.png
docs/reports/task_6_3_5/screenshots/33_workspace_to_run.png
docs/reports/task_6_3_5/screenshots/40_read_only_workspace.png
docs/reports/task_6_3_5/streamlit_debug.log
docs/reports/task_6_3_6/TASK_6_3_6_STAGE_0_TRACEABILITY_ARCHITECTURE_DISCOVERY.md
docs/reports/task_6_3_6/TASK_6_3_6_STAGE_1_TRUSTED_DOCUMENT_CONTEXT_IMPLEMENTATION.md
docs/reports/task_6_3_6/TASK_6_3_6_STAGE_2_END_TO_END_VERIFICATION_AND_DATA_INTEGRITY_AUDIT.md
docs/reports/task_6_3_7/TASK_6_3_7_DOCUMENT_CENTRIC_WORKSPACE_AND_NAVIGATION_REPORT.md
docs/reports/task_6_3_7/TASK_6_3_7_STAGE_1_ARCHITECTURE_DISCOVERY_AND_RELATIONSHIP_MAP.md
docs/reports/task_6_3_8/TASK_6_3_8_STAGE_0_OPERATOR_WORKFLOW_DISCOVERY.md
docs/reports/task_6_3_8/TASK_6_3_8_STAGE_1_WORKFLOW_STATE_AND_PROGRESS_READ_MODEL.md
docs/reports/task_6_3_8/TASK_6_3_8_STAGE_2_WORKSPACE_PROGRESS_UI_INTEGRATION.md
docs/reports/task_6_4_1/TASK_6_4_1_STAGE_0_CONFIGURATION_ENVIRONMENT_DEPLOYMENT_DISCOVERY.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_1_LOGGING_FULL_SOURCES.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_2_CORRELATION_FULL_SOURCES.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_3_DIAGNOSTICS_FULL_SOURCES.md
docs/reports/task_6_4_2/TASK_6_4_2_STAGE_4_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_1_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_2_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_1_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_1_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_FULL_SOURCES.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_2_UI.md
docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_3_TESTS.md
docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_1_SOURCE.md
docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_2_TESTS.md
docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_3_DOCS.md
docs/reports/task_7_1_2/01_CHANGED_FILES.md
docs/reports/task_7_1_2/02_TEST_EVIDENCE.md
docs/reports/task_7_1_2/03_MIGRATION_CHECK.md
docs/reports/task_7_2_1/DOC_01_ARCHITECTURE.md
docs/reports/task_7_2_1/SOURCE_01_MODELS.py
docs/reports/task_7_2_1/SOURCE_02_MIGRATIONS.py
docs/reports/task_7_2_1/SOURCE_03_REPOSITORY.py
docs/reports/task_7_2_1/SOURCE_04_CONSTANTS.py
docs/reports/task_7_2_1/SOURCE_05_DB_INIT.py
docs/reports/task_7_2_1/SOURCE_06_PASSAGE_EVIDENCE_SERVICE.py
docs/reports/task_7_2_1/SOURCE_07_DOCUMENT_WORKSPACE_UI.py
docs/reports/task_7_2_1/TEST_01_PASSAGE_EVIDENCE_UNIT.py
docs/reports/task_7_2_1/TEST_02_PASSAGE_EVIDENCE_INTEGRATION.py
docs/reports/task_7_2_1_7_2_2/01_contracts.py
docs/reports/task_7_2_1_7_2_2/02_assessment_report_service.py
docs/reports/task_7_2_1_7_2_2/03_passage_evidence_service.py
docs/reports/task_7_2_1_7_2_2/04_repository.py
docs/reports/task_7_2_1_7_2_2/05_export_renderers.py
docs/reports/task_7_2_1_7_2_2/06_assessment_reports.py
docs/reports/task_7_2_1_7_2_2/07_document_workspace.py
docs/reports/task_7_2_1_7_2_2/08_test_snapshot_provenance.py
docs/reports/task_7_2_1_7_2_2/09_test_snapshot_provenance_integration.py
docs/reports/task_7_2_1_7_2_2/10_test_passage_evidence_service.py
docs/reports/task_7_2_1_7_2_2/11_test_export_renderers.py
docs/reports/task_7_2_1_7_2_2/12_test_e2e_assessment_pipeline.py
docs/reports/task_7_3_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
docs/reports/task_7_3_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
docs/reports/task_7_3_1/DB_MIGRATIONS_SOURCE.md
docs/reports/task_7_3_1/DB_MODELS_SOURCE.md
docs/reports/task_7_3_1/EXPORT_RENDERERS_SOURCE.md
docs/reports/task_7_3_1/GAP_ANALYSIS_SERVICE_SOURCE.md
docs/reports/task_7_3_1/PASSAGE_EVIDENCE_SERVICE_SOURCE.md
docs/reports/task_7_3_1/REPORT_CONTRACTS_SOURCE.md
docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_E2E.md
docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
docs/reports/task_7_3_1/TEST_GAP_ANALYSIS_UNIT.md
docs/reports/task_7_3_1/TEST_PASSAGE_EVIDENCE_UNIT.md
docs/reports/task_7_3_1/UI_ASSESSMENT_REPORTS_SOURCE.md
docs/reports/task_7_3_1/UI_DOCUMENT_WORKSPACE_SOURCE.md
docs/reports/task_7_3_2/DECISION_MATRIX.md
docs/reports/task_7_3_2/MIGRATION_5.md
docs/reports/task_7_3_2/TEST_OUTPUT.md
docs/reports/task_7_3_3/ASSESSMENT_REPORT_SERVICE_SOURCE.md
docs/reports/task_7_3_3/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
docs/reports/task_7_3_3/DB_MIGRATIONS_SOURCE.md
docs/reports/task_7_3_3/DB_MODELS_SOURCE.md
docs/reports/task_7_3_3/EXPORT_RENDERERS_SOURCE.md
docs/reports/task_7_3_3/REPORT_CONTRACTS_SOURCE.md
docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_E2E.md
docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_E2E.md
docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_UNIT.md
docs/reports/task_7_3_3/UI_ASSESSMENT_REPORTS_SOURCE.md
docs/reports/task_7_3_3/UI_DOCUMENT_WORKSPACE_SOURCE.md
docs/reports/task_7_4_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
docs/reports/task_7_4_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
docs/reports/task_7_4_1/DB_MIGRATIONS_SOURCE.md
docs/reports/task_7_4_1/DB_MODELS_SOURCE.md
docs/reports/task_7_4_1/REPORT_CONTRACTS_SOURCE.md
docs/reports/task_7_4_1/SOA_SERVICE_SOURCE.md
docs/reports/task_7_4_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
docs/reports/task_7_4_1/TEST_SOA_ASSESSMENT_INTEGRATION.md
docs/reports/task_7_4_1/TEST_SOA_LIFECYCLE_UNIT.md
docs/reports/task_7_4_1/UI_SOA_PAGE_SOURCE.md
docs/reports/task_7_4_2/TASK_7_4_2_COMPLETION_REPORT.md
docs/reports/task_7_4_2/source_appendices/A10_db_migrations.py
docs/reports/task_7_4_2/source_appendices/A1_soa_implementation_service.py
docs/reports/task_7_4_2/source_appendices/A2_soa_service.py
docs/reports/task_7_4_2/source_appendices/A3_soa_models.py
docs/reports/task_7_4_2/source_appendices/A4_compliance_assessment_service.py
docs/reports/task_7_4_2/source_appendices/A5_assessment_report_service.py
docs/reports/task_7_4_2/source_appendices/A6_document_workspace_service.py
docs/reports/task_7_4_2/source_appendices/A7_report_contracts.py
docs/reports/task_7_4_2/source_appendices/A8_export_renderers.py
docs/reports/task_7_4_2/source_appendices/A9_db_models.py
docs/reports/task_7_4_2/source_appendices/T1_unit_control_implementation_service.py
docs/reports/task_7_4_2/source_appendices/T2_integration_control_implementation_chain.py
docs/reports/task_7_4_2/source_appendices/T3_unit_report_snapshot_7_4_2.py
docs/reports/task_7_4_2/source_appendices/T4_unit_control_implementation_migration.py
docs/reports/task_7_4_3/TASK_7_4_3_COMPLETION_REPORT.md
docs/reports/task_7_4_3/source_appendices/A1_soa_implementation_service.py
docs/reports/task_7_4_3/source_appendices/A2_ui_control_monitoring.py
docs/reports/task_7_4_3/source_appendices/A3_ui_control_monitoring_contracts.py
docs/reports/task_7_4_3/source_appendices/A4_ui_auth.py
docs/reports/task_7_4_3/source_appendices/T1_unit_control_monitoring_service.py
docs/reports/task_7_5_1/TASK_7_5_1_COMPLETION_REPORT.md
docs/reports/task_7_5_1/source_appendices/A1_risk_contracts.py
docs/reports/task_7_5_1/source_appendices/A2_db_models.py
docs/reports/task_7_5_1/source_appendices/A3_db_migrations.py
docs/reports/task_7_5_1/source_appendices/A4_risk_assessment_service.py
docs/reports/task_7_5_1/source_appendices/A5_soa_implementation_service.py
docs/reports/task_7_5_1/source_appendices/A6_assessment_report_service.py
docs/reports/task_7_5_1/source_appendices/A7_report_contracts.py
docs/reports/task_7_5_1/source_appendices/A8_export_renderers.py
docs/reports/task_7_5_1/source_appendices/A9_ui_risk_register.py
docs/reports/task_7_5_1/source_appendices/T1_integration_risk_treatment_effectiveness.py
docs/reports/task_7_5_1/source_appendices/T2_unit_risk_treatment_migration.py
docs/reports/task_7_5_1/source_appendices/T3_unit_report_snapshot_7_5_1.py
docs/reports/task_7_5_1/source_appendices/T4_unit_export_renderers.py
docs/reports/task_7_5_1/source_appendices/T5_integration_e2e_assessment_pipeline.py
docs/reports/task_7_5_2/TASK_7_5_2_COMPLETION_REPORT.md
docs/reports/task_7_5_2/source_appendices/A10_ui_risk_register.py
docs/reports/task_7_5_2/source_appendices/A1_risk_contracts.py
docs/reports/task_7_5_2/source_appendices/A2_db_models.py
docs/reports/task_7_5_2/source_appendices/A3_db_migrations.py
docs/reports/task_7_5_2/source_appendices/A4_risk_assessment_service.py
docs/reports/task_7_5_2/source_appendices/A5_soa_implementation_service.py
docs/reports/task_7_5_2/source_appendices/A6_soa_service.py
docs/reports/task_7_5_2/source_appendices/A7_report_contracts.py
docs/reports/task_7_5_2/source_appendices/A8_assessment_report_service.py
docs/reports/task_7_5_2/source_appendices/A9_export_renderers.py
docs/reports/task_7_5_2/source_appendices/T1_integration_risk_review_workflow_service.py
docs/reports/task_7_5_2/source_appendices/T2_unit_risk_treatment_migration.py
docs/reports/task_7_5_3/TASK_7_5_3_COMPLETION_REPORT.md
docs/reports/task_7_5_3/source_appendices/A1_risk_contracts.py
docs/reports/task_7_5_3/source_appendices/A2_db_models.py
docs/reports/task_7_5_3/source_appendices/A3_db_migrations.py
docs/reports/task_7_5_3/source_appendices/A4_risk_assessment_service.py
docs/reports/task_7_5_3/source_appendices/A5_risk_governance_service.py
docs/reports/task_7_5_3/source_appendices/A6_report_contracts.py
docs/reports/task_7_5_3/source_appendices/A7_assessment_report_service.py
docs/reports/task_7_5_3/source_appendices/A8_export_renderers.py
docs/reports/task_7_5_3/source_appendices/A9_ui_risk_register.py
docs/reports/task_7_5_3/source_appendices/T1_integration_risk_governance_service.py
docs/reports/task_7_5_3/source_appendices/T2_unit_risk_treatment_migration.py
docs/reports/task_7_5_3/source_appendices/T3_unit_report_snapshot_7_5_3.py
docs/reports/task_7_6_1/TASK_7_6_1_COMPLETION_REPORT.md
docs/reports/task_7_6_1/source_appendices.zip
docs/reports/task_7_6_1/source_appendices/A1_src_iso_assistant_asset_contracts.py
docs/reports/task_7_6_1/source_appendices/A2_src_iso_assistant_asset___init__.py
docs/reports/task_7_6_1/source_appendices/A3_src_iso_assistant_services_asset_inventory_service.py
docs/reports/task_7_6_1/source_appendices/A4_ui_asset_inventory.py
docs/reports/task_7_6_1/source_appendices/A5_constants_asset_enums.py
docs/reports/task_7_6_1/source_appendices/A6_models_asset_tables.py
docs/reports/task_7_6_1/source_appendices/A7_migrations_asset_inventory.py
docs/reports/task_7_6_1/source_appendices/T1_tests_integration_services_test_asset_inventory_service.py
docs/reports/task_7_6_1/source_appendices/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
docs/reports/task_7_6_1_1/TASK_7_6_1_1_COMPLETION_REPORT.md
docs/reports/task_7_6_1_1/source_appendices/A1_src_iso_assistant_services_asset_inventory_service.py
docs/reports/task_7_6_1_1/source_appendices/A2_src_iso_assistant_asset_contracts.py
docs/reports/task_7_6_1_1/source_appendices/A3_ui_asset_inventory.py
docs/reports/task_7_6_1_1/source_appendices/T1_tests_integration_services_test_asset_remediation_service.py
docs/reports/task_7_6_2_2_a_appendices/A1_journey_contracts.py
docs/reports/task_7_6_2_2_a_appendices/A2_journey_errors.py
docs/reports/task_7_6_2_2_a_appendices/A3_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_a_appendices/A4_db_models.py
docs/reports/task_7_6_2_2_a_appendices/A5_db_migrations.py
docs/reports/task_7_6_2_2_a_appendices/A6_constants.py
docs/reports/task_7_6_2_2_a_appendices/T1_test_journey_contracts.py
docs/reports/task_7_6_2_2_a_appendices/T2_test_journey_transitions.py
docs/reports/task_7_6_2_2_a_appendices/T3_test_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_a_appendices/T4_test_journey_orchestrator_hardening.py
docs/reports/task_7_6_2_2_appendices/A1_journey__init__.py
docs/reports/task_7_6_2_2_appendices/A2_journey_contracts.py
docs/reports/task_7_6_2_2_appendices/A3_journey_errors.py
docs/reports/task_7_6_2_2_appendices/A4_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_appendices/T1_test_journey_contracts.py
docs/reports/task_7_6_2_2_appendices/T2_test_journey_transitions.py
docs/reports/task_7_6_2_2_appendices/T3_test_journey_orchestrator_service.py
docs/reports/task_7_6_2_2_b_appendices/D1_stage_sequence.diff.md
docs/reports/task_7_6_2_2_b_appendices/D2_j9_risk_gate.diff.md
docs/reports/task_7_6_2_2_b_appendices/D3_j6_evidence_gate.diff.md
docs/reports/task_7_6_2_2_b_appendices/D4_j8_human_review.diff.md
docs/reports/task_7_6_2_2_b_appendices/T1_regression_tests.diff.md
docs/reports/task_7_6_2_3_appendices/D1_sidebar.diff.md
docs/reports/task_7_6_2_3_appendices/D2_dispatch.diff.md
docs/reports/task_7_6_2_3_appendices/D3_helpers.diff.md
docs/reports/task_7_6_2_3_appendices/D4_workspace.diff.md
docs/reports/task_7_6_2_3_appendices/T1_tests.diff.md
docs/reports/task_7_6_2_4_appendices/D1_project_context.diff.md
docs/reports/task_7_6_2_4_appendices/D2_start_preselect.diff.md
docs/reports/task_7_6_2_4_appendices/D3_open_page_context.diff.md
docs/reports/task_7_6_2_4_appendices/D4_helpers.diff.md
docs/reports/task_7_6_2_4_appendices/T1_tests.diff.md
docs/reports/task_7_6_2_5_appendices/D1_orchestrator_fix.md
docs/reports/task_7_6_2_5_appendices/T1_acceptance_run.txt
isolation_test.py
src.zip
src/iso_assistant/analysis/__init__.py
src/iso_assistant/analysis/analyzer_adapter.py
src/iso_assistant/analysis/collector.py
src/iso_assistant/analysis/context.py
src/iso_assistant/analysis/contracts.py
src/iso_assistant/analysis/engine.py
src/iso_assistant/analysis/errors.py
src/iso_assistant/analysis/findings.py
src/iso_assistant/analysis/persistence.py
src/iso_assistant/analysis/profile.py
src/iso_assistant/asset/__init__.py
src/iso_assistant/asset/contracts.py
src/iso_assistant/automation/bootstrap.py
src/iso_assistant/automation/contracts.py
src/iso_assistant/automation/errors.py
src/iso_assistant/automation/execution/__init__.py
src/iso_assistant/automation/execution/errors.py
src/iso_assistant/automation/execution/input_resolver.py
src/iso_assistant/automation/execution/observer.py
src/iso_assistant/automation/execution/sequential_executor.py
src/iso_assistant/automation/execution/state.py
src/iso_assistant/automation/registry/__init__.py
src/iso_assistant/automation/registry/task_registry.py
src/iso_assistant/automation/src.zip
src/iso_assistant/automation/tasks/__init__.py
src/iso_assistant/automation/tasks/iso27001/__init__.py
src/iso_assistant/automation/tasks/iso27001/backup.py
src/iso_assistant/automation/tasks/iso27001/document_analysis.py
src/iso_assistant/automation/tasks/iso27001/document_chunk.py
src/iso_assistant/automation/tasks/iso27001/document_extraction.py
src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py
src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py
src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py
src/iso_assistant/automation/workflow/__init__.py
src/iso_assistant/automation/workflow/compiler.py
src/iso_assistant/automation/workflow/errors.py
src/iso_assistant/automation/workflow/models.py
src/iso_assistant/automation/workflow/validation.py
src/iso_assistant/automation/workflows/__init__.py
src/iso_assistant/automation/workflows/iso27001.py
src/iso_assistant/backup_cli.py
src/iso_assistant/db/migrations.py
src/iso_assistant/db/workflow_repository.py
src/iso_assistant/journey/__init__.py
src/iso_assistant/journey/contracts.py
src/iso_assistant/journey/errors.py
src/iso_assistant/llm/__init__.py
src/iso_assistant/llm/contracts.py
src/iso_assistant/llm/exceptions.py
src/iso_assistant/llm/fake.py
src/iso_assistant/llm/ollama_adapter.py
src/iso_assistant/llm/openai_adapter.py
src/iso_assistant/reports/__init__.py
src/iso_assistant/reports/contracts.py
src/iso_assistant/reports/export_contracts.py
src/iso_assistant/reports/export_renderers.py
src/iso_assistant/risk/__init__.py
src/iso_assistant/risk/contracts.py
src/iso_assistant/risk/profiles.py
src/iso_assistant/runtime/__init__.py
src/iso_assistant/runtime/composition.py
src/iso_assistant/services/assessment_report_export_service.py
src/iso_assistant/services/assessment_report_service.py
src/iso_assistant/services/asset_inventory_service.py
src/iso_assistant/services/automation_center_service.py
src/iso_assistant/services/automation_service.py
src/iso_assistant/services/backup_operations_service.py
src/iso_assistant/services/backup_restore_app_service.py
src/iso_assistant/services/backup_set_service.py
src/iso_assistant/services/compliance_assessment_service.py
src/iso_assistant/services/data_integrity_app_service.py
src/iso_assistant/services/data_integrity_service.py
src/iso_assistant/services/data_lifecycle_service.py
src/iso_assistant/services/database_backup_service.py
src/iso_assistant/services/diagnostics_service.py
src/iso_assistant/services/document_intelligence_service.py
src/iso_assistant/services/document_taxonomy.py
src/iso_assistant/services/document_workspace_service.py
src/iso_assistant/services/findings_service.py
src/iso_assistant/services/journey_orchestrator_service.py
src/iso_assistant/services/passage_evidence_service.py
src/iso_assistant/services/project_service.py
src/iso_assistant/services/readiness_service.py
src/iso_assistant/services/restore_activation_service.py
src/iso_assistant/services/restore_staging_service.py
src/iso_assistant/services/risk_assessment_service.py
src/iso_assistant/services/risk_governance_service.py
src/iso_assistant/services/upgrade_service.py
src/iso_assistant/services/workflow_history_service.py
src/iso_assistant/services/workflow_persistence_observer.py
src/iso_assistant/services/workflow_recovery_service.py
src/iso_assistant/soa/implementation_service.py
src/iso_assistant/utils/correlation.py
src/iso_assistant/verification/__init__.py
src/iso_assistant/verification/capabilities.py
src/iso_assistant/verification/catalog.py
src/iso_assistant/verification/classifier.py
src/iso_assistant/verification/commands.py
src/iso_assistant/verification/evaluator.py
src/iso_assistant/verification/regression.py
src/iso_assistant/verification/result.py
src/iso_assistant/verification/status.py
tasks/TASK_6.1.1_REPORT.md
tasks/TASK_6.2.1_REPORT.md
tasks/TASK_6.2.5_R1_AUDIT_FIX_REPORT.md
tasks/TASK_6.2.5_R1_REPORT.md
tasks/TASK_6.2.5_R1_SERIALIZER_FIX_REPORT.md
tasks/TASK_6.2.5_REPORT.md
tasks/TASK_6.3.1-R1-FINAL_REPORT.md
tasks/TASK_6.3.1-R1_REPORT.md
tasks/TASK_6.3.1_REPORT.md
tasks/TASK_6.3.2_REPORT.md
tasks/TASK_6.3.3-R1-AUDIT-FIX_REPORT.md
tasks/TASK_6.3.3-R1_REPORT.md
tasks/TASK_6.3.3_REPORT.md
tasks/TASK_6.3.4_REPORT.md
tasks/TASK_6.3.5_REPORT.md
tasks/TASK_6.4.1_R2_AUDIT.md
tasks/TASK_6.4.1_R3_REPORT.md
tasks/TASK_6.4.1_R4_REPORT.md
tasks/TASK_6.4.1_REPORT.md
tasks/TASK_6.4.2_REPORT.md
tasks/TASK_6.4.3_AUDIT_PACKAGE.md
tasks/TASK_6.4.3_R1_REPORT.md
tasks/TASK_6.4.3_R2_REPORT.md
tasks/TASK_6.4.3_REPORT.md
tasks/TASK_6.4.4_R1_REPORT.md
tasks/TASK_6.4.4_R2_REPORT.md
tasks/TASK_6.4.4_R3_REPORT.md
tasks/TASK_6.4.4_R3_SOURCE_AUDIT.md
tasks/TASK_6.4.4_R4_REPORT.md
tasks/TASK_6.4.4_REPORT.md
tasks/TASK_6.5.1_REPORT.md
tasks/TASK_6.5.2_R1_REPORT.md
tasks/TASK_6.5.2_REPORT.md
tasks/TASK_6.5.3_R1_REPORT.md
tasks/TASK_6.5.3_R2_REPORT.md
tasks/TASK_6.5.3_REPORT.md
tasks/TASK_6.5.4_R1_REPORT.md
tasks/TASK_6.5.4_R1_VERIFY_REPORT.md
tasks/TASK_6.5.4_REPORT.md
tasks/TASK_6.5.5_R1_REPORT.md
tasks/TASK_6.5.5_R2_REPORT.md
tasks/TASK_6.5.5_REPORT.md
tasks/TASK_6.5.6_R1_REPORT.md
tasks/TASK_6.5.6_R1_SOURCE_AUDIT_REPORT.md
tasks/TASK_6.5.6_R1_TEST_SOURCES.md
tasks/TASK_6.5.6_R1_VERIFY_REPORT.md
tasks/TASK_6.5.6_R2_FIX_REPORT.md
tasks/TASK_6.5.6_R2_REPORT.md
tasks/TASK_6.5.6_REPORT.md
tests/fixtures/llm_evaluation/README.md
tests/fixtures/llm_evaluation/__init__.py
tests/fixtures/llm_evaluation/iso_access_control_sample.json
tests/fixtures/llm_evaluation/iso_incident_management_sample.json
tests/fixtures/llm_evaluation/iso_policy_sample.json
tests/fixtures/llm_evaluation/metrics.py
tests/integration/analysis/test_semantic_workflow.py
tests/integration/automation/__init__.py
tests/integration/automation/sample_iso_doc.txt
tests/integration/automation/tasks/__init__.py
tests/integration/automation/tasks/test_document_analysis_workflow.py
tests/integration/automation/tasks/test_document_extraction_workflow.py
tests/integration/automation/tasks/test_document_text_chunking_workflow.py
tests/integration/automation/tasks/test_document_text_preparation_workflow.py
tests/integration/automation/test_iso_document_processing_workflow.py
tests/integration/automation/test_iso_workflow.py
tests/integration/browser/__init__.py
tests/integration/browser/test_backup_restore_browser_journeys.py
tests/integration/browser/test_streamlit_browser_smoke.py
tests/integration/browser/test_task_6_3_5_browser_journeys.py
tests/integration/compliance_workspace/_journey_fixtures.py
tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py
tests/integration/compliance_workspace/test_full_journey.py
tests/integration/compliance_workspace/test_journey_human_gates.py
tests/integration/compliance_workspace/test_journey_project_isolation.py
tests/integration/compliance_workspace/test_journey_recovery.py
tests/integration/compliance_workspace/test_journey_transaction_integrity.py
tests/integration/llm/__init__.py
tests/integration/llm/test_llm_evaluation_regression.py
tests/integration/llm/test_openai_adapter_integration.py
tests/integration/llm_live/__init__.py
tests/integration/llm_live/conftest.py
tests/integration/llm_live/test_openai_live_integration.py
tests/integration/services/test_assessment_report_export_service.py
tests/integration/services/test_assessment_report_service.py
tests/integration/services/test_asset_inventory_service.py
tests/integration/services/test_asset_remediation_service.py
tests/integration/services/test_asset_transaction_integrity.py
tests/integration/services/test_compliance_assessment_report_integration.py
tests/integration/services/test_document_intelligence_service.py
tests/integration/services/test_document_workspace_service.py
tests/integration/services/test_findings_persistence.py
tests/integration/services/test_journey_orchestrator_hardening.py
tests/integration/services/test_journey_orchestrator_service.py
tests/integration/services/test_journey_stage_integrity.py
tests/integration/services/test_passage_evidence_service.py
tests/integration/services/test_project_integrity.py
tests/integration/services/test_risk_assessment_service.py
tests/integration/services/test_risk_governance_service.py
tests/integration/services/test_risk_monitoring_service.py
tests/integration/services/test_risk_review_workflow_service.py
tests/integration/services/test_risk_treatment_effectiveness_service.py
tests/integration/services/test_snapshot_provenance_integration.py
tests/integration/services/test_source_locations.py
tests/integration/services/test_stage2_document_traceability.py
tests/integration/test_assessment_reports_ui.py
tests/integration/test_backup_cli.py
tests/integration/test_backup_operations_service.py
tests/integration/test_backup_restore_ui.py
tests/integration/test_backup_restore_workspace.py
tests/integration/test_backup_set_service.py
tests/integration/test_compliance_assessment_e2e.py
tests/integration/test_control_implementation_chain.py
tests/integration/test_criterion_provenance_e2e.py
tests/integration/test_data_integrity_ui.py
tests/integration/test_data_integrity_workspace.py
tests/integration/test_deployment_upgrade.py
tests/integration/test_e2e_assessment_pipeline.py
tests/integration/test_findings_review_ui.py
tests/integration/test_operational_acceptance.py
tests/integration/test_restore_activation_service.py
tests/integration/test_restore_staging_service.py
tests/integration/test_risk_e2e_journey.py
tests/integration/test_risk_register_ui.py
tests/integration/test_soa_assessment_integration.py
tests/integration/test_task_05_6a_streamlit_shell.py
tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
tests/integration/test_task_05_6b_evidence_ui.py
tests/integration/test_task_6_3_8_operator_journey.py
tests/integration/test_ui_rbac.py
tests/integration/ui/test_compliance_workspace.py
tests/integration/ui/test_create_project_ui.py
tests/integration/ui/test_navigation_ui.py
tests/integration/ui/test_project_switch_isolation_apptest.py
tests/unit/analysis/test_analyzer_adapter.py
tests/unit/analysis/test_contracts.py
tests/unit/analysis/test_engine.py
tests/unit/analysis/test_persistence.py
tests/unit/analysis/test_profile.py
tests/unit/automation/__init__.py
tests/unit/automation/bootstrap/test_bootstrap.py
tests/unit/automation/execution/test_input_resolver.py
tests/unit/automation/execution/test_observer_contracts.py
tests/unit/automation/execution/test_observer_integration.py
tests/unit/automation/execution/test_sequential_executor.py
tests/unit/automation/execution/test_state.py
tests/unit/automation/tasks/__init__.py
tests/unit/automation/tasks/test_document_analysis_handler.py
tests/unit/automation/tasks/test_document_extraction_handler.py
tests/unit/automation/tasks/test_document_text_chunking_handler.py
tests/unit/automation/tasks/test_document_text_preparation_handler.py
tests/unit/automation/tasks/test_llm_document_analyzer.py
tests/unit/automation/test_task_registry.py
tests/unit/automation/workflow/test_compiler.py
tests/unit/automation/workflow/test_dag_validation.py
tests/unit/automation/workflow/test_input_mapping.py
tests/unit/automation/workflow/test_workflow_errors.py
tests/unit/automation/workflow/test_workflow_models.py
tests/unit/journey/test_journey_contracts.py
tests/unit/journey/test_journey_transitions.py
tests/unit/llm/__init__.py
tests/unit/llm/test_contracts.py
tests/unit/llm/test_evaluation_dataset.py
tests/unit/llm/test_exceptions.py
tests/unit/llm/test_fake.py
tests/unit/llm/test_ollama_adapter.py
tests/unit/llm/test_openai_adapter.py
tests/unit/reports/test_export_renderers.py
tests/unit/reports/test_report_snapshot_7_4_2.py
tests/unit/reports/test_report_snapshot_7_5_1.py
tests/unit/reports/test_report_snapshot_7_5_3.py
tests/unit/reports/test_report_snapshot_7_6_1.py
tests/unit/reports/test_report_snapshot_builder.py
tests/unit/reports/test_snapshot_provenance.py
tests/unit/risk/test_risk_profiles.py
tests/unit/runtime/__init__.py
tests/unit/runtime/test_composition.py
tests/unit/runtime/test_default_analyzer.py
tests/unit/services/test_compliance_assessment_service.py
tests/unit/services/test_criterion_provenance.py
tests/unit/services/test_findings_service.py
tests/unit/services/test_project_service.py
tests/unit/test_ai_provider_selection.py
tests/unit/test_ai_schema_migration.py
tests/unit/test_authentication.py
tests/unit/test_automation_center_service.py
tests/unit/test_automation_service.py
tests/unit/test_backup_cli.py
tests/unit/test_backup_operations_service.py
tests/unit/test_backup_restore_app_service.py
tests/unit/test_backup_set_service.py
tests/unit/test_bootstrap.py
tests/unit/test_cli_startup.py
tests/unit/test_config.py
tests/unit/test_config_safety.py
tests/unit/test_control_implementation_migration.py
tests/unit/test_control_implementation_service.py
tests/unit/test_control_mapping.py
tests/unit/test_control_monitoring_service.py
tests/unit/test_correlation.py
tests/unit/test_data_integrity_app_service.py
tests/unit/test_data_integrity_service.py
tests/unit/test_data_lifecycle_service.py
tests/unit/test_database_backup_service.py
tests/unit/test_diagnostics_cli.py
tests/unit/test_diagnostics_runtime_smoke.py
tests/unit/test_diagnostics_service.py
tests/unit/test_document_intelligence_service.py
tests/unit/test_domain_config.py
tests/unit/test_e2e08_cleanup_helpers.py
tests/unit/test_e2e08_runtime_context.py
tests/unit/test_e2e08_smoke.py
tests/unit/test_e2e_harness_integrity.py
tests/unit/test_export_download_path.py
tests/unit/test_gap_analysis_service.py
tests/unit/test_helpers.py
tests/unit/test_identity_models.py
tests/unit/test_logging.py
tests/unit/test_migrations.py
tests/unit/test_ollama_provider.py
tests/unit/test_passage_evidence_service.py
tests/unit/test_provenance_extraction.py
tests/unit/test_readiness_service.py
tests/unit/test_restore_activation_service.py
tests/unit/test_restore_staging_service.py
tests/unit/test_risk_treatment_migration.py
tests/unit/test_security_regression.py
tests/unit/test_soa_lifecycle.py
tests/unit/test_task_05_4_ai_integrity.py
tests/unit/test_task_05_5_db_integrity.py
tests/unit/test_task_05_6b_e2e_34_session_revocation.py
tests/unit/test_upgrade_service.py
tests/unit/test_user_context_factory.py
tests/unit/test_user_management.py
tests/unit/test_user_management_cli.py
tests/unit/test_workflow_correlation.py
tests/unit/test_workflow_history_and_concurrency.py
tests/unit/test_workflow_persistence.py
tests/unit/test_workflow_recovery_service.py
tests/unit/ui/test_compliance_workspace_helpers.py
tests/unit/ui/test_context.py
tests/unit/ui/test_context_isolation.py
tests/unit/ui/test_navigation_targets.py
tests/unit/ui/test_runtime.py
tests/unit/verification/test_capabilities.py
tests/unit/verification/test_catalog.py
tests/unit/verification/test_classifier.py
tests/unit/verification/test_evaluator.py
tests/unit/verification/test_regression.py
tests/unit/verification/test_result.py
ui/assessment_reports.py
ui/asset_inventory.py
ui/automation_center.py
ui/backup_restore.py
ui/compliance_workspace.py
ui/compliance_workspace_helpers.py
ui/context.py
ui/control_monitoring.py
ui/control_monitoring_contracts.py
ui/data_integrity.py
ui/document_workspace.py
ui/findings_review.py
ui/navigation.py
ui/risk_register.py
ui/runtime.py
```text

## PART 8 — SHA-256 Manifest

Source: `SHA256_MANIFEST.txt` (included verbatim).

The consolidated file itself is not listed in its own manifest: a manifest cannot
contain its own hash without changing that hash. Its SHA-256 is reported in the
Consolidation Completion Report and in the Kilo final response.

```text
TASK 7.8.4-R1 SHA-256 MANIFEST
Generated: 
2026-12-01T20:01:05+02:00
Algorithm: SHA256 (uppercase hex)
Files: 
26
Note: this manifest file itself is intentionally excluded.

1D39C18CDE9E2CD7B352E3DFA338DF2C98351CA7E9DC5FA884322DDE86174EC3	appendices\B1_git_status_before.txt
1D39C18CDE9E2CD7B352E3DFA338DF2C98351CA7E9DC5FA884322DDE86174EC3	appendices\B2_git_status_after.txt
1ABBC408B84C00476F240E3244A80C001C21885C580DC8686DAFD574BD86577A	appendices\B3_git_diffstat_after.txt
D263EAD9B4F8EBE87EF14E0B07FD6B23574DDDF7616507B9D1D222872B9CF86E	appendices\B4_git_name_status_after.txt
54E878E20C4D06F407EF307E5B9C1F222DB1413DF95A6066011B59454F698E29	appendices\B5_untracked_after.txt
084072F18185C66A35692FA2F1D66CC79DE52E9130039597D7FAF284AFB41B7D	appendices\C1_targeted_tests.txt
2A76B3875214EF2D1B52EAFD1E8AC6B6028601F5986EF298E2F542ECCB72269D	appendices\C2_git_diff_check.txt
40C724437AD774D2CAEBCA781A87FEB06158DEFEDFA4ABBD0830AC6539B4E062	appendices\C3_ruff_attempt.txt
9F4CE94BD4C05301AE049D355E338B010F23208AF763BD4C1CA3928068249CCC	appendices\C4_actual_evaluation.txt
2D481AF400E20790A253C9D2CB9522867F97036AB96B2CF4EE9460DA5F4C1420	appendices\S1_verification___init__.py
2C3077EC734A7FF929613B1CEE575090EBD03FF34241BBBFA6CF696CA1FF603B	appendices\S2_verification_status.py
C3B3CA62DDC798054D9E9CE4EB3717B526CF768608322227332DF37F663547E6	appendices\S3_verification_commands.py
C4CFAF58BBA0DD1674375ADF08C9C91D70822C79C23EDC0A40615386BBD137C4	appendices\S4_verification_catalog.py
8BF2C738E220A2B74A1BB85C8375AEAE9D5B58A466D9569FACCDB6DC977F458C	appendices\S5_verification_capabilities.py
8CB3631BCBA4D43D2D2319D40B45258C680D0163C9A7E2F9E3203694EAEAFB5A	appendices\S6_verification_result.py
E6B6395C5012EF0C1DA4095303BD0D481E1DBBB4B11FBC713CEBCB1CF19E1B94	appendices\S7_verification_classifier.py
23498703E9CED28981B3CE3C99A9BF31D1134B3B277334A63D9771A434E3B6DC	appendices\S8_verification_evaluator.py
446078A135DEF0238AF9200D65C9E297744D33B43642DC177323388D5A69D7E8	appendices\S9_verification_regression.py
B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4	appendices\T1_test_catalog.py
7B28A79CE8F31F362F3CDA85FF3CCAB7F595B662DB1373128E85F8694D8C5C79	appendices\T2_test_capabilities.py
E2D4C44F6C72922D875C82C7A72D15E2A350AA0764F6B46C0CF8A89F0F89F1BD	appendices\T3_test_result.py
DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248	appendices\T4_test_classifier.py
271DD7C88A12EADEA9C96F7536F51C53DEDAB835D6164EE425DCECF00FE87809	appendices\T5_test_evaluator.py
EE606D675D1DC5D0959441ABCB641BC74C701C5EE38494E17FB4FEC5086C4D4F	appendices\T6_test_regression.py
5AB961E5B9A68143CC854C440B3C1461E77A3FF997125361BDF254575917C851	TASK_7_8_4_R1_ARCHITECTURE.md
00E334D2C73ED9C7DD3EF2F1438DD03542FB2DE3483B9795693A0506E1C80FFA	TASK_7_8_4_R1_COMPLETION_REPORT.md
```text

## PART 9 — Consolidation Integrity Report

| Artifact | Original SHA-256 | Included | Complete | Verified |
|----------|------------------|----------|----------|----------|
| S1 — src/iso_assistant/verification/__init__.py | `2D481AF400E20790A253C9D2CB9522867F97036AB96B2CF4EE9460DA5F4C1420` | YES | YES | YES |
| S2 — src/iso_assistant/verification/status.py | `2C3077EC734A7FF929613B1CEE575090EBD03FF34241BBBFA6CF696CA1FF603B` | YES | YES | YES |
| S3 — src/iso_assistant/verification/commands.py | `C3B3CA62DDC798054D9E9CE4EB3717B526CF768608322227332DF37F663547E6` | YES | YES | YES |
| S4 — src/iso_assistant/verification/catalog.py | `C4CFAF58BBA0DD1674375ADF08C9C91D70822C79C23EDC0A40615386BBD137C4` | YES | YES | YES |
| S5 — src/iso_assistant/verification/capabilities.py | `8BF2C738E220A2B74A1BB85C8375AEAE9D5B58A466D9569FACCDB6DC977F458C` | YES | YES | YES |
| S6 — src/iso_assistant/verification/result.py | `8CB3631BCBA4D43D2D2319D40B45258C680D0163C9A7E2F9E3203694EAEAFB5A` | YES | YES | YES |
| S7 — src/iso_assistant/verification/classifier.py | `E6B6395C5012EF0C1DA4095303BD0D481E1DBBB4B11FBC713CEBCB1CF19E1B94` | YES | YES | YES |
| S8 — src/iso_assistant/verification/evaluator.py | `23498703E9CED28981B3CE3C99A9BF31D1134B3B277334A63D9771A434E3B6DC` | YES | YES | YES |
| S9 — src/iso_assistant/verification/regression.py | `446078A135DEF0238AF9200D65C9E297744D33B43642DC177323388D5A69D7E8` | YES | YES | YES |
| T1 — tests/unit/verification/test_catalog.py | `B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4` | YES | YES | YES |
| T2 — tests/unit/verification/test_capabilities.py | `7B28A79CE8F31F362F3CDA85FF3CCAB7F595B662DB1373128E85F8694D8C5C79` | YES | YES | YES |
| T3 — tests/unit/verification/test_result.py | `E2D4C44F6C72922D875C82C7A72D15E2A350AA0764F6B46C0CF8A89F0F89F1BD` | YES | YES | YES |
| T4 — tests/unit/verification/test_classifier.py | `DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248` | YES | YES | YES |
| T5 — tests/unit/verification/test_evaluator.py | `271DD7C88A12EADEA9C96F7536F51C53DEDAB835D6164EE425DCECF00FE87809` | YES | YES | YES |
| T6 — tests/unit/verification/test_regression.py | `EE606D675D1DC5D0959441ABCB641BC74C701C5EE38494E17FB4FEC5086C4D4F` | YES | YES | YES |
| C1 — appendices/C1_targeted_tests.txt | `084072F18185C66A35692FA2F1D66CC79DE52E9130039597D7FAF284AFB41B7D` | YES | YES | YES |
| C2 — appendices/C2_git_diff_check.txt | `2A76B3875214EF2D1B52EAFD1E8AC6B6028601F5986EF298E2F542ECCB72269D` | YES | YES | YES |
| C3 — appendices/C3_ruff_attempt.txt | `40C724437AD774D2CAEBCA781A87FEB06158DEFEDFA4ABBD0830AC6539B4E062` | YES | YES | YES |
| C4 — appendices/C4_actual_evaluation.txt | `9F4CE94BD4C05301AE049D355E338B010F23208AF763BD4C1CA3928068249CCC` | YES | YES | YES |
| B1 — appendices/B1_git_status_before.txt | `1D39C18CDE9E2CD7B352E3DFA338DF2C98351CA7E9DC5FA884322DDE86174EC3` | YES | YES | YES |
| B2 — appendices/B2_git_status_after.txt | `1D39C18CDE9E2CD7B352E3DFA338DF2C98351CA7E9DC5FA884322DDE86174EC3` | YES | YES | YES |
| B3 — appendices/B3_git_diffstat_after.txt | `1ABBC408B84C00476F240E3244A80C001C21885C580DC8686DAFD574BD86577A` | YES | YES | YES |
| B4 — appendices/B4_git_name_status_after.txt | `D263EAD9B4F8EBE87EF14E0B07FD6B23574DDDF7616507B9D1D222872B9CF86E` | YES | YES | YES |
| B5 — appendices/B5_untracked_after.txt | `54E878E20C4D06F407EF307E5B9C1F222DB1413DF95A6066011B59454F698E29` | YES | YES | YES |
| PART2 — TASK_7_8_4_R1_COMPLETION_REPORT.md | `00E334D2C73ED9C7DD3EF2F1438DD03542FB2DE3483B9795693A0506E1C80FFA` | YES | YES | YES |
| PART3 — TASK_7_8_4_R1_ARCHITECTURE.md | `5AB961E5B9A68143CC854C440B3C1461E77A3FF997125361BDF254575917C851` | YES | YES | YES |
| MANIFEST — SHA256_MANIFEST.txt | `07038ABA44A70375796539925EAE62F1ACC1FE8383D8691DB300C82EF3BBE6AF` | YES | YES | YES |

- Source artifacts discovered: 27
- Artifacts included: 27
- Artifacts fully verified: 27
- Missing artifacts: 0
- SHA-256 mismatches: 0
- Consolidation errors: 0

No placeholder markers (`[content omitted]`, `same as above`, standalone `...`)
are used; every artifact is embedded in full between explicit boundaries.

## Consolidation Completion Report

| Field | Value |
|-------|-------|
| Final path | `docs/reports/milestone_7_8/task_7_8_4_r1/TASK_7_8_4_R1_COMPLETE_AUDIT_BUNDLE.md` |
| Size | 214438 bytes |
| Lines | 5045 |
| Source artifacts discovered | 27 |
| Source files | 9 |
| Test files | 6 |
| Log files | 4 |
| Git evidence files | 5 |
| SHA-256 verified | 27 |
| Errors | 0 |
| Missing artifacts | 0 |
| git diff --check | 0 (clean) |
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Source code/test changes | NONE beyond the R1 remediation |
| Commit/push | NONE |

