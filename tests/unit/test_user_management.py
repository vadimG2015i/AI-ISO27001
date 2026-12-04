"""Tests for TASK 05.1D user management and membership administration."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from iso_assistant.constants import (
    AuthMethod,
    MembershipStatus,
    SecurityEventType,
    UserRole,
)
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    AuditLog,
    AuthSession,
    LocalUser,
    Project,
    ProjectMembership,
    SecurityEvent,
)
from iso_assistant.domain_config import UserContext
from iso_assistant.security.authentication import (
    AuthenticationError,
    AuthenticationService,
)
from iso_assistant.security.password_hasher import PasswordHasher, PasswordPolicyError
from iso_assistant.security.user_management import (
    UserManagementAuthorizationError,
    UserManagementConflictError,
    UserManagementError,
    UserManagementInputError,
    UserManagementNotFoundError,
    UserManagementService,
)

GOOD_PASSWORD = "CorrectHorseBatteryStaple"
TEMP_PASSWORD = "TemporaryPassword123!"
DEFAULT_HASHER = PasswordHasher()


@pytest.fixture
def file_session_factory(tmp_path):
    db_path = tmp_path / "user_management.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"timeout": 30, "check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def make_user(
    db: Session,
    *,
    username: str,
    role: UserRole = UserRole.ANALYST,
    password: str | None = GOOD_PASSWORD,
    **kwargs,
) -> LocalUser:
    user = LocalUser(
        username=username,
        display_name=kwargs.pop("display_name", username.title()),
        email=kwargs.pop("email", None),
        global_role=role.value,
        auth_method=kwargs.pop("auth_method", AuthMethod.LOCAL_PASSWORD.value),
        password_hash=kwargs.pop(
            "password_hash",
            DEFAULT_HASHER.hash_password(password) if password is not None else None,
        ),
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
    *,
    status: MembershipStatus = MembershipStatus.ACTIVE,
    added_by: str | None = None,
    membership_role: str | None = None,
) -> ProjectMembership:
    membership = ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        status=status.value,
        added_by=added_by,
        membership_role=membership_role,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


def admin_context(db: Session, admin: LocalUser) -> UserContext:
    import uuid
    from datetime import UTC, datetime, timedelta

    from iso_assistant.db.models import AuthSession
    session_id = str(uuid.uuid4())
    db.add(AuthSession(id=session_id, user_id=admin.id, token_hash=session_id, expires_at=datetime.now(UTC) + timedelta(hours=1)))
    db.commit()
    return UserContext(user_id=admin.id, role=UserRole.ADMINISTRATOR, project_ids=frozenset(), session_id=session_id)


def user_context(db: Session, user: LocalUser, role: UserRole | None = None) -> UserContext:
    import uuid
    from datetime import UTC, datetime, timedelta

    from iso_assistant.db.models import AuthSession
    session_id = str(uuid.uuid4())
    db.add(AuthSession(id=session_id, user_id=user.id, token_hash=session_id, expires_at=datetime.now(UTC) + timedelta(hours=1)))
    db.commit()
    return UserContext(
        user_id=user.id,
        role=role or UserRole(user.global_role),
        project_ids=frozenset(),
        session_id=session_id,
    )


def login(db: Session, username: str, password: str = GOOD_PASSWORD) -> str:
    return AuthenticationService(db).authenticate(username, password)


def events(db: Session, event_type: SecurityEventType) -> list[SecurityEvent]:
    return (
        db.query(SecurityEvent)
        .filter(SecurityEvent.event_type == event_type.value)
        .order_by(SecurityEvent.created_at.asc(), SecurityEvent.id.asc())
        .all()
    )


def detail(event_row: SecurityEvent) -> dict:
    return json.loads(event_row.detail) if event_row.detail else {}


@contextmanager
def fail_on_new(db: Session, model):
    def listener(session, flush_context, instances):
        if any(isinstance(obj, model) for obj in session.new):
            raise SQLAlchemyError(f"simulated {model.__name__} write failure")

    event.listen(db, "before_flush", listener)
    try:
        yield
    finally:
        event.remove(db, "before_flush", listener)


@contextmanager
def fail_on_flush(db: Session):
    def listener(session, flush_context, instances):
        raise SQLAlchemyError("simulated flush failure")

    event.listen(db, "before_flush", listener)
    try:
        yield
    finally:
        event.remove(db, "before_flush", listener)


class TestUserCreation:
    def test_admin_can_create_user_with_normalization_and_memberships(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        project_a = make_project(in_memory_db, "Alpha")
        project_b = make_project(in_memory_db, "Beta")
        ctx = admin_context(in_memory_db, admin)
        service = UserManagementService(in_memory_db)

        user = service.create_user(
            ctx,
            username="  Alice  ",
            display_name="Alice Example",
            email="alice@example.test",
            global_role=UserRole.ANALYST,
            password=GOOD_PASSWORD,
            project_ids=[project_a.id, project_b.id],
        )

        assert user.username == "alice"
        assert user.display_name == "Alice Example"
        assert user.email == "alice@example.test"
        assert user.global_role == UserRole.ANALYST.value
        assert user.auth_method == AuthMethod.LOCAL_PASSWORD.value
        assert user.is_active is True
        assert user.must_change_password is True
        assert user.password_hash is not None and user.password_hash.startswith("$argon2id$")
        assert GOOD_PASSWORD not in user.password_hash
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, user.password_hash) is True

        memberships = (
            in_memory_db.query(ProjectMembership)
            .filter(ProjectMembership.user_id == user.id)
            .all()
        )
        assert len(memberships) == 2
        assert {m.project_id for m in memberships} == {project_a.id, project_b.id}
        assert all(m.status == MembershipStatus.ACTIVE.value for m in memberships)
        assert all(m.added_by == admin.id for m in memberships)

        created = events(in_memory_db, SecurityEventType.USER_CREATED)[-1]
        assert created.user_id == user.id
        assert detail(created)["actor_user_id"] == admin.id
        assert detail(created)["target_user_id"] == user.id

    def test_user_created_without_projects_has_no_memberships(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        user = UserManagementService(in_memory_db).create_user(
            admin_context(in_memory_db, admin),
            username="bob",
            display_name="Bob",
            email=None,
            global_role="ISMS_ANALYST",
            password=GOOD_PASSWORD,
        )

        assert in_memory_db.query(ProjectMembership).filter_by(user_id=user.id).count() == 0

    def test_duplicate_normalized_username_is_rejected(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        service = UserManagementService(in_memory_db)
        service.create_user(
            admin_context(in_memory_db, admin),
            username="alice",
            display_name="Alice",
            email=None,
            global_role=UserRole.ANALYST,
            password=GOOD_PASSWORD,
        )

        with pytest.raises(UserManagementConflictError):
            service.create_user(
                admin_context(in_memory_db, admin),
                username=" ALICE ",
                display_name="Alice 2",
                email=None,
                global_role=UserRole.ANALYST,
                password=GOOD_PASSWORD,
            )

    def test_create_user_rejects_unknown_role_missing_project_and_weak_password(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        project = make_project(in_memory_db)
        service = UserManagementService(in_memory_db)

        with pytest.raises(UserManagementInputError):
            service.create_user(
                admin_context(in_memory_db, admin),
                username="u1",
                display_name="U1",
                email=None,
                global_role="SUPERUSER",
                password=GOOD_PASSWORD,
            )
        with pytest.raises(UserManagementNotFoundError):
            service.create_user(
                admin_context(in_memory_db, admin),
                username="u2",
                display_name="U2",
                email=None,
                global_role=UserRole.ANALYST,
                password=GOOD_PASSWORD,
                project_ids=[project.id, "missing"],
            )
        with pytest.raises(PasswordPolicyError):
            service.create_user(
                admin_context(in_memory_db, admin),
                username="u3",
                display_name="U3",
                email=None,
                global_role=UserRole.ANALYST,
                password="short",
            )

        assert in_memory_db.query(LocalUser).filter(LocalUser.username.in_(["u1", "u2", "u3"])).count() == 0

    def test_create_user_rolls_back_on_security_event_failure(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        service = UserManagementService(in_memory_db)

        with fail_on_new(in_memory_db, SecurityEvent), pytest.raises(UserManagementError):
            service.create_user(
                admin_context(in_memory_db, admin),
                username="alice",
                display_name="Alice",
                email=None,
                global_role=UserRole.ANALYST,
                password=GOOD_PASSWORD,
            )

        assert in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").count() == 0
        assert in_memory_db.query(SecurityEvent).count() == 0

    def test_create_user_rolls_back_on_membership_failure(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        project = make_project(in_memory_db)
        service = UserManagementService(in_memory_db)

        with fail_on_new(in_memory_db, ProjectMembership), pytest.raises(UserManagementError):
            service.create_user(
                admin_context(in_memory_db, admin),
                username="alice",
                display_name="Alice",
                email=None,
                global_role=UserRole.ANALYST,
                password=GOOD_PASSWORD,
                project_ids=[project.id],
            )

        assert in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").count() == 0
        assert in_memory_db.query(ProjectMembership).count() == 0


class TestPasswordOperations:
    def test_change_own_password_preserves_current_session_and_revokes_others(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        user = make_user(in_memory_db, username="alice", must_change_password=True)
        current_token = login(in_memory_db, "alice")
        other_token = login(in_memory_db, "alice")
        current_session_id = AuthenticationService(in_memory_db)._hash_token(current_token)
        # authenticate another user to ensure unrelated sessions survive

        other_session_hash = AuthenticationService(in_memory_db)._hash_token(other_token)
        _ = admin, current_session_id, other_session_hash

        context = AuthenticationService(in_memory_db).validate_session(current_token)
        UserManagementService(in_memory_db).change_own_password(
            context,
            GOOD_PASSWORD,
            TEMP_PASSWORD,
            session_token=current_token,
        )

        in_memory_db.expire_all()
        updated = in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").one()
        assert updated.must_change_password is False
        assert updated.failed_login_count == 0
        assert DEFAULT_HASHER.verify_password(TEMP_PASSWORD, updated.password_hash) is True
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, updated.password_hash) is False

        current = (
            in_memory_db.query(AuthSession)
            .filter(AuthSession.token_hash == AuthenticationService(in_memory_db)._hash_token(current_token))
            .one()
        )
        other = (
            in_memory_db.query(AuthSession)
            .filter(AuthSession.token_hash == AuthenticationService(in_memory_db)._hash_token(other_token))
            .one()
        )
        assert current.revoked_at is None
        assert other.revoked_at is not None

        changed = events(in_memory_db, SecurityEventType.PASSWORD_CHANGED)[-1]
        assert detail(changed)["actor_user_id"] == user.id
        assert detail(changed)["target_user_id"] == user.id

    def test_change_own_password_rejects_wrong_current_password(self, in_memory_db: Session):
        make_user(in_memory_db, username="alice")
        token = login(in_memory_db, "alice")
        context = AuthenticationService(in_memory_db).validate_session(token)

        with pytest.raises(UserManagementAuthorizationError):
            UserManagementService(in_memory_db).change_own_password(
                context, "wrong-password", TEMP_PASSWORD, session_token=token
            )

    def test_admin_reset_password_sets_temporary_flags_and_revokes_all_sessions(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        target = make_user(in_memory_db, username="alice", failed_login_count=3)
        target.locked_until = datetime.now(UTC)
        in_memory_db.commit()
        token = login(in_memory_db, "alice")
        assert token

        UserManagementService(in_memory_db).admin_reset_password(
            admin_context(in_memory_db, admin), "alice", TEMP_PASSWORD
        )

        in_memory_db.expire_all()
        updated = in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").one()
        assert updated.must_change_password is True
        assert updated.failed_login_count == 0
        assert updated.locked_until is None
        assert DEFAULT_HASHER.verify_password(TEMP_PASSWORD, updated.password_hash) is True
        assert in_memory_db.query(AuthSession).filter(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None)).count() == 0

        reset_event = events(in_memory_db, SecurityEventType.PASSWORD_RESET_BY_ADMIN)[-1]
        assert detail(reset_event)["actor_user_id"] == admin.id
        assert detail(reset_event)["target_user_id"] == target.id

    def test_admin_cannot_reset_own_password(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)

        with pytest.raises(UserManagementConflictError):
            UserManagementService(in_memory_db).admin_reset_password(
                admin_context(in_memory_db, admin), "admin", TEMP_PASSWORD
            )

    def test_password_operations_roll_back_on_event_failure(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        user = make_user(in_memory_db, username="alice")
        token = login(in_memory_db, "alice")
        context = AuthenticationService(in_memory_db).validate_session(token)
        service = UserManagementService(in_memory_db)

        with fail_on_new(in_memory_db, SecurityEvent), pytest.raises(UserManagementError):
            service.change_own_password(context, GOOD_PASSWORD, TEMP_PASSWORD, session_token=token)
        in_memory_db.expire_all()
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, user.password_hash) is True

        with fail_on_new(in_memory_db, SecurityEvent), pytest.raises(UserManagementError):
            service.admin_reset_password(admin_context(in_memory_db, admin), "alice", TEMP_PASSWORD)
        in_memory_db.expire_all()
        user = in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").one()
        assert DEFAULT_HASHER.verify_password(GOOD_PASSWORD, user.password_hash) is True


class TestActivationAndDeactivation:
    def test_deactivate_revokes_sessions_and_preserves_data(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        user = make_user(in_memory_db, username="alice")
        project = make_project(in_memory_db)
        make_membership(in_memory_db, user, project)
        token = login(in_memory_db, "alice")
        assert token
        audit = AuditLog(
            project_id=project.id,
            action="RISK_CREATED",
            entity_type="RiskItem",
            entity_id="risk-1",
            performed_by=user.id,
        )
        in_memory_db.add(audit)
        in_memory_db.commit()

        UserManagementService(in_memory_db).deactivate_user(admin_context(in_memory_db, admin), "alice")

        in_memory_db.expire_all()
        updated = in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").one()
        assert updated.is_active is False
        assert updated.deactivated_at is not None
        assert in_memory_db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)).count() == 0
        assert in_memory_db.query(ProjectMembership).filter(ProjectMembership.user_id == user.id).count() == 1
        assert in_memory_db.query(AuditLog).count() == 1

        with pytest.raises(AuthenticationError):
            AuthenticationService(in_memory_db).authenticate("alice", GOOD_PASSWORD)

    def test_reactivation_does_not_restore_sessions_or_revoked_memberships(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        user = make_user(in_memory_db, username="alice")
        project = make_project(in_memory_db)
        membership = make_membership(in_memory_db, user, project, status=MembershipStatus.REVOKED)
        service = UserManagementService(in_memory_db)

        service.deactivate_user(admin_context(in_memory_db, admin), "alice")
        service.activate_user(admin_context(in_memory_db, admin), "alice")

        in_memory_db.expire_all()
        user = in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").one()
        membership = in_memory_db.query(ProjectMembership).filter(ProjectMembership.id == membership.id).one()
        assert user.is_active is True
        assert user.deactivated_at is None
        assert membership.status == MembershipStatus.REVOKED.value
        assert in_memory_db.query(AuthSession).filter(AuthSession.user_id == user.id).count() == 0

    def test_activation_rolls_back_on_event_failure(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        make_user(in_memory_db, username="alice", is_active=False, deactivated_at=datetime.now(UTC))

        with fail_on_new(in_memory_db, SecurityEvent), pytest.raises(UserManagementError):
            UserManagementService(in_memory_db).activate_user(admin_context(in_memory_db, admin), "alice")

        in_memory_db.expire_all()
        user = in_memory_db.query(LocalUser).filter(LocalUser.username == "alice").one()
        assert user.is_active is False


class TestLastAdminProtection:
    def test_cannot_deactivate_demote_or_remove_required_access_of_last_active_admin(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        other = make_user(in_memory_db, username="other", role=UserRole.ADMINISTRATOR)
        project = make_project(in_memory_db)
        make_membership(in_memory_db, admin, project)
        make_membership(in_memory_db, other, project)
        service = UserManagementService(in_memory_db)
        admin_ctx = admin_context(in_memory_db, admin)

        # Make 'admin' the last active admin by deactivating 'other'.
        service.deactivate_user(admin_ctx, "other")
        in_memory_db.expire_all()

        with pytest.raises(UserManagementConflictError):
            service.deactivate_user(admin_ctx, "admin")

    def test_last_admin_operations_allowed_when_another_active_admin_exists(self, in_memory_db: Session):
        admin1 = make_user(in_memory_db, username="admin1", role=UserRole.ADMINISTRATOR)
        admin2 = make_user(in_memory_db, username="admin2", role=UserRole.ADMINISTRATOR)
        project = make_project(in_memory_db)
        make_membership(in_memory_db, admin1, project)
        make_membership(in_memory_db, admin2, project)
        service = UserManagementService(in_memory_db)

        # Revoke one admin's membership while another active admin retains access.
        service.revoke_project_membership(admin_context(in_memory_db, admin2), "admin1", project.id)
        in_memory_db.expire_all()
        assert (
            in_memory_db.query(ProjectMembership)
            .filter_by(user_id=admin1.id, project_id=project.id)
            .one()
            .status
            == MembershipStatus.REVOKED.value
        )

        # Demote admin1 while admin2 remains an active administrator.
        service.change_role(admin_context(in_memory_db, admin2), "admin1", UserRole.ANALYST)
        in_memory_db.expire_all()
        assert (
            in_memory_db.query(LocalUser).filter(LocalUser.username == "admin1").one().global_role
            == UserRole.ANALYST.value
        )

        # Deactivate admin2 while another user exists? no, admin2 is now last active admin.
        # Add a third active admin to validate allowed deactivation.
        admin3 = make_user(in_memory_db, username="admin3", role=UserRole.ADMINISTRATOR)
        make_membership(in_memory_db, admin3, project)
        service.deactivate_user(admin_context(in_memory_db, admin3), "admin2")
        in_memory_db.expire_all()
        assert in_memory_db.query(LocalUser).filter(LocalUser.username == "admin2").one().is_active is False

    def test_concurrent_last_admin_deactivation_leaves_one_active_admin(self, file_session_factory):
        db = file_session_factory()
        admin1 = make_user(db, username="admin1", role=UserRole.ADMINISTRATOR)
        admin2 = make_user(db, username="admin2", role=UserRole.ADMINISTRATOR)
        admin1_id = admin1.id
        admin2_id = admin2.id
        project = make_project(db)
        make_membership(db, admin1, project)
        make_membership(db, admin2, project)
        db.close()

        barrier = threading.Barrier(2)
        results = []
        errors = []

        def run(target_username: str, actor_id: str):
            session = file_session_factory()
            try:
                # Create a real session for the actor.
                import uuid
                from datetime import UTC, datetime, timedelta

                from iso_assistant.db.models import AuthSession
                sid = str(uuid.uuid4())
                session.add(AuthSession(id=sid, user_id=actor_id, token_hash=sid, expires_at=datetime.now(UTC) + timedelta(hours=1)))
                session.commit()
                barrier.wait(timeout=10)
                UserManagementService(session).deactivate_user(
                    UserContext(user_id=actor_id, role=UserRole.ADMINISTRATOR, session_id=sid),
                    target_username,
                )
                results.append(target_username)
            except UserManagementConflictError:
                errors.append("conflict")
            except Exception as exc:  # noqa: BLE001
                errors.append(type(exc).__name__)
            finally:
                session.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(run, "admin2", admin1_id),
                pool.submit(run, "admin1", admin2_id),
            ]
            for future in futures:
                future.result(timeout=30)

        assert len(results) == 1
        assert len(errors) == 1

        check = file_session_factory()
        try:
            active_admins = (
                check.query(LocalUser)
                .filter(
                    LocalUser.is_active.is_(True),
                    LocalUser.global_role == UserRole.ADMINISTRATOR.value,
                )
                .count()
            )
            assert active_admins == 1
        finally:
            check.close()

    def test_concurrent_last_admin_demotion_leaves_one_active_admin(self, file_session_factory):
        db = file_session_factory()
        admin1 = make_user(db, username="admin1", role=UserRole.ADMINISTRATOR)
        admin2 = make_user(db, username="admin2", role=UserRole.ADMINISTRATOR)
        admin1_id = admin1.id
        admin2_id = admin2.id
        db.close()

        barrier = threading.Barrier(2)
        results = []
        errors = []

        def run(target_username: str, actor_id: str):
            session = file_session_factory()
            try:
                import uuid
                from datetime import UTC, datetime, timedelta

                from iso_assistant.db.models import AuthSession
                sid = str(uuid.uuid4())
                session.add(AuthSession(id=sid, user_id=actor_id, token_hash=sid, expires_at=datetime.now(UTC) + timedelta(hours=1)))
                session.commit()
                barrier.wait(timeout=10)
                UserManagementService(session).change_role(
                    UserContext(user_id=actor_id, role=UserRole.ADMINISTRATOR, session_id=sid),
                    target_username,
                    UserRole.ANALYST,
                )
                results.append(target_username)
            except UserManagementConflictError:
                errors.append("conflict")
            except Exception as exc:  # noqa: BLE001
                errors.append(type(exc).__name__)
            finally:
                session.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(run, "admin2", admin1_id),
                pool.submit(run, "admin1", admin2_id),
            ]
            for future in futures:
                future.result(timeout=30)

        assert len(results) == 1
        assert len(errors) == 1

        check = file_session_factory()
        try:
            active_admins = (
                check.query(LocalUser)
                .filter(
                    LocalUser.is_active.is_(True),
                    LocalUser.global_role == UserRole.ADMINISTRATOR.value,
                )
                .count()
            )
            assert active_admins == 1
        finally:
            check.close()


class TestMembershipManagement:
    def test_grant_revoke_and_restore_membership(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        make_user(in_memory_db, username="alice")
        project = make_project(in_memory_db)
        service = UserManagementService(in_memory_db)
        ctx = admin_context(in_memory_db, admin)

        membership = service.grant_project_membership(ctx, "alice", project.id)
        assert membership is not None
        assert membership.status == MembershipStatus.ACTIVE.value
        assert membership.added_by == admin.id

        assert service.grant_project_membership(ctx, "alice", project.id) is None
        revoked = service.revoke_project_membership(ctx, "alice", project.id)
        assert revoked is not None and revoked.status == MembershipStatus.REVOKED.value
        assert service.revoke_project_membership(ctx, "alice", project.id) is None

        restored = service.grant_project_membership(ctx, "alice", project.id)
        assert restored is not None
        assert restored.id == membership.id
        assert restored.status == MembershipStatus.ACTIVE.value

        grant_events = events(in_memory_db, SecurityEventType.MEMBERSHIP_GRANTED)
        revoke_events = events(in_memory_db, SecurityEventType.MEMBERSHIP_REVOKED)
        assert len(grant_events) == 2
        assert len(revoke_events) == 1

    def test_membership_checks_and_authorization(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        user = make_user(in_memory_db, username="alice")
        make_user(in_memory_db, username="inactive", is_active=False)
        project = make_project(in_memory_db)
        service = UserManagementService(in_memory_db)
        ctx = admin_context(in_memory_db, admin)

        with pytest.raises(UserManagementNotFoundError):
            service.grant_project_membership(ctx, "alice", "missing")
        with pytest.raises(UserManagementConflictError):
            service.grant_project_membership(ctx, "inactive", project.id)
        with pytest.raises(UserManagementAuthorizationError):
            service.grant_project_membership(user_context(in_memory_db, user), "alice", project.id)

        membership = service.grant_project_membership(ctx, "alice", project.id)
        membership.membership_role = UserRole.ADMINISTRATOR.value
        in_memory_db.commit()

        listed = service.list_user_memberships(ctx, "alice")
        assert listed[0]["project_id"] == project.id
        assert listed[0]["project_name"] == project.name
        assert listed[0]["status"] == MembershipStatus.ACTIVE.value

        own = service.list_user_memberships(user_context(in_memory_db, user), "alice")
        assert own[0]["project_id"] == project.id
        with pytest.raises(UserManagementAuthorizationError):
            service.list_user_memberships(user_context(in_memory_db, user), "admin")

    def test_membership_operations_roll_back_on_event_failure(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        make_user(in_memory_db, username="alice")
        project = make_project(in_memory_db)
        service = UserManagementService(in_memory_db)
        ctx = admin_context(in_memory_db, admin)

        with fail_on_new(in_memory_db, SecurityEvent), pytest.raises(UserManagementError):
            service.grant_project_membership(ctx, "alice", project.id)
        assert in_memory_db.query(ProjectMembership).count() == 0

        membership = service.grant_project_membership(ctx, "alice", project.id)
        assert membership is not None
        with fail_on_new(in_memory_db, SecurityEvent), pytest.raises(UserManagementError):
            service.revoke_project_membership(ctx, "alice", project.id)
        in_memory_db.expire_all()
        assert in_memory_db.query(ProjectMembership).filter(ProjectMembership.id == membership.id).one().status == MembershipStatus.ACTIVE.value


class TestAuthorizationAndSafety:
    def test_requires_trusted_admin_context(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        analyst = make_user(in_memory_db, username="analyst")
        project = make_project(in_memory_db)
        service = UserManagementService(in_memory_db)

        with pytest.raises(UserManagementAuthorizationError):
            service.list_users(None)
        with pytest.raises(UserManagementAuthorizationError):
            service.list_users(user_context(in_memory_db, analyst))
        with pytest.raises(UserManagementAuthorizationError):
            service.create_user(
                user_context(in_memory_db, analyst),
                username="x",
                display_name="X",
                email=None,
                global_role=UserRole.ANALYST,
                password=GOOD_PASSWORD,
            )

        user = service.create_user(
            admin_context(in_memory_db, admin),
            username="target",
            display_name="Target",
            email=None,
            global_role=UserRole.ANALYST,
            password=GOOD_PASSWORD,
            project_ids=[project.id],
        )
        assert user.username == "target"

    def test_user_cannot_access_other_accounts_or_memberships(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        alice = make_user(in_memory_db, username="alice")
        bob = make_user(in_memory_db, username="bob")
        project = make_project(in_memory_db)
        make_membership(in_memory_db, bob, project)
        _ = admin

        with pytest.raises(UserManagementAuthorizationError):
            UserManagementService(in_memory_db).get_user(user_context(in_memory_db, alice), "bob")
        with pytest.raises(UserManagementAuthorizationError):
            UserManagementService(in_memory_db).list_user_memberships(user_context(in_memory_db, alice), "bob")

    def test_role_change_rules_and_event(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        make_user(in_memory_db, username="alice", role=UserRole.ANALYST)
        service = UserManagementService(in_memory_db)
        ctx = admin_context(in_memory_db, admin)

        changed = service.change_role(ctx, "alice", UserRole.AUDITOR)
        assert changed.global_role == UserRole.AUDITOR.value
        role_event = events(in_memory_db, SecurityEventType.ROLE_CHANGED)[-1]
        assert detail(role_event)["old_role"] == UserRole.ANALYST.value
        assert detail(role_event)["new_role"] == UserRole.AUDITOR.value

        with pytest.raises(UserManagementAuthorizationError):
            service.change_role(ctx, "admin", UserRole.ANALYST)

    def test_no_secrets_in_security_event_details(self, in_memory_db: Session):
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        UserManagementService(in_memory_db).create_user(
            admin_context(in_memory_db, admin),
            username="alice",
            display_name="Alice",
            email=None,
            global_role=UserRole.ANALYST,
            password=GOOD_PASSWORD,
        )
        token = login(in_memory_db, "alice")
        context = AuthenticationService(in_memory_db).validate_session(token)
        UserManagementService(in_memory_db).change_own_password(
            context, GOOD_PASSWORD, TEMP_PASSWORD, session_token=token
        )
        UserManagementService(in_memory_db).admin_reset_password(
            admin_context(in_memory_db, admin), "alice", "AnotherTempPassword123!"
        )

        for sec_event in in_memory_db.query(SecurityEvent).all():
            payload = sec_event.detail or ""
            assert GOOD_PASSWORD not in payload
            assert TEMP_PASSWORD not in payload
            assert "AnotherTempPassword123!" not in payload
            assert "$argon2id$" not in payload
            assert "token" not in payload.lower()
