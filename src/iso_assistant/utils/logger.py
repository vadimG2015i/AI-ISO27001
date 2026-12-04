"""Centralized operational logging configuration for the ISO 27001 Assistant.

Operational logging is intentionally separate from the database-backed audit
trail. This module owns handler and formatter configuration only; it does not
write audit records and does not add retention or remote shipping.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
from datetime import UTC, datetime
from typing import Any

from iso_assistant.config import settings
from iso_assistant.utils.correlation import get_correlation_id

_OWNED_HANDLER_ATTR = "_iso_assistant_logging_handler"
_CONFIG_LOCK = threading.Lock()
_LAST_SIGNATURE: tuple[Any, ...] | None = None

_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
_FORMATS = {"text", "json"}
_TEXT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class CorrelationFilter(logging.Filter):
    """Attach the active correlation id to each record for downstream handlers."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id() or "-"
        return True


class TextFormatter(logging.Formatter):
    """Format one text record without appending exception details."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = self.formatTime(record, self.datefmt)
        correlation_id = (
            getattr(record, "correlation_id", None) or get_correlation_id() or "-"
        )
        return (
            f"{timestamp} | {record.levelname:<7} | "
            f"{record.name}:{record.funcName}:{record.lineno} | "
            f"correlation_id={correlation_id} - {record.getMessage()}"
        )


class JsonFormatter(logging.Formatter):
    """Format one log record as a single JSON object without exception bodies."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", None)
            or get_correlation_id(),
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _resolve_level() -> tuple[int, str | None]:
    if settings.debug:
        return logging.DEBUG, None
    raw = (settings.log_level or "").strip().upper()
    if raw in _LEVELS:
        return _LEVELS[raw], None
    return logging.INFO, raw or "<empty>"


def _resolve_format() -> tuple[str, str | None]:
    raw = (getattr(settings, "log_format", "text") or "text").strip().lower()
    if raw in _FORMATS:
        return raw, None
    return "text", raw or "<empty>"


def _configuration_signature() -> tuple[Any, ...]:
    level, invalid_level = _resolve_level()
    log_format, invalid_format = _resolve_format()
    return level, log_format, invalid_level, invalid_format


def _is_owned(handler: logging.Handler) -> bool:
    return bool(getattr(handler, _OWNED_HANDLER_ATTR, False))


def _remove_owned_handlers(root: logging.Logger) -> list[logging.Handler]:
    owned = [handler for handler in root.handlers if _is_owned(handler)]
    for handler in owned:
        root.removeHandler(handler)
        handler.close()
    return owned


def configure_logging(*, force: bool = False) -> logging.Logger:
    """Configure the root logger once and return it.

    Repeated calls are idempotent. A configuration change replaces only handlers
    owned by this module, leaving unrelated handlers such as pytest's capture
    handler intact.
    """

    global _LAST_SIGNATURE

    with _CONFIG_LOCK:
        signature = _configuration_signature()
        level, invalid_level = signature[0], signature[2]
        log_format, invalid_format = signature[1], signature[3]
        root = logging.getLogger()

        if (
            not force
            and signature == _LAST_SIGNATURE
            and any(_is_owned(handler) for handler in root.handlers)
        ):
            return root

        _remove_owned_handlers(root)

        handler: logging.Handler = logging.StreamHandler(sys.stdout)
        setattr(handler, _OWNED_HANDLER_ATTR, True)
        if log_format == "json":
            handler.setFormatter(JsonFormatter())
        else:
            handler.setFormatter(TextFormatter(datefmt=_TEXT_DATE_FORMAT))
        root.addHandler(handler)
        root.setLevel(level)
        _LAST_SIGNATURE = signature

        if invalid_level is not None:
            logging.getLogger(__name__).warning(
                "Invalid LOG_LEVEL %r; falling back to INFO.", invalid_level
            )
        if invalid_format is not None:
            logging.getLogger(__name__).warning(
                "Invalid LOG_FORMAT %r; falling back to text.", invalid_format
            )

        return root


def get_logger(name: str) -> logging.Logger:
    """Return a named logger that writes through the central root handler."""

    configure_logging()
    logger = logging.getLogger(name)
    logger.setLevel(logging.NOTSET)
    logger.propagate = True
    if not any(isinstance(item, CorrelationFilter) for item in logger.filters):
        logger.addFilter(CorrelationFilter())
    return logger


__all__ = [
    "CorrelationFilter",
    "JsonFormatter",
    "TextFormatter",
    "configure_logging",
    "get_logger",
]
