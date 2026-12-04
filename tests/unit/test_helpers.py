# Common test helper for creating a real AuthSession and UserContext (fail‑closed Session Revalidation)

import uuid
from datetime import UTC, datetime, timedelta

from iso_assistant.constants import MembershipStatus
from iso_assistant.db.models import AuthSession, LocalUser, ProjectMembership
from iso_assistant.domain_config import UserContext


def make_ctx(db, user_id, role, project_ids):
    """Create a LocalUser, ProjectMembership(s) and an AuthSession, then return a UserContext.
    Args:
        db: Active SQLAlchemy Session.
        user_id: str identifier for the user.
        role: iso_assistant.constants.UserRole enum value.
        project_ids: iterable of project ids the user should belong to.
    Returns:
        UserContext with a valid session_id.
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
    # Ensure memberships exist
    for pid in project_ids:
        membership = db.query(ProjectMembership).filter(
            ProjectMembership.user_id == user_id,
            ProjectMembership.project_id == pid,
        ).first()
        if membership is None:
            db.add(ProjectMembership(user_id=user_id, project_id=pid, status=MembershipStatus.ACTIVE.value))
    db.commit()
    # Create auth session
    session_id = str(uuid.uuid4())
    db.add(
        AuthSession(
            id=session_id,
            user_id=user_id,
            token_hash=session_id,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    db.commit()
    return UserContext(user_id=user_id, role=role, project_ids=frozenset(project_ids), session_id=session_id)
