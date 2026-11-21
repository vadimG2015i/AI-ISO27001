"""Secure initial local administrator bootstrap.

The bootstrap is an explicit operator action. It never runs automatically on
application startup, never accepts a password from command-line arguments, and
never creates a second administrator when an active one already exists.

Concurrency: on SQLite the service opens a write transaction with
``BEGIN IMMEDIATE`` before checking for an active administrator. This
serializes concurrent bootstrap processes at the database level instead of
relying on a pre-check SELECT alone.

PostgreSQL and other databases are intentionally out of scope for this task;
the service refuses to run on them rather than silently using an unsafe path.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    AuthMethod,
    MembershipStatus,
    SecurityEventType,
    UserRole,
)
from iso_assistant.db.models import LocalUser, ProjectMembership, SecurityEvent
from iso_assistant.db.repository import ProjectRepository
from iso_assistant.security.authentication import normalize_username
from iso_assistant.security.password_hasher import PasswordHasher

_MAX_USERNAME_LENGTH = 64


class BootstrapError(RuntimeError):
    """Raised when administrator bootstrap cannot be completed safely."""


class BootstrapInputError(BootstrapError):
    """Raised for invalid interactive bootstrap input."""


class BootstrapConflictError(BootstrapError):
    """Raised when bootstrap is refused because an administrator already exists."""


def validate_password_confirmation(password: str, confirmation: str) -> None:
    """Validates the interactive password confirmation without storing anything."""

    if not isinstance(password, str) or not isinstance(confirmation, str):
        raise BootstrapInputError("Password and confirmation must be strings.")
    if password != confirmation:
        raise BootstrapInputError("Passwords do not match.")


class BootstrapService:
    """Creates the first active local administrator atomically."""

    def __init__(self, db: Session, *, password_hasher: PasswordHasher | None = None) -> None:
        self.db = db
        self._passwords = password_hasher or PasswordHasher()

    def bootstrap_admin(self, username: str, password: str) -> LocalUser:
        """Creates one active administrator, default project, membership, and event.

        Raises:
            BootstrapInputError: for an empty/oversized username.
            PasswordPolicyError: for a password that violates the policy.
            BootstrapConflictError: when an active administrator already exists
                or the normalized username is already taken.
            BootstrapError: when the database operation fails; all changes are
                rolled back and the message contains no secrets.
        """

        normalized = self._normalize_and_validate_username(username)
        self._passwords.validate_password(password)

        bind = self.db.get_bind()
        if bind is None or bind.dialect.name != "sqlite":
            raise BootstrapError(
                "Concurrent bootstrap is only implemented for SQLite. "
                "PostgreSQL bootstrap is out of scope."
            )

        try:
            self.db.rollback()
            self.db.execute(text("BEGIN IMMEDIATE"))

            self._ensure_no_active_administrator()
            self._ensure_username_available(normalized)

            project = ProjectRepository.get_or_create_default_project(self.db, commit=False)

            user = LocalUser(
                username=normalized,
                display_name=normalized.title(),
                global_role=UserRole.ADMINISTRATOR.value,
                auth_method=AuthMethod.LOCAL_PASSWORD.value,
                is_active=True,
                password_hash=self._passwords.hash_password(password),
                must_change_password=True,
                failed_login_count=0,
            )
            self.db.add(user)
            self.db.flush()

            self.db.add(
                ProjectMembership(
                    user_id=user.id,
                    project_id=project.id,
                    status=MembershipStatus.ACTIVE.value,
                )
            )
            self.db.flush()

            self.db.add(
                SecurityEvent(
                    event_type=SecurityEventType.ADMIN_BOOTSTRAPPED.value,
                    user_id=user.id,
                    username=user.username,
                    success=True,
                    detail="Initial local administrator bootstrap.",
                )
            )
            self.db.commit()
            return user
        except BootstrapConflictError:
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise BootstrapError(
                "Administrator bootstrap failed; no changes were committed."
            ) from None
        except Exception:
            self.db.rollback()
            raise

    @staticmethod
    def _normalize_and_validate_username(username: str) -> str:
        """Applies the canonical username rule and rejects invalid input."""

        if not isinstance(username, str):
            raise BootstrapInputError("Username must be a string.")
        normalized = normalize_username(username)
        if not normalized:
            raise BootstrapInputError("Username must not be empty.")
        if len(normalized) > _MAX_USERNAME_LENGTH:
            raise BootstrapInputError(
                f"Username must be at most {_MAX_USERNAME_LENGTH} characters long."
            )
        return normalized

    def _ensure_no_active_administrator(self) -> None:
        """Fails when any active ADMINISTRATOR already exists."""

        active_admin = (
            self.db.query(LocalUser)
            .filter(
                LocalUser.is_active.is_(True),
                LocalUser.global_role == UserRole.ADMINISTRATOR.value,
            )
            .first()
        )
        if active_admin is not None:
            raise BootstrapConflictError(
                "An active administrator already exists; bootstrap refused."
            )

    def _ensure_username_available(self, normalized: str) -> None:
        """Fails when the normalized username is already stored."""

        existing = (
            self.db.query(LocalUser)
            .filter(LocalUser.username == normalized)
            .first()
        )
        if existing is not None:
            raise BootstrapConflictError("Username is already in use.")