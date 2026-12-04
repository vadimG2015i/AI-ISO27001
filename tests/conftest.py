'''Pytest fixtures providing in-memory database and test utilities.

All fixtures are pure and do not rely on global state. The core helper
`make_user_context` is a plain Python function that receives an explicit SQLAlchemy
Session and creates the required authentication artifacts.
'''

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from iso_assistant.constants import MembershipStatus, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import AuthSession, LocalUser, Project, ProjectMembership
from iso_assistant.domain_config import UserContext
from iso_assistant.security.authentication import AuthenticationService, UnauthorizedActionError

# ---------------------------------------------------------------------------
# Database fixture
# ---------------------------------------------------------------------------

@pytest.fixture(scope="function")
def in_memory_db() -> Generator[Session, None, None]:
    """Provide a fresh in‑memory SQLite DB session for each test.

    A new engine is created per test to guarantee isolation, even when tests
    commit transactions. The schema is created on the fresh engine and dropped
    after the test finishes.
    """
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.rollback()
        db.close()
        Base.metadata.drop_all(bind=engine)

# ---------------------------------------------------------------------------
# Core factory function (no pytest dependency)
# ---------------------------------------------------------------------------

def make_user_context(db: Session, user_id: str, role: UserRole, project_id: str) -> UserContext:
    """Create a trusted ``UserContext`` using the supplied DB session.

    * Creates or re‑uses a ``LocalUser``.
    * Ensures an active ``ProjectMembership``.
    * Generates a new ``AuthSession`` where ``id`` is the internal UUID and
      ``token_hash`` stores the hash of a freshly generated bearer token.
    * Returns ``UserContext`` with ``session_id`` equal to the ``AuthSession``
      ``id`` – the production contract required by ``AuthenticationService``.
    """
    # Ensure user exists
    user = db.query(LocalUser).filter(LocalUser.id == user_id).first()
    if user is None:
        user = LocalUser(
            id=user_id,
            username=user_id,
            display_name=user_id,
            global_role=role.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            password_hash="x",
        )
        db.add(user)
        db.flush()
    # Ensure membership
    membership = (
        db.query(ProjectMembership)
        .filter(ProjectMembership.user_id == user_id, ProjectMembership.project_id == project_id)
        .first()
    )
    if membership is None:
        db.add(ProjectMembership(user_id=user_id, project_id=project_id, status=MembershipStatus.ACTIVE.value))
        db.flush()
    elif membership.status != MembershipStatus.ACTIVE.value:
        raise UnauthorizedActionError('Inactive project membership')
    # Create session
    raw_token = AuthenticationService._new_session_token()
    token_hash = AuthenticationService._hash_token(raw_token)
    session_id = str(uuid.uuid4())
    db.add(AuthSession(id=session_id, user_id=user_id, token_hash=token_hash, expires_at=datetime.now(UTC) + timedelta(hours=1)))
    db.flush()
    return UserContext(user_id=user_id, role=role, project_ids=frozenset({project_id}), session_id=session_id)

# ---------------------------------------------------------------------------
# Fixture that proxies to the pure function for existing test code
# ---------------------------------------------------------------------------

@pytest.fixture(scope="function")
def _make_user_context(in_memory_db: Session):
    """Factory fixture returning a callable that proxies to ``make_user_context``.

    Existing tests that depend on this fixture continue to work unchanged.
    """
    def factory(user_id: str, role: UserRole, project_id: str) -> UserContext:
        return make_user_context(in_memory_db, user_id, role, project_id)
    return factory

# ---------------------------------------------------------------------------
# Sample project fixture
# ---------------------------------------------------------------------------

@pytest.fixture(scope="function")
def sample_project(in_memory_db: Session) -> Project:
    """Create a sample ``Project`` persisted in the in‑memory DB."""
    project = Project(name="Test Project", organization_name="Test Org", scope_description="Test scope")
    in_memory_db.add(project)
    in_memory_db.flush()
    return project

# NOTE: The previous ``_ctx`` fixture and global ``_ctx`` helper have been
# removed. Tests should obtain a ``UserContext`` by either injecting
# ``_make_user_context`` (which now calls ``make_user_context``) or by calling
# ``make_user_context`` directly with the session they already have.

# ---------------------------------------------------------------------------
# Backward‑compatibility shim for the historic ``_ctx`` fixture
# ---------------------------------------------------------------------------

def _ctx(project_id: str, user_id: str | None = None, role: UserRole = UserRole.ADMINISTRATOR) -> UserContext:
    """Legacy helper retained for compatibility.

    Provides a ``UserContext`` for the given ``project_id`` using a fresh in‑memory
    ``SessionLocal`` session.  This mirrors the original behaviour of the removed
    ``_ctx`` fixture so existing tests that call ``_ctx(...)`` continue to work.
    """
    # Create a fresh in‑memory SQLite session (same pattern as ``in_memory_db``)
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    try:
        if user_id is None:
            user_id = f"user-{uuid.uuid4().hex[:8]}"
        return make_user_context(db, user_id, role, project_id)
    finally:
        db.rollback()
        db.close()
        Base.metadata.drop_all(bind=engine)
