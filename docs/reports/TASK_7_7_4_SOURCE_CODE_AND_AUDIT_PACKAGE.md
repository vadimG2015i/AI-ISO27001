# TASK 7.7.4 — Complete Source Code & Audit Package

**Milestone:** 7.7 — Product Acceptance & Quality  
**Branch:** `feature/document-ingestion`  
**Date:** 2026-11-30  
**Purpose:** Self-contained evidence package for independent review of TASK 7.7.4 (findings D1–D4 remediation).

> No application source code, tests, or configuration were modified during this export task. This file only concatenates existing file contents verbatim.

## Section 1 — Package overview

TASK 7.7.4 remediated four navigation/project-isolation findings (D1–D4) from TASK 7.7.3. This package embeds the complete final contents of every source and test file touched by that task, plus the relevant reports and appendices, so an auditor can review without repository access.

Git working-tree status (task files):

```
 M ui/auth.py
?? ui/navigation.py
?? src/iso_assistant/services/project_service.py
?? tests/unit/ui/test_navigation_targets.py
?? tests/unit/services/test_project_service.py
```

`ui/auth.py` is tracked+modified (cumulative, includes prior 7.6.x/7.7.2 work; 7.7.4 added safe dispatch + logging). The other four are untracked files created in 7.7.2/7.7.4. No commit or push was performed.

## Section 2 — Complete file inventory

| # | Path | Type | Status | Full contents | Reason |
|---|---|---|---|---|---|
| 1 | `ui/navigation.py` | Source | untracked | yes | D1 resolver, D2/D4 project-scoped keys |
| 2 | `ui/auth.py` | Source | modified | yes | D1 safe dispatch + logging |
| 3 | `src/iso_assistant/services/project_service.py` | Source | untracked | yes | D3 duplicate hardening |
| 4 | `tests/unit/ui/test_navigation_targets.py` | Test | untracked | yes | D1/D2/D4 coverage |
| 5 | `tests/unit/services/test_project_service.py` | Test | untracked | yes | D3 + Part A regression |
| 6 | `docs/reports/TASK_7_7_4_COMPLETION_REPORT.md` | Report | report | yes | Main completion report |
| 7 | `docs/reports/TASK_7_7_3_AUDIT_REPORT.md` | Report | report | yes | Findings D1–D4 |
| 8 | `docs/reports/TASK_7_7_2_COMPLETION_REPORT.md` | Report | report | yes | Navigation baseline |
| 9 | `docs/reports/TASK_7_7_4/TEST_RESULTS/test_run.md` | Report | report | yes | Test commands/results |
| 10 | `docs/reports/TASK_7_7_4/APPENDICES/git_verification.md` | Report | report | yes | Git verification |
| 11 | `docs/reports/TASK_7_7_4/APPENDICES/session_state_inventory.md` | Report | report | yes | Session-key inventory |

No configuration, DB model, or migration files were created or modified by TASK 7.7.4.

## Section 2.1 — `ui/navigation.py`

**Type:** Source (untracked)  
**Included:** full contents  
**Reason:** D1 resolver + D2/D4 keys

````python
"""Navigation and project-context constants (TASK 7.7.2 Part B).

Kept free of Streamlit imports so the mapping and the set of project-scoped session
keys can be unit-tested without a Streamlit runtime. ``ui/auth.py`` imports these.
"""

from __future__ import annotations

from typing import Callable


class NavigationTargetError(Exception):
    """Raised when a navigation label cannot be resolved to a renderer."""


# Project-scoped UI selection/cache keys. Cleared when the active project changes so
# stale data from the previous project is never reused. Authentication and unrelated
# preferences are intentionally excluded.
PROJECT_SCOPED_STATE_KEYS: tuple[str, ...] = (
    "workspace_document_id",
    "evidence_selected_id",
    "assessment_selected_report_id",
    "assessment_selected_export_id",
    "assessment_view",
    "assessment_view_requested",
    "risk_selected_id",
    "risk_view_requested",
    "findings_selected_id",
    "findings_view",
    "automation_selected_run_id",
    "automation_view",
    "asset_codes",
    "data_integrity_plan",
    "data_integrity_recon_plan",
    "restore_stage_result",
    "restore_activation_result",
    # Transient widget state that holds a record id from the previous project.
    "risk_open",
    "risk_action_select",
    "risk_option",
    "selected_action",
    "ar_open",
    "ar_documents",
    "fr_open",
    "fr_document",
    "ws_open_finding",
    "ws_open_report",
    "ws_open_risk",
    "ws_open_run",
    "view_run",
    "evidence_detail_select",
    "open_review_task",
    # Create-project form toggle (UI state, not auth).
    "show_create_project",
)

# Sidebar entry -> existing page renderer (module, function). Navigation only; no
# business logic is duplicated. Pages revalidate RBAC and project access themselves.
NAV_PAGE_TARGETS: dict[str, tuple[str, str]] = {
    "ISO Controls": ("ui.control_monitoring", "render_control_monitoring"),
    "Gap Analysis": ("ui.document_workspace", "render_document_workspace"),
    "Risk Register": ("ui.risk_register", "render_risk_register"),
    "Reports": ("ui.assessment_reports", "render_assessment_reports"),
}


def resolve_renderer(
    label: str,
    targets: dict[str, tuple[str, str]] | None = None,
) -> Callable[..., object]:
    """Resolve a navigation label to its page renderer.

    Raises :class:`NavigationTargetError` for an unknown label, a missing module or a
    missing renderer, so callers can fail safely without leaking internals.
    """

    mapping = NAV_PAGE_TARGETS if targets is None else targets
    entry = mapping.get(label)
    if entry is None:
        raise NavigationTargetError(f"Unknown navigation target: {label!r}")
    module_name, func_name = entry
    try:
        module = __import__(module_name, fromlist=[func_name])
        return getattr(module, func_name)
    except (ImportError, AttributeError) as exc:  # missing module or renderer
        raise NavigationTargetError(
            f"Navigation target {label!r} is unavailable."
        ) from exc
````

## Section 2.2 — `ui/auth.py`

**Type:** Source (modified)  
**Included:** full contents  
**Reason:** D1 safe dispatch + logging

