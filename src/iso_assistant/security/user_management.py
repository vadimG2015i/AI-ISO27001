"""Local user, password, and project-membership administration.

This module is the service-layer enforcement point for TASK 05.1D operations.
CLI handlers and future UI must delegate to it; they must not mutate ``LocalUser``,
``AuthSession``, ``ProjectMembership``, or ``SecurityEvent`` records directly.

Security properties:
- Every mutating method requires a trusted, DB-derived ``UserContext`` obtained via
  ``AuthenticationService.validate_session()`` and never trusts caller-supplied
  role, user id, or project ids.
- Administrative methods require ``UserRole.ADMINISTRATOR`` and are enforced inside
  the service, not only in the CLI.
- All mutations (user, session, membership, and ``SecurityEvent``) execute in one
  transaction owned by the service. A security-event write failure rolls back the
  entire operation.
- Secrets (passwords, password hashes, raw session tokens) never appear in logs,
  returned objects, security-event details, or exception messages.
- The last active administrator is protected inside a serialized SQLite write
  transaction (``BEGIN IMMEDIATE``).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    AuthMethod,
    MembershipStatus,
    SecurityEventType,
    UserRole,
)
from iso_assistant.db.models import (
    AuthSession,
    LocalUser,
    Project,
    ProjectMembership,
    SecurityEvent,
)
from iso_assistant.domain_config import (
    SessionContext,
    UnauthorizedActionError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.security.authentication import (
    _as_utc,
    _utcnow,
    normalize_username,
)
from iso_assistant.security.password_hasher import PasswordHasher

_MAX_USERNAME_LENGTH = 64
_SQLITE_ONLY = (
    "Concurrent administrative serialization is only implemented for SQLite. "
    "PostgreSQL is out of scope."
)


class UserManagementError(Exception):
    """Base error for local user-management operations.

    Messages are safe for an untrusted caller and must not contain secrets or SQL.
    """


class UserManagementInputError(UserManagementError):
    """Raised for invalid user input."""


class UserManagementNotFoundError(UserManagementError):
    """Raised when a requested user, project, or membership does not exist."""


class UserManagementConflictError(UserManagementError):
    """Raised when an operation conflicts with current state or safety rules."""


class UserManagementAuthorizationError(UserManagementError):
    """Raised when the trusted context is missing or lacks required privilege."""


def _require_sqlite_write_lock(db: Session) -> None:
    """Starts a serialized SQLite write transaction for safety-critical operations."""

    bind = db.get_bind()
    if bind is None or bind.dialect.name != "sqlite":
        raise UserManagementError(_SQLITE_ONLY)
    db.rollback()
    db.execute(text("BEGIN IMMEDIATE"))


def _safe_detail(data: dict[str, Any] | None) -> str | None:
    """Serializes event detail as JSON, dropping ``None`` values."""

    if not data:
        return None
    cleaned = {k: v for k, v in data.items() if v is not None}
    if not cleaned:
        return None
    return json.dumps(cleaned, sort_keys=True, separators=(",", ":"))


class UserManagementService:
    """Owns local user, password, and membership administration."""

    def __init__(self, db: Session, *, password_hasher: PasswordHasher | None = None) -> None:
        self.db = db
        self._passwords = password_hasher or PasswordHasher()

    # ------------------------------------------------------------------
    # Authorization and common helpers
    # ------------------------------------------------------------------

    def _trusted_context(self, user_context: UserContext | None) -> UserContext:
        """Validates and returns a trusted ``UserContext``.

        Revalidates the session against the database at the service boundary.
        """

        try:
            return require_trusted_context(user_context, db=self.db)
        except UnauthorizedActionError as exc:
            raise UserManagementAuthorizationError(str(exc)) from exc

    @staticmethod
    def revalidate_session(
        db: Session,
        session_id: str | None,
        *,
        expected_user_id: str | None = None,
        now: datetime | None = None,
    ) -> SessionContext:
        """Revalidates a session id and returns a fresh SessionContext."""
        return SessionContext.revalidate(db, session_id, expected_user_id=expected_user_id, now=now)

    @staticmethod
    def _require_admin(user_context: UserContext) -> None:
        """Enforces the administrator role inside the service."""

        if user_context.role != UserRole.ADMINISTRATOR:
            raise UserManagementAuthorizationError(
                "Administrator role is required for this operation."
            )

    @staticmethod
    def _resolve_role(global_role: str | UserRole | None) -> UserRole:
        """Resolves a role from the existing ``UserRole`` enum only."""

        if isinstance(global_role, UserRole):
            return global_role
        if not isinstance(global_role, str) or not global_role:
            raise UserManagementInputError("A valid global role is required.")
        try:
            return UserRole(global_role)
        except ValueError as exc:
            raise UserManagementInputError("Unknown global role.") from exc

    def _add_security_event(
        self,
        event_type: SecurityEventType,
        *,
        user_id: str | None = None,
        username: str | None = None,
        success: bool = True,
        detail: dict[str, Any] | None = None,
    ) -> None:
        """Adds an append-only security event to the current transaction."""

        if not isinstance(event_type, SecurityEventType):
            raise TypeError(f"Invalid security event type: {event_type!r}")
        self.db.add(
            SecurityEvent(
                event_type=event_type.value,
                user_id=user_id,
                username=username,
                success=success,
                detail=_safe_detail(detail),
            )
        )

    def _get_user_by_id(self, user_id: str) -> LocalUser | None:
        if not isinstance(user_id, str) or not user_id:
            return None
        return self.db.query(LocalUser).filter(LocalUser.id == user_id).one_or_none()

    def _get_user_by_username(self, username: str) -> LocalUser | None:
        normalized = normalize_username(username)
        if not normalized:
            return None
        return (
            self.db.query(LocalUser)
            .filter(LocalUser.username == normalized)
            .one_or_none()
        )

    @staticmethod
    def _normalize_and_validate_username(username: str) -> str:
        if not isinstance(username, str):
            raise UserManagementInputError("Username must be a string.")
        normalized = normalize_username(username)
        if not normalized:
            raise UserManagementInputError("Username must not be empty.")
        if len(normalized) > _MAX_USERNAME_LENGTH:
            raise UserManagementInputError(
                f"Username must be at most {_MAX_USERNAME_LENGTH} characters long."
            )
        return normalized

    @staticmethod
    def _normalize_optional_text(value: str | None, field: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise UserManagementInputError(f"{field} must be a string.")
        stripped = value.strip()
        return stripped or None

    def _revoke_sessions(
        self,
        user_id: str,
        *,
        except_session_id: str | None = None,
        now: datetime | None = None,
    ) -> int:
        """Revokes active sessions in the current transaction."""

        timestamp = now or _utcnow()
        sessions = (
            self.db.query(AuthSession)
            .filter(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .all()
        )
        revoked = 0
        for session in sessions:
            if except_session_id is not None and session.id == except_session_id:
                continue
            session.revoked_at = timestamp
            revoked += 1
        return revoked

    @staticmethod
    def _hash_token(session_token: str) -> str:
        return hashlib.sha256(session_token.encode("utf-8")).hexdigest()

    def _resolve_preserved_session_id(self, user_id: str, session_token: str | None) -> str | None:
        """Returns the ID of a valid active session owned by ``user_id``."""

        if not isinstance(session_token, str) or not session_token:
            return None
        session = (
            self.db.query(AuthSession)
            .filter(AuthSession.token_hash == self._hash_token(session_token))
            .one_or_none()
        )
        if session is None:
            return None
        if session.user_id != user_id or session.revoked_at is not None:
            return None
        expires_at = _as_utc(session.expires_at)
        if expires_at is None or expires_at <= _utcnow():
            return None
        return session.id

    def _count_active_admins(self, *, exclude_user_id: str | None = None) -> int:
        """Counts active administrators in the current serialized transaction."""

        query = self.db.query(LocalUser).filter(
            LocalUser.is_active.is_(True),
            LocalUser.global_role == UserRole.ADMINISTRATOR.value,
        )
        if exclude_user_id is not None:
            query = query.filter(LocalUser.id != exclude_user_id)
        return query.count()

    def _is_last_active_admin(self, user: LocalUser) -> bool:
        if not user.is_active or user.global_role != UserRole.ADMINISTRATOR.value:
            return False
        return self._count_active_admins(exclude_user_id=user.id) == 0

    def _would_remove_last_admin_project_access(
        self, user: LocalUser, project_id: str
    ) -> bool:
        """Returns True when revoking ``project_id`` would leave no active admin with access."""

        if not user.is_active or user.global_role != UserRole.ADMINISTRATOR.value:
            return False

        current_active_project_ids = {
            membership.project_id
            for membership in self.db.query(ProjectMembership)
            .filter(
                ProjectMembership.user_id == user.id,
                ProjectMembership.status == MembershipStatus.ACTIVE.value,
            )
            .all()
        }
        if project_id not in current_active_project_ids:
            return False

        remaining = current_active_project_ids - {project_id}
        if remaining:
            return False

        # The user would lose access to all projects. Refuse if no other active
        # administrator retains ACTIVE access to any project.
        other_admins = (
            self.db.query(LocalUser)
            .filter(
                LocalUser.is_active.is_(True),
                LocalUser.global_role == UserRole.ADMINISTRATOR.value,
                LocalUser.id != user.id,
            )
            .all()
        )
        for other in other_admins:
            other_has_access = (
                self.db.query(ProjectMembership)
                .filter(
                    ProjectMembership.user_id == other.id,
                    ProjectMembership.status == MembershipStatus.ACTIVE.value,
                )
                .first()
                is not None
            )
            if other_has_access:
                return False
        return True

    # ------------------------------------------------------------------
    # User operations
    # ------------------------------------------------------------------

    def create_user(
        self,
        user_context: UserContext | None,
        *,
        username: str,
        display_name: str,
        password: str,
        global_role: str | UserRole,
        email: str | None = None,
        project_ids: list[str] | None = None,
    ) -> LocalUser:
        """Creates a local user and optional initial ACTIVE memberships."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        normalized = self._normalize_and_validate_username(username)
        display = self._normalize_optional_text(display_name, "display_name")
        if not display:
            raise UserManagementInputError("display_name must not be empty.")
        if len(display) > 128:
            raise UserManagementInputError("display_name must be at most 128 characters long.")
        normalized_email = self._normalize_optional_text(email, "email")
        if normalized_email and len(normalized_email) > 255:
            raise UserManagementInputError("email must be at most 255 characters long.")
        role = self._resolve_role(global_role)
        self._passwords.validate_password(password)
        requested_projects = list(project_ids or [])

        try:
            _require_sqlite_write_lock(self.db)

            if self._get_user_by_username(normalized) is not None:
                raise UserManagementConflictError("Username is already in use.")

            projects: list[Project] = []
            seen: set[str] = set()
            for project_id in requested_projects:
                if not isinstance(project_id, str) or not project_id:
                    raise UserManagementInputError("project_id must be a non-empty string.")
                if project_id in seen:
                    continue
                seen.add(project_id)
                project = self.db.query(Project).filter(Project.id == project_id).one_or_none()
                if project is None:
                    raise UserManagementNotFoundError(f"Project not found: {project_id}")
                projects.append(project)

            user = LocalUser(
                username=normalized,
                display_name=display,
                email=normalized_email,
                global_role=role.value,
                auth_method=AuthMethod.LOCAL_PASSWORD.value,
                is_active=True,
                password_hash=self._passwords.hash_password(password),
                must_change_password=True,
                failed_login_count=0,
            )
            self.db.add(user)
            self.db.flush()

            for project in projects:
                self.db.add(
                    ProjectMembership(
                        user_id=user.id,
                        project_id=project.id,
                        status=MembershipStatus.ACTIVE.value,
                        added_by=context.user_id,
                    )
                )
            self.db.flush()

            self._add_security_event(
                SecurityEventType.USER_CREATED,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": context.user_id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                    "global_role": user.global_role,
                    "project_ids": [project.id for project in projects],
                },
            )
            self.db.commit()
            return user
        except (UserManagementError, ValueError):
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to create user.") from None

    def list_users(self, user_context: UserContext | None) -> list[dict[str, Any]]:
        """Returns safe account summaries for administrators."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        try:
            users = self.db.query(LocalUser).order_by(LocalUser.username.asc()).all()
        except SQLAlchemyError:
            raise UserManagementError("Unable to list users.") from None
        return [
            {
                "id": user.id,
                "username": user.username,
                "display_name": user.display_name,
                "global_role": user.global_role,
                "is_active": bool(user.is_active),
                "must_change_password": bool(user.must_change_password),
            }
            for user in users
        ]

    def get_user(self, user_context: UserContext | None, username: str) -> dict[str, Any]:
        """Returns safe account details and memberships."""

        context = self._trusted_context(user_context)
        normalized = self._normalize_and_validate_username(username)
        try:
            user = self._get_user_by_username(normalized)
        except SQLAlchemyError:
            raise UserManagementError("Unable to load user.") from None
        if user is None:
            raise UserManagementNotFoundError("User not found.")

        if context.role != UserRole.ADMINISTRATOR and context.user_id != user.id:
            raise UserManagementAuthorizationError(
                "You may only view your own account information."
            )

        memberships = self.list_user_memberships(user_context, user.username)
        return {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "email": user.email,
            "global_role": user.global_role,
            "auth_method": user.auth_method,
            "is_active": bool(user.is_active),
            "must_change_password": bool(user.must_change_password),
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "updated_at": user.updated_at.isoformat() if user.updated_at else None,
            "deactivated_at": user.deactivated_at.isoformat() if user.deactivated_at else None,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "memberships": memberships,
        }

    def deactivate_user(self, user_context: UserContext | None, username: str) -> LocalUser:
        """Deactivates a user and revokes all active sessions."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        normalized = self._normalize_and_validate_username(username)

        try:
            _require_sqlite_write_lock(self.db)
            user = self._get_user_by_username(normalized)
            if user is None:
                raise UserManagementNotFoundError("User not found.")
            if not user.is_active:
                raise UserManagementConflictError("User is already deactivated.")
            if self._is_last_active_admin(user):
                raise UserManagementConflictError(
                    "Cannot deactivate the last active administrator."
                )

            user.is_active = False
            user.deactivated_at = _utcnow()
            self._revoke_sessions(user.id)
            self._add_security_event(
                SecurityEventType.USER_DEACTIVATED,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": context.user_id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                },
            )
            self.db.commit()
            return user
        except UserManagementError:
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to deactivate user.") from None

    def activate_user(self, user_context: UserContext | None, username: str) -> LocalUser:
        """Re-activates a user without restoring sessions or revoked memberships."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        normalized = self._normalize_and_validate_username(username)

        try:
            _require_sqlite_write_lock(self.db)
            user = self._get_user_by_username(normalized)
            if user is None:
                raise UserManagementNotFoundError("User not found.")
            if user.is_active:
                raise UserManagementConflictError("User is already active.")

            user.is_active = True
            user.deactivated_at = None
            self._add_security_event(
                SecurityEventType.USER_ACTIVATED,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": context.user_id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                },
            )
            self.db.commit()
            return user
        except UserManagementError:
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to activate user.") from None

    def change_role(
        self,
        user_context: UserContext | None,
        username: str,
        new_role: str | UserRole,
    ) -> LocalUser:
        """Changes a user's global role with last-admin protection."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        normalized = self._normalize_and_validate_username(username)
        role = self._resolve_role(new_role)

        try:
            _require_sqlite_write_lock(self.db)
            user = self._get_user_by_username(normalized)
            if user is None:
                raise UserManagementNotFoundError("User not found.")
            if user.id == context.user_id:
                raise UserManagementAuthorizationError(
                    "You cannot change your own global role."
                )

            old_role = UserRole(user.global_role)
            if old_role == role:
                raise UserManagementConflictError("User already has the requested role.")

            if (
                old_role == UserRole.ADMINISTRATOR
                and role != UserRole.ADMINISTRATOR
                and self._is_last_active_admin(user)
            ):
                raise UserManagementConflictError(
                    "Cannot demote the last active administrator."
                )

            user.global_role = role.value
            self._add_security_event(
                SecurityEventType.ROLE_CHANGED,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": context.user_id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                    "old_role": old_role.value,
                    "new_role": role.value,
                },
            )
            self.db.commit()
            return user
        except UserManagementError:
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to change user role.") from None

    # ------------------------------------------------------------------
    # Password operations
    # ------------------------------------------------------------------

    def change_own_password(
        self,
        user_context: UserContext | None,
        current_password: str,
        new_password: str,
        session_token: str | None = None,
    ) -> None:
        """Changes the authenticated user's own password."""

        context = self._trusted_context(user_context)
        if not isinstance(current_password, str) or not isinstance(new_password, str):
            raise UserManagementInputError("Password values must be strings.")

        try:
            _require_sqlite_write_lock(self.db)
            user = self._get_user_by_id(context.user_id)
            if user is None or not user.is_active:
                raise UserManagementAuthorizationError("Authenticated user is not available.")

            if not self._passwords.verify_password(current_password, user.password_hash):
                raise UserManagementAuthorizationError("Current password is incorrect.")

            new_hash = self._passwords.hash_password(new_password)
            preserved_session_id = self._resolve_preserved_session_id(user.id, session_token)

            user.password_hash = new_hash
            user.must_change_password = False
            user.failed_login_count = 0
            user.locked_until = None
            self._revoke_sessions(user.id, except_session_id=preserved_session_id)
            self._add_security_event(
                SecurityEventType.PASSWORD_CHANGED,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": user.id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                },
            )
            self.db.commit()
        except (UserManagementError, ValueError):
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to change password.") from None

    def admin_reset_password(
        self,
        user_context: UserContext | None,
        username: str,
        temporary_password: str,
    ) -> LocalUser:
        """Sets a temporary password for another user and revokes all sessions."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        normalized = self._normalize_and_validate_username(username)
        self._passwords.validate_password(temporary_password)

        try:
            _require_sqlite_write_lock(self.db)
            user = self._get_user_by_username(normalized)
            if user is None:
                raise UserManagementNotFoundError("User not found.")
            if user.id == context.user_id:
                raise UserManagementConflictError(
                    "Administrators cannot reset their own password with this operation."
                )

            user.password_hash = self._passwords.hash_password(temporary_password)
            user.must_change_password = True
            user.failed_login_count = 0
            user.locked_until = None
            self._revoke_sessions(user.id)
            self._add_security_event(
                SecurityEventType.PASSWORD_RESET_BY_ADMIN,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": context.user_id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                },
            )
            self.db.commit()
            return user
        except (UserManagementError, ValueError):
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to reset password.") from None

    # ------------------------------------------------------------------
    # Membership operations
    # ------------------------------------------------------------------

    def list_user_memberships(
        self, user_context: UserContext | None, username: str
    ) -> list[dict[str, Any]]:
        """Lists project memberships for a user."""

        context = self._trusted_context(user_context)
        normalized = self._normalize_and_validate_username(username)
        try:
            user = self._get_user_by_username(normalized)
            if user is None:
                raise UserManagementNotFoundError("User not found.")
            if context.role != UserRole.ADMINISTRATOR and context.user_id != user.id:
                raise UserManagementAuthorizationError(
                    "You may only view your own memberships."
                )
            rows = (
                self.db.query(ProjectMembership, Project)
                .outerjoin(Project, Project.id == ProjectMembership.project_id)
                .filter(ProjectMembership.user_id == user.id)
                .order_by(ProjectMembership.created_at.asc())
                .all()
            )
        except UserManagementError:
            raise
        except SQLAlchemyError:
            raise UserManagementError("Unable to list memberships.") from None

        memberships: list[dict[str, Any]] = []
        for membership, project in rows:
            memberships.append(
                {
                    "project_id": membership.project_id,
                    "project_name": project.name if project is not None else None,
                    "status": membership.status,
                    "created_at": membership.created_at.isoformat() if membership.created_at else None,
                    "updated_at": membership.updated_at.isoformat() if membership.updated_at else None,
                }
            )
        return memberships

    def grant_project_membership(
        self,
        user_context: UserContext | None,
        username: str,
        project_id: str,
    ) -> ProjectMembership | None:
        """Grants ACTIVE membership or restores a revoked/suspended membership."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        normalized = self._normalize_and_validate_username(username)
        if not isinstance(project_id, str) or not project_id:
            raise UserManagementInputError("project_id must be a non-empty string.")

        try:
            _require_sqlite_write_lock(self.db)
            user = self._get_user_by_username(normalized)
            if user is None:
                raise UserManagementNotFoundError("User not found.")
            project = self.db.query(Project).filter(Project.id == project_id).one_or_none()
            if project is None:
                raise UserManagementNotFoundError("Project not found.")
            if not user.is_active:
                raise UserManagementConflictError(
                    "Cannot grant ACTIVE membership to an inactive user."
                )

            membership = (
                self.db.query(ProjectMembership)
                .filter(
                    ProjectMembership.user_id == user.id,
                    ProjectMembership.project_id == project.id,
                )
                .one_or_none()
            )
            if membership is not None and membership.status == MembershipStatus.ACTIVE.value:
                self.db.rollback()
                return None

            if membership is None:
                membership = ProjectMembership(
                    user_id=user.id,
                    project_id=project.id,
                    status=MembershipStatus.ACTIVE.value,
                    added_by=context.user_id,
                )
                self.db.add(membership)
            else:
                membership.status = MembershipStatus.ACTIVE.value
                membership.added_by = context.user_id
            self.db.flush()

            self._add_security_event(
                SecurityEventType.MEMBERSHIP_GRANTED,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": context.user_id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                    "project_id": project.id,
                },
            )
            self.db.commit()
            return membership
        except UserManagementError:
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to grant project membership.") from None

    def revoke_project_membership(
        self,
        user_context: UserContext | None,
        username: str,
        project_id: str,
    ) -> ProjectMembership | None:
        """Revokes a membership by status change (no physical delete)."""

        context = self._trusted_context(user_context)
        self._require_admin(context)
        normalized = self._normalize_and_validate_username(username)
        if not isinstance(project_id, str) or not project_id:
            raise UserManagementInputError("project_id must be a non-empty string.")

        try:
            _require_sqlite_write_lock(self.db)
            user = self._get_user_by_username(normalized)
            if user is None:
                raise UserManagementNotFoundError("User not found.")
            membership = (
                self.db.query(ProjectMembership)
                .filter(
                    ProjectMembership.user_id == user.id,
                    ProjectMembership.project_id == project_id,
                )
                .one_or_none()
            )
            if membership is None:
                raise UserManagementNotFoundError("Membership not found.")
            if membership.status == MembershipStatus.REVOKED.value:
                self.db.rollback()
                return None

            if self._would_remove_last_admin_project_access(user, project_id):
                raise UserManagementConflictError(
                    "Cannot revoke the last active administrator's required project access."
                )

            membership.status = MembershipStatus.REVOKED.value
            self.db.flush()
            self._add_security_event(
                SecurityEventType.MEMBERSHIP_REVOKED,
                user_id=user.id,
                username=user.username,
                detail={
                    "actor_user_id": context.user_id,
                    "target_user_id": user.id,
                    "target_username": user.username,
                    "project_id": project_id,
                },
            )
            self.db.commit()
            return membership
        except UserManagementError:
            self.db.rollback()
            raise
        except SQLAlchemyError:
            self.db.rollback()
            raise UserManagementError("Unable to revoke project membership.") from None