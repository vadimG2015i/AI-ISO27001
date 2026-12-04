"""TASK 7.7.2 - Create-project UI acceptance (Streamlit AppTest).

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
from iso_assistant.security.bootstrap import BootstrapService


def _make_temp_db(tmp_path: Path):
    db_path = tmp_path / "test_create_project.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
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





def _set_input(app, label: str, value: str) -> None:
    for widget in (*app.text_input, *app.text_area):
        if str(widget.label).strip().lower() == label.strip().lower():
            widget.set_value(value)
            return
    raise AssertionError(f"text input or area '{label}' not found")


def test_create_project_from_ui(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    _patch_app_db(monkeypatch, SessionLocal, init_db_func)
    init_db_func()

    db = SessionLocal()
    try:
        BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
        admin = db.query(LocalUser).filter(LocalUser.username == "admin").one()
        admin.must_change_password = False
        db.commit()
    finally:
        db.close()

    app = _run_app()
    app.text_input[0].set_value("admin")
    app.text_input[1].set_value("ChangeMe_123!")
    app.button(key="FormSubmitter:login_form-Sign in").click().run()
    assert not app.exception, f"login failed: {app.exception}"

    create_btn = next(b for b in app.button if b.label.strip().lower() == "create project")
    create_btn.click().run()
    assert not app.exception, f"create toggle failed: {app.exception}"

    _set_input(app, "Project name", "New Project")
    _set_input(app, "Organization name", "New Org")
    _set_input(app, "Scope description", "Pilot scope")
    app.button(key="FormSubmitter:create_project_form-Create project").click().run()

    assert not app.exception, f"create submit failed: {app.exception}"
    assert not app.error, f"create project reported an error: {[e.value for e in app.error]}"
    assert app.selectbox, "project selector should render after creation"
    assert any("New Project" in str(o) for o in app.selectbox[0].options)

    engine.dispose()