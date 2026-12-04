"""Per-execution filename context for filename-agnostic analyzers.

The Automation Core's ``DocumentAnalyzer`` protocol only receives the chunk
list, not the document filename. The analysis task handler therefore publishes
the current filename through this ``ContextVar`` before invoking the analyzer,
and a filename-agnostic analyzer reads it at call time.

The context variable is scoped to the current execution context (thread/task),
so concurrent workflow runs cannot observe each other's filename.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_current_filename: ContextVar[str | None] = ContextVar(
    "iso27001_semantic_analysis_filename", default=None
)
_current_document_id: ContextVar[str | None] = ContextVar(
    "iso27001_semantic_analysis_document_id", default=None
)


def get_current_filename() -> str | None:
    """Return the filename published for the current execution, or None."""

    return _current_filename.get()


def get_current_document_id() -> str | None:
    """Return the document id published for the current execution, or None."""

    return _current_document_id.get()


@contextmanager
def use_document_filename(filename: str) -> Iterator[None]:
    """Publish ``filename`` for the duration of the ``with`` block."""

    if not isinstance(filename, str) or filename.strip() == "":
        raise ValueError("filename must be a non-empty string")
    token = _current_filename.set(filename)
    try:
        yield
    finally:
        _current_filename.reset(token)


@contextmanager
def use_document_id(document_id: str | None) -> Iterator[None]:
    """Publish ``document_id`` for the duration of the ``with`` block."""

    token = _current_document_id.set(document_id)
    try:
        yield
    finally:
        _current_document_id.reset(token)


__all__ = [
    "get_current_document_id",
    "get_current_filename",
    "use_document_filename",
    "use_document_id",
]