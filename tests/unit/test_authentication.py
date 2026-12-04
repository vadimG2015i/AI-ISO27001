"""Tests for TASK 05.1B local authentication and trusted session resolution."""

import hashlib
import inspect
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event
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
from iso_assistant.domain_config import UserContext
from iso_assistant.security.authentication import (
    GENERIC_LOGIN_ERROR,
    GENERIC_SESSION_ERROR,
    AuthenticationError,
    AuthenticationService,
    InvalidSessionError,
    UserInactiveError,
    normalize_username,
)
from iso_assistant.security.password_hasher import PasswordHasher, PasswordPolicyError

GOOD_PASSWORD = "CorrectHorseBatteryStaple"
WRONG_PASSWORD = "WrongPassword123"
DEFAULT_HASHER = PasswordHasher()


def make_user(
    db: Session,
    *,
    username: str = "alice",
    password: str = GOOD_PASSWORD,
    role: UserRole = UserRole.ANALYST,
    **kwargs,
) -> LocalUser:
    password_hash = kwargs.pop(
        "password_hash",
        DEFAULT_HASHER.hash_password(password) if password is not None else None,
    )
    user = LocalUser(
        username=username,
        display_name=kwargs.pop("display_name", username.title()),
        global_role=role.value,
        auth_method=kwargs.pop("auth_method", AuthMethod.LOCAL_PASSWORD.value),
        password_hash=password_hash,
        **kwargs,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_project(db: Session, name: str = "Project") -> Project:
    project = Project(name=name, organization_name=f"{name} Org")
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def make_membership(
    db: Session,
    user: LocalUser,
    project: Project,
    status: MembershipStatus = MembershipStatus.ACTIVE,
    membership_role: str | None = None,
) -> ProjectMembership:
    membership = ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        status=status.value,
        membership_role=membership_role,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


def service(db: Session, **kwargs) -> AuthenticationService:
    return AuthenticationService(db, **kwargs)


def login(db: Session, username: str = "alice", password: str = GOOD_PASSWORD) -> str:
    return service(db).authenticate(username, password)


def event_count(db: Session, event_type: SecurityEventType) -> int:
    return (
        db.query(SecurityEvent)
        .filter(SecurityEvent.event_type == event_type.value)
        .count()
    )


class TestPasswordHasher:
    def test_hash_is_argon2id_and_does_not_contain_password(self):
        digest = DEFAULT_HASHER.hash_password(GOOD_PASSWORD)

        assert digest.startswith("$argon2id$")
        assert GOOD_PASSWORD not in digest

    def test_correct_password_verifies_and_wrong_password_is_rejected(self):
        digest = DEFAULT_HASHER.hash_password(GOOD_PASSWORD)

        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, digest) is True
        assert DEFAULT_HASHER.verify_password(WRONG_PASSWORD, digest) is False

    def test_same_password_produces_different_hashes(self):
        first = DEFAULT_HASHER.hash_password(GOOD_PASSWORD)
        second = DEFAULT_HASHER.hash_password(GOOD_PASSWORD)

        assert first != second
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, first) is True
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, second) is True

    def test_empty_short_and_too_long_passwords_are_rejected(self):
        with pytest.raises(PasswordPolicyError):
            DEFAULT_HASHER.hash_password("")
        with pytest.raises(PasswordPolicyError):
            DEFAULT_HASHER.hash_password("short")
        with pytest.raises(PasswordPolicyError):
            DEFAULT_HASHER.hash_password("a" * (DEFAULT_HASHER.max_length + 1))

    def test_verify_rejects_empty_and_malformed_hash(self):
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, None) is False
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, "") is False
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, "not-an-argon2-hash") is False
        assert (
            DEFAULT_HASHER.verify_password(
                "", DEFAULT_HASHER.hash_password(GOOD_PASSWORD)
            )
            is False
        )

    def test_needs_rehash_detects_older_parameters(self):
        weak = PasswordHasher(time_cost=1)
        weak_digest = weak.hash_password(GOOD_PASSWORD)
        strong_digest = DEFAULT_HASHER.hash_password(GOOD_PASSWORD)

        assert DEFAULT_HASHER.needs_rehash(weak_digest) is True
        assert DEFAULT_HASHER.needs_rehash(strong_digest) is False
        assert DEFAULT_HASHER.needs_rehash(None) is True

    def test_policy_error_does_not_include_password(self):
        with pytest.raises(PasswordPolicyError) as exc_info:
            DEFAULT_HASHER.hash_password("short")

        assert "short" not in str(exc_info.value)


