from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
for p in (str(ROOT), str(SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import LocalUser
from iso_assistant.security.authentication import AuthenticationService, InvalidSessionError
from iso_assistant.security.password_hasher import PasswordHasher


def _setup(tmp_path):
    db_path = tmp_path / "sess.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    hasher = PasswordHasher()
    u_a = LocalUser(username="user_a", display_name="A", global_role=UserRole.ANALYST.value, auth_method="LOCAL_PASSWORD", is_active=True, must_change_password=False, password_hash=hasher.hash_password("PassA_12345!"))
    u_b = LocalUser(username="user_b", display_name="B", global_role=UserRole.ANALYST.value, auth_method="LOCAL_PASSWORD", is_active=True, must_change_password=False, password_hash=hasher.hash_password("PassB_12345!"))
    db.add_all([u_a, u_b])
    db.commit()
    db.refresh(u_a)
    db.refresh(u_b)
    auth = AuthenticationService(db)
    token_a = auth.authenticate("user_a", "PassA_12345!")
    token_b = auth.authenticate("user_b", "PassB_12345!")
    ctx_a = auth.validate_session(token_a)
    ctx_b = auth.validate_session(token_b)
    return db, engine, token_a, token_b, ctx_a, ctx_b, u_a, u_b


def test_session_revocation_scenario(tmp_path):
    db, engine, token_a, token_b, ctx_a, _ctx_b, u_a, u_b = _setup(tmp_path)
    try:
        auth = AuthenticationService(db)
        # both valid
        assert auth.validate_session(token_a).user_id == u_a.id
        assert auth.validate_session(token_b).user_id == u_b.id
        # logout A
        auth.logout(token_a)
        # A invalid
        try:
            auth.validate_session(token_a)
            assert False, "expected InvalidSessionError"
        except InvalidSessionError:
            pass
        # B still valid
        assert auth.validate_session(token_b).user_id == u_b.id
        # repeated logout A safe no-op
        auth.logout(token_a)
        # B still valid
        assert auth.validate_session(token_b).user_id == u_b.id
        # diagnostic: old ctx_a still usable (known limitation)
        assert ctx_a.user_id == u_a.id
    finally:
        db.close()
        engine.dispose()
