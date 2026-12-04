"""TASK 05.6A Streamlit application shell integration tests.

Uses Streamlit AppTest with temporary SQLite databases and backend services only.
No real user database is touched.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
for p in (str(ROOT), str(SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import iso_assistant.db.connection as db_connection
from iso_assistant.constants import MembershipStatus, UserRole
from iso_assistant.db.models import AuthSession, Base, Project, ProjectMembership
from iso_assistant.db.standards_loader import seed_database_standards
from iso_assistant.security.authentication import AuthenticationService
from iso_assistant.security.bootstrap import BootstrapService
from iso_assistant.security.user_management import UserManagementService
from iso_assistant.services.risk_service import RiskService
from tests.conftest import make_user_context


def _make_temp_db(tmp_path: Path):
    db_path = tmp_path / "test_05_6a.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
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
    return ui_auth


def _run_app():
    app = AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30)
    return app.run()


def _all_text(app) -> str:
    parts = []
    for attr in ("title", "header", "subheader", "caption", "markdown", "info", "warning", "error", "success"):
        for el in getattr(app, attr, []):
            parts.append(str(getattr(el, "value", "")))
    for m in getattr(app, "metric", []):
        parts.append(f"{getattr(m, 'label', '')}={getattr(m, 'value', '')}")
    return "\n".join(parts)


def _login(app, username: str, password: str):
    app.text_input[0].set_value(username)
    app.text_input[1].set_value(password)
    app.button(key="FormSubmitter:login_form-Sign in").click().run()
    return app


def _bootstrap(app, username: str, password: str, confirm: str):
    app.text_input[0].set_value(username)
    app.text_input[1].set_value(password)
    app.text_input[2].set_value(confirm)
    app.button(key="FormSubmitter:bootstrap_admin_form-Create administrator").click().run()
    return app


def _change_password(app, current: str, new: str, confirm: str):
    app.text_input[0].set_value(current)
    app.text_input[1].set_value(new)
    app.text_input[2].set_value(confirm)
    app.button(key="FormSubmitter:password_change_form-Update password").click().run()
    return app


def _logout(app):
    for b in app.button:
        if "log out" in b.label.lower():
            b.click().run()
            return app
    raise AssertionError(f"Logout button not found. buttons={[b.label for b in app.button]}")


def _select_project_option(app, needle: str) -> bool:
    for sb in app.selectbox:
        opts = list(sb.options)
        for i, opt in enumerate(opts):
            if needle in str(opt):
                sb.select_index(i).run()
                return True
    return False


def _assert_no_exception(app):
    assert not app.exception, f"Unexpected Streamlit exception: {app.exception}"


# Root-cause notes (diagnosed before fix):
# 1) AppTest form interactions in the initial tests used .input(...).run() per field, which
#    reruns the script and loses in-progress form state before submit (Streamlit 1.67).
#    Correct interaction: set values, then submit once. Application/service behavior correct.
# 2) Dashboard assertions failed downstream of incomplete auth flow in tests; with corrected
#    interactions metrics render from authorized backend services.
# 3) Tests that seed backend fixtures must initialize schema on temp DBs (init_db_func).


def test_bootstrap_login_mandatory_password_change_logout_and_project_isolation(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    _patch_app_db(monkeypatch, SessionLocal, init_db_func)

    app = _run_app()
    _assert_no_exception(app)
    assert "initial administrator setup" in _all_text(app).lower()

    _bootstrap(app, "admin", "ChangeMe_123!", "ChangeMe_123!")
    _assert_no_exception(app)
    # bootstrap success triggers rerun to login
    assert any(b.key == "FormSubmitter:login_form-Sign in" for b in app.button) or "sign in" in _all_text(app).lower()

    db = SessionLocal()
    try:
        from iso_assistant.db.models import LocalUser

        admins = db.query(LocalUser).filter(LocalUser.username == "admin").all()
        assert len(admins) == 1
        assert admins[0].must_change_password is True
    finally:
        db.close()

    app = _run_app()
    _assert_no_exception(app)
    assert any(b.key == "FormSubmitter:login_form-Sign in" for b in app.button)

    _login(app, "admin", "WrongPassword!")
    _assert_no_exception(app)
    assert any("authentication failed" in e.value.lower() or "check your credentials" in e.value.lower() for e in app.error)

    app = _run_app()
    _login(app, "admin", "ChangeMe_123!")
    _assert_no_exception(app)
    gate_text = _all_text(app).lower()
    assert "must change your password" in gate_text or "password change required" in gate_text

    _change_password(app, "ChangeMe_123!", "NewPassword_123!", "Mismatch_123!")
    _assert_no_exception(app)
    gate_text = _all_text(app).lower()
    assert "must change your password" in gate_text or "password change required" in gate_text or "match" in gate_text

    _change_password(app, "ChangeMe_123!", "NewPassword_123!", "NewPassword_123!")
    _assert_no_exception(app)
    assert any("project dashboard" in h.value.lower() for h in app.header)

    db = SessionLocal()
    try:
        admin_token = AuthenticationService(db).authenticate("admin", "NewPassword_123!")
        admin_ctx = AuthenticationService(db).validate_session(admin_token)
        um = UserManagementService(db)
        project_b = Project(name="Project B", organization_name="Org B", scope_description="Isolated")
        db.add(project_b)
        db.commit()
        db.refresh(project_b)
        um.create_user(
            admin_ctx,
            username="analyst1",
            display_name="Analyst One",
            password="AnalystPass_123!",
            global_role=UserRole.ANALYST,
            project_ids=[project_b.id],
        )
        AuthenticationService(db).logout(admin_token)
    finally:
        db.close()

    _logout(app)
    _assert_no_exception(app)
    app = _run_app()
    assert any(b.key == "FormSubmitter:login_form-Sign in" for b in app.button)

    _login(app, "analyst1", "AnalystPass_123!")
    assert "must change your password" in _all_text(app).lower() or "password change required" in _all_text(app).lower()
    _change_password(app, "AnalystPass_123!", "AnalystNew_123!", "AnalystNew_123!")
    _assert_no_exception(app)
    assert any("project dashboard" in h.value.lower() for h in app.header)

    assert app.selectbox
    options = [str(o) for o in app.selectbox[0].options]
    assert any("Project B" in o for o in options)
    assert not any("Default ISO 27001 Workspace" in o for o in options)
    all_text = _all_text(app)
    assert "Project B" in all_text
    assert "Traceback" not in all_text

    app.session_state["selected_project_id"] = "injected-inaccessible-project"
    app.run()
    _assert_no_exception(app)
    assert app.session_state["selected_project_id"] != "injected-inaccessible-project"
    assert app.selectbox and any("Project B" in str(o) for o in app.selectbox[0].options)

    engine.dispose()


def test_bootstrap_conflict_and_revoked_session(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    _patch_app_db(monkeypatch, SessionLocal, init_db_func)
    init_db_func()

    db = SessionLocal()
    try:
        BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
    finally:
        db.close()

    app = _run_app()
    _assert_no_exception(app)
    assert not any("initial administrator setup" in i.value.lower() for i in app.info)
    assert any(b.key == "FormSubmitter:login_form-Sign in" for b in app.button)

    _login(app, "admin", "ChangeMe_123!")
    _change_password(app, "ChangeMe_123!", "NewPassword_123!", "NewPassword_123!")
    assert any("project dashboard" in h.value.lower() for h in app.header)

    token = app.session_state.get("auth_session_token")
    assert token
    db = SessionLocal()
    try:
        uid = AuthenticationService(db).validate_session(token).user_id
        AuthenticationService(db).revoke_all_user_sessions(uid)
    finally:
        db.close()

    app.run()
    _assert_no_exception(app)
    text = _all_text(app).lower()
    assert "session is no longer valid" in text or "sign in" in text
    assert any(b.key == "FormSubmitter:login_form-Sign in" for b in app.button)
    engine.dispose()


def test_expired_session_and_membership_revocation(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    _patch_app_db(monkeypatch, SessionLocal, init_db_func)
    init_db_func()

    db = SessionLocal()
    try:
        BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
        admin_token = AuthenticationService(db).authenticate("admin", "ChangeMe_123!")
        admin_ctx = AuthenticationService(db).validate_session(admin_token)
        um = UserManagementService(db)
        project_b = Project(name="Project B", organization_name="Org B", scope_description="B")
        db.add(project_b)
        db.commit()
        db.refresh(project_b)
        project_b_id = project_b.id
        um.create_user(
            admin_ctx,
            username="analyst1",
            display_name="Analyst One",
            password="AnalystPass_123!",
            global_role=UserRole.ANALYST,
            project_ids=[project_b.id],
        )
        analyst_token = AuthenticationService(db).authenticate("analyst1", "AnalystPass_123!")
        analyst_ctx = AuthenticationService(db).validate_session(analyst_token)
        um.change_own_password(analyst_ctx, "AnalystPass_123!", "AnalystNew_123!", session_token=analyst_token)
        AuthenticationService(db).logout(analyst_token)
        AuthenticationService(db).logout(admin_token)
    finally:
        db.close()

    app = _run_app()
    _login(app, "analyst1", "AnalystNew_123!")
    assert any("project dashboard" in h.value.lower() for h in app.header)
    token = app.session_state.get("auth_session_token")
    db = SessionLocal()
    try:
        sess = db.query(AuthSession).filter(AuthSession.token_hash == AuthenticationService._hash_token(token)).one()
        sess.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()
    app.run()
    _assert_no_exception(app)
    # Expired token is rejected on revalidation and cleared; main app returns to login.
    assert app.session_state.get("auth_session_token") in (None, "")
    assert any(b.key == "FormSubmitter:login_form-Sign in" for b in app.button)

    app = _run_app()
    _login(app, "analyst1", "AnalystNew_123!")
    assert any("project dashboard" in h.value.lower() for h in app.header)
    db = SessionLocal()
    try:
        admin_token = AuthenticationService(db).authenticate("admin", "ChangeMe_123!")
        admin_ctx = AuthenticationService(db).validate_session(admin_token)
        try:
            UserManagementService(db).change_own_password(admin_ctx, "ChangeMe_123!", "NewPassword_123!", session_token=admin_token)
            admin_ctx = AuthenticationService(db).validate_session(admin_token)
        except Exception:  # noqa: BLE001 - test fixture best-effort setup across temp DB states
            db.rollback()
        UserManagementService(db).revoke_project_membership(admin_ctx, "analyst1", project_b_id)
        AuthenticationService(db).logout(admin_token)
    finally:
        db.close()
    app.run()
    _assert_no_exception(app)
    assert "no accessible projects are assigned" in _all_text(app).lower()
    engine.dispose()


def test_dashboard_metrics_project_scoped_and_safe(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    _patch_app_db(monkeypatch, SessionLocal, init_db_func)

    db = SessionLocal()
    try:
        init_db_func()
        seed_database_standards(db)
        db.commit()
        admin = BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
        admin_token = AuthenticationService(db).authenticate("admin", "ChangeMe_123!")
        admin_ctx = AuthenticationService(db).validate_session(admin_token)
        UserManagementService(db).change_own_password(admin_ctx, "ChangeMe_123!", "NewPassword_123!", session_token=admin_token)
        admin_ctx = AuthenticationService(db).validate_session(admin_token)

        project = Project(name="Metrics Project", organization_name="Org M", scope_description="Scope")
        db.add(project)
        db.commit()
        db.refresh(project)
        db.add(ProjectMembership(user_id=admin.id, project_id=project.id, status=MembershipStatus.ACTIVE.value))
        db.commit()

        RiskService.create_risk(
            db,
            project_id=project.id,
            risk_title="Test Risk",
            asset_or_process="Process",
            threat="Threat",
            vulnerability="Vuln",
            impacted_cia="Confidentiality",
            inherent_likelihood=3,
            inherent_impact=3,
            treatment_strategy="Mitigate",
            user_context=make_user_context(db, admin.id, UserRole.ADMINISTRATOR, project.id),
        )
        AuthenticationService(db).logout(admin_token)
    finally:
        db.close()

    app = _run_app()
    _login(app, "admin", "NewPassword_123!")
    _assert_no_exception(app)
    assert any("project dashboard" in h.value.lower() for h in app.header)
    assert _select_project_option(app, "Metrics Project")

    labels = [m.label for m in app.metric]
    values = [str(m.value) for m in app.metric]
    assert "Open risks" in labels
    assert values[labels.index("Open risks")] == "1"
    if "Approved assessments" in labels:
        assert values[labels.index("Approved assessments")] in {"0", "Not available"}

    text = _all_text(app)
    assert "Traceback" not in text
    assert "Not available" in text
    assert "database_url" not in text.lower()
    engine.dispose()


def test_dashboard_service_failure_is_safe(tmp_path, monkeypatch):
    engine, SessionLocal, init_db_func = _make_temp_db(tmp_path)
    ui_auth = _patch_app_db(monkeypatch, SessionLocal, init_db_func)
    init_db_func()

    db = SessionLocal()
    try:
        BootstrapService(db).bootstrap_admin("admin", "ChangeMe_123!")
        token = AuthenticationService(db).authenticate("admin", "ChangeMe_123!")
        ctx = AuthenticationService(db).validate_session(token)
        UserManagementService(db).change_own_password(ctx, "ChangeMe_123!", "NewPassword_123!", session_token=token)
        AuthenticationService(db).logout(token)
    finally:
        db.close()

    def boom(*args, **kwargs):
        raise RuntimeError("synthetic gap service failure")

    monkeypatch.setattr(ui_auth.GapAnalysisService, "get_compliance_metrics", staticmethod(boom))

    app = _run_app()
    _login(app, "admin", "NewPassword_123!")
    _assert_no_exception(app)
    text = _all_text(app)
    assert "Gap analysis metrics unavailable" in text or "Not available" in text
    assert "synthetic gap service failure" not in text
    assert "Traceback" not in text
    engine.dispose()