class TestLogin:
    def test_successful_login_creates_hashed_session_and_event(self, in_memory_db: Session):
        user = make_user(in_memory_db)

        token = login(in_memory_db)

        assert token
        assert len(token) >= 43
        session = in_memory_db.query(AuthSession).one()
        assert session.user_id == user.id
        assert session.token_hash == hashlib.sha256(token.encode("utf-8")).hexdigest()
        assert session.revoked_at is None
        assert session.expires_at is not None

        event = (
            in_memory_db.query(SecurityEvent)
            .filter(SecurityEvent.event_type == SecurityEventType.LOGIN_SUCCEEDED.value)
            .one()
        )
        assert event.user_id == user.id
        assert event.username == "alice"
        assert event.success is True

        in_memory_db.refresh(user)
        assert user.last_login_at is not None
        assert user.failed_login_count == 0

    def test_wrong_password_increments_counter_and_records_failure(self, in_memory_db: Session):
        user = make_user(in_memory_db)

        with pytest.raises(AuthenticationError) as exc_info:
            login(in_memory_db, password=WRONG_PASSWORD)

        assert str(exc_info.value) == GENERIC_LOGIN_ERROR
        in_memory_db.refresh(user)
        assert user.failed_login_count == 1
        event = (
            in_memory_db.query(SecurityEvent)
            .filter(SecurityEvent.event_type == SecurityEventType.LOGIN_FAILED.value)
            .one()
        )
        assert event.user_id == user.id
        assert event.success is False

    def test_unknown_username_records_failure_without_user_id(self, in_memory_db: Session):
        with pytest.raises(AuthenticationError):
            login(in_memory_db, username="nobody", password=WRONG_PASSWORD)

        event = (
            in_memory_db.query(SecurityEvent)
            .filter(SecurityEvent.event_type == SecurityEventType.LOGIN_FAILED.value)
            .one()
        )
        assert event.user_id is None
        assert event.username == "nobody"
        assert event.success is False

    def test_inactive_user_is_rejected_generically(self, in_memory_db: Session):
        make_user(in_memory_db, is_active=False)

        with pytest.raises(AuthenticationError) as exc_info:
            login(in_memory_db)

        assert str(exc_info.value) == GENERIC_LOGIN_ERROR
        assert in_memory_db.query(AuthSession).count() == 0
        event = (
            in_memory_db.query(SecurityEvent)
            .filter(SecurityEvent.event_type == SecurityEventType.LOGIN_FAILED.value)
            .one()
        )
        assert event.detail == "inactive account"

    def test_locked_account_rejects_even_correct_password(self, in_memory_db: Session):
        locked_until = datetime.now(UTC) + timedelta(hours=1)
        user = make_user(
            in_memory_db,
            failed_login_count=5,
            locked_until=locked_until,
        )

        with pytest.raises(AuthenticationError) as exc_info:
            login(in_memory_db)

        assert str(exc_info.value) == GENERIC_LOGIN_ERROR
        assert in_memory_db.query(AuthSession).count() == 0
        in_memory_db.refresh(user)
        assert user.locked_until is not None
        assert user.locked_until > datetime.now(UTC).replace(tzinfo=None)

    def test_threshold_lockout_and_lock_expiry_resets_counter(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db, max_failed_logins=3)

        for _ in range(3):
            with pytest.raises(AuthenticationError):
                auth.authenticate("alice", WRONG_PASSWORD)

        in_memory_db.refresh(user)
        assert user.failed_login_count == 3
        assert user.locked_until is not None
        assert event_count(in_memory_db, SecurityEventType.LOGIN_FAILED) == 3
        assert event_count(in_memory_db, SecurityEventType.ACCOUNT_LOCKED) == 1

        with pytest.raises(AuthenticationError):
            auth.authenticate("alice", GOOD_PASSWORD)

        in_memory_db.refresh(user)
        assert user.failed_login_count == 3
        user.locked_until = datetime.now(UTC) - timedelta(minutes=1)
        in_memory_db.commit()

        assert auth.authenticate("alice", GOOD_PASSWORD)
        in_memory_db.refresh(user)
        assert user.failed_login_count == 0
        assert user.locked_until is None

    def test_successful_login_resets_failed_counter(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db)

        with pytest.raises(AuthenticationError):
            auth.authenticate("alice", WRONG_PASSWORD)
        auth.authenticate("alice", GOOD_PASSWORD)

        in_memory_db.refresh(user)
        assert user.failed_login_count == 0
        assert user.locked_until is None

    def test_unknown_user_and_wrong_password_share_external_message(self, in_memory_db: Session):
        make_user(in_memory_db)

        with pytest.raises(AuthenticationError) as unknown:
            login(in_memory_db, username="nobody", password=WRONG_PASSWORD)
        with pytest.raises(AuthenticationError) as wrong:
            login(in_memory_db, username="alice", password=WRONG_PASSWORD)

        assert str(unknown.value) == str(wrong.value) == GENERIC_LOGIN_ERROR

    def test_username_is_normalized_before_lookup(self, in_memory_db: Session):
        make_user(in_memory_db, username="alice")

        token = login(in_memory_db, username="  ALICE  ")

        assert token
        assert normalize_username("  ALICE  ") == "alice"

    def test_non_local_identity_is_rejected(self, in_memory_db: Session):
        make_user(
            in_memory_db,
            username="sso-user",
            password=None,
            auth_method=AuthMethod.OIDC.value,
        )

        with pytest.raises(AuthenticationError) as exc_info:
            login(in_memory_db, username="sso-user", password=GOOD_PASSWORD)

        assert str(exc_info.value) == GENERIC_LOGIN_ERROR
        assert in_memory_db.query(AuthSession).count() == 0


