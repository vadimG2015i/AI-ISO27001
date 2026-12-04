"""CLI tests for TASK 05.1D user management commands."""


import pytest

from iso_assistant.cli import build_parser, main
from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.security.authentication import AuthenticationError
from iso_assistant.security.user_management import UserManagementAuthorizationError

GOOD_PASSWORD = "CorrectHorseBatteryStaple"


class DummySession:
    def __init__(self):
        self.closed = False
        self.rolled_back = False

    def close(self):
        self.closed = True

    def rollback(self):
        self.rolled_back = True


class DummyAuth:
    def __init__(self, db, *, token="temp-token", context=None, fail_auth=False, fail_validate=False):
        self.db = db
        self.token = token
        self.context = context or UserContext(
            user_id="admin-id", role=UserRole.ADMINISTRATOR, project_ids=frozenset()
        )
        self.fail_auth = fail_auth
        self.fail_validate = fail_validate
        self.logged_out = []

    def authenticate(self, username, password):
        if self.fail_auth:
            raise AuthenticationError("Invalid username or password.")
        return self.token

    def validate_session(self, token):
        if self.fail_validate:
            from iso_assistant.security.authentication import InvalidSessionError

            raise InvalidSessionError("Invalid session.")
        return self.context

    def logout(self, token):
        self.logged_out.append(token)


def _patch_db(monkeypatch, session):
    monkeypatch.setattr("iso_assistant.cli.init_db", lambda: None)
    monkeypatch.setattr("iso_assistant.cli.SessionLocal", lambda: session)


def test_password_arguments_are_not_accepted_by_cli():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["create-user", "--password", GOOD_PASSWORD])
    with pytest.raises(SystemExit):
        parser.parse_args(["change-password", "--password", GOOD_PASSWORD])
    with pytest.raises(SystemExit):
        parser.parse_args(["reset-user-password", "--username", "u", "--password", GOOD_PASSWORD])
    with pytest.raises(SystemExit):
        parser.parse_args(["list-users", "--token", "x"])


