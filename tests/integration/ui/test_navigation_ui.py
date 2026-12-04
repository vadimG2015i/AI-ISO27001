"""TASK 7.7.2 Part B - Sidebar navigation UI acceptance (Streamlit AppTest).

Skipped when Streamlit is not installed (environment limitation, not a defect).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="streamlit not installed")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
for p in (str(ROOT), str(SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import iso_assistant.db.connection as db_connection
from iso_assistant.db.models import Base, LocalUser
from iso_assistant.security.authentication import AuthenticationService
from iso_assistant.security.bootstrap import BootstrapService
from iso_assistant.services.project_service import ProjectService
from ui.navigation import NAV_PAGE_TARGETS


def _make_temp_db(tmp_path: Path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'nav.db'}", connect_args={"check_same_thread": False}
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _init_db() -> None:
        Base.metadata.create_all(bind=engine)

    return engine, SessionLocal, _init_db


def _patch_app_db(monkeypatch, SessionLocal, init_db_func):
    import ui.auth as ui_auth

    monkeypatch.setattr(ui_auth, "SessionLocal", SessionLocal)
    monkeypatch.setattr(ui_auth, "init_db", init_db_func)
    monkeypatch.setattr(db_connection, "SessionLocal", SessionLocal, raising=False)
    monkeypatch.setattr(db_connection, "engine", SessionLocal.kw["bind"], raising=False)


def _run_app():
    return AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30).run()


def test_sidebar_navigation_opens_real_pages(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    _patch_app_db(monkeypatch, SessionLocal, init_db_func)
    init_db_func()

    db = SessionLocal()
    try:
        BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
        admin = db.query(LocalUser).filter(LocalUser.username == "admin").one()
        admin.must_change_password = False
        db.commit()
        admin_token = AuthenticationService(db).authenticate("admin", "ChangeMe_123!")
        ctx = AuthenticationService(db).validate_session(admin_token)
        ProjectService.create_project(db, ctx, name="Nav Project", organization_name="Org")
        db.commit()
    finally:
        db.close()

    app = _run_app()
    app.text_input[0].set_value("admin")
    app.text_input[1].set_value("ChangeMe_123!")
    app.button(key="FormSubmitter:login_form-Sign in").click().run()
    assert not app.exception, f"login failed: {app.exception}"

    radio = next(r for r in app.radio if r.key == "nav_selection")
    for label in NAV_PAGE_TARGETS:
        radio.set_value(label).run()
        assert not app.exception, f"navigation to {label} raised: {app.exception}"

    engine.dispose()