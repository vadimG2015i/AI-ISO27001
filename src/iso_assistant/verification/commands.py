"""Safe, non-shell command representation for verification gates.

Commands are stored as an argument vector and are never executed through a
shell. This prevents user-controlled command construction and makes redaction
of sensitive arguments deterministic.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable
from dataclasses import dataclass, replace

REDACTED = "***REDACTED***"


@dataclass(frozen=True)
class CommandSpec:
    """An executable invocation represented as an argument vector."""

    argv: tuple[str, ...]
    workdir: str | None = None

    def __post_init__(self) -> None:
        if not self.argv:
            raise ValueError("CommandSpec requires at least one argument")
        if any(not isinstance(part, str) or part == "" for part in self.argv):
            raise ValueError("CommandSpec arguments must be non-empty strings")
        if self.workdir is not None and self.workdir == "":
            raise ValueError("CommandSpec workdir must be non-empty when provided")

    def render(self) -> str:
        """Return a human-readable, shell-quoted rendering (never executed)."""

        rendered = shlex.join(self.argv)
        if self.workdir:
            return f"{rendered} (workdir={self.workdir})"
        return rendered

    def redact(self, secrets: Iterable[str]) -> CommandSpec:
        """Return a copy with sensitive values replaced in every output field.

        Redaction covers both ``argv`` and ``workdir`` because both appear in
        :meth:`render`. The original immutable instance is never mutated.
        """

        needles = tuple(secret for secret in secrets if secret)
        if not needles:
            return self

        def _redact(value: str) -> str:
            return REDACTED if any(needle in value for needle in needles) else value

        redacted_argv = tuple(_redact(part) for part in self.argv)
        redacted_workdir = _redact(self.workdir) if self.workdir else self.workdir
        return replace(self, argv=redacted_argv, workdir=redacted_workdir)

    def contains(self, needle: str) -> bool:
        if any(needle in part for part in self.argv):
            return True
        return bool(self.workdir) and needle in self.workdir