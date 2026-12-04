"""Focused tests for centralized operational logging configuration."""

from __future__ import annotations

import io
import json
import logging
import sys

import pytest

from iso_assistant.config import settings
from iso_assistant.utils import logger as logger_module
from iso_assistant.utils.correlation import use_correlation_id
from iso_assistant.utils.logger import configure_logging, get_logger


@pytest.fixture()
def isolated_logging(monkeypatch):
    root = logging.getLogger()
    saved_level = root.level
    saved_propagate = root.propagate
    saved_owned = [
        handler for handler in root.handlers if logger_module._is_owned(handler)
    ]
    for handler in saved_owned:
        root.removeHandler(handler)

    logger_module._LAST_SIGNATURE = None
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "log_level", "INFO")
    monkeypatch.setattr(settings, "log_format", "text")

    yield root

    for handler in [h for h in root.handlers if logger_module._is_owned(h)]:
        root.removeHandler(handler)
        handler.close()
    for handler in saved_owned:
        root.addHandler(handler)
    root.setLevel(saved_level)
    root.propagate = saved_propagate
    logger_module._LAST_SIGNATURE = None


def _owned_handlers(root: logging.Logger) -> list[logging.Handler]:
    return [handler for handler in root.handlers if logger_module._is_owned(handler)]


def test_get_logger_returns_named_logger_without_child_handler(isolated_logging):
    logger = get_logger("iso_assistant.test.logging.named")

    assert logger.name == "iso_assistant.test.logging.named"
    assert logger.handlers == []
    assert logger.propagate is True


def test_repeated_configuration_does_not_duplicate_handlers(isolated_logging):
    configure_logging(force=True)
    first = len(_owned_handlers(isolated_logging))

    configure_logging()
    configure_logging()
    configure_logging(force=True)

    assert len(_owned_handlers(isolated_logging)) == first == 1


def test_repeated_get_logger_does_not_increase_handlers(isolated_logging):
    first = get_logger("iso_assistant.test.logging.repeat")
    first_count = len(first.handlers)

    second = get_logger("iso_assistant.test.logging.repeat")

    assert first is second
    assert len(second.handlers) == first_count == 0
    assert len(_owned_handlers(isolated_logging)) == 1


def test_different_named_loggers_emit_one_record_once(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.one").warning("synthetic-once-message")

    assert stream.getvalue().count("synthetic-once-message") == 1


def test_default_output_is_stdout(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)

    configure_logging(force=True)

    handlers = _owned_handlers(isolated_logging)
    assert len(handlers) == 1
    assert handlers[0].stream is stream
    assert not any(isinstance(handler, logging.FileHandler) for handler in handlers)


@pytest.mark.parametrize(
    ("raw_level", "expected"),
    [
        ("DEBUG", logging.DEBUG),
        ("INFO", logging.INFO),
        ("WARNING", logging.WARNING),
        ("ERROR", logging.ERROR),
        ("CRITICAL", logging.CRITICAL),
        ("warning", logging.WARNING),
    ],
)
def test_supported_levels_are_parsed(
    isolated_logging, monkeypatch, raw_level, expected
):
    monkeypatch.setattr(settings, "log_level", raw_level)

    configure_logging(force=True)

    assert isolated_logging.level == expected


def test_debug_overrides_log_level(isolated_logging, monkeypatch):
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "log_level", "ERROR")

    configure_logging(force=True)

    assert isolated_logging.level == logging.DEBUG


def test_invalid_log_level_falls_back_to_info_with_warning(
    isolated_logging, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "log_level", "NOT_A_LEVEL")

    configure_logging(force=True)

    assert isolated_logging.level == logging.INFO
    assert "Invalid LOG_LEVEL" in caplog.text
    assert "NOT_A_LEVEL" in caplog.text


def test_text_format_contains_expected_diagnostic_fields(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.text").info("synthetic-text-message")

    line = stream.getvalue().strip()
    assert "INFO" in line
    assert "iso_assistant.test.logging.text" in line
    assert "test_text_format_contains_expected_diagnostic_fields" in line
    assert "synthetic-text-message" in line


def test_json_format_is_valid_json_with_expected_fields(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", "json")
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.json").warning("synthetic-json-message")

    line = stream.getvalue().strip()
    payload = json.loads(line)
    assert payload["level"] == "WARNING"
    assert payload["logger"] == "iso_assistant.test.logging.json"
    assert payload["module"] == "test_logging"
    assert payload["function"] == "test_json_format_is_valid_json_with_expected_fields"
    assert payload["message"] == "synthetic-json-message"
    assert payload["timestamp"]
    assert payload["line"] > 0


def test_invalid_log_format_falls_back_to_text_with_warning(
    isolated_logging, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "log_format", "yaml")

    configure_logging(force=True)

    assert "Invalid LOG_FORMAT" in caplog.text
    assert "yaml" in caplog.text
    assert len(_owned_handlers(isolated_logging)) == 1


def test_text_format_includes_correlation_id(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    with use_correlation_id("corr-text-123"):
        get_logger("iso_assistant.test.logging.corr").info("synthetic-corr-message")

    line = stream.getvalue().strip()
    assert "correlation_id=corr-text-123" in line
    assert "synthetic-corr-message" in line


def test_json_format_includes_correlation_id_field(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", "json")
    configure_logging(force=True)

    with use_correlation_id("corr-json-456"):
        get_logger("iso_assistant.test.logging.corr").warning("synthetic-json-corr")

    payload = json.loads(stream.getvalue().strip())
    assert payload["correlation_id"] == "corr-json-456"


def test_log_without_correlation_context_is_safe(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.no-corr").info("synthetic-no-corr")

    line = stream.getvalue().strip()
    assert "correlation_id=-" in line
    assert "synthetic-no-corr" in line


@pytest.mark.parametrize("log_format", ["text", "json"])
def test_exception_does_not_emit_synthetic_secret(
    isolated_logging, monkeypatch, log_format
):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", log_format)
    configure_logging(force=True)
    canary = "SYNTHETIC_LOGGING_SECRET_DO_NOT_LOG"

    try:
        raise RuntimeError(canary)
    except RuntimeError:
        get_logger("iso_assistant.test.logging.exception").exception(
            "synthetic operation failed"
        )

    output = stream.getvalue()
    assert canary not in output
    assert "Traceback" not in output
    assert "synthetic operation failed" in output
