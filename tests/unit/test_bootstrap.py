"""Tests for TASK 05.1C secure local administrator bootstrap."""

import argparse
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from iso_assistant.cli import _bootstrap_admin, _prompt_credentials, build_parser
from iso_assistant.constants import (
    AuditAction,
    AuthMethod,
    MembershipStatus,
    SecurityEventType,
    UserRole,
)
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    AuditLog,
    LocalUser,
    Project,
    ProjectMembership,
    SecurityEvent,
)
from iso_assistant.security.bootstrap import (
    BootstrapConflictError,
    BootstrapError,
    BootstrapInputError,
    BootstrapService,
    validate_password_confirmation,
)
from iso_assistant.security.password_hasher import PasswordHasher, PasswordPolicyError

GOOD_PASSWORD = "CorrectHorseBatteryStaple"


def make_user(
    db: Session,
    *,
    username: str = "existing",
    role: UserRole = UserRole.ANALYST,
    **kwargs,
) -> LocalUser:
    user = LocalUser(
        username=username,
        display_name=username.title(),
        global_role=role.value,
        auth_method=kwargs.pop("auth_method", AuthMethod.LOCAL_PASSWORD.value),
        password_hash=kwargs.pop(
            "password_hash", PasswordHasher().hash_password(GOOD_PASSWORD)
        ),
        **kwargs,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_project(db: Session, name: str = "Existing Project") -> Project:
    project = Project(name=name, organization_name=f"{name} Org")
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _make_listener(model):
    def listener(session, flush_context, instances):
        if any(isinstance(obj, model) for obj in session.new):
            raise SQLAlchemyError(f"simulated {model.__name__} write failure")

    return listener


@contextmanager
def fail_on_new(db: Session, model):
    listener = _make_listener(model)
    event.listen(db, "before_flush", listener)
    try:
        yield
    finally:
        event.remove(db, "before_flush", listener)


@pytest.fixture
def file_session_factory(tmp_path):
    db_path = tmp_path / "bootstrap.db"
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


class TestBootstrapSuccess:
    def test_first_bootstrap_creates_active_administrator(self, in_memory_db: Session):
        user = BootstrapService(in_memory_db).bootstrap_admin("Admin", GOOD_PASSWORD)

        assert user.username == "admin"
        assert user.display_name == "Admin"
        assert user.global_role == UserRole.ADMINISTRATOR.value
        assert user.auth_method == AuthMethod.LOCAL_PASSWORD.value
        assert user.is_active is True
        assert in_memory_db.query(AuditLog).count() == 0

    def test_password_is_stored_only_as_argon2id_hash(self, in_memory_db: Session):
        user = BootstrapService(in_memory_db).bootstrap_admin("admin", GOOD_PASSWORD)

        assert user.password_hash is not None
        assert user.password_hash.startswith("$argon2id$")
        assert GOOD_PASSWORD not in user.password_hash
        assert PasswordHasher().verify_password(GOOD_PASSWORD, user.password_hash) is True

    def test_must_change_password_is_set(self, in_memory_db: Session):
        user = BootstrapService(in_memory_db).bootstrap_admin("admin", GOOD_PASSWORD)

        assert user.must_change_password is True

    def test_active_membership_is_created(self, in_memory_db: Session):
        user = BootstrapService(in_memory_db).bootstrap_admin("admin", GOOD_PASSWORD)

        membership = in_memory_db.query(ProjectMembership).one()
        assert membership.user_id == user.id
        assert membership.status == MembershipStatus.ACTIVE.value
        assert membership.added_by is None
        assert membership.membership_role is None

    def test_default_project_is_created_when_missing(self, in_memory_db: Session):
        BootstrapService(in_memory_db).bootstrap_admin("admin", GOOD_PASSWORD)

        project = in_memory_db.query(Project).one()
        assert project.name == "Default ISO 27001 Workspace"
        assert project.organization_name == "Enterprise Organization"

    def test_admin_bootstrapped_event_is_recorded(self, in_memory_db: Session):
        user = BootstrapService(in_memory_db).bootstrap_admin("admin", GOOD_PASSWORD)

        security_event = (
            in_memory_db.query(SecurityEvent)
            .filter(
                SecurityEvent.event_type
                == SecurityEventType.ADMIN_BOOTSTRAPPED.value
            )
            .one()
        )
        assert security_event.user_id == user.id
        assert security_event.username == "admin"
        assert security_event.success is True
        assert GOOD_PASSWORD not in (security_event.detail or "")
        assert (user.password_hash or "") not in (security_event.detail or "")

    def test_existing_project_and_audit_log_are_preserved(self, in_memory_db: Session):
        project = make_project(in_memory_db, "Existing")
        audit = AuditLog(
            project_id=project.id,
            action=AuditAction.RISK_CREATED.value,
            entity_type="RiskItem",
            entity_id="legacy-risk",
            performed_by="legacy-user",
        )
        in_memory_db.add(audit)
        in_memory_db.commit()
        audit_id = audit.id

        BootstrapService(in_memory_db).bootstrap_admin("admin", GOOD_PASSWORD)

        assert in_memory_db.query(Project).count() == 1
        assert (
            in_memory_db.query(Project)
            .filter(Project.id == project.id)
            .count()
            == 1
        )
        assert (
            in_memory_db.query(AuditLog)
            .filter(AuditLog.id == audit_id)
            .count()
            == 1
        )
        membership = in_memory_db.query(ProjectMembership).one()
        assert membership.project_id == project.id


class TestBootstrapRefusal:
    def test_repeated_bootstrap_is_refused(self, in_memory_db: Session):
        service = BootstrapService(in_memory_db)
        service.bootstrap_admin("admin", GOOD_PASSWORD)

        with pytest.raises(BootstrapConflictError):
            service.bootstrap_admin("other", GOOD_PASSWORD)

        assert in_memory_db.query(LocalUser).count() == 1

    def test_bootstrap_is_refused_when_active_admin_exists(self, in_memory_db: Session):
        make_user(
            in_memory_db,
            username="active-admin",
            role=UserRole.ADMINISTRATOR,
            is_active=True,
        )

        with pytest.raises(BootstrapConflictError):
            BootstrapService(in_memory_db).bootstrap_admin("new", GOOD_PASSWORD)

        assert in_memory_db.query(LocalUser).count() == 1

    def test_inactive_admin_does_not_block_bootstrap(self, in_memory_db: Session):
        make_user(
            in_memory_db,
            username="old-admin",
            role=UserRole.ADMINISTRATOR,
            is_active=False,
            deactivated_at=datetime.now(UTC),
        )

        user = BootstrapService(in_memory_db).bootstrap_admin("new-admin", GOOD_PASSWORD)

        assert user.is_active is True
        assert in_memory_db.query(LocalUser).count() == 2
        assert (
            in_memory_db.query(LocalUser)
            .filter(
                LocalUser.global_role == UserRole.ADMINISTRATOR.value,
                LocalUser.is_active.is_(True),
            )
            .count()
            == 1
        )

    def test_duplicate_username_is_rejected_before_project_creation(
        self, in_memory_db: Session
    ):
        make_user(in_memory_db, username="taken")

        with pytest.raises(BootstrapConflictError):
            BootstrapService(in_memory_db).bootstrap_admin("TAKEN", GOOD_PASSWORD)

        assert in_memory_db.query(LocalUser).count() == 1
        assert in_memory_db.query(Project).count() == 0

    def test_invalid_usernames_are_rejected(self, in_memory_db: Session):
        service = BootstrapService(in_memory_db)

        for username in ("", "   ", "a" * 65, None):
            with pytest.raises(BootstrapInputError):
                service.bootstrap_admin(username, GOOD_PASSWORD)

        assert in_memory_db.query(LocalUser).count() == 0
        assert in_memory_db.query(Project).count() == 0

    def test_weak_password_is_rejected_before_any_write(self, in_memory_db: Session):
        with pytest.raises(PasswordPolicyError):
            BootstrapService(in_memory_db).bootstrap_admin("admin", "short")

        assert in_memory_db.query(LocalUser).count() == 0
        assert in_memory_db.query(Project).count() == 0

    def test_mismatched_password_confirmation_is_rejected(self, in_memory_db: Session):
        with pytest.raises(BootstrapInputError):
            validate_password_confirmation(GOOD_PASSWORD, "different")


class TestBootstrapAtomicity:
    def test_security_event_failure_rolls_back_everything(
        self, in_memory_db: Session
    ):
        with fail_on_new(in_memory_db, SecurityEvent), pytest.raises(BootstrapError):
            BootstrapService(in_memory_db).bootstrap_admin(
                "admin", GOOD_PASSWORD
            )

        assert in_memory_db.query(LocalUser).count() == 0
        assert in_memory_db.query(Project).count() == 0
        assert in_memory_db.query(ProjectMembership).count() == 0
        assert in_memory_db.query(SecurityEvent).count() == 0

    def test_membership_failure_rolls_back_everything(
        self, in_memory_db: Session
    ):
        with fail_on_new(in_memory_db, ProjectMembership), pytest.raises(BootstrapError):
            BootstrapService(in_memory_db).bootstrap_admin(
                "admin", GOOD_PASSWORD
            )

        assert in_memory_db.query(LocalUser).count() == 0
        assert in_memory_db.query(Project).count() == 0
        assert in_memory_db.query(ProjectMembership).count() == 0
        assert in_memory_db.query(SecurityEvent).count() == 0

    def test_project_failure_rolls_back_user_creation(
        self, in_memory_db: Session
    ):
        with fail_on_new(in_memory_db, Project), pytest.raises(BootstrapError):
            BootstrapService(in_memory_db).bootstrap_admin(
                "admin", GOOD_PASSWORD
            )

        assert in_memory_db.query(LocalUser).count() == 0
        assert in_memory_db.query(Project).count() == 0
        assert in_memory_db.query(SecurityEvent).count() == 0

    def test_user_failure_rolls_back_project_creation(
        self, in_memory_db: Session
    ):
        with fail_on_new(in_memory_db, LocalUser), pytest.raises(BootstrapError):
            BootstrapService(in_memory_db).bootstrap_admin(
                "admin", GOOD_PASSWORD
            )

        assert in_memory_db.query(LocalUser).count() == 0
        assert in_memory_db.query(Project).count() == 0
        assert in_memory_db.query(SecurityEvent).count() == 0

    def test_password_and_hash_are_not_in_logs_or_errors(
        self, in_memory_db: Session, caplog
    ):
        service = BootstrapService(in_memory_db)
        with caplog.at_level("DEBUG"):
            user = service.bootstrap_admin("admin", GOOD_PASSWORD)

        assert GOOD_PASSWORD not in caplog.text
        assert (user.password_hash or "") not in caplog.text

        with pytest.raises(BootstrapConflictError) as exc_info:
            service.bootstrap_admin("other", GOOD_PASSWORD)

        assert GOOD_PASSWORD not in str(exc_info.value)


class TestBootstrapConcurrency:
    def test_concurrent_bootstrap_creates_exactly_one_admin(
        self, file_session_factory
    ):
        barrier = threading.Barrier(2)
        results = []
        errors = []
        lock = threading.Lock()

        def run(username: str) -> None:
            db = file_session_factory()
            try:
                barrier.wait(timeout=10)
                user = BootstrapService(db).bootstrap_admin(username, GOOD_PASSWORD)
                with lock:
                    results.append(user.id)
            except BootstrapConflictError as exc:
                with lock:
                    errors.append(("conflict", str(exc)))
            except Exception as exc:  # noqa: BLE001
                with lock:
                    errors.append((type(exc).__name__, str(exc)))
            finally:
                db.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run, "admin1"), pool.submit(run, "admin2")]
            for future in futures:
                future.result(timeout=30)

        assert len(results) == 1
        assert len(errors) == 1
        assert errors[0][0] == "conflict"

        db = file_session_factory()
        try:
            admins = (
                db.query(LocalUser)
                .filter(
                    LocalUser.global_role == UserRole.ADMINISTRATOR.value,
                    LocalUser.is_active.is_(True),
                )
                .all()
            )
            assert len(admins) == 1
            assert db.query(LocalUser).count() == 1
            assert db.query(ProjectMembership).count() == 1
            assert (
                db.query(SecurityEvent)
                .filter(
                    SecurityEvent.event_type
                    == SecurityEventType.ADMIN_BOOTSTRAPPED.value
                )
                .count()
                == 1
            )
        finally:
            db.close()


