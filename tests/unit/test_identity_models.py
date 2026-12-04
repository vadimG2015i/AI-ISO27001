"""Focused tests for the TASK 05.1A identity database models.

Covers model creation, UUID keys, relationships, unique constraints, status
values, nullable fields, deactivation/deletion behaviour, and additive
``create_all`` compatibility with an existing database.

No authentication, password hashing, session-token generation, or membership
service logic is exercised here; those are out of scope for this task.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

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
    AuthSession,
    LocalUser,
    Project,
    ProjectMembership,
    SecurityEvent,
)


def make_user(
    db: Session,
    username: str = "alice",
    role: UserRole = UserRole.ANALYST,
    **kwargs,
) -> LocalUser:
    user = LocalUser(
        username=username,
        display_name=kwargs.pop("display_name", username.title()),
        global_role=role.value,
        auth_method=kwargs.pop("auth_method", AuthMethod.LOCAL_PASSWORD.value),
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


# ---------------------------------------------------------------------------
# Creation, keys, and relationships
# ---------------------------------------------------------------------------


class TestIdentityModelCreation:
    def test_create_all_four_models(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        project = make_project(in_memory_db)

        membership = ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            status=MembershipStatus.ACTIVE.value,
        )
        session = AuthSession(
            user_id=user.id,
            token_hash="a" * 64,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        event = SecurityEvent(
            event_type=SecurityEventType.LOGIN_SUCCEEDED.value,
            user_id=user.id,
            username=user.username,
            success=True,
        )
        in_memory_db.add_all([membership, session, event])
        in_memory_db.commit()

        assert isinstance(membership.id, str)
        assert isinstance(session.id, str)
        assert isinstance(event.id, str)
        assert membership.status == MembershipStatus.ACTIVE.value
        assert session.token_hash == "a" * 64
        assert event.event_type == SecurityEventType.LOGIN_SUCCEEDED.value

    def test_uuid_primary_keys_are_unique_valid_uuids(self, in_memory_db: Session):
        first = make_user(in_memory_db, username="user1")
        second = make_user(in_memory_db, username="user2")

        for user in (first, second):
            assert len(user.id) == 36
            uuid.UUID(user.id)  # raises if not a valid UUID

        assert first.id != second.id

    def test_membership_relationships(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        admin = make_user(in_memory_db, username="admin", role=UserRole.ADMINISTRATOR)
        project = make_project(in_memory_db)

        membership = ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            status=MembershipStatus.ACTIVE.value,
            added_by=admin.id,
        )
        in_memory_db.add(membership)
        in_memory_db.commit()

        assert membership.user.id == user.id
        assert membership.added_by_user.id == admin.id
        assert membership.project.id == project.id
        assert membership.id in {m.id for m in project.memberships}
        assert membership.id in {m.id for m in user.memberships}
        assert membership.id in {m.id for m in admin.granted_memberships}

    def test_auth_session_relationship(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth_session = AuthSession(
            user_id=user.id,
            token_hash="b" * 64,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        in_memory_db.add(auth_session)
        in_memory_db.commit()

        assert auth_session.user.id == user.id
        assert auth_session.id in {s.id for s in user.auth_sessions}

    def test_security_event_relationship(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        event = SecurityEvent(
            event_type=SecurityEventType.LOGIN_SUCCEEDED.value,
            user_id=user.id,
            username=user.username,
            success=True,
        )
        in_memory_db.add(event)
        in_memory_db.commit()

        assert event.user.id == user.id
        assert event.id in {e.id for e in user.security_events}


# ---------------------------------------------------------------------------
# Unique constraints
# ---------------------------------------------------------------------------


class TestIdentityUniqueConstraints:
    def test_username_is_unique(self, in_memory_db: Session):
        make_user(in_memory_db, username="duplicate")

        with pytest.raises(IntegrityError):
            make_user(in_memory_db, username="duplicate")
        in_memory_db.rollback()

    def test_membership_user_project_is_unique(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        project = make_project(in_memory_db)
        in_memory_db.add(
            ProjectMembership(
                user_id=user.id,
                project_id=project.id,
                status=MembershipStatus.ACTIVE.value,
            )
        )
        in_memory_db.commit()

        with pytest.raises(IntegrityError):
            in_memory_db.add(
                ProjectMembership(
                    user_id=user.id,
                    project_id=project.id,
                    status=MembershipStatus.ACTIVE.value,
                )
            )
            in_memory_db.commit()
        in_memory_db.rollback()

    def test_token_hash_is_unique(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        expires = datetime.now(UTC) + timedelta(hours=1)
        in_memory_db.add(
            AuthSession(user_id=user.id, token_hash="c" * 64, expires_at=expires)
        )
        in_memory_db.commit()

        with pytest.raises(IntegrityError):
            in_memory_db.add(
                AuthSession(user_id=user.id, token_hash="c" * 64, expires_at=expires)
            )
            in_memory_db.commit()
        in_memory_db.rollback()


# ---------------------------------------------------------------------------
# Status values and check constraints
# ---------------------------------------------------------------------------


class TestIdentityStatusAndValueConstraints:
    def test_all_membership_status_values_are_accepted(self, in_memory_db: Session):
        project = make_project(in_memory_db)
        for index, status in enumerate(MembershipStatus):
            user = make_user(in_memory_db, username=f"user_{index}")
            in_memory_db.add(
                ProjectMembership(
                    user_id=user.id,
                    project_id=project.id,
                    status=status.value,
                )
            )
        in_memory_db.commit()

        stored = {
            m.status
            for m in in_memory_db.query(ProjectMembership)
            .filter(ProjectMembership.project_id == project.id)
            .all()
        }
        assert stored == {status.value for status in MembershipStatus}

    def test_invalid_membership_status_is_rejected(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        project = make_project(in_memory_db)

        with pytest.raises(IntegrityError):
            in_memory_db.add(
                ProjectMembership(
                    user_id=user.id,
                    project_id=project.id,
                    status="BOGUS",
                )
            )
            in_memory_db.commit()
        in_memory_db.rollback()

    def test_invalid_global_role_is_rejected(self, in_memory_db: Session):
        with pytest.raises(IntegrityError):
            in_memory_db.add(
                LocalUser(
                    username="bad_role",
                    display_name="Bad Role",
                    global_role="SUPER_ADMIN",
                )
            )
            in_memory_db.commit()
        in_memory_db.rollback()

    def test_invalid_auth_method_is_rejected(self, in_memory_db: Session):
        with pytest.raises(IntegrityError):
            in_memory_db.add(
                LocalUser(
                    username="bad_auth",
                    display_name="Bad Auth",
                    global_role=UserRole.ANALYST.value,
                    auth_method="MAGIC",
                )
            )
            in_memory_db.commit()
        in_memory_db.rollback()

    def test_failed_login_count_must_be_non_negative(self, in_memory_db: Session):
        with pytest.raises(IntegrityError):
            in_memory_db.add(
                LocalUser(
                    username="negative",
                    display_name="Negative",
                    global_role=UserRole.ANALYST.value,
                    failed_login_count=-1,
                )
            )
            in_memory_db.commit()
        in_memory_db.rollback()


# ---------------------------------------------------------------------------
# Nullable fields
# ---------------------------------------------------------------------------


class TestIdentityNullableFields:
    def test_local_user_optional_fields_default_to_null(self, in_memory_db: Session):
        user = make_user(in_memory_db, username="minimal")

        assert user.email is None
        assert user.password_hash is None
        assert user.locked_until is None
        assert user.last_login_at is None
        assert user.deactivated_at is None
        assert user.must_change_password is False
        assert user.failed_login_count == 0
        assert user.is_active is True
        assert user.auth_method == AuthMethod.LOCAL_PASSWORD.value

    def test_membership_optional_fields_default_to_null(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        project = make_project(in_memory_db)
        membership = ProjectMembership(user_id=user.id, project_id=project.id)
        in_memory_db.add(membership)
        in_memory_db.commit()

        assert membership.membership_role is None
        assert membership.added_by is None
        assert membership.added_by_user is None
        assert membership.status == MembershipStatus.ACTIVE.value

    def test_auth_session_optional_fields_default_to_null(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        auth_session = AuthSession(
            user_id=user.id,
            token_hash="d" * 64,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        in_memory_db.add(auth_session)
        in_memory_db.commit()

        assert auth_session.last_seen_at is None
        assert auth_session.revoked_at is None
        assert auth_session.user_agent is None
        assert auth_session.ip_address is None

    def test_security_event_optional_fields_default_to_null(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        event = SecurityEvent(
            event_type=SecurityEventType.LOGIN_FAILED.value,
            user_id=user.id,
            success=False,
        )
        in_memory_db.add(event)
        in_memory_db.commit()

        assert event.username is None
        assert event.detail is None
        assert event.ip_address is None
        assert event.user_agent is None
        assert event.success is False


# ---------------------------------------------------------------------------
# Deactivation and deletion behaviour
# ---------------------------------------------------------------------------


class TestIdentityRetentionBehaviour:
    def test_deactivation_preserves_user_and_security_history(self, in_memory_db: Session):
        user = make_user(in_memory_db)
        event = SecurityEvent(
            event_type=SecurityEventType.LOGIN_SUCCEEDED.value,
            user_id=user.id,
            username=user.username,
            success=True,
        )
        in_memory_db.add(event)
        in_memory_db.commit()
        event_id = event.id

        user.is_active = False
        user.deactivated_at = datetime.now(UTC)
        in_memory_db.commit()
        in_memory_db.refresh(user)

        assert user.is_active is False
        assert user.deactivated_at is not None
        assert in_memory_db.query(LocalUser).filter(LocalUser.id == user.id).count() == 1
        assert in_memory_db.query(SecurityEvent).filter(SecurityEvent.id == event_id).count() == 1
        assert event.user_id == user.id

    def test_deleting_user_nulls_security_event_user_id_but_keeps_event(
        self, in_memory_db: Session
    ):
        user = make_user(in_memory_db)
        event = SecurityEvent(
            event_type=SecurityEventType.LOGIN_FAILED.value,
            user_id=user.id,
            username=user.username,
            success=False,
            detail="invalid password",
        )
        in_memory_db.add(event)
        in_memory_db.commit()
        event_id = event.id
        username = event.username
        detail = event.detail

        in_memory_db.delete(user)
        in_memory_db.commit()
        in_memory_db.expire_all()

        retained = in_memory_db.query(SecurityEvent).filter(SecurityEvent.id == event_id).first()
        assert retained is not None
        assert retained.user_id is None
        assert retained.username == username
        assert retained.detail == detail

    def test_deleting_user_cascades_memberships_and_sessions(
        self, in_memory_db: Session
    ):
        user = make_user(in_memory_db)
        project = make_project(in_memory_db)
        in_memory_db.add_all(
            [
                ProjectMembership(user_id=user.id, project_id=project.id),
                AuthSession(
                    user_id=user.id,
                    token_hash="e" * 64,
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                ),
            ]
        )
        in_memory_db.commit()
        membership_id = in_memory_db.query(ProjectMembership).one().id
        session_id = in_memory_db.query(AuthSession).one().id

        in_memory_db.delete(user)
        in_memory_db.commit()
        in_memory_db.expire_all()

        assert in_memory_db.query(ProjectMembership).filter(
            ProjectMembership.id == membership_id
        ).count() == 0
        assert in_memory_db.query(AuthSession).filter(AuthSession.id == session_id).count() == 0


# ---------------------------------------------------------------------------
# Project relationship and audit isolation
# ---------------------------------------------------------------------------


class TestProjectRelationshipRules:
    def test_membership_relationship_has_no_delete_orphan(self):
        assert "delete-orphan" not in Project.memberships.property.cascade
        assert "delete-orphan" not in Project.audit_logs.property.cascade

    def test_project_deletion_with_audit_does_not_delete_audit_or_membership(
        self, in_memory_db: Session
    ):
        user = make_user(in_memory_db)
        project = make_project(in_memory_db)
        membership = ProjectMembership(user_id=user.id, project_id=project.id)
        audit = AuditLog(
            project_id=project.id,
            action=AuditAction.RISK_CREATED.value,
            entity_type="RiskItem",
            entity_id="risk-1",
            performed_by=user.id,
        )
        in_memory_db.add_all([membership, audit])
        in_memory_db.commit()
        membership_id = membership.id
        audit_id = audit.id

        with pytest.raises(IntegrityError):
            in_memory_db.delete(project)
            in_memory_db.commit()
        in_memory_db.rollback()

        assert in_memory_db.query(AuditLog).filter(AuditLog.id == audit_id).count() == 1
        assert in_memory_db.query(ProjectMembership).filter(
            ProjectMembership.id == membership_id
        ).count() == 1

    def test_project_deletion_without_audit_cascades_membership(
        self, in_memory_db: Session
    ):
        user = make_user(in_memory_db)
        project = make_project(in_memory_db)
        membership = ProjectMembership(user_id=user.id, project_id=project.id)
        in_memory_db.add(membership)
        in_memory_db.commit()
        membership_id = membership.id

        in_memory_db.delete(project)
        in_memory_db.commit()
        in_memory_db.expire_all()

        assert in_memory_db.query(ProjectMembership).filter(
            ProjectMembership.id == membership_id
        ).count() == 0


# ---------------------------------------------------------------------------
# Additive schema compatibility
# ---------------------------------------------------------------------------


class TestIdentitySchemaCompatibility:
    def test_create_all_adds_identity_tables_without_data_loss(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)

        # Simulate an older database that predates the identity tables.
        Base.metadata.drop_all(
            engine,
            tables=[
                ProjectMembership.__table__,
                AuthSession.__table__,
                SecurityEvent.__table__,
                LocalUser.__table__,
            ],
        )

        Session = sessionmaker(bind=engine)
        db = Session()
        project = Project(name="Legacy", organization_name="Legacy Org")
        db.add(project)
        db.commit()
        project_id = project.id
        db.close()

        # Additive create_all must restore only the missing tables.
        Base.metadata.create_all(engine)

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {
            "local_users",
            "project_memberships",
            "auth_sessions",
            "security_events",
        } <= tables

        db = Session()
        assert db.query(Project).filter(Project.id == project_id).count() == 1
        db.close()

    def test_create_all_does_not_rewrite_existing_audit_rows(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)

        Session = sessionmaker(bind=engine)
        db = Session()
        project = Project(name="Legacy", organization_name="Legacy Org")
        db.add(project)
        db.commit()
        audit = AuditLog(
            project_id=project.id,
            action=AuditAction.RISK_CREATED.value,
            entity_type="RiskItem",
            entity_id="legacy-risk",
            performed_by="legacy-free-text-user",
        )
        db.add(audit)
        db.commit()
        audit_id = audit.id
        db.close()

        Base.metadata.create_all(engine)

        db = Session()
        retained = db.query(AuditLog).filter(AuditLog.id == audit_id).one()
        assert retained.performed_by == "legacy-free-text-user"
        db.close()