def test_create_user_uses_getpass_confirmation_and_service(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    auth = DummyAuth(session)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)

    inputs = iter(["admin", "Alice", "Alice Example", "alice@example.test", "ISMS_ANALYST"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    passwords = iter(["admin-pass", "NewUserPassword123!", "NewUserPassword123!"])
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: next(passwords))

    captured = {}

    class DummyUserMgmt:
        def __init__(self, db):
            captured["db"] = db

        def create_user(self, context, **kwargs):
            captured["context"] = context
            captured["kwargs"] = kwargs

            class U:
                username = kwargs["username"].strip().lower()

            return U()

    monkeypatch.setattr("iso_assistant.cli.UserManagementService", DummyUserMgmt)

    rc = main(["create-user", "--project-id", "p1", "--project-id", "p2"])
    assert rc == 0
    assert captured["context"].role == UserRole.ADMINISTRATOR
    assert captured["kwargs"]["project_ids"] == ["p1", "p2"]
    assert auth.logged_out == ["temp-token"]
    assert session.closed is True
    out = capsys.readouterr().out
    assert "created" in out.lower()


def test_list_users_hides_secrets_and_uses_admin_session(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    auth = DummyAuth(session)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)
    monkeypatch.setattr("builtins.input", lambda prompt: "admin")
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: "admin-pass")

    class DummyUserMgmt:
        def __init__(self, db):
            pass

        def list_users(self, context):
            return [
                {
                    "username": "alice",
                    "display_name": "Alice",
                    "global_role": "ISMS_ANALYST",
                    "is_active": True,
                    "must_change_password": False,
                }
            ]

    monkeypatch.setattr("iso_assistant.cli.UserManagementService", DummyUserMgmt)

    rc = main(["list-users"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "alice" in out
    assert "$argon2" not in out
    assert "token" not in out.lower() or "temp-token" not in out
    assert auth.logged_out == ["temp-token"]


def test_admin_command_refuses_invalid_credentials(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    auth = DummyAuth(session, fail_auth=True)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)
    monkeypatch.setattr("builtins.input", lambda prompt: "admin")
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: "bad")

    rc = main(["list-users"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Invalid username or password" in err


def test_admin_command_refuses_non_administrator(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    context = UserContext(user_id="u1", role=UserRole.ANALYST, project_ids=frozenset())
    auth = DummyAuth(session, context=context)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)
    monkeypatch.setattr("builtins.input", lambda prompt: "analyst")
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: "pass")

    rc = main(["list-users"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Administrator role is required" in err
    assert auth.logged_out == ["temp-token"]


def test_deactivate_requires_confirmation(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    auth = DummyAuth(session)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)
    inputs = iter(["admin", "n"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: "admin-pass")

    called = {"deactivate": False}

    class DummyUserMgmt:
        def __init__(self, db):
            pass

        def deactivate_user(self, context, username):
            called["deactivate"] = True

    monkeypatch.setattr("iso_assistant.cli.UserManagementService", DummyUserMgmt)

    rc = main(["deactivate-user", "--username", "alice"])
    assert rc == 1
    assert called["deactivate"] is False
    assert "cancelled" in capsys.readouterr().err.lower()


def test_change_password_preserves_verified_session(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    auth = DummyAuth(session, context=UserContext(user_id="u1", role=UserRole.ANALYST))
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)

    inputs = iter(["alice"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    passwords = iter([
        "login-pass",  # auth
        "CurrentPassword123!",  # current
        "NewPassword12345!",  # new
        "NewPassword12345!",  # confirm
    ])
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: next(passwords))

    captured = {}

    class DummyUserMgmt:
        def __init__(self, db):
            pass

        def change_own_password(self, context, current_password, new_password, session_token=None):
            captured["context"] = context
            captured["current"] = current_password
            captured["new"] = new_password
            captured["token"] = session_token

    monkeypatch.setattr("iso_assistant.cli.UserManagementService", DummyUserMgmt)

    rc = main(["change-password"])
    assert rc == 0
    assert captured["context"].user_id == "u1"
    assert captured["token"] == "temp-token"
    assert auth.logged_out == []  # preserved on success
    assert "Password changed" in capsys.readouterr().out


def test_reset_user_password_rejects_mismatch_and_service_auth_error(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    auth = DummyAuth(session)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)

    # mismatch
    inputs = iter(["admin"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    passwords = iter(["admin-pass", "TempPassword123!", "DifferentPassword123!"])
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: next(passwords))
    rc = main(["reset-user-password", "--username", "alice"])
    assert rc == 1
    assert "do not match" in capsys.readouterr().err.lower()

    # service authz error propagates as safe message
    session2 = DummySession()
    _patch_db(monkeypatch, session2)
    auth2 = DummyAuth(session2)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth2)
    inputs = iter(["admin"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    passwords = iter(["admin-pass", "TempPassword123!", "TempPassword123!"])
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: next(passwords))

    class DummyUserMgmt:
        def __init__(self, db):
            pass

        def admin_reset_password(self, context, username, temporary_password):
            raise UserManagementAuthorizationError("Operation not permitted.")

    monkeypatch.setattr("iso_assistant.cli.UserManagementService", DummyUserMgmt)
    rc = main(["reset-user-password", "--username", "alice"])
    assert rc == 1
    assert "Operation not permitted" in capsys.readouterr().err


def test_membership_commands_use_service(monkeypatch, capsys):
    session = DummySession()
    _patch_db(monkeypatch, session)
    auth = DummyAuth(session)
    monkeypatch.setattr("iso_assistant.cli.AuthenticationService", lambda db: auth)
    inputs = iter(["admin", "admin", "admin"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    monkeypatch.setattr("iso_assistant.cli.getpass.getpass", lambda prompt: "admin-pass")

    calls = []

    class DummyUserMgmt:
        def __init__(self, db):
            pass

        def grant_project_membership(self, context, username, project_id):
            calls.append(("grant", username, project_id))
            return object()

        def revoke_project_membership(self, context, username, project_id):
            calls.append(("revoke", username, project_id))
            return object()

        def list_user_memberships(self, context, username):
            calls.append(("list", username))
            return [{"project_id": "p1", "project_name": "Proj", "status": "ACTIVE", "created_at": None, "updated_at": None}]

    monkeypatch.setattr("iso_assistant.cli.UserManagementService", DummyUserMgmt)

    assert main(["grant-project", "--username", "alice", "--project-id", "p1"]) == 0
    assert main(["revoke-project", "--username", "alice", "--project-id", "p1"]) == 0
    assert main(["list-memberships", "--username", "alice"]) == 0
    assert ("grant", "alice", "p1") in calls
    assert ("revoke", "alice", "p1") in calls
    assert ("list", "alice") in calls
    out = capsys.readouterr().out
    assert "p1" in out
    assert "$argon2" not in out