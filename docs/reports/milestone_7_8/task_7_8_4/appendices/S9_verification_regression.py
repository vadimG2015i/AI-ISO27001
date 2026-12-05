"""Full-regression result classification and count reconciliation.

Collection errors and setup/runtime errors are distinct categories. Module-level
skips are distinct from in-test skips. Counts are reconciled arithmetically and
never by inventing test identities from progress dots.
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
    """One error entry with its category and cause."""

    node_id: str
    category: ErrorCategory
    cause: str

    def to_dict(self) -> dict[str, str]:
        return {
            "node_id": self.node_id,
            "category": self.category.value,
            "cause": self.cause,
        }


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

    def to_dict(self) -> dict[str, object]:
        return {
            "counts": self.counts.to_dict(),
            "collection_errors": len(self.collection_errors),
            "setup_errors": len(self.setup_errors),
            "module_level_skips": len(self.module_level_skips),
            "in_test_skips": len(self.in_test_skips),
            "errors": [error.to_dict() for error in self.errors],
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

    @property
    def balanced(self) -> bool:
        return self.accounted == self.collected and self.difference == self.expected_difference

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
            "balanced": self.balanced,
        }


def parse_summary_line(line: str) -> TestCounts | None:
    """Parse a pytest summary line into technical counts."""

    if "passed" not in line and "failed" not in line and "error" not in line:
        if "skipped" not in line:
            return None
    counts = {}
    for field, pattern in _SUMMARY_PATTERNS.items():
        match = pattern.search(line)
        counts[field] = int(match.group(1)) if match else 0
    if not any(counts.values()):
        return None
    return TestCounts(**counts)


def classify_error(node_id: str, cause: str, *, category: ErrorCategory) -> ErrorRecord:
    return ErrorRecord(node_id=node_id, category=category, cause=cause)


def reconcile(summary: RegressionSummary, *, collected: int) -> Reconciliation:
    """Reconcile collected items against outcomes, skips and setup errors."""

    counts = summary.counts
    in_test = len(summary.in_test_skips)
    setup = len(summary.setup_errors)
    module = len(summary.module_level_skips)
    accounted = counts.passed + counts.failed + in_test + setup
    difference = collected - counts.outcomes
    expected = setup - module
    return Reconciliation(
        collected=collected,
        outcomes=counts.outcomes,
        module_level_skips=module,
        setup_errors=setup,
        collection_errors=len(summary.collection_errors),
        accounted=accounted,
        difference=difference,
        expected_difference=expected,
    )