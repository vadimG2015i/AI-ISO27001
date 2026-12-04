"""Local authentication and trusted session resolution.

This module is the single production trust boundary for turning a local
username/password pair into a :class:`~iso_assistant.domain_config.UserContext`.

Security properties:
- Passwords are hashed with Argon2id and verified with the library's
  constant-time API; raw passwords and hashes never enter logs or exceptions.
- Session bearer tokens contain at least 256 bits of entropy. Only their
  SHA-256 hash is persisted; the raw token is returned to the caller exactly
  once.
- ``UserContext`` is built only from persisted ``LocalUser``,
  ``AuthSession``, and active ``ProjectMembership`` rows. Role, user id, and
  project ids are never accepted from request data.
- Every mutation (user counters, session, and ``SecurityEvent``) shares one
  transaction owned by this service. A security-event write failure rolls back
  the authentication change.
- No UI, CLI, bootstrap, SSO, or membership-management logic lives here.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import (
    AuthMethod,
    MembershipStatus,
    SecurityEventType,
    UserRole,
)
from iso_assistant.db.models import (
    AuthSession,
    LocalUser,
    ProjectMembership,
    SecurityEvent,
)
from iso_assistant.domain_config import UserContext
from iso_assistant.security.password_hasher import PasswordHasher
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

# Deliberately identical for every failed login so callers cannot distinguish
# unknown username, inactive account, locked account, or wrong password.
GENERIC_LOGIN_ERROR = "Invalid username or password."
GENERIC_SESSION_ERROR = "Invalid or expired session."

_MAX_USERNAME_LENGTH = 64
_SESSION_TOKEN_BYTES = 32  # 256 bits of entropy

# A valid Argon2id hash of a value no real account uses. Verifying a candidate
# against it keeps the unknown-user path's cost close to the real-verification
# path, mitigating username-enumeration timing differences. It is not a secret.
_DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=2$TYLAVacOVD8mgJldX/aiyA$"
    "Ghe7OMgh0jXmQkbJ0XvcNZpod4irBOMcck8Ma65vYQM"
)


class UnauthorizedActionError(Exception):
    """Raised when an unauthorized action is attempted, e.g., when a user has an inactive membership."""

class AuthenticationError(Exception):
    """Raised when authentication cannot be completed.

    Messages are safe to return to an untrusted caller and contain no password,
    hash, token, or SQL detail.
    """


class InvalidSessionError(AuthenticationError):
    """Raised when a session token is missing, unknown, revoked, or expired."""


class UserInactiveError(AuthenticationError):
    """Raised when an inactive account attempts a protected operation."""


def normalize_username(username: str) -> str:
    """Applies the single canonical username rule: trim and lower-case."""

    if not isinstance(username, str):
        return ""
    return username.strip().lower()


def _utcnow() -> datetime:
    """Returns the current timezone-aware UTC timestamp."""

    return datetime.now(UTC)


def _as_utc(value: datetime | None) -> datetime | None:
    """Normalizes a possibly-naive SQLite timestamp to UTC.

    SQLite's ``DateTime`` column returns naive datetimes. Values are written as
    UTC wall time, so attaching UTC to a naive value is correct and avoids
    aware/naive comparison errors.
    """

    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class AuthenticationService:
    """Owns local login, logout, session validation, and password changes."""

    def __init__(
        self,
        db: Session,
        *,
        password_hasher: PasswordHasher | None = None,
        max_failed_logins: int | None = None,
        lockout_minutes: int | None = None,
        session_ttl_minutes: int | None = None,
    ) -> None:
        self.db = db
        self._passwords = password_hasher or PasswordHasher()
        self._max_failed_logins = (
            settings.auth_max_failed_logins
            if max_failed_logins is None
            else max_failed_logins
        )
        self._lockout_minutes = (
            settings.auth_lockout_minutes if lockout_minutes is None else lockout_minutes
        )
        self._session_ttl_minutes = (
            settings.auth_session_ttl_minutes
            if session_ttl_minutes is None
            else session_ttl_minutes
        )
        if self._max_failed_logins < 1:
            raise ValueError("max_failed_logins must be at least 1.")
        if self._lockout_minutes < 1:
            raise ValueError("lockout_minutes must be at least 1.")
        if self._session_ttl_minutes < 1:
            raise ValueError("session_ttl_minutes must be at least 1.")

    # ------------------------------------------------------------------
    # Token primitives
    # ------------------------------------------------------------------

    @staticmethod
    def _hash_token(session_token: str) -> str:
        """Returns the SHA-256 hex digest used as the stored token identifier."""

        return hashlib.sha256(session_token.encode("utf-8")).hexdigest()

    @staticmethod
    def _new_session_token() -> str:
        """Returns a URL-safe bearer token with 256 bits of entropy."""

        return secrets.token_urlsafe(_SESSION_TOKEN_BYTES)

    # ------------------------------------------------------------------
    # Security events
    # ------------------------------------------------------------------

    def _add_security_event(
        self,
        event_type: SecurityEventType,
        *,
        user_id: str | None = None,
        username: str | None = None,
        success: bool = True,
        detail: str | None = None,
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
                detail=detail,
            )
        )

    @staticmethod
    def _safe_username(username: str | None) -> str | None:
        """Truncates a username for event storage without leaking oversized input."""

        if not isinstance(username, str) or not username:
            return None
        return username[:_MAX_USERNAME_LENGTH]

    def _record_failed_login(
        self,
        user: LocalUser | None,
        username: str | None,
        detail: str,
    ) -> None:
        """Records LOGIN_FAILED in the current transaction."""

        self._add_security_event(
            SecurityEventType.LOGIN_FAILED,
            user_id=user.id if user is not None else None,
            username=self._safe_username(username),
            success=False,
            detail=detail,
        )

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    def authenticate(self, username: str, password: str) -> str:
        """Authenticates a local user and returns a one-time raw session token.

        Raises:
            AuthenticationError: with the same generic message for every failure
                mode. The caller must not branch on the reason.
        """

        if not isinstance(username, str) or not isinstance(password, str):
            raise AuthenticationError(GENERIC_LOGIN_ERROR)

        normalized = normalize_username(username)
        if not normalized:
            raise AuthenticationError(GENERIC_LOGIN_ERROR)

        try:
            user = (
                self.db.query(LocalUser)
                .filter(LocalUser.username == normalized)
                .one_or_none()
            )

            if user is None:
                # Equalize timing with the real-verification path.
                self._passwords.verify_password(password, _DUMMY_PASSWORD_HASH)
                self._record_failed_login(None, normalized, "unknown username")
                self.db.commit()
                raise AuthenticationError(GENERIC_LOGIN_ERROR)

            if not user.is_active:
                self._record_failed_login(user, user.username, "inactive account")
                self.db.commit()
                raise AuthenticationError(GENERIC_LOGIN_ERROR)

            now = _utcnow()
            locked_until = _as_utc(user.locked_until)

            if locked_until is not None and locked_until > now:
                self._record_failed_login(user, user.username, "account locked")
                self.db.commit()
                raise AuthenticationError(GENERIC_LOGIN_ERROR)

            if locked_until is not None and locked_until <= now:
                # A lockout that has elapsed starts a fresh attempt budget.
                user.locked_until = None
                user.failed_login_count = 0

            if user.auth_method != AuthMethod.LOCAL_PASSWORD.value or not user.password_hash:
                self._passwords.verify_password(password, _DUMMY_PASSWORD_HASH)
                self._record_failed_login(user, user.username, "non-local identity")
                self.db.commit()
                raise AuthenticationError(GENERIC_LOGIN_ERROR)

            if not self._passwords.verify_password(password, user.password_hash):
                user.failed_login_count = int(user.failed_login_count or 0) + 1
                if user.failed_login_count >= self._max_failed_logins:
                    user.locked_until = now + timedelta(minutes=self._lockout_minutes)
                    self._record_failed_login(user, user.username, "invalid password; locked")
                    self._add_security_event(
                        SecurityEventType.ACCOUNT_LOCKED,
                        user_id=user.id,
                        username=user.username,
                        success=False,
                        detail="failed login threshold reached",
                    )
                else:
                    self._record_failed_login(user, user.username, "invalid password")
                self.db.commit()
                raise AuthenticationError(GENERIC_LOGIN_ERROR)

            # Success: reset counters, issue a session, and record the event.
            user.failed_login_count = 0
            user.locked_until = None
            user.last_login_at = now

            raw_token = self._new_session_token()
            self.db.add(
                AuthSession(
                    user_id=user.id,
                    token_hash=self._hash_token(raw_token),
                    expires_at=now + timedelta(minutes=self._session_ttl_minutes),
                    last_seen_at=now,
                )
            )
            self._add_security_event(
                SecurityEventType.LOGIN_SUCCEEDED,
                user_id=user.id,
                username=user.username,
                success=True,
            )
            self.db.commit()
            logger.info("Successful local login for user_id=%s", user.id)
            return raw_token
        except SQLAlchemyError:
            self.db.rollback()
            raise AuthenticationError(GENERIC_LOGIN_ERROR) from None

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def validate_session(self, session_token: str) -> UserContext:
        """Resolves an opaque token into a trusted, DB-derived ``UserContext``.

        The method accepts only the token. It never trusts caller-supplied role,
        user id, or project ids. Sessions are not auto-extended.
        """

        if not isinstance(session_token, str) or not session_token:
            raise InvalidSessionError(GENERIC_SESSION_ERROR)

        try:
            session = (
                self.db.query(AuthSession)
                .filter(AuthSession.token_hash == self._hash_token(session_token))
                .one_or_none()
            )
        except SQLAlchemyError:
            raise InvalidSessionError(GENERIC_SESSION_ERROR) from None
        if session is None:
            raise InvalidSessionError(GENERIC_SESSION_ERROR)

        if session.revoked_at is not None:
            raise InvalidSessionError(GENERIC_SESSION_ERROR)

        if _as_utc(session.expires_at) is None or _as_utc(session.expires_at) <= _utcnow():
            raise InvalidSessionError(GENERIC_SESSION_ERROR)

        user = session.user
        if user is None or not user.is_active:
            raise InvalidSessionError(GENERIC_SESSION_ERROR)

        try:
            role = UserRole(user.global_role)
        except (TypeError, ValueError):
            raise InvalidSessionError(GENERIC_SESSION_ERROR) from None

        try:
            active_memberships = (
                self.db.query(ProjectMembership)
                .filter(
                    ProjectMembership.user_id == user.id,
                    ProjectMembership.status == MembershipStatus.ACTIVE.value,
                )
                .all()
            )
        except SQLAlchemyError:
            raise InvalidSessionError(GENERIC_SESSION_ERROR) from None
        project_ids = frozenset(membership.project_id for membership in active_memberships)

        return UserContext(
            user_id=user.id,
            role=role,
            email=user.email,
            project_ids=project_ids,
            session_id=session.id,
        )

    def logout(self, session_token: str) -> None:
        """Revokes the session identified by ``session_token``.

        Unknown or already-revoked tokens are safe no-ops and do not create a new
        event or extend the session.
        """

        if not isinstance(session_token, str) or not session_token:
            return

        try:
            session = (
                self.db.query(AuthSession)
                .filter(AuthSession.token_hash == self._hash_token(session_token))
                .one_or_none()
            )
            if session is None or session.revoked_at is not None:
                return

            session.revoked_at = _utcnow()
            self._add_security_event(
                SecurityEventType.LOGOUT,
                user_id=session.user_id,
                username=session.user.username if session.user is not None else None,
                success=True,
            )
            self.db.commit()
            logger.info("Local logout for user_id=%s", session.user_id)
        except SQLAlchemyError:
            self.db.rollback()
            raise AuthenticationError("Unable to complete logout.") from None

    def revoke_all_user_sessions(self, user_id: str) -> int:
        """Revokes every active session for ``user_id`` and returns the count."""

        if not isinstance(user_id, str) or not user_id:
            raise ValueError("user_id must be a non-empty string.")

        try:
            revoked = self._revoke_sessions(user_id)
            self.db.commit()
            logger.info("Revoked %d session(s) for user_id=%s", revoked, user_id)
            return revoked
        except SQLAlchemyError:
            self.db.rollback()
            raise AuthenticationError("Unable to revoke sessions.") from None

    def _revoke_sessions(
        self,
        user_id: str,
        *,
        except_session_id: str | None = None,
        now: datetime | None = None,
    ) -> int:
        """Marks matching sessions revoked in the current transaction."""

        timestamp = now or _utcnow()
        sessions = (
            self.db.query(AuthSession)
            .filter(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
            .all()
        )

        revoked = 0
        for session in sessions:
            if except_session_id is not None and session.id == except_session_id:
                continue
            session.revoked_at = timestamp
            revoked += 1
        return revoked

    # ------------------------------------------------------------------
    # Password change
    # ------------------------------------------------------------------

    def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
        session_token: str | None = None,
    ) -> None:
        """Changes a local user's password and revokes other sessions.

        The current password is verified with Argon2id. The new password is
        validated against the configured policy before hashing. When a valid
        ``session_token`` is supplied, that session is preserved; all other
        sessions are revoked. All changes commit atomically.
        """

        if not isinstance(user_id, str) or not user_id:
            raise ValueError("user_id must be a non-empty string.")

        try:
            user = (
                self.db.query(LocalUser)
                .filter(LocalUser.id == user_id)
                .one_or_none()
            )
            if user is None:
                raise AuthenticationError("Invalid current password.")
            if not user.is_active:
                raise UserInactiveError("User account is not active.")
            if not self._passwords.verify_password(current_password, user.password_hash):
                raise AuthenticationError("Invalid current password.")

            new_hash = self._passwords.hash_password(new_password)

            current_session_id: str | None = None
            if isinstance(session_token, str) and session_token:
                current_session = (
                    self.db.query(AuthSession)
                    .filter(AuthSession.token_hash == self._hash_token(session_token))
                    .one_or_none()
                )
                if (
                    current_session is not None
                    and current_session.user_id == user.id
                    and current_session.revoked_at is None
                    and _as_utc(current_session.expires_at) is not None
                    and _as_utc(current_session.expires_at) > _utcnow()
                ):
                    current_session_id = current_session.id

            user.password_hash = new_hash
            user.must_change_password = False
            user.failed_login_count = 0
            user.locked_until = None
            self._revoke_sessions(user.id, except_session_id=current_session_id)
            self._add_security_event(
                SecurityEventType.PASSWORD_CHANGED,
                user_id=user.id,
                username=user.username,
                success=True,
            )
            self.db.commit()
            logger.info("Local password changed for user_id=%s", user.id)
        except SQLAlchemyError:
            self.db.rollback()
            raise AuthenticationError("Unable to change password.") from None