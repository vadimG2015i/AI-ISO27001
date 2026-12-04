"""Tests for the canonical ``make_user_context`` factory.

These verify membership creation rules and the authentication contract.
"""

import importlib.util
import pathlib

import pytest
from sqlalchemy.orm import Session

from iso_assistant.constants import MembershipStatus, UserRole
from iso_assistant.db.models import AuthSession, LocalUser, ProjectMembership
from iso_assistant.security.authentication import (
    AuthenticationService,
    InvalidSessionError,
    UnauthorizedActionError,
)

# Load the conftest module to get ``make_user_context``
spec = importlib.util.spec_from_file_location(
    "conftest", pathlib.Path(__file__).parents[1] / "conftest.py"
)
conftest = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(conftest)

make_user_context = conftest.make_user_context

@pytest.fixture
def project(in_memory_db: Session):
    from iso_assistant.db.models import Project
    proj = Project(name="P", organization_name="O", scope_description="S")
    in_memory_db.add(proj)
    in_memory_db.flush()
    return proj

def test_creates_active_membership(in_memory_db: Session, project):
    ctx = make_user_context(in_memory_db, "user1", UserRole.ANALYST, project.id)
    # exactly one membership, active
    memberships = (
        in_memory_db.query(ProjectMembership)
        .filter(ProjectMembership.user_id == "user1", ProjectMembership.project_id == project.id)
        .all()
    )
    assert len(memberships) == 1
    assert memberships[0].status == MembershipStatus.ACTIVE.value
    # session id matches AuthSession.id
    auth = in_memory_db.query(AuthSession).filter(AuthSession.id == ctx.session_id).one()
    assert auth.user_id == "user1"

def test_reuses_existing_active_membership(in_memory_db: Session, project):
    # pre‑create user and active membership
    in_memory_db.add(
        LocalUser(
            id="user2",
            username="user2",
            display_name="User 2",
            global_role=UserRole.ANALYST.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            password_hash="x",
        )
    )
    in_memory_db.add(
        ProjectMembership(
            user_id="user2",
            project_id=project.id,
            status=MembershipStatus.ACTIVE.value,
        )
    )
    in_memory_db.flush()
    ctx = make_user_context(in_memory_db, "user2", UserRole.ANALYST, project.id)
    memberships = (
        in_memory_db.query(ProjectMembership)
        .filter(ProjectMembership.user_id == "user2", ProjectMembership.project_id == project.id)
        .all()
    )
    # still only one membership, still active
    assert len(memberships) == 1
    assert memberships[0].status == MembershipStatus.ACTIVE.value
    auth = in_memory_db.query(AuthSession).filter(AuthSession.id == ctx.session_id).one()
    assert auth.user_id == "user2"

def test_preserves_inactive_membership(in_memory_db: Session, project):
    # pre‑create user and inactive membership
    in_memory_db.add(
        LocalUser(
            id="user3",
            username="user3",
            display_name="User 3",
            global_role=UserRole.ANALYST.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            password_hash="x",
        )
    )
    in_memory_db.add(
        ProjectMembership(
            user_id="user3",
            project_id=project.id,
            status=MembershipStatus.SUSPENDED.value,
        )
    )
    in_memory_db.flush()
    # Expect failure when inactive membership exists
    with pytest.raises(UnauthorizedActionError):
        make_user_context(in_memory_db, "user3", UserRole.ANALYST, project.id)
    memberships = (
        in_memory_db.query(ProjectMembership)
        .filter(ProjectMembership.user_id == "user3", ProjectMembership.project_id == project.id)
        .order_by(ProjectMembership.id)
        .all()
    )
    # Only the original inactive membership should remain
    assert len(memberships) == 1
    assert memberships[0].status == MembershipStatus.SUSPENDED.value

def test_authentication_contract(in_memory_db: Session, project):
    ctx = make_user_context(in_memory_db, "user4", UserRole.ANALYST, project.id)
    auth = in_memory_db.query(AuthSession).filter(AuthSession.id == ctx.session_id).one()
    # session_id must equal AuthSession.id
    assert ctx.session_id == auth.id
    # token_hash must be a hash (non‑empty)
    assert auth.token_hash
    # Validate that a fresh token does NOT validate (negative control)
    with pytest.raises(InvalidSessionError):
        AuthenticationService(in_memory_db).validate_session("invalid-token")
