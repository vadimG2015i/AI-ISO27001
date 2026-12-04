"""Correlation context for a single application operation.

The correlation identifier is a technical tracing value. It is not an
authorization token and must never be used to grant access to a workflow,
document, or project.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_correlation_id: ContextVar[str | None] = ContextVar(
    "iso_assistant_correlation_id", default=None
)


def get_correlation_id() -> str | None:
    """Return the correlation ID for the current context, or None."""

    return _correlation_id.get()


@contextmanager
def use_correlation_id(
    correlation_id: str | uuid.UUID | None,
) -> Iterator[str | None]:
    """Set the correlation ID for the duration of the context block."""

    value = str(correlation_id).strip() if correlation_id is not None else ""
    if not value:
        yield None
        return

    token = _correlation_id.set(value)
    try:
        yield value
    finally:
        _correlation_id.reset(token)


__all__ = ["get_correlation_id", "use_correlation_id"]
