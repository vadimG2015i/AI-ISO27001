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
    normalize_error_category,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import GateResult, TestCounts
from iso_assistant.verification.status import EvidenceStatus, RootCause

__all__ = [
    "DEFAULT_CATALOG",
    "AcceptanceDecision",
    "CapabilityCheck",
    "CapabilityKind",
    "CapabilityReport",
    "CapabilityRequirement",
    "CapabilityState",
    "CommandSpec",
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
    "normalize_error_category",
    "parse_summary_line",
    "reconcile",
]