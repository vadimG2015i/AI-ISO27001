"""TASK 7.8.3 project-switch isolation AppTest (Workstream B).

Verifies through the real Streamlit AppTest harness that switching the active
project clears all project- and document-scoped session state while preserving
global navigation and authentication state.

The test is skipped when Streamlit is not installed (environment limitation).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
for p in (str(ROOT), str(SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import iso_assistant.db.connection as db_connection  # noqa: E402
from iso_assistant.constants import MembershipStatus, UserRole  # noqa: E402
from iso_assistant.db.models import Base, Project, ProjectMembership  # noqa: E402
from iso_assistant.security.authentication import AuthenticationService  # noqa: E402
from iso_assistant.security.bootstrap import BootstrapService  # noqa: E402
from iso_assistant.security.user_management import UserManagementService  # noqa: E402

SCOPED_KEYS = (
    "workspace_document_id",
    "evidence_selected_id",
    "ws_open_run",
    "ws_evidence_passage",
    "ar_open",
    "risk_selected_id",
)


def _make_temp_db(tmp_path: Path):
    db_path = tmp_path / "test_7_8_3_isolation.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _init_db() -> None:
        Base.metadata.create_all(bind=engine)

    return engine, session_local, _init_db


def _patch_app_db(monkeypatch, session_local, init_db_func):
    import ui.auth as ui_auth

    monkeypatch.setattr(ui_auth, "SessionLocal", session_local)
    monkeypatch.setattr(ui_auth, "init_db", init_db_func)
    monkeypatch.setattr(db_connection, "SessionLocal", session_local, raising=False)
    monkeypatch.setattr(db_connection, "engine", session_local.kw["bind"], raising=False)
    return ui_auth


def _run_app() -> AppTest:
    return AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30).run()


def _login(app: AppTest, username: str, password: str) -> AppTest:
    app.text_input[0].set_value(username)
    app.text_input[1].set_value(password)
    app.button(key="FormSubmitter:login_form-Sign in").click().run()
    return app


def _change_password(app: AppTest, current: str, new: str, confirm: str) -> AppTest:
    app.text_input[0].set_value(current)
    app.text_input[1].set_value(new)
    app.text_input[2].set_value(confirm)
    app.button(key="FormSubmitter:password_change_form-Update password").click().run()
    return app


def _select_project(app: AppTest, needle: str) -> bool:
    for selectbox in app.selectbox:
        for index, option in enumerate(selectbox.options):
            if needle in str(option):
                selectbox.select_index(index).run()
                return True
    return False


def test_project_switch_clears_scoped_state_and_preserves_global_state(tmp_path, monkeypatch):
    engine, session_local, init_db_func = _make_temp_db(tmp_path)
    _patch_app_db(monkeypatch, session_local, init_db_func)
    init_db_func()

    db = session_local()
    try:
        admin = BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
        admin_token = AuthenticationService(db).authenticate("admin", "ChangeMe_123!")
        admin_ctx = AuthenticationService(db).validate_session(admin_token)
        UserManagementService(db).change_own_password(
            admin_ctx, "ChangeMe_123!", "NewPassword_123!", session_token=admin_token
        )
        admin_ctx = AuthenticationService(db).validate_session(admin_token)
        for name, org in (("Project A", "Org A"), ("Project B", "Org B")):
            project = Project(name=name, organization_name=org, scope_description="Isolation")
            db.add(project)
            db.commit()
            db.refresh(project)
            db.add(
                ProjectMembership(
                    user_id=admin.id,
                    project_id=project.id,
                    status=MembershipStatus.ACTIVE.value,
                )
            )
            db.commit()
        AuthenticationService(db).logout(admin_token)
    finally:
        db.close()

    app = _run_app()
    _login(app, "admin", "NewPassword_123!")
    assert not app.exception, f"Unexpected Streamlit exception: {app.exception}"

    assert _select_project(app, "Project A")
    assert not app.exception, f"Unexpected Streamlit exception: {app.exception}"

    for key in SCOPED_KEYS:
        app.session_state[key] = f"{key}-project-a"
    app.run()
    assert not app.exception, f"Unexpected Streamlit exception: {app.exception}"
    for key in SCOPED_KEYS:
        assert app.session_state[key] == f"{key}-project-a"

    nav_before = app.session_state.get("nav_selection")
    token_before = app.session_state.get("auth_session_token")
    assert token_before

    assert _select_project(app, "Project B")
    assert not app.exception, f"Unexpected Streamlit exception: {app.exception}"

    for key in SCOPED_KEYS:
        assert key not in app.session_state, f"{key} leaked across project switch"
    assert app.session_state.get("nav_selection") == nav_before
    assert app.session_state.get("auth_session_token") == token_before
    assert app.session_state.get("selected_project_id") != "project-a"

    engine.dispose()