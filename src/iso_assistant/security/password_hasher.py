"""Argon2id password hashing and verification.

Security properties:
- Argon2id (memory-hard, salted) via the maintained ``argon2-cffi`` binding.
- A fresh random 16-byte salt is generated for every hash by the library.
- Verification uses the library's constant-time verification API.
- Passwords and password hashes never appear in exception messages or logs.
- The service never commits; callers own the transaction boundary.
"""

from __future__ import annotations

from argon2 import PasswordHasher as Argon2PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from iso_assistant.config import settings


class PasswordPolicyError(ValueError):
    """Raised when a candidate password violates the configured policy.

    The message intentionally contains no password material.
    """


class PasswordHasher:
    """Wraps Argon2id hashing, verification, and rehash detection."""

    def __init__(
        self,
        *,
        min_length: int | None = None,
        max_length: int | None = None,
        time_cost: int | None = None,
        memory_cost_kib: int | None = None,
        parallelism: int | None = None,
        hash_len: int | None = None,
        salt_len: int | None = None,
    ) -> None:
        self._min_length = settings.auth_password_min_length if min_length is None else min_length
        self._max_length = settings.auth_password_max_length if max_length is None else max_length
        if self._min_length < 1:
            raise ValueError("min_length must be at least 1.")
        if self._max_length < self._min_length:
            raise ValueError("max_length must be greater than or equal to min_length.")

        self._argon2 = Argon2PasswordHasher(
            time_cost=settings.auth_argon2_time_cost if time_cost is None else time_cost,
            memory_cost=settings.auth_argon2_memory_cost_kib
            if memory_cost_kib is None
            else memory_cost_kib,
            parallelism=settings.auth_argon2_parallelism if parallelism is None else parallelism,
            hash_len=settings.auth_argon2_hash_len if hash_len is None else hash_len,
            salt_len=settings.auth_argon2_salt_len if salt_len is None else salt_len,
        )

    @property
    def min_length(self) -> int:
        """Configured minimum password length."""

        return self._min_length

    @property
    def max_length(self) -> int:
        """Configured maximum password length."""

        return self._max_length

    def validate_password(self, password: str) -> None:
        """Validates a candidate password without hashing it.

        Raises:
            PasswordPolicyError: if the password is empty, too short, or too long.
        """

        if not isinstance(password, str):
            raise PasswordPolicyError("Password must be a string.")
        if not password:
            raise PasswordPolicyError("Password must not be empty.")
        if len(password) < self._min_length:
            raise PasswordPolicyError(
                f"Password must be at least {self._min_length} characters long."
            )
        if len(password) > self._max_length:
            raise PasswordPolicyError(
                f"Password must be at most {self._max_length} characters long."
            )

    def hash_password(self, password: str) -> str:
        """Returns a new Argon2id encoded hash for ``password``.

        Each call uses a fresh random salt, so equal passwords produce different
        hashes.
        """

        self.validate_password(password)
        return self._argon2.hash(password)

    def verify_password(self, password: str, password_hash: str | None) -> bool:
        """Verifies ``password`` against ``password_hash`` using Argon2id.

        Returns ``False`` for any invalid input, malformed hash, or mismatch.
        Never raises a mismatch error to the caller and never includes password
        or hash material in an exception.
        """

        if not isinstance(password, str) or not password:
            return False
        if len(password) > self._max_length:
            return False
        if not isinstance(password_hash, str) or not password_hash:
            return False

        try:
            return self._argon2.verify(password_hash, password)
        except (VerificationError, InvalidHashError, TypeError):
            return False

    def needs_rehash(self, password_hash: str | None) -> bool:
        """Returns True when ``password_hash`` uses outdated parameters.

        A malformed or missing hash is treated as needing rehash so that callers
        can fail closed and force a password reset.
        """

        if not isinstance(password_hash, str) or not password_hash:
            return True
        try:
            return bool(self._argon2.check_needs_rehash(password_hash))
        except (InvalidHashError, TypeError, ValueError):
            return True