class TestSessionValidation:
    def test_raw_token_is_not_stored(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)

        session = in_memory_db.query(AuthSession).one()
        assert token not in session.token_hash
        assert session.token_hash == hashlib.sha256(token.encode("utf-8")).hexdigest()

    def test_valid_token_returns_trusted_context(self, in_memory_db: Session):
        user = make_user(in_memory_db, email="alice@example.test")
        project = make_project(in_memory_db)
        make_membership(in_memory_db, user, project)

        token = login(in_memory_db)
        context = service(in_memory_db).validate_session(token)

        assert isinstance(context, UserContext)
        assert context.user_id == user.id
        assert context.role == UserRole.ANALYST
        assert context.email == "alice@example.test"
        assert context.project_ids == frozenset({project.id})

    def test_unknown_token_is_rejected(self, in_memory_db: Session):
        with pytest.raises(InvalidSessionError) as exc_info:
            service(in_memory_db).validate_session("unknown-token")

        assert str(exc_info.value) == GENERIC_SESSION_ERROR

    def test_expired_session_is_rejected(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)
        session = in_memory_db.query(AuthSession).one()
        session.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        in_memory_db.commit()

        with pytest.raises(InvalidSessionError):
            service(in_memory_db).validate_session(token)

    def test_revoked_session_is_rejected(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)
        session = in_memory_db.query(AuthSession).one()
        session.revoked_at = datetime.now(UTC)
        in_memory_db.commit()

        with pytest.raises(InvalidSessionError):
            service(in_memory_db).validate_session(token)

    def test_inactive_user_session_is_rejected(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)
        user = in_memory_db.query(LocalUser).one()
        user.is_active = False
        in_memory_db.commit()

        with pytest.raises(InvalidSessionError):
            service(in_memory_db).validate_session(token)

    def test_no_active_membership_yields_empty_project_ids(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)

        context = service(in_memory_db).validate_session(token)

        assert context.project_ids == frozenset()

    def test_multiple_active_memberships_are_included(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        first = make_project(in_memory_db, "First")
        second = make_project(in_memory_db, "Second")
        make_membership(in_memory_db, user, first)
        make_membership(in_memory_db, user, second)

        token = login(in_memory_db)
        context = service(in_memory_db).validate_session(token)

        assert context.project_ids == frozenset({first.id, second.id})

    def test_non_active_memberships_are_excluded(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        active = make_project(in_memory_db, "Active")
        suspended = make_project(in_memory_db, "Suspended")
        revoked = make_project(in_memory_db, "Revoked")
        make_membership(in_memory_db, user, active, MembershipStatus.ACTIVE)
        make_membership(in_memory_db, user, suspended, MembershipStatus.SUSPENDED)
        make_membership(in_memory_db, user, revoked, MembershipStatus.REVOKED)

        token = login(in_memory_db)
        context = service(in_memory_db).validate_session(token)

        assert context.project_ids == frozenset({active.id})

    def test_membership_role_cannot_elevate_global_role(self, in_memory_db: Session):
        user = make_user(in_memory_db, role=UserRole.ANALYST)
        project = make_project(in_memory_db)
        make_membership(
            in_memory_db,
            user,
            project,
            membership_role=UserRole.ADMINISTRATOR.value,
        )

        token = login(in_memory_db)
        context = service(in_memory_db).validate_session(token)

        assert context.role == UserRole.ANALYST
        assert context.project_ids == frozenset({project.id})

    def test_global_role_change_is_reflected_on_next_validation(self, in_memory_db: Session):
        user = make_user(in_memory_db, role=UserRole.ANALYST)
        token = login(in_memory_db)
        assert service(in_memory_db).validate_session(token).role == UserRole.ANALYST

        user.global_role = UserRole.ADMINISTRATOR.value
        in_memory_db.commit()

        assert service(in_memory_db).validate_session(token).role == UserRole.ADMINISTRATOR

    def test_validation_does_not_auto_extend_expiry(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)
        session = in_memory_db.query(AuthSession).one()
        before = session.expires_at
        before_seen = session.last_seen_at

        service(in_memory_db).validate_session(token)

        in_memory_db.refresh(session)
        assert session.expires_at == before
        assert session.last_seen_at == before_seen

    def test_forged_role_and_project_ids_cannot_be_passed_to_public_api(self):
        params = inspect.signature(AuthenticationService.validate_session).parameters
        assert list(params) == ["self", "session_token"]

        for name, member in inspect.getmembers(AuthenticationService, inspect.isfunction):
            if name.startswith("_"):
                continue
            member_params = inspect.signature(member).parameters
            assert "role" not in member_params
            assert "project_ids" not in member_params


class TestLogout:
    def test_logout_revokes_session(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)

        service(in_memory_db).logout(token)

        session = in_memory_db.query(AuthSession).one()
        assert session.revoked_at is not None
        with pytest.raises(InvalidSessionError):
            service(in_memory_db).validate_session(token)
        assert event_count(in_memory_db, SecurityEventType.LOGOUT) == 1

    def test_repeated_logout_is_safe_and_does_not_duplicate_event(self, in_memory_db: Session):
        make_user(in_memory_db)
        token = login(in_memory_db)
        auth = service(in_memory_db)

        auth.logout(token)
        auth.logout(token)

        session = in_memory_db.query(AuthSession).one()
        assert session.revoked_at is not None
        assert event_count(in_memory_db, SecurityEventType.LOGOUT) == 1

    def test_unknown_token_logout_is_noop(self, in_memory_db: Session):
        service(in_memory_db).logout("unknown-token")

        assert in_memory_db.query(AuthSession).count() == 0
        assert event_count(in_memory_db, SecurityEventType.LOGOUT) == 0


class TestPasswordChange:
    def test_password_change_updates_hash_and_event(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        old_hash = user.password_hash
        token = login(in_memory_db)

        service(in_memory_db).change_password(
            user.id,
            GOOD_PASSWORD,
            "NewCorrectHorseBatteryStaple",
            session_token=token,
        )

        in_memory_db.refresh(user)
        assert user.password_hash != old_hash
        assert user.must_change_password is False
        assert user.failed_login_count == 0
        assert event_count(in_memory_db, SecurityEventType.PASSWORD_CHANGED) == 1

    def test_old_password_stops_working_and_new_password_works(self, in_memory_db: Session):
        make_user(in_memory_db)
        service(in_memory_db).change_password(
            in_memory_db.query(LocalUser).one().id,
            GOOD_PASSWORD,
            "NewCorrectHorseBatteryStaple",
        )
        auth = service(in_memory_db)

        with pytest.raises(AuthenticationError):
            auth.authenticate("alice", GOOD_PASSWORD)
        assert auth.authenticate("alice", "NewCorrectHorseBatteryStaple")

    def test_wrong_current_password_is_rejected_without_changes(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        old_hash = user.password_hash

        with pytest.raises(AuthenticationError):
            service(in_memory_db).change_password(
                user.id,
                WRONG_PASSWORD,
                "NewCorrectHorseBatteryStaple",
            )

        in_memory_db.refresh(user)
        assert user.password_hash == old_hash
        assert event_count(in_memory_db, SecurityEventType.PASSWORD_CHANGED) == 0

    def test_other_sessions_are_revoked_and_current_is_preserved(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db)
        current_token = auth.authenticate("alice", GOOD_PASSWORD)
        other_token = auth.authenticate("alice", GOOD_PASSWORD)

        auth.change_password(
            user.id,
            GOOD_PASSWORD,
            "NewCorrectHorseBatteryStaple",
            session_token=current_token,
        )

        assert auth.validate_session(current_token).user_id == user.id
        with pytest.raises(InvalidSessionError):
            auth.validate_session(other_token)

    def test_password_change_without_token_revokes_all_sessions(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db)
        token = auth.authenticate("alice", GOOD_PASSWORD)

        auth.change_password(user.id, GOOD_PASSWORD, "NewCorrectHorseBatteryStaple")

        with pytest.raises(InvalidSessionError):
            auth.validate_session(token)

    def test_inactive_user_cannot_change_password(self, in_memory_db: Session):
        user = make_user(in_memory_db, is_active=False)

        with pytest.raises(UserInactiveError):
            service(in_memory_db).change_password(
                user.id,
                GOOD_PASSWORD,
                "NewCorrectHorseBatteryStaple",
            )

    def test_weak_new_password_is_rejected(self, in_memory_db: Session):
        user = make_user(in_memory_db)

        with pytest.raises(PasswordPolicyError):
            service(in_memory_db).change_password(user.id, GOOD_PASSWORD, "short")

    def test_revoke_all_user_sessions_returns_count(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db)
        auth.authenticate("alice", GOOD_PASSWORD)
        auth.authenticate("alice", GOOD_PASSWORD)

        assert auth.revoke_all_user_sessions(user.id) == 2
        assert in_memory_db.query(AuthSession).filter(AuthSession.revoked_at.is_(None)).count() == 0


class TestTransactionAtomicity:
    def test_failed_login_rolls_back_counter_when_event_write_fails(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db)

        def fail_security_event(session, flush_context, instances):
            if any(isinstance(obj, SecurityEvent) for obj in session.new):
                raise SQLAlchemyError("simulated security-event write failure")

        event.listen(in_memory_db, "before_flush", fail_security_event)
        try:
            with pytest.raises(AuthenticationError):
                auth.authenticate("alice", WRONG_PASSWORD)
        finally:
            event.remove(in_memory_db, "before_flush", fail_security_event)

        reloaded = in_memory_db.query(LocalUser).filter(LocalUser.id == user.id).one()
        assert reloaded.failed_login_count == 0
        assert in_memory_db.query(SecurityEvent).count() == 0

    def test_successful_login_rolls_back_session_and_event_on_failure(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db)

        def fail_security_event(session, flush_context, instances):
            if any(isinstance(obj, SecurityEvent) for obj in session.new):
                raise SQLAlchemyError("simulated security-event write failure")

        event.listen(in_memory_db, "before_flush", fail_security_event)
        try:
            with pytest.raises(AuthenticationError):
                auth.authenticate("alice", GOOD_PASSWORD)
        finally:
            event.remove(in_memory_db, "before_flush", fail_security_event)

        assert in_memory_db.query(AuthSession).count() == 0
        assert in_memory_db.query(SecurityEvent).count() == 0
        reloaded = in_memory_db.query(LocalUser).filter(LocalUser.id == user.id).one()
        assert reloaded.last_login_at is None

    def test_password_change_rolls_back_on_event_failure(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth = service(in_memory_db)
        token = auth.authenticate("alice", GOOD_PASSWORD)
        old_hash = user.password_hash

        def fail_security_event(session, flush_context, instances):
            if any(isinstance(obj, SecurityEvent) for obj in session.new):
                raise SQLAlchemyError("simulated security-event write failure")

        event.listen(in_memory_db, "before_flush", fail_security_event)
        try:
            with pytest.raises(AuthenticationError):
                auth.change_password(
                    user.id,
                    GOOD_PASSWORD,
                    "NewCorrectHorseBatteryStaple",
                    session_token=token,
                )
        finally:
            event.remove(in_memory_db, "before_flush", fail_security_event)

        reloaded = in_memory_db.query(LocalUser).filter(LocalUser.id == user.id).one()
        assert reloaded.password_hash == old_hash
        assert event_count(in_memory_db, SecurityEventType.PASSWORD_CHANGED) == 0


class TestAuthenticationSecurityProperties:
    def test_session_token_has_sufficient_entropy_and_uniqueness(self, in_memory_db: Session):
        make_user(in_memory_db)
        auth = service(in_memory_db)

        tokens = [auth.authenticate("alice", GOOD_PASSWORD) for _ in range(10)]

        assert all(len(token) >= 43 for token in tokens)
        assert len(set(tokens)) == len(tokens)

    def test_passwords_hashes_and_tokens_are_absent_from_logs(
        self, in_memory_db: Session, caplog
    ):
        make_user(in_memory_db)
        auth = service(in_memory_db)

        with caplog.at_level("DEBUG", logger="iso_assistant.security.authentication"):
            token = auth.authenticate("alice", GOOD_PASSWORD)

        assert GOOD_PASSWORD not in caplog.text
        assert token not in caplog.text
        session = in_memory_db.query(AuthSession).one()
        assert session.token_hash not in caplog.text

    def test_passwords_hashes_and_tokens_are_absent_from_security_events(
        self, in_memory_db: Session
    ):
        make_user(in_memory_db)
        auth = service(in_memory_db)

        token = auth.authenticate("alice", GOOD_PASSWORD)
        session = in_memory_db.query(AuthSession).one()

        for security_event in in_memory_db.query(SecurityEvent).all():
            assert GOOD_PASSWORD not in (security_event.detail or "")
            assert token not in (security_event.detail or "")
            assert session.token_hash not in (security_event.detail or "")

    def test_consecutive_failed_logins_enforce_lockout_without_bypass(
        self, in_memory_db: Session
    ):
        user = make_user(in_memory_db)
        auth = service(in_memory_db, max_failed_logins=2)

        for _ in range(2):
            with pytest.raises(AuthenticationError):
                auth.authenticate("alice", WRONG_PASSWORD)

        in_memory_db.refresh(user)
        assert user.locked_until is not None
        with pytest.raises(AuthenticationError):
            auth.authenticate("alice", GOOD_PASSWORD)

    def test_username_normalization_is_trim_and_lowercase(self):
        assert normalize_username("  Alice  ") == "alice"
        assert normalize_username("ALICE") == "alice"
        assert normalize_username("") == ""
        assert normalize_username(None) == ""

def test_unknown_user_uses_dummy_verification(in_memory_db):
    """Unknown users must not return before the password-verification cost."""

    hasher = PasswordHasher()
    original = hasher.verify_password
    seen = []

    def spy(password, password_hash):
        seen.append(password_hash)
        return original(password, password_hash)

    hasher.verify_password = spy
    service = AuthenticationService(in_memory_db, password_hasher=hasher)

    with pytest.raises(AuthenticationError) as exc:
        service.authenticate("nobody", GOOD_PASSWORD)

    assert str(exc.value) == GENERIC_LOGIN_ERROR
    assert seen and seen[0].startswith("$argon2id$")
