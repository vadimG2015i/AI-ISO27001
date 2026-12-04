"""Per-execution collector for semantic analysis results (TASK 6.2.2).

The Automation Core's ``DocumentAnalyzer`` protocol returns only findings, so the
full :class:`SemanticAnalysisResult` produced by the engine would otherwise be
discarded before the Service Layer can persist it. This module provides a
thread/task-scoped collector that the analyzer writes to and the Service Layer
reads after execution.

The collector is a plain in-memory object; it performs no I/O and holds no DB
session. It is scoped with a ``ContextVar`` so concurrent executions cannot
observe each other's results.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from iso_assistant.analysis.contracts import SemanticAnalysisResult
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    TextSegmentModel,
)


@dataclass
class AnalysisRecord:
    """A single analysis result together with the chunks it was derived from.

    The chunks are retained so the Service Layer can re-verify evidence quotes
    against the exact source text at persistence time. ``segments`` carries the
    prepared-text provenance used to resolve source locations.
    """

    result: SemanticAnalysisResult
    chunks: list[DocumentChunk] = field(default_factory=list)
    segments: list[TextSegmentModel] = field(default_factory=list)


class SemanticAnalysisCollector:
    """Collects analysis records produced during one workflow execution."""

    def __init__(self) -> None:
        self.records: list[AnalysisRecord] = []

    def record(
        self,
        result: SemanticAnalysisResult,
        chunks: list[DocumentChunk],
        segments: list[TextSegmentModel] | None = None,
    ) -> None:
        self.records.append(
            AnalysisRecord(
                result=result,
                chunks=list(chunks),
                segments=list(segments or []),
            )
        )

    def __bool__(self) -> bool:
        return bool(self.records)


_current: ContextVar[SemanticAnalysisCollector | None] = ContextVar(
    "iso27001_semantic_analysis_collector", default=None
)
_current_segments: ContextVar[list[TextSegmentModel] | None] = ContextVar(
    "iso27001_semantic_analysis_segments", default=None
)


def get_current_collector() -> SemanticAnalysisCollector | None:
    """Return the collector active for the current execution, or None."""

    return _current.get()


def get_current_segments() -> list[TextSegmentModel]:
    """Return the provenance segments published for the current execution."""

    return _current_segments.get() or []


@contextmanager
def use_segments(segments: list[TextSegmentModel]) -> Iterator[None]:
    """Publish provenance segments for the duration of the ``with`` block."""

    token = _current_segments.set(list(segments))
    try:
        yield
    finally:
        _current_segments.reset(token)


@contextmanager
def use_collector() -> Iterator[SemanticAnalysisCollector]:
    """Install a fresh collector for the duration of the ``with`` block."""

    collector = SemanticAnalysisCollector()
    token = _current.set(collector)
    try:
        yield collector
    finally:
        _current.reset(token)


__all__ = [
    "AnalysisRecord",
    "SemanticAnalysisCollector",
    "get_current_collector",
    "get_current_segments",
    "use_collector",
    "use_segments",
]