````python
"""Trusted Streamlit integration helpers for TASK 05.6A.

This module is presentation-layer wiring only:
- it calls existing backend services/repositories for auth, bootstrap, and metrics
- it keeps session tokens server-side in Streamlit session_state only
- it revalidates sessions and project access on every protected render/action
- it never constructs trusted UserContext from UI state
- it never verifies passwords, assigns roles, or mutates domain data directly

UI pages must treat this as the single gate for protected access.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import MembershipStatus, Permission, UserRole
from iso_assistant.db.connection import SessionLocal, init_db
from iso_assistant.db.models import LocalUser, Project, ProjectMembership
from iso_assistant.db.repository import ControlRepository, DocumentRepository
from iso_assistant.db.standards_loader import seed_database_standards
from iso_assistant.domain_config import (
    DomainValidationError,
    UnauthorizedActionError,
    UserContext,
)
from iso_assistant.security.authentication import (
    AuthenticationError,
    AuthenticationService,
    InvalidSessionError,
)
from iso_assistant.security.bootstrap import (
    BootstrapConflictError,
    BootstrapInputError,
    BootstrapService,
    validate_password_confirmation,
)
from iso_assistant.security.password_hasher import PasswordPolicyError
from iso_assistant.security.user_management import (
    UserManagementAuthorizationError,
    UserManagementConflictError,
    UserManagementError,
    UserManagementInputError,
    UserManagementNotFoundError,
    UserManagementService,
)
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.gap_analysis import GapAnalysisService
from iso_assistant.services.risk_service import RiskService
from ui.navigation import (
    NAV_PAGE_TARGETS,
    PROJECT_SCOPED_STATE_KEYS,
    NavigationTargetError,
    resolve_renderer,
)

SESSION_TOKEN_KEY = "auth_session_token"
SELECTED_PROJECT_ID_KEY = "selected_project_id"

logger = logging.getLogger(__name__)

GENERIC_AUTH_ERROR = (
    "Authentication failed. Please check your credentials and try again."
)
GENERIC_SESSION_EXPIRED = "Your session is no longer valid. Please sign in again."
GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_UNAVAILABLE = "This information is not available right now."
GENERIC_BOOTSTRAP_ERROR = (
    "Initial setup could not be completed. Please review the input and try again."
)
GENERIC_CREATE_PROJECT_ERROR = "The project could not be created. Please try again."


@dataclass(frozen=True)
class TrustedSession:
    token: str
    context: UserContext
    username: str
    display_name: str
    must_change_password: bool


@dataclass(frozen=True)
class AccessibleProject:
    id: str
    name: str
    organization_name: str
    scope_description: str | None


class UIFlowError(Exception):
    """Safe, user-displayable UI flow error."""


def _init_state() -> None:
    st.session_state.setdefault(SESSION_TOKEN_KEY, None)
    st.session_state.setdefault(SELECTED_PROJECT_ID_KEY, None)
    st.session_state.setdefault("ui_init_error", None)


def _open_db() -> Session:
    return SessionLocal()


def _safe_user_message(exc: Exception, fallback: str) -> str:
    # Never expose raw exception details, SQL, stack traces, tokens, or hashes.
    if isinstance(exc, UIFlowError):
        return str(exc) or fallback
    if isinstance(exc, (InvalidSessionError,)):
        return GENERIC_SESSION_EXPIRED
    if isinstance(exc, (AuthenticationError,)):
        return GENERIC_AUTH_ERROR
    if isinstance(exc, (UnauthorizedActionError, UserManagementAuthorizationError)):
        return GENERIC_ACCESS_ERROR
    if isinstance(
        exc, (UserManagementInputError, BootstrapInputError, PasswordPolicyError)
    ):
        msg = str(exc).strip()
        return msg if msg else fallback
    if isinstance(exc, (UserManagementConflictError, BootstrapConflictError)):
        msg = str(exc).strip()
        return msg if msg else fallback
    if isinstance(exc, (UserManagementNotFoundError,)):
        return "The requested account or project could not be found."
    return fallback


def _ensure_app_initialized() -> tuple[bool, str | None]:
    """Idempotent startup: schema checks/init and baseline standards seed if needed.

    Does not create users/projects/memberships automatically.
    """
    _init_state()
    if st.session_state.get("ui_init_error"):
        return False, st.session_state["ui_init_error"]
    try:
        init_db()
        db = _open_db()
        try:
            # Seed only when baseline catalog is missing/incomplete; idempotent.
            if ControlRepository.count_controls(db) == 0:
                seed_database_standards(db)
                db.commit()
        finally:
            db.close()
        return True, None
    except Exception:  # noqa: BLE001 - fail safe with generic UI message
        msg = "Application initialization failed. Please contact an administrator."
        st.session_state["ui_init_error"] = msg
        return False, msg


def clear_auth_state(*, keep_init_error: bool = True) -> None:
    init_error = st.session_state.get("ui_init_error") if keep_init_error else None
    for key in list(st.session_state.keys()):
        if key in {"ui_init_error"}:
            continue
        del st.session_state[key]
    _init_state()
    if keep_init_error:
        st.session_state["ui_init_error"] = init_error


def get_token() -> str | None:
    token = st.session_state.get(SESSION_TOKEN_KEY)
    return token if isinstance(token, str) and token else None


def set_token(token: str) -> None:
    st.session_state[SESSION_TOKEN_KEY] = token


def logout_current_session() -> None:
    token = get_token()
    if token:
        try:
            db = _open_db()
            try:
                AuthenticationService(db).logout(token)
            finally:
                db.close()
        except Exception:  # noqa: BLE001,S110 - best-effort logout; local state must clear
            pass
    clear_auth_state()


def _username_for_context(db: Session, context: UserContext) -> tuple[str, str]:
    user = db.get(LocalUser, context.user_id)
    if user is None or not user.is_active:
        raise InvalidSessionError("Invalid or expired session.")
    return user.username, (user.display_name or user.username)


def resolve_trusted_session() -> TrustedSession | None:
    """Revalidates current token and returns trusted session details or None."""
    token = get_token()
    if not token:
        return None
    db = _open_db()
    try:
        context = AuthenticationService(db).validate_session(token)
        username, display_name = _username_for_context(db, context)
        # Trusted self-service read; requires authenticated context.
        details = UserManagementService(db).get_user(context, username)
        must_change = bool(details.get("must_change_password", False))
        return TrustedSession(
            token=token,
            context=context,
            username=username,
            display_name=display_name,
            must_change_password=must_change,
        )
    except (
        InvalidSessionError,
        AuthenticationError,
        UserManagementError,
        UnauthorizedActionError,
        SQLAlchemyError,
    ):
        clear_auth_state()
        return None
    finally:
        db.close()


def authenticate_user(username: str, password: str) -> tuple[bool, str | None]:
    try:
        db = _open_db()
        try:
            token = AuthenticationService(db).authenticate(username, password)
            set_token(token)
            st.session_state[SELECTED_PROJECT_ID_KEY] = None
            return True, None
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - generic auth failure
        clear_auth_state()
        return False, _safe_user_message(exc, GENERIC_AUTH_ERROR)


def change_own_password(
    current_password: str, new_password: str, confirm_password: str
) -> tuple[bool, str | None]:
    trusted = resolve_trusted_session()
    if trusted is None:
        return False, GENERIC_SESSION_EXPIRED
    try:
        validate_password_confirmation(new_password, confirm_password)
    except Exception as exc:  # noqa: BLE001 - safe validation message
        return False, _safe_user_message(exc, "Password confirmation does not match.")
    db = _open_db()
    try:
        UserManagementService(db).change_own_password(
            trusted.context,
            current_password=current_password,
            new_password=new_password,
            session_token=trusted.token,
        )
        return True, None
    except Exception as exc:  # noqa: BLE001 - safe password-change failure
        # Session may have been revoked/invalidated; force revalidation path.
        if isinstance(exc, (UserManagementAuthorizationError, InvalidSessionError)):
            clear_auth_state()
            return False, GENERIC_SESSION_EXPIRED
        return False, _safe_user_message(exc, "Unable to change password.")
    finally:
        db.close()


def has_active_admin() -> bool:
    db = _open_db()
    try:
        from iso_assistant.constants import UserRole

        return (
            db.query(LocalUser)
            .filter(
                LocalUser.is_active.is_(True),
                LocalUser.global_role == UserRole.ADMINISTRATOR.value,
            )
            .first()
            is not None
        )
    except Exception:  # noqa: BLE001 - fail closed
        return True  # fail closed: do not expose bootstrap when uncertain
    finally:
        db.close()


def bootstrap_first_admin(
    username: str, password: str, confirm_password: str
) -> tuple[bool, str | None]:
    try:
        validate_password_confirmation(password, confirm_password)
        db = _open_db()
        try:
            BootstrapService(db).bootstrap_admin(username=username, password=password)
            return True, None
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - safe bootstrap failure
        return False, _safe_user_message(exc, GENERIC_BOOTSTRAP_ERROR)


def list_accessible_projects(context: UserContext) -> list[AccessibleProject]:
    if not context.project_ids:
        return []
    db = _open_db()
    try:
        rows = (
            db.query(Project)
            .join(ProjectMembership, ProjectMembership.project_id == Project.id)
            .filter(
                Project.id.in_(set(context.project_ids)),
                ProjectMembership.user_id == context.user_id,
                ProjectMembership.status == MembershipStatus.ACTIVE.value,
            )
            .order_by(Project.name.asc())
            .all()
        )
        return [
            AccessibleProject(
                id=p.id,
                name=p.name,
                organization_name=p.organization_name,
                scope_description=p.scope_description,
            )
            for p in rows
        ]
    except Exception:  # noqa: BLE001 - fail closed to no accessible projects
        return []
    finally:
        db.close()


def _clear_document_context() -> None:
    """Drop project-scoped UI context that belongs to the previous project.

    Only project-dependent selection/cache keys are cleared (see
    ``PROJECT_SCOPED_STATE_KEYS``); authentication and unrelated preferences are
    preserved.
    """

    for key in PROJECT_SCOPED_STATE_KEYS:
        st.session_state.pop(key, None)


def get_valid_selected_project(trusted: TrustedSession) -> AccessibleProject | None:
    projects = list_accessible_projects(trusted.context)
    if not projects:
        st.session_state[SELECTED_PROJECT_ID_KEY] = None
        _clear_document_context()
        return None
    previous = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    selected = previous
    allowed_ids = {p.id for p in projects}
    if selected not in allowed_ids:
        selected = projects[0].id
    if selected != previous:
        # Project changed (or was invalid): drop the previous project's document
        # context so a stale document is never reused with the new project.
        _clear_document_context()
    st.session_state[SELECTED_PROJECT_ID_KEY] = selected
    for p in projects:
        if p.id == selected:
            return p
    st.session_state[SELECTED_PROJECT_ID_KEY] = projects[0].id
    return projects[0]


def require_trusted_session(
    *, allow_password_change: bool = False
) -> TrustedSession | None:
    """Gate for protected pages. Reruns to login/required flow when needed."""
    ok, init_error = _ensure_app_initialized()
    if not ok:
        st.error(init_error or GENERIC_UNAVAILABLE)
        st.stop()

    trusted = resolve_trusted_session()
    if trusted is None:
        st.session_state[SELECTED_PROJECT_ID_KEY] = None
        st.warning(GENERIC_SESSION_EXPIRED)
        render_login_screen()
        st.stop()

    if trusted.must_change_password and not allow_password_change:
        render_password_change_screen(trusted, mandatory=True)
        st.stop()
    return trusted


def render_login_screen() -> None:
    st.title("AI ISO 27001 Compliance Assistant")
    st.caption("Sign in with your local account.")

    if not has_active_admin():
        st.info(
            "No active administrator account was found. Complete initial administrator setup."
        )
        with st.form("bootstrap_admin_form", clear_on_submit=False):
            username = st.text_input("Administrator username")
            password = st.text_input("Password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("Create administrator", type="primary")
        if submitted:
            success, error = bootstrap_first_admin(username, password, confirm)
            if success:
                st.success("Administrator account created. Sign in to continue.")
                st.rerun()
            else:
                st.error(error or GENERIC_BOOTSTRAP_ERROR)
        st.caption("Passwords and setup details are never displayed after submission.")
        return

    with st.form("login_form", clear_on_submit=False):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        success, error = authenticate_user(username, password)
        if success:
            st.rerun()
        else:
            st.error(error or GENERIC_AUTH_ERROR)


def render_password_change_screen(trusted: TrustedSession, *, mandatory: bool) -> None:
    st.title("Password change required" if mandatory else "Change password")
    if mandatory:
        st.warning("You must change your password before accessing the application.")
    with st.form("password_change_form", clear_on_submit=False):
        current_password = st.text_input("Current password", type="password")
        new_password = st.text_input("New password", type="password")
        confirm_password = st.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Update password", type="primary")
    if submitted:
        success, error = change_own_password(
            current_password, new_password, confirm_password
        )
        if success:
            st.success("Password updated. Please continue.")
            st.rerun()
        else:
            st.error(error or "Unable to change password.")
    if not mandatory and st.button("Back"):
        st.rerun()


def render_project_selector(trusted: TrustedSession) -> AccessibleProject | None:
    projects = list_accessible_projects(trusted.context)
    if not projects:
        st.session_state[SELECTED_PROJECT_ID_KEY] = None
        st.warning("No accessible projects are assigned to your account.")
        return None
    options = {f"{p.name} ({p.organization_name})": p.id for p in projects}
    labels = list(options.keys())
    current = get_valid_selected_project(trusted)
    current_id = current.id if current else projects[0].id
    current_label = next(
        (l for l, pid in options.items() if pid == current_id), labels[0]
    )
    selected_label = st.selectbox(
        "Active project",
        labels,
        index=labels.index(current_label),
        key="__project_selector",
    )
    previous = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    new_id = options[selected_label]
    st.session_state[SELECTED_PROJECT_ID_KEY] = new_id
    if new_id != previous:
        _clear_document_context()
    return get_valid_selected_project(trusted)


def render_create_project_form(trusted: TrustedSession) -> None:
    """Inline create-project form (TASK 7.7.2).

    Uses the existing :class:`ProjectService`; the UI owns the transaction
    (commit/rollback) and never writes to the ORM directly.
    """

    from iso_assistant.services.project_service import ProjectService

    st.subheader("Create project")
    with st.form("create_project_form"):
        name = st.text_input("Project name")
        organization_name = st.text_input("Organization name")
        scope_description = st.text_area("Scope description")
        submitted = st.form_submit_button("Create project", type="primary")
    if not submitted:
        return
    db = _open_db()
    try:
        view = ProjectService.create_project(
            db,
            trusted.context,
            name=name,
            organization_name=organization_name,
            scope_description=scope_description,
        )
        db.commit()
    except DomainValidationError as exc:
        db.rollback()
        st.error(str(exc))
        return
    except Exception:  # noqa: BLE001 - never leak internals
        db.rollback()
        st.error(GENERIC_CREATE_PROJECT_ERROR)
        return
    finally:
        db.close()
    st.session_state[SELECTED_PROJECT_ID_KEY] = view.id
    _clear_document_context()
    st.session_state.pop("show_create_project", None)
    st.success(f"Project '{view.name}' created.")
    st.rerun()


def _count_documents(
    db: Session, project_id: str, context: UserContext
) -> tuple[int | str, str | None]:
    try:
        docs = DocumentService.list_documents(db, project_id, user_context=context)
        return len(docs), None
    except Exception:  # noqa: BLE001 - degrade safely to fallback/not available
        try:
            # Fallback read path only if service path fails unexpectedly; still scoped.
            context.require_permission(Permission.VIEW_PROJECT)
            context.require_project_access(project_id)
            return len(DocumentRepository.list_project_documents(db, project_id)), None
        except Exception:  # noqa: BLE001 - metrics must degrade safely
            return "Not available", "Unavailable"


def load_project_dashboard(
    trusted: TrustedSession, project: AccessibleProject
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "project": project,
        "iso_total_controls": len(
            __import__(
                "iso_assistant.db.standards_loader", fromlist=["ISO_27001_2022_DATA"]
            ).ISO_27001_2022_DATA
        ),
        "documents": "Not available",
        "gap": None,
        "risk": None,
        "errors": [],
    }
    db = _open_db()
    try:
        # Revalidate project access in trusted context before reads.
        trusted.context.require_project_access(project.id)
        data["documents"], doc_err = _count_documents(db, project.id, trusted.context)
        if doc_err:
            data["errors"].append("Document metrics unavailable.")
        try:
            data["gap"] = GapAnalysisService.get_compliance_metrics(
                db, project.id, user_context=trusted.context
            )
        except Exception:  # noqa: BLE001 - dashboard must not expose service internals
            data["errors"].append("Gap analysis metrics unavailable.")
        try:
            data["risk"] = RiskService.get_risk_metrics(
                db, project.id, user_context=trusted.context
            )
        except Exception:  # noqa: BLE001 - dashboard must not expose service internals
            data["errors"].append("Risk metrics unavailable.")
        try:
            db_count = ControlRepository.count_controls(db)
            if db_count:
                data["iso_total_controls"] = db_count
        except Exception:  # noqa: BLE001,S110 - optional count fallback
            pass
        return data
    finally:
        db.close()


def render_sidebar(trusted: TrustedSession, project: AccessibleProject | None) -> str:
    with st.sidebar:
        st.markdown(f"**Signed in:** {trusted.display_name}")
        st.caption(f"Role: {trusted.context.role.value}")
        if project:
            st.caption(f"Project: {project.name}")
        st.divider()
        pages = ["Dashboard"]
        # Visibility hints only; pages must enforce permissions.
        if trusted.context.has_permission(Permission.VIEW_PROJECT):
            pages.extend(
                [
                    "Compliance Workspace",
                    "Evidence",
                    "Document Workspace",
                    "Control Monitoring",
                    "Asset Inventory",
                    "Automation Center",
                    "ISO Controls",
                    "Gap Analysis",
                    "Risk Register",
                    "Reports",
                ]
            )
        pages.append("Settings")
        if trusted.context.role == UserRole.ADMINISTRATOR:
            pages.insert(len(pages) - 1, "Backup & Restore")
            pages.insert(len(pages) - 1, "Data Integrity")
        requested_nav = st.session_state.pop("nav_requested", None)
        if requested_nav:
            st.session_state["nav_selection"] = requested_nav
        selection = st.radio("Navigation", pages, index=0, key="nav_selection")
        st.divider()
        if st.button("Change password", use_container_width=True):
            st.session_state["show_password_change"] = True
            st.rerun()
        if st.button("Log out", use_container_width=True):
            logout_current_session()
            st.rerun()
    return selection


def render_placeholder(
    title: str,
    description: str,
    trusted: TrustedSession,
    project: AccessibleProject | None,
) -> None:
    st.header(title)
    st.info("Not implemented yet.")
    st.write(description)
    if project is None:
        st.warning("Select an accessible project to continue.")
    elif not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)


def render_settings(trusted: TrustedSession, project: AccessibleProject | None) -> None:
    st.header("Settings")
    st.subheader("Account")
    st.write(f"Display name: {trusted.display_name}")
    st.write(f"Role: {trusted.context.role.value}")
    st.write(f"Accessible projects: {len(trusted.context.project_ids)}")
    if st.button("Change my password"):
        st.session_state["show_password_change"] = True
        st.rerun()
    st.subheader("Application")
    # Avoid exposing sensitive runtime details (DB URI, secrets, tokens, provider internals).
    st.write(f"Application: {settings.app_name}")
    st.write(
        "AI/provider and advanced configuration are managed by administrators outside this screen."
    )
    st.subheader("Modules")
    st.caption(
        "ISO Controls, Gap Analysis, Risk Register, and Reports remain placeholders in this release. Evidence management is available with backend-enforced RBAC and project isolation."
    )


def render_dashboard(
    trusted: TrustedSession, project: AccessibleProject | None
) -> None:
    st.header("Project dashboard")
    if project is None:
        st.warning("No accessible projects are assigned to your account.")
        st.info("Contact an administrator to grant project access.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    st.subheader("Project context")
    st.write(f"**Name:** {project.name}")
    st.write(f"**Organization:** {project.organization_name}")
    st.write(f"**Scope:** {project.scope_description or 'Not specified'}")

    try:
        data = load_project_dashboard(trusted, project)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001 - safe dashboard failure
        st.error("Dashboard metrics could not be loaded.")
        return

    for err in data.get("errors", []):
        st.warning(err)

    gap = data.get("gap") or {}
    risk = data.get("risk") or {}

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "ISO controls (baseline)", data.get("iso_total_controls", "Not available")
    )
    c2.metric("Documents", data.get("documents", "Not available"))
    c3.metric("Assessed controls", gap.get("assessed_controls_count", "Not available"))
    c4.metric(
        "Pending review (AI draft)", gap.get("pending_review_count", "Not available")
    )

    c5, c6, c7, c8 = st.columns(4)
    c5.metric(
        "Applicable controls", gap.get("total_applicable_controls", "Not available")
    )
    c6.metric(
        "Approved assessments",
        gap.get(
            "approved_applicable_controls_count",
            gap.get("approved_assessments_count", "Not available"),
        ),
    )
    c7.metric("Open risks", risk.get("open_risks", "Not available"))
    c8.metric(
        "Overdue treatments", risk.get("overdue_treatment_plans", "Not available")
    )

    st.subheader("Compliance and risk summary")
    left, right = st.columns(2)
    with left:
        st.markdown("**Gap analysis (project-scoped)**")
        if gap:
            st.write(
                f"Assessment coverage: {gap.get('assessment_coverage_pct', 'Not available')}%"
            )
            st.write(
                f"Evidence-mapped controls: {gap.get('controls_with_accepted_evidence', gap.get('controls_with_evidence_count', 'Not available'))}"
            )
            st.write(
                f"Compliance rate (approved): {gap.get('compliance_rate_pct', 'Not available')}%"
            )
            dist = gap.get("status_distribution") or {}
            st.caption(
                "Status distribution: "
                + (
                    ", ".join(f"{k}: {v}" for k, v in sorted(dist.items()))
                    if dist
                    else "Not available"
                )
            )
        else:
            st.caption("Not available.")
    with right:
        st.markdown("**Risk register (project-scoped)**")
        if risk:
            st.write(f"Total risks: {risk.get('total_risks', 'Not available')}")
            st.write(f"In progress: {risk.get('in_progress_risks', 'Not available')}")
            st.write(f"Treated: {risk.get('treated_risks', 'Not available')}")
            st.write(f"Accepted: {risk.get('accepted_risks', 'Not available')}")
        else:
            st.caption("Not available.")

    st.subheader("Other status")
    st.write("Evidence verification breakdown: Not available")
    st.write("Recent audit events: Not available")
    st.caption(
        "Metrics are project-scoped and sourced from authorized backend services where available. AI drafts are not counted as approved."
    )


def run_app() -> None:
    st.set_page_config(page_title="AI ISO 27001 Compliance Assistant", layout="wide")
    ok, init_error = _ensure_app_initialized()
    if not ok:
        st.error(init_error or GENERIC_UNAVAILABLE)
        return

    trusted = resolve_trusted_session()
    if trusted is None:
        render_login_screen()
        return

    if trusted.must_change_password or st.session_state.get("show_password_change"):
        render_password_change_screen(trusted, mandatory=trusted.must_change_password)
        if not trusted.must_change_password and st.session_state.get(
            "show_password_change"
        ):
            # allow cancel by clearing flag when user navigates away via rerun button logic above
            pass
        if st.session_state.get("show_password_change") and st.button(
            "Cancel password change"
        ):
            st.session_state["show_password_change"] = False
            st.rerun()
        return

    # Project selection is required context for project-scoped areas.
    st.sidebar.empty()  # avoid stale sidebar fragments before render
    # Render project selector in main area for visibility and trusted validation.
    with st.container():
        project = None
        # Precompute trusted project in sidebar flow: render selector first in sidebar-like section? easier: top area
    # We'll render selector and then sidebar + content.
    # Temporary layout: selector above content.
    top_left, top_right = st.columns([3, 1])
    with top_left:
        project = render_project_selector(trusted)
    with top_right:
        st.write("")
        st.write("")
        if st.button("Refresh access"):
            st.rerun()
        if trusted.context.has_permission(Permission.ADMIN_CONFIG):
            if st.button("Create project"):
                st.session_state["show_create_project"] = True
                st.rerun()

    if st.session_state.get("show_create_project") and trusted.context.has_permission(
        Permission.ADMIN_CONFIG
    ):
        render_create_project_form(trusted)

    selection = render_sidebar(trusted, project)

    # Revalidate after any rerun-triggering action/navigation context.
    trusted = resolve_trusted_session()
    if trusted is None:
        st.warning(GENERIC_SESSION_EXPIRED)
        render_login_screen()
        return
    if trusted.must_change_password:
        render_password_change_screen(trusted, mandatory=True)
        return
    project = get_valid_selected_project(trusted)

    if selection == "Dashboard":
        render_dashboard(trusted, project)
    elif selection == "Compliance Workspace":
        from ui.compliance_workspace import render_compliance_workspace

        render_compliance_workspace(trusted, project)
    elif selection == "Evidence":
        from ui.evidence import render_evidence_page

        render_evidence_page(trusted, project)
    elif selection == "Document Workspace":
        from ui.document_workspace import render_document_workspace

        render_document_workspace(trusted, project)
    elif selection == "Control Monitoring":
        from ui.control_monitoring import render_control_monitoring

        render_control_monitoring(trusted, project)
    elif selection == "Asset Inventory":
        from ui.asset_inventory import render_asset_inventory

        render_asset_inventory(trusted, project)
    elif selection == "Automation Center":
        from ui.automation_center import render_automation_center

        render_automation_center(trusted, project)
    elif selection == "Backup & Restore":
        from ui.backup_restore import render_backup_restore

        render_backup_restore(trusted, project)
    elif selection == "Data Integrity":
        from ui.data_integrity import render_data_integrity

        render_data_integrity(trusted, project)
    elif selection in NAV_PAGE_TARGETS:
        try:
            renderer = resolve_renderer(selection)
        except NavigationTargetError:
            logger.warning("Navigation target unavailable: %s", selection)
            st.error(GENERIC_UNAVAILABLE)
        else:
            renderer(trusted, project)
    elif selection == "Settings":
        render_settings(trusted, project)
    else:
        render_dashboard(trusted, project)

````

## Section 2.3 — `src/iso_assistant/services/project_service.py`

**Type:** Source (untracked)  
**Included:** full contents  
**Reason:** D3 duplicate hardening

````python
"""Project lifecycle service (TASK 7.7.2).