class TestBootstrapCli:
    def test_cli_does_not_accept_password_argument(self):
        parser = build_parser()

        with pytest.raises(SystemExit):
            parser.parse_args(["bootstrap-admin", "--password", GOOD_PASSWORD])

    def test_cli_prompts_for_username_and_hidden_password(self, monkeypatch):
        prompts = []

        def fake_input(prompt: str) -> str:
            prompts.append(prompt)
            return "admin"

        def fake_getpass(prompt: str) -> str:
            prompts.append(prompt)
            return GOOD_PASSWORD

        monkeypatch.setattr("builtins.input", fake_input)
        monkeypatch.setattr("iso_assistant.cli.getpass.getpass", fake_getpass)

        username, password, confirmation = _prompt_credentials()

        assert username == "admin"
        assert password == GOOD_PASSWORD
        assert confirmation == GOOD_PASSWORD
        assert any("password" in prompt.lower() for prompt in prompts)

    def test_cli_mismatched_password_does_not_touch_database(self, monkeypatch):
        monkeypatch.setattr(
            "iso_assistant.cli._prompt_credentials",
            lambda: ("admin", GOOD_PASSWORD, "different"),
        )

        def fail_init_db() -> None:
            raise AssertionError("init_db must not be called on input failure")

        monkeypatch.setattr("iso_assistant.cli.init_db", fail_init_db)

        assert _bootstrap_admin(argparse.Namespace()) == 1

    def test_cli_closes_session_before_printing_username(self, monkeypatch, capsys):
        class FakeUser:
            username = "admin"

        class FakeSession:
            closed = False

            def close(self) -> None:
                self.closed = True

        fake_session = FakeSession()
        monkeypatch.setattr(
            "iso_assistant.cli._prompt_credentials",
            lambda: ("admin", GOOD_PASSWORD, GOOD_PASSWORD),
        )
        monkeypatch.setattr("iso_assistant.cli.init_db", lambda: None)
        monkeypatch.setattr("iso_assistant.cli.SessionLocal", lambda: fake_session)
        monkeypatch.setattr(
            "iso_assistant.cli.BootstrapService",
            lambda db: type(
                "FakeService",
                (),
                {"bootstrap_admin": lambda self, username, password: FakeUser()},
            )(),
        )

        assert _bootstrap_admin(argparse.Namespace()) == 0
        assert fake_session.closed is True
        assert "Administrator 'admin' created." in capsys.readouterr().out