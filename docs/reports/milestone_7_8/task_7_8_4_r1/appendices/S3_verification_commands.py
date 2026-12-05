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
        """Return a copy with sensitive argument values replaced."""

        needles = tuple(secret for secret in secrets if secret)
        if not needles:
            return self
        redacted = tuple(
            REDACTED if any(needle in part for needle in needles) else part
            for part in self.argv
        )
        return replace(self, argv=redacted)

    def contains(self, needle: str) -> bool:
        return any(needle in part for part in self.argv)