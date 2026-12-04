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
                        + counts.deselected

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


def normalize_error_category(category: object) -> ErrorCategory | None:
    """Normalize a category value to an :class:`ErrorCategory`.

    ``ErrorCategory`` members and their exact string values normalize to the
    corresponding member. ``None``, unknown strings and unsupported types
    normalize to ``None`` and are reported as invalid by
    :meth:`RegressionSummary.validate`; they are never silently reclassified.
    """

    if isinstance(category, ErrorCategory):
        return category
    if isinstance(category, str):
        try:
            return ErrorCategory(category)
        except ValueError:
            return None
    return None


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
        return tuple(
            error
            for error in self.errors
            if normalize_error_category(error.category) is ErrorCategory.COLLECTION_ERROR
        )

    @property
    def setup_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(
            error
            for error in self.errors
            if normalize_error_category(error.category) is ErrorCategory.SETUP_ERROR
        )

    @property
    def uncategorized_errors(self) -> tuple[ErrorRecord, ...]:
        """Errors whose category is missing, unknown or of an unsupported type."""

        return tuple(
            error for error in self.errors if normalize_error_category(error.category) is None
        )

    def validate(self) -> tuple[str, ...]:
        """Return diagnostics for every violated invariant (empty when valid)."""

        diagnostics: list[str] = []
        counts = self.counts

        if counts.errors != len(self.errors):
            diagnostics.append(
                f"error_count_mismatch: declared={counts.errors} records={len(self.errors)}"
            )

        collection = len(self.collection_errors)
        setup = len(self.setup_errors)
        if counts.errors != collection + setup:
            diagnostics.append(
                "category_count_mismatch: "
                f"declared={counts.errors} collection={collection} setup={setup}"
            )

        if counts.skipped != len(self.module_level_skips) + len(self.in_test_skips):
            diagnostics.append(
                "skip_count_mismatch: "
                f"declared={counts.skipped} "
                f"module={len(self.module_level_skips)} "
                f"in_test={len(self.in_test_skips)}"
            )

        in_test = len(self.in_test_skips)
        expected_collected = counts.passed + counts.failed + in_test + setup + counts.deselected
        if counts.collected != expected_collected:
            diagnostics.append(
                "collected_count_mismatch: "
                f"declared={counts.collected} expected={expected_collected}"
            )

        seen_errors: set[str] = set()
        for error in self.errors:
            if not error.node_id:
                diagnostics.append("invalid_error: empty node_id")
            if normalize_error_category(error.category) is None:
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
            "uncategorized_errors": len(self.uncategorized_errors),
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
    deselected: int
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
            "deselected": self.deselected,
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

    if not any(
        token in line for token in ("passed", "failed", "error", "skipped", "deselected")
    ):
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
    deselected = counts.deselected
    accounted = counts.passed + counts.failed + in_test + setup + deselected
    difference = declared_collected - counts.outcomes
    expected = setup + deselected - module

    return Reconciliation(
        collected=declared_collected,
        outcomes=counts.outcomes,
        deselected=deselected,
        module_level_skips=module,
        setup_errors=setup,
        collection_errors=len(summary.collection_errors),
        accounted=accounted,
        difference=difference,
        expected_difference=expected,
        diagnostics=tuple(diagnostics),
    )