Creates a project and grants the creating administrator an ACTIVE membership so the
project is immediately visible and selectable. The service is caller-transaction
owned: it flushes but never commits.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, MembershipStatus, Permission
from iso_assistant.db.models import Project, ProjectMembership
from iso_assistant.domain_config import (
    DomainValidationError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.security.audit_logger import AuditLogger

_MAX_NAME = 128


class ProjectView(BaseModel):
    """Read model for a created project."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    organization_name: str
    scope_description: str | None
    created_at: datetime


class ProjectService:
    """Project creation with RBAC, validation and audit (TASK 7.7.2)."""

    @staticmethod
    def create_project(
        db: Session,
        user_context: UserContext,
        *,
        name: str,
        organization_name: str,
        scope_description: str | None = None,
    ) -> ProjectView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.ADMIN_CONFIG)

        clean_name = (name or "").strip()
        clean_org = (organization_name or "").strip()
        if not clean_name:
            raise DomainValidationError("Project name is required.")
        if not clean_org:
            raise DomainValidationError("Organization name is required.")
        if len(clean_name) > _MAX_NAME:
            raise DomainValidationError(
                f"Project name must be {_MAX_NAME} characters or fewer."
            )
        if len(clean_org) > _MAX_NAME:
            raise DomainValidationError(
                f"Organization name must be {_MAX_NAME} characters or fewer."
            )
        scope = (scope_description or "").strip() or None

        duplicate = (
            db.query(Project)
            .filter(
                Project.name == clean_name,
                Project.organization_name == clean_org,
            )
            .first()
        )
        if duplicate is not None:
            raise DomainValidationError(
                "A project with this name and organization already exists."
            )

        project = Project(
            name=clean_name,
            organization_name=clean_org,
            scope_description=scope,
        )
        db.add(project)
        db.flush()

        db.add(
            ProjectMembership(
                user_id=trusted.user_id,
                project_id=project.id,
                status=MembershipStatus.ACTIVE.value,
                added_by=trusted.user_id,
            )
        )
        AuditLogger.log_action(
            db,
            project.id,
            AuditAction.PROJECT_CREATED,
            "Project",
            project.id,
            trusted.user_id,
            new_state={
                "name": clean_name,
                "organization_name": clean_org,
            },
        )
        db.flush()

        return ProjectView(
            id=project.id,
            name=project.name,
            organization_name=project.organization_name,
            scope_description=project.scope_description,
            created_at=project.created_at or datetime.now(UTC),
        )
````

## Section 2.4 — `tests/unit/ui/test_navigation_targets.py`

**Type:** Test (untracked)  
**Included:** full contents  
**Reason:** D1/D2/D4 coverage

````python
"""Navigation mapping and project-context key tests (TASK 7.7.2 Part B).

Streamlit-free: imports ``ui.navigation`` only, so it runs without a Streamlit runtime.
"""

from __future__ import annotations

import pytest

from ui.navigation import (
    NAV_PAGE_TARGETS,
    PROJECT_SCOPED_STATE_KEYS,
    NavigationTargetError,
    resolve_renderer,
)


def test_four_entries_map_to_existing_pages():
    assert set(NAV_PAGE_TARGETS) == {
        "ISO Controls",
        "Gap Analysis",
        "Risk Register",
        "Reports",
    }
    expected = {
        "ISO Controls": ("ui.control_monitoring", "render_control_monitoring"),
        "Gap Analysis": ("ui.document_workspace", "render_document_workspace"),
        "Risk Register": ("ui.risk_register", "render_risk_register"),
        "Reports": ("ui.assessment_reports", "render_assessment_reports"),
    }
    assert NAV_PAGE_TARGETS == expected


def test_no_placeholder_targets_remain():
    assert all("Placeholder" not in label for label in NAV_PAGE_TARGETS)
    assert all("placeholder" not in func for _m, func in NAV_PAGE_TARGETS.values())


def test_project_scoped_keys_cover_stale_selections():
    for key in (
        "workspace_document_id",
        "evidence_selected_id",
        "assessment_selected_report_id",
        "risk_selected_id",
        "findings_selected_id",
        "automation_selected_run_id",
    ):
        assert key in PROJECT_SCOPED_STATE_KEYS


def test_project_scoped_keys_preserve_auth_and_nav():
    for key in (
        "auth_session_token",
        "selected_project_id",
        "show_password_change",
        "nav_selection",
        "nav_requested",
    ):
        assert key not in PROJECT_SCOPED_STATE_KEYS


def test_project_scoped_keys_include_record_widgets_and_create_toggle():
    for key in (
        "risk_open",
        "ar_open",
        "fr_open",
        "ws_open_risk",
        "view_run",
        "evidence_detail_select",
        "open_review_task",
        "show_create_project",
    ):
        assert key in PROJECT_SCOPED_STATE_KEYS


def test_resolve_renderer_unknown_label_raises():
    with pytest.raises(NavigationTargetError):
        resolve_renderer("Does Not Exist")


def test_resolve_renderer_missing_module_raises_nav_error():
    targets = {"Broken": ("ui.nonexistent_module_xyz", "render_nope")}
    with pytest.raises(NavigationTargetError):
        resolve_renderer("Broken", targets)
````

## Section 2.5 — `tests/unit/services/test_project_service.py`

**Type:** Test (untracked)  
**Included:** full contents  
**Reason:** D3 + Part A regression

````python
"""ProjectService tests (TASK 7.7.2).

Covers creation, RBAC, validation, duplicate handling, membership grant, audit and
the caller-owned transaction contract (no commit).
"""

from __future__ import annotations

import pytest

from iso_assistant.constants import AuditAction, MembershipStatus, UserRole
from iso_assistant.db.models import AuditLog, Project, ProjectMembership
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.project_service import ProjectService
from tests.conftest import make_user_context


def _ctx(db, project_id, user_id="u-admin", role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def test_create_project_grants_membership_and_audits(in_memory_db, sample_project):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    view = ProjectService.create_project(
        db, admin, name="Acme", organization_name="Acme Inc", scope_description="Scope"
    )
    assert view.name == "Acme"
    membership = (
        db.query(ProjectMembership)
        .filter(
            ProjectMembership.project_id == view.id,
            ProjectMembership.user_id == "u-admin",
        )
        .one()
    )
    assert membership.status == MembershipStatus.ACTIVE.value
    actions = {
        row.action
        for row in db.query(AuditLog)
        .filter(AuditLog.entity_id == view.id)
        .all()
    }
    assert AuditAction.PROJECT_CREATED.value in actions
    assert db.query(Project).filter(Project.id == view.id).one().name == "Acme"


def test_create_project_requires_admin(in_memory_db, sample_project):
    db = in_memory_db
    analyst = _ctx(db, sample_project.id, user_id="u-analyst", role=UserRole.ANALYST)
    with pytest.raises(UnauthorizedActionError):
        ProjectService.create_project(
            db, analyst, name="X", organization_name="Y"
        )


@pytest.mark.parametrize(
    "name,org",
    [
        ("", "Org"),
        ("Name", ""),
        ("   ", "Org"),
        ("N" * 129, "Org"),
        ("Name", "O" * 129),
    ],
)
def test_create_project_validation(in_memory_db, sample_project, name, org):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    with pytest.raises(DomainValidationError):
        ProjectService.create_project(db, admin, name=name, organization_name=org)


def test_create_project_rejects_duplicate(in_memory_db, sample_project):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    ProjectService.create_project(db, admin, name="Dup", organization_name="Org")
    with pytest.raises(DomainValidationError):
        ProjectService.create_project(db, admin, name="Dup", organization_name="Org")


def test_create_project_rejects_when_duplicates_already_exist(in_memory_db, sample_project):
    """A pre-existing duplicate must yield a safe validation error, not a crash."""
    db = in_memory_db
    admin = _ctx(db, sample_project.id)
    db.add(Project(name="Dup", organization_name="Org"))
    db.add(Project(name="Dup", organization_name="Org"))
    db.flush()
    with pytest.raises(DomainValidationError):
        ProjectService.create_project(db, admin, name="Dup", organization_name="Org")


def test_create_project_does_not_commit(in_memory_db, sample_project, monkeypatch):
    db = in_memory_db
    admin = _ctx(db, sample_project.id)

    def _boom(*_a, **_k):
        raise AssertionError("ProjectService must not commit")

    monkeypatch.setattr(db, "commit", _boom)
    view = ProjectService.create_project(db, admin, name="NoCommit", organization_name="Org")
    assert db.query(Project).filter(Project.id == view.id).one().id == view.id
````

## Section 2.6 — `docs/reports/TASK_7_7_4_COMPLETION_REPORT.md`

**Type:** Report  
**Included:** full contents  
**Reason:** Main completion report

````markdown
# TASK 7.7.4 â€” Completion Report (Navigation & Project Isolation Remediation)

**Milestone:** 7.7 â€” Product Acceptance & Quality
**Depends on:** TASK 7.7.2, TASK 7.7.3
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Status:** D1â€“D4 remediated; tests added.
**Scope note:** The task text was truncated after Area A.8. The objective (D1â€“D4) was
fully specified, so all four findings were remediated; any later areas were not provided.

---

## 1. Remediation summary

| ID | Finding | Change | File |
|---|---|---|---|
| D1 | Dynamic import not fail-safe | Added `resolve_renderer()` + `NavigationTargetError`; `run_app` catches and shows `GENERIC_UNAVAILABLE`, logs a warning | `ui/navigation.py`, `ui/auth.py` |
| D2 | Stale widget record-id keys not cleared | Added record-selection widget keys to `PROJECT_SCOPED_STATE_KEYS` | `ui/navigation.py` |
| D3 | Duplicate check `.one_or_none()` crash | Changed to `.first()` â†’ safe `DomainValidationError` | `src/iso_assistant/services/project_service.py` |
| D4 | `show_create_project` not cleared on switch | Added to `PROJECT_SCOPED_STATE_KEYS` | `ui/navigation.py` |

No architecture change; `NAV_PAGE_TARGETS` remains the authoritative mapping; no business
logic duplicated; RBAC/isolation unchanged.

## 2. Files created / modified

Modified:
- `ui/navigation.py` â€” `NavigationTargetError`, `resolve_renderer`, expanded
  `PROJECT_SCOPED_STATE_KEYS`.
- `ui/auth.py` â€” import resolver/logger; safe dispatch in `run_app`.
- `src/iso_assistant/services/project_service.py` â€” `.first()` duplicate check.
- `tests/unit/ui/test_navigation_targets.py` â€” resolver + key tests.
- `tests/unit/services/test_project_service.py` â€” pre-existing-duplicate test.

Created: none (all files pre-existed from 7.7.2/7.7.3).
Deleted: none.

## 3. BEFORE/AFTER

### D1 â€” `ui/auth.py` `run_app`
BEFORE:
```python
elif selection in NAV_PAGE_TARGETS:
    module_name, func_name = NAV_PAGE_TARGETS[selection]
    module = __import__(module_name, fromlist=[func_name])
    getattr(module, func_name)(trusted, project)
```
AFTER:
```python
elif selection in NAV_PAGE_TARGETS:
    try:
        renderer = resolve_renderer(selection)
    except NavigationTargetError:
        logger.warning("Navigation target unavailable: %s", selection)
        st.error(GENERIC_UNAVAILABLE)
    else:
        renderer(trusted, project)
```

### D1 â€” `ui/navigation.py` (new)
```python
class NavigationTargetError(Exception): ...
def resolve_renderer(label, targets=None):
    ...
    try:
        module = __import__(module_name, fromlist=[func_name])
        return getattr(module, func_name)
    except (ImportError, AttributeError) as exc:
        raise NavigationTargetError(...) from exc
```

### D2/D4 â€” `ui/navigation.py` `PROJECT_SCOPED_STATE_KEYS`
Added: `risk_open, risk_action_select, risk_option, selected_action, ar_open,
ar_documents, fr_open, fr_document, ws_open_finding, ws_open_report, ws_open_risk,
ws_open_run, view_run, evidence_detail_select, open_review_task, show_create_project`.

### D3 â€” `project_service.py`
BEFORE: `.one_or_none()` AFTER: `.first()`.

## 4. Tests

- `tests/unit/ui/test_navigation_targets.py`: unknown label â†’ `NavigationTargetError`;
  missing module â†’ `NavigationTargetError`; new keys present; auth/nav keys preserved.
- `tests/unit/services/test_project_service.py`: pre-existing duplicate rows â†’
  `DomainValidationError` (no `MultipleResultsFound`).
- D1/D2/D4 UI integration remains covered by AppTest (skipped, streamlit absent).

## 5. Commands and results

- `python -m py_compile ...` â†’ compile OK
- `python -m pytest tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py tests/integration/compliance_workspace -q`
  â†’ **30 passed, 1 skipped** (UI acceptance skipped: streamlit absent)
- `python -m pytest tests/unit/test_security_regression.py tests/unit/test_authentication.py -q`
  â†’ **92 passed** (no RBAC/auth regression)
- `git diff --check` (tracked) â†’ clean.

## 6. Environment limitations

`streamlit` MISSING â†’ UI AppTests skipped (not reported as passed). `ruff` MISSING â†’
lint NOT VERIFIED. No dependencies installed.

## 7. Git state

- `git status --short` (task files):
  - ` M ui/auth.py` (cumulative; this task added safe dispatch)
  - `?? ui/navigation.py`
  - `?? src/iso_assistant/services/project_service.py`
  - `?? tests/unit/ui/test_navigation_targets.py`
  - `?? tests/unit/services/test_project_service.py`
- `git diff --check`: clean. Untracked whitespace scan: clean.
- No commit or push performed. Pre-existing working-tree changes preserved.

## 8. Known limitations

- UI-level safe-dispatch behavior verified only via unit resolver tests here; full AppTest
  blocked by missing Streamlit.
- Widget keys are cleared by name; if new record-id widgets are added later they must be
  added to `PROJECT_SCOPED_STATE_KEYS` (documented in code).
- Task text truncated after Area A.8; later areas (if any) not addressed.
````

## Section 2.7 — `docs/reports/TASK_7_7_3_AUDIT_REPORT.md`

**Type:** Report  
**Included:** full contents  
**Reason:** Findings D1-D4

````markdown
# TASK 7.7.3 â€” Deep Technical Audit & Verification of Navigation and Project Isolation

**Milestone:** 7.7 â€” Product Acceptance & Quality
**Type:** Independent technical / security audit (AUDIT ONLY â€” no production change)
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Scope note:** The task text was truncated after Area D.8. Areas Aâ€“D are audited below;
any later areas were not provided and are not covered.

---

## 1. Executive summary

TASK 7.7.2 navigation and project isolation are **functionally correct and
service-authoritative**. All four sidebar entries dispatch to the real pages, project
selection is revalidated on every execution, and RBAC/isolation are enforced at the
service layer (118 targeted tests pass). Project creation is transactionally consistent
and audited.

Four low/medium findings were identified (no critical defect):

- **D1 (LOW)** â€” dynamic page import is not fail-safe (unhandled exception if a module/
  renderer is missing). `ui/auth.py:861`.
- **D2 (LOWâ€“MEDIUM)** â€” `PROJECT_SCOPED_STATE_KEYS` omits several transient widget keys
  that hold record ids; stale widget state survives a project switch. Actual data leak is
  prevented by service-layer scoping. `ui/navigation.py`.
- **D3 (LOW)** â€” duplicate-project check uses `.one_or_none()`; pre-existing duplicate
  rows would raise `MultipleResultsFound`. `project_service.py:76`.
- **D4 (LOW)** â€” `show_create_project` is not cleared on project switch (UX only).

No production code was modified. No commit/push.

---

## 2. Area A â€” Navigation architecture

### 2.1 Coverage matrix

| Sidebar entry | Target (module:function) | Authoritative page | Verified |
|---|---|---|---|
| ISO Controls | `ui.control_monitoring:render_control_monitoring` | Control implementation monitoring | yes (`ui/navigation.py`) |
| Gap Analysis | `ui.document_workspace:render_document_workspace` | Scope/criterion-set + snapshots | yes |
| Risk Register | `ui.risk_register:render_risk_register` | Risk register | yes |
| Reports | `ui.assessment_reports:render_assessment_reports` | Assessment reports | yes |

- No placeholder navigation remains: the four `render_placeholder(...)` branches were
  removed; `NAV_PAGE_TARGETS` has no â€œPlaceholderâ€ labels (unit test
  `test_navigation_targets.py::test_no_placeholder_targets_remain` passes).
- Dispatch (`ui/auth.py:859-862`) resolves the module and calls the renderer with the
  **validated** `trusted` (re-resolved at `:815`) and `project`
  (`get_valid_selected_project(trusted)` at `:823`).
- `nav_requested`/`nav_selection` (`ui/auth.py:609-612`) only choose a label; every page
  re-checks RBAC, so manipulating them cannot bypass authorization.

### 2.2 Finding D1 â€” dynamic import not fail-safe

- **Location:** `ui/auth.py:861` `module = __import__(module_name, fromlist=[func_name])`
  and `:862` `getattr(module, func_name)`.
- **Repro:** rename/remove a target module or renderer â†’ Streamlit shows an unhandled
  `ImportError`/`AttributeError` traceback instead of a safe message.
- **Impact:** functional (poor UX), not security. Modules currently exist, so not
  triggered.
- **Severity:** LOW.
- **Remediation (separate task):** wrap in `try/except (ImportError, AttributeError)` and
  render `GENERIC_UNAVAILABLE`; do not change behavior otherwise.

---

## 3. Area B â€” Project isolation

### 3.1 Verification

- `selected_project_id` is validated on every render: `resolve_trusted_session()`
  (`ui/auth.py:193`) + `get_valid_selected_project()` (`:823`) which rejects any id not
  in `list_accessible_projects` and resets to an allowed project.
- Inaccessible/injected ids are reset (existing AppTest
  `test_task_05_6a_streamlit_shell.py::...project_isolation` lines 210-214 â€” **skipped
  here: streamlit absent**).
- On project change, `_clear_document_context()` (`ui/auth.py:335-344`) clears
  `PROJECT_SCOPED_STATE_KEYS`.
- Service reads are project-scoped (`require_project_access`, `_get_scoped`), so even a
  stale id cannot return another project's data.

### 3.2 Session-key comparison

All `st.session_state` string keys found in `ui/*.py`:
`assessment_selected_export_id, assessment_selected_report_id, assessment_view,
assessment_view_requested, asset_codes, automation_selected_run_id, automation_view,
data_integrity_plan, data_integrity_recon_plan, evidence_selected_id,
findings_selected_id, findings_view, nav_requested, nav_selection,
restore_activation_result, restore_stage_result, risk_selected_id, risk_view_requested,
show_create_project, show_password_change, ui_init_error, workspace_document_id`.

- **Correctly classified (project data):** all `*_selected_id`, `*_view*`,
  `workspace_document_id`, `evidence_selected_id`, `asset_codes`, `data_integrity_*`,
  `restore_*` â†’ present in `PROJECT_SCOPED_STATE_KEYS`.
- **Correctly preserved:** `nav_requested`, `nav_selection`, `show_password_change`,
  `ui_init_error` (not project data).
- **Missing (Finding D2):** transient **widget** keys that hold record ids are not in
  `PROJECT_SCOPED_STATE_KEYS`, e.g. `risk_open`, `risk_action_select`, `selected_action`,
  `ar_open`, `ar_documents`, `fr_open`, `fr_document`, `ws_open_finding`,
  `ws_open_report`, `ws_open_risk`, `ws_open_run`, `view_run`,
  `evidence_detail_select`, `open_review_task`, `risk_option`.
- **Redundant:** none identified.
- **Finding D4:** `show_create_project` is not cleared on project switch (UX only).

### 3.3 Finding D2 â€” incomplete stale-widget clearing

- **Location:** `ui/navigation.py` `PROJECT_SCOPED_STATE_KEYS` (missing widget keys above).
- **Repro:** open a risk (`risk_open=<id>`) in project A, switch to project B â†’ widget
  state persists; the page may attempt to open the stale id.
- **Impact:** stale UI state / possible error; **no cross-project data leak** because
  services are project-scoped and reject foreign ids.
- **Severity:** LOWâ€“MEDIUM.
- **Remediation (separate task):** add record-selection widget keys to
  `PROJECT_SCOPED_STATE_KEYS`, or namespace widget keys per project id.

---

## 4. Area C â€” RBAC and security

Service boundaries use `require_trusted_context` + `require_permission` +
`require_project_access`; UI visibility is never the authorization boundary.

| # | Negative scenario | Evidence | Executed here |
|---|---|---|---|
| 1 | No project access opens a project | `get_valid_selected_project` resets; `require_project_access` | service tests pass; AppTest skipped (streamlit) |
| 2 | Manual `selected_project_id` | `get_valid_selected_project` resets invalid id | AppTest skipped (streamlit) |
| 3 | Another project's risk | `test_risk_assessment_service.py::test_rbac_and_project_isolation` | **passed** |
| 4 | Unauthorized project creation | `test_project_service.py::test_create_project_requires_admin` | **passed** |
| 5 | Unauthorized risk modification | `test_risk_assessment_service.py` (rbac) | **passed** |
| 6 | Unauthorized risk acceptance | `test_risk_assessment_service.py` (rbac) | **passed** |
| 7 | Expired/invalid session dispatch | `test_authentication.py` (revoked/expired) | **passed** |
| 8 | Direct service call w/o trusted context | `test_security_regression.py` | **passed** |

No permission was weakened by 7.7.2.

---

## 5. Area D â€” Project creation

- **Permission:** `create_project` requires `require_trusted_context` +
  `Permission.ADMIN_CONFIG` (`project_service.py:51-52`). Verified by
  `test_create_project_requires_admin` (passed).
- **Validation:** name/org required, â‰¤128 chars, trimmed (`:56-66`). 5 cases pass.
- **Duplicate handling:** rejected via `DomainValidationError` (`:74-80`). Passes.
- **Transactional consistency:** project + ACTIVE membership + audit all in one session;
  service uses `flush()` only, no `commit()` (`:89,111`). UI owns commit/rollback.
  Verified by `test_create_project_does_not_commit` (passed).
- **Audit:** `PROJECT_CREATED` logged with `project.id` (`:99-108`); test passes.
- **Failure during membership/audit:** exception propagates; UI rolls back â†’ no partial
  project (no commit in service).
- **Finding D3:** duplicate check `.one_or_none()` (`:76`) raises `MultipleResultsFound`
  if duplicate rows already exist (no DB unique constraint on name+org). Severity LOW;
  remediation: `.first()` or a unique constraint (schema change â†’ separate task).

---

## 6. Test execution

Command:
`python -m pytest tests/unit/services/test_project_service.py tests/unit/ui/test_navigation_targets.py tests/integration/compliance_workspace/test_journey_project_isolation.py tests/unit/test_security_regression.py tests/unit/test_authentication.py tests/unit/test_passage_evidence_service.py -q`

Result: **118 passed** in 17.75s.

Not executed (environment):
- `tests/integration/test_ui_rbac.py` â€” collection error: `ModuleNotFoundError:
  streamlit` (**BLOCKED BY ENVIRONMENT**, not reported as passed).
- UI AppTests (`test_create_project_ui.py`, `test_navigation_ui.py`) â€” skipped
  (streamlit absent).

---

## 7. Environment limitations

`streamlit` MISSING â†’ all AppTest/UI-RBAC runtime checks blocked. `ruff` MISSING â†’ lint
NOT VERIFIED. No dependencies installed.

---

## 8. Git state (unchanged by this audit)

No files created or modified by this audit except this report. `git diff --check`
clean for tracked changes; no commit/push.

---

## 9. Findings summary

| ID | Area | Severity | Location | Issue |
|---|---|---|---|---|
| D1 | A | LOW | `ui/auth.py:861-862` | dynamic import not fail-safe |
| D2 | B | LOWâ€“MEDIUM | `ui/navigation.py` | widget record-id keys not cleared on project switch (no data leak) |
| D3 | D | LOW | `project_service.py:76` | `.one_or_none()` on duplicates |
| D4 | B | LOW | `ui/auth.py` | `show_create_project` not cleared on switch |

No critical or high-severity defect found. No production change made.
````

## Section 2.8 — `docs/reports/TASK_7_7_2_COMPLETION_REPORT.md`

**Type:** Report  
**Included:** full contents  
**Reason:** Navigation baseline

````markdown
# TASK 7.7.2 â€” Completion Report (Part A + Part B)

**Milestone:** 7.7 â€” Product Acceptance & Quality
**Task:** Navigation & Entry-Point Acceptance
**Branch:** `feature/document-ingestion`
**Date:** 2026-11-30
**Status:** Part A complete; Part B complete.

---

## 1. Final status

| Part | Status | Notes |
|---|---|---|
| A â€” Create project | IMPLEMENTED | `ProjectService.create_project` + UI form (unchanged from Part A) |
| B â€” Sidebar navigation | IMPLEMENTED | Four placeholders replaced with real pages; project-context clearing expanded |

No production business logic was duplicated; navigation only dispatches to existing
page renderers. Part A was preserved (no rewrite).

## 2. Files created / modified / deleted

Created:
- `src/iso_assistant/services/project_service.py` (Part A)
- `ui/navigation.py` (Part B â€” Streamlit-free nav map + project-scoped keys)
- `tests/unit/services/test_project_service.py` (Part A)
- `tests/unit/ui/test_navigation_targets.py` (Part B)
- `tests/integration/ui/test_create_project_ui.py` (Part A, AppTest)
- `tests/integration/ui/test_navigation_ui.py` (Part B, AppTest)

Modified:
- `src/iso_assistant/constants.py` â€” added `AuditAction.PROJECT_CREATED` (Part A)
- `ui/auth.py` â€” create-project form/button (Part A); sidebar labels + dispatch via
  `NAV_PAGE_TARGETS`, `_clear_document_context` uses `PROJECT_SCOPED_STATE_KEYS` (Part B)

Deleted: none.

## 3. Navigation mapping (menu entry â†’ actual page/entry point)

| Menu entry | Module | Function | Authoritative page |
|---|---|---|---|
| ISO Controls | `ui.control_monitoring` | `render_control_monitoring` | Control implementation monitoring (ISO controls) |
| Gap Analysis | `ui.document_workspace` | `render_document_workspace` | Scope/criterion-set + assessment snapshots |
| Risk Register | `ui.risk_register` | `render_risk_register` | Risk register (create/treat/review) |
| Reports | `ui.assessment_reports` | `render_assessment_reports` | Assessment reports list/detail/export |

Dispatch in `ui/auth.py` `run_app`:
```python
elif selection in NAV_PAGE_TARGETS:
    module_name, func_name = NAV_PAGE_TARGETS[selection]
    module = __import__(module_name, fromlist=[func_name])
    getattr(module, func_name)(trusted, project)
```
The four `render_placeholder(...)` branches were removed. `NAV_PAGE_TARGETS` lives in
`ui/navigation.py` (no Streamlit import) so it is unit-testable.

## 4. Project-context preservation & stale-state handling

- `selected_project_id` is set by `render_project_selector` / `get_valid_selected_project`
  and revalidated every render (`resolve_trusted_session` + `get_valid_selected_project`).
- On project change (or invalid id), `_clear_document_context()` now clears
  `PROJECT_SCOPED_STATE_KEYS`:
  `workspace_document_id`, `evidence_selected_id`, `assessment_selected_report_id`,
  `assessment_selected_export_id`, `assessment_view`, `assessment_view_requested`,
  `risk_selected_id`, `risk_view_requested`, `findings_selected_id`, `findings_view`,
  `automation_selected_run_id`, `automation_view`, `asset_codes`,
  `data_integrity_plan`, `data_integrity_recon_plan`, `restore_stage_result`,
  `restore_activation_result`.
- Preserved (never cleared): `auth_session_token`, `selected_project_id`,
  `show_password_change`, `nav_selection`, `nav_requested`.
- Each page loads data for the currently selected project and revalidates access; the
  UI never trusts an old session value.

## 5. RBAC & project isolation

- Navigation does not alter permissions. Pages call service methods that enforce
  `require_trusted_context` + `require_permission` + `require_project_access`.
- `ISO Controls`/`Gap Analysis`/`Reports` require `VIEW_PROJECT`; Risk actions require
  `CREATE_RISK`/`UPDATE_RISK`/`ACCEPT_RISK` at the service layer.
- `get_valid_selected_project` rejects an injected/inaccessible `selected_project_id`
  and resets to an allowed project (existing test
  `test_task_05_6a_streamlit_shell.py::test_bootstrap_login_mandatory_password_change_logout_and_project_isolation`).
- No permission was weakened.

## 6. Part A regression results

`tests/unit/services/test_project_service.py` â€” all pass (create+membership+audit,
`ADMIN_CONFIG` denial, 5 validation cases, duplicate rejection, no-commit contract,
auto-select + context clear covered by UI AppTest when Streamlit present).

## 7. Commands and results

- `python -m py_compile ...` â†’ compile OK
- `python -m pytest tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py tests/integration/ui tests/integration/compliance_workspace -q`
  â†’ **26 passed, 4 skipped**
  - skipped: 2 UI AppTests (`test_create_project_from_ui`, `test_sidebar_navigation_opens_real_pages`)
    and 2 streamlit-dependent compliance-workspace UI tests â€” all **BLOCKED BY ENVIRONMENT**
    (`streamlit` absent).
- `git diff --check` (tracked) â†’ clean (only CRLF warnings).
- Untracked whitespace scan (new files) â†’ 0 files with trailing whitespace.

## 8. Environment limitations

- `streamlit` MISSING â†’ UI AppTests skipped (not reported as passed).
- `ruff` MISSING â†’ lint NOT VERIFIED.
- No dependencies installed.

## 9. BEFORE/AFTER fragments

### 9.1 Sidebar labels (`ui/auth.py`, `render_sidebar`)
BEFORE:
```python
"ISO Controls (Placeholder)",
"Gap Analysis (Placeholder)",
"Risk Register (Placeholder)",
"Reports (Placeholder)",
```
AFTER:
```python
"ISO Controls",
"Gap Analysis",
"Risk Register",
"Reports",
```

### 9.2 Dispatch (`ui/auth.py`, `run_app`)
BEFORE: four `elif selection == "... (Placeholder)": render_placeholder(...)` branches.
AFTER:
```python
elif selection in NAV_PAGE_TARGETS:
    module_name, func_name = NAV_PAGE_TARGETS[selection]
    module = __import__(module_name, fromlist=[func_name])
    getattr(module, func_name)(trusted, project)
```

### 9.3 Context clearing (`ui/auth.py`, `_clear_document_context`)
BEFORE: `for key in ("workspace_document_id", "evidence_selected_id"):`
AFTER: `for key in PROJECT_SCOPED_STATE_KEYS:` (full list in Â§4).

### 9.4 New nav map (`ui/navigation.py`)
`NAV_PAGE_TARGETS` and `PROJECT_SCOPED_STATE_KEYS` (see Â§3â€“Â§4).

## 10. Git state

- `git status --short` (scoped to this task):
  - ` M src/iso_assistant/constants.py` (cumulative; this task added one enum member)
  - ` M ui/auth.py` (cumulative; this task added nav + context clearing)
  - `?? ui/navigation.py`
  - `?? src/iso_assistant/services/project_service.py`
  - `?? tests/unit/ui/`, `?? tests/integration/ui/`,
    `?? tests/unit/services/test_project_service.py`
  - `?? docs/reports/`
  - (Other ` M`/`??` entries such as `ui/app.py`, `ui/evidence.py`, `ui/automation_center.py`
    are pre-existing from earlier tasks, not this task.)
- `git diff --stat` (tracked, cumulative): `constants.py` +177, `ui/auth.py` +308/-59
  (includes prior 7.6.x/7.7.1 work).
- `git diff --check`: clean.
- Untracked whitespace scan: clean.
- No commit or push performed.

## 11. Known limitations

- UI AppTests not executed here (Streamlit absent) â€” BLOCKED BY ENVIRONMENT.
- `render_placeholder` remains defined but unused (harmless; no callers).
- Gap Analysis reuses the Document Workspace page (scope/assessment); no separate gap
  page exists by design.
- Full regression not run; scope limited to navigation, project-context and Part A
  tests plus journey acceptance.
````

## Section 2.9 — `docs/reports/TASK_7_7_4/TEST_RESULTS/test_run.md`

**Type:** Report  
**Included:** full contents  
**Reason:** Test commands/results

````markdown
# TASK 7.7.4 â€” Test Results

Environment: Windows, Python 3.14, `PYTHONPATH=src` (via pyproject). `streamlit` and
`ruff` are NOT installed.

## Command 1 â€” remediation tests
```
python -m py_compile ui/navigation.py ui/auth.py src/iso_assistant/services/project_service.py tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py
-> compile OK

python -m pytest tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py tests/integration/compliance_workspace -q
-> 30 passed, 1 skipped in 4.43s
```
Skipped: `tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py::test_workspace_renders_empty_state_without_error`
(BLOCKED BY ENVIRONMENT â€” streamlit absent).

## Command 2 â€” RBAC/auth regression
```
python -m pytest tests/unit/test_security_regression.py tests/unit/test_authentication.py -q
-> 92 passed in 15.49s
```

## Coverage mapping
| Finding | Test |
|---|---|
| D1 safe resolver | `test_navigation_targets.py::test_resolve_renderer_unknown_label_raises`, `::test_resolve_renderer_missing_module_raises_nav_error` |
| D2 stale widget keys | `test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle` |
| D3 duplicate rows | `test_project_service.py::test_create_project_rejects_when_duplicates_already_exist` |
| D4 create toggle cleared | `test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle` |
| Part A regression | `test_project_service.py` (all), `test_navigation_targets.py` (mapping) |

## Not executed
- UI AppTests (`test_create_project_ui.py`, `test_navigation_ui.py`) â€” streamlit absent.
- `tests/integration/test_ui_rbac.py` â€” collection error (imports streamlit).
- Full repo regression â€” out of scope; only navigation/RBAC/creation subset run.

No skipped test is reported as passed.
````

## Section 2.10 — `docs/reports/TASK_7_7_4/APPENDICES/git_verification.md`

**Type:** Report  
**Included:** full contents  
**Reason:** Git verification

````markdown
# TASK 7.7.4 â€” Git Verification

Branch: `feature/document-ingestion`

## git status --short (task files)
```
 M ui/auth.py
?? src/iso_assistant/services/project_service.py
?? tests/unit/services/test_project_service.py
?? tests/unit/ui/test_navigation_targets.py
?? ui/navigation.py
```
`ui/auth.py` is tracked and modified (cumulative, includes prior 7.6.x/7.7.2 work; this
task added safe dispatch + logging). The other four are untracked new files from
7.7.2/7.7.4.

## git diff --stat (tracked)
```
ui/auth.py | 320 +++++++++++++++++++++++++++++++++++++++++++++++++++----------
1 file changed, 268 insertions(+), 52 deletions(-)
```
(Cumulative for ui/auth.py, not only this task.)

## git diff --check
Clean (no whitespace errors; only CRLF/LF warnings).

## Untracked whitespace scan
0 untracked task files with trailing whitespace.

## Commit/push
None performed.

## Preservation
All pre-existing working-tree changes were preserved; no reset/clean/stash/checkout.
````

## Section 2.11 — `docs/reports/TASK_7_7_4/APPENDICES/session_state_inventory.md`

**Type:** Report  
**Included:** full contents  
**Reason:** Session-key inventory

````markdown
# TASK 7.7.4 â€” Session-State Inventory & Classification

Source: `Select-String` over `ui/*.py` for `st.session_state[...]` / `.pop(...)`.

## Project-scoped keys (cleared on project change via PROJECT_SCOPED_STATE_KEYS)
workspace_document_id, evidence_selected_id, assessment_selected_report_id,
assessment_selected_export_id, assessment_view, assessment_view_requested,
risk_selected_id, risk_view_requested, findings_selected_id, findings_view,
automation_selected_run_id, automation_view, asset_codes, data_integrity_plan,
data_integrity_recon_plan, restore_stage_result, restore_activation_result,
risk_open, risk_action_select, risk_option, selected_action, ar_open, ar_documents,
fr_open, fr_document, ws_open_finding, ws_open_report, ws_open_risk, ws_open_run,
view_run, evidence_detail_select, open_review_task, show_create_project.

## Preserved (auth / navigation / preferences â€” NOT cleared)
auth_session_token, selected_project_id, show_password_change, nav_selection,
nav_requested, ui_init_error.

## Notes
- D2 (7.7.3) closed: record-id widget keys (risk_open, ar_open, fr_open, ws_open_*,
  view_run, evidence_detail_select, open_review_task, etc.) added.
- D4 (7.7.3) closed: show_create_project added.
- Remaining widget keys are transient form inputs (e.g. risk_title, acc_comment) that do
  not reference a persisted record id; they are not project-data caches.
- Service layer remains authoritative for project scoping; UI clearing is defense-in-depth.
````


