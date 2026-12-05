"""Tests for UI runtime error boundaries (TASK 7.8.2 Work Package A)."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from ui.navigation import NavigationTargetError
from ui.runtime import (
    ErrorSeverity,
    classify_exception,
    diagnostic_summary,
    execute_component,
    execute_page,
    safe_user_message,
)


def _integrity() -> IntegrityError:
    return IntegrityError("INSERT", None, Exception("duplicate"))


def test_classify_validation_is_page() -> None:
    assert classify_exception(DomainValidationError("bad")) is ErrorSeverity.PAGE


def test_classify_authorization_is_page() -> None:
    assert classify_exception(UnauthorizedActionError("no")) is ErrorSeverity.PAGE


def test_classify_navigation_is_page() -> None:
    assert classify_exception(NavigationTargetError("missing")) is ErrorSeverity.PAGE


def test_classify_integrity_is_critical() -> None:
    assert classify_exception(_integrity()) is ErrorSeverity.CRITICAL


def test_classify_operational_is_critical() -> None:
    assert classify_exception(OperationalError("stmt", None, Exception("db"))) is (
        ErrorSeverity.CRITICAL
    )


def test_classify_unexpected_is_component() -> None:
    assert classify_exception(ValueError("boom")) is ErrorSeverity.COMPONENT


def test_safe_message_validation_is_preserved() -> None:
    assert safe_user_message(DomainValidationError("Name is required.")) == (
        "Name is required."
    )


def test_safe_message_authorization_does_not_leak() -> None:
    message = safe_user_message(UnauthorizedActionError("secret project X"))
    assert "secret" not in message.lower()
    assert message == "You do not have access to the requested project or action."


def test_safe_message_integrity_uses_fallback() -> None:
    assert safe_user_message(_integrity(), "fallback") == "fallback"


def test_diagnostic_summary_is_internal() -> None:
    assert diagnostic_summary(ValueError("boom")) == "ValueError: boom"


def test_execute_component_success() -> None:
    assert execute_component("c", lambda: 7) == 7


def test_execute_component_recovers_and_reports() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []

    def boom() -> int:
        raise ValueError("boom")

    result = execute_component(
        "c", boom, report=lambda *a: seen.append(a), fallback=0
    )
    assert result == 0
    assert seen[0][0] == "c"
    assert seen[0][1] is ErrorSeverity.COMPONENT


def test_execute_component_reraises_critical() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []

    def boom() -> int:
        raise _integrity()

    with pytest.raises(IntegrityError):
        execute_component("c", boom, report=lambda *a: seen.append(a))
    assert seen[0][1] is ErrorSeverity.CRITICAL


def test_execute_page_reports_and_stops() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []
    stopped: list[bool] = []

    def boom() -> int:
        raise ValueError("boom")

    execute_page(
        "p",
        boom,
        report=lambda *a: seen.append(a),
        stop=lambda: stopped.append(True),
    )
    assert seen[0][1] is ErrorSeverity.PAGE
    assert stopped == [True]


def test_execute_page_reraises_critical_without_stop() -> None:
    stopped: list[bool] = []

    def boom() -> int:
        raise _integrity()

    with pytest.raises(IntegrityError):
        execute_page("p", boom, stop=lambda: stopped.append(True))
    assert stopped == []

@pytest.mark.parametrize(
    "exc",
    [
        IntegrityError("INSERT", None, Exception("duplicate")),
        OperationalError("SELECT", None, Exception("db")),
        SQLAlchemyError("generic"),
    ],
)
def test_database_infrastructure_errors_are_critical(exc):
    assert classify_exception(exc) is ErrorSeverity.CRITICAL
    assert safe_user_message(exc, "fallback") == "fallback"


def test_database_error_is_not_a_logout_message():
    message = safe_user_message(OperationalError("SELECT", None, Exception("db")))
    assert "session" not in message.lower()
    assert "not authorized" not in message.lower()
