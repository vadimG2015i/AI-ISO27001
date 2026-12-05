"""UI runtime error boundaries (TASK 7.8.2 Work Package A).

The pure helpers in this module are deliberately free of Streamlit imports so the
classification and message-safety rules can be unit-tested without a UI runtime.
The thin ``execute_*`` wrappers accept injected ``report``/``stop`` callables and
only log; ``ui/auth.py`` supplies the Streamlit-specific reporter.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from enum import Enum
from typing import TypeVar

from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from iso_assistant.domain_config import (
    DomainValidationError,
    UnauthorizedActionError,
)
from ui.navigation import NavigationTargetError

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ErrorSeverity(str, Enum):
    """Recovery boundary for an exception raised during rendering."""

    COMPONENT = "component"
    PAGE = "page"
    CRITICAL = "critical"


# Failures that must never be presented as a recoverable component error: they
# indicate a data-integrity or persistence problem that the caller must roll back
# and that must not be silently swallowed.
_CRITICAL_TYPES: tuple[type[BaseException], ...] = (
    IntegrityError,
    OperationalError,
    SQLAlchemyError,
)

# Failures that are safe to present as a controlled page-level message.
_PAGE_TYPES: tuple[type[BaseException], ...] = (
    DomainValidationError,
    UnauthorizedActionError,
    NavigationTargetError,
)

_FALLBACK_MESSAGE = "This information is not available right now."
_ACCESS_MESSAGE = "You do not have access to the requested project or action."
_SESSION_MESSAGE = "Your session is no longer valid. Please sign in again."


def classify_exception(exc: BaseException) -> ErrorSeverity:
    """Classify ``exc`` into a recovery boundary.

    * CRITICAL — persistence/integrity failure; never swallowed.
    * PAGE — validation, authorization or navigation failure; safe to report.
    * COMPONENT — any other unexpected failure in a single component.
    """

    if isinstance(exc, _CRITICAL_TYPES):
        return ErrorSeverity.CRITICAL
    if isinstance(exc, _PAGE_TYPES):
        return ErrorSeverity.PAGE
    return ErrorSeverity.COMPONENT


def safe_user_message(exc: BaseException, fallback: str = _FALLBACK_MESSAGE) -> str:
    """Return a user-facing message that never leaks internal details.

    Only authored validation messages are surfaced verbatim. Authorization,
    navigation and unexpected failures are mapped to fixed, non-sensitive text.
    """

    if isinstance(exc, DomainValidationError):
        return str(exc)
    if isinstance(exc, UnauthorizedActionError):
        return _ACCESS_MESSAGE
    if isinstance(exc, NavigationTargetError):
        return _FALLBACK_MESSAGE
    if isinstance(exc, (IntegrityError, OperationalError, SQLAlchemyError)):
        return fallback
    return fallback


def diagnostic_summary(exc: BaseException) -> str:
    """Internal diagnostic string (never shown to end users)."""

    return f"{type(exc).__name__}: {exc}"


def execute_component(
    name: str,
    func: Callable[[], T],
    *,
    report: Callable[[str, ErrorSeverity, str], None] | None = None,
    fallback: T | None = None,
) -> T | None:
    """Run a non-critical component, containing recoverable failures.

    CRITICAL failures are logged and re-raised so they are not swallowed.
    """

    try:
        return func()
    except Exception as exc:  # noqa: BLE001 - boundary is the point
        severity = classify_exception(exc)
        logger.exception("UI component %s failed", name)
        if report is not None:
            report(name, severity, safe_user_message(exc))
        if severity is ErrorSeverity.CRITICAL:
            raise
        return fallback


def execute_page(
    name: str,
    func: Callable[[], T],
    *,
    report: Callable[[str, ErrorSeverity, str], None] | None = None,
    stop: Callable[[], None] | None = None,
) -> T | None:
    """Run a page renderer, containing recoverable page failures.

    COMPONENT and PAGE failures are reported and the page is stopped (when a
    ``stop`` callable is supplied). CRITICAL failures are logged and re-raised.
    """

    try:
        return func()
    except Exception as exc:  # noqa: BLE001 - boundary is the point
        severity = classify_exception(exc)
        if severity is ErrorSeverity.COMPONENT:
            severity = ErrorSeverity.PAGE
        logger.exception("UI page %s failed", name)
        if report is not None:
            report(name, severity, safe_user_message(exc))
        if severity is ErrorSeverity.CRITICAL:
            raise
        if stop is not None:
            stop()
        return None