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
from ui.context import clear_document_context, transition_project
from ui.navigation import (
    NAV_PAGE_TARGETS,
    NavigationTargetError,
    resolve_renderer,
)
from ui.runtime import ErrorSeverity, execute_page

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


def _report_render_error(name: str, severity: ErrorSeverity, message: str) -> None:
    """User-facing sink for the page/component error boundary (A1/A2)."""

    logger.error("UI render failure in %s (severity=%s)", name, severity.value)
    st.error(message)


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
    """Drop document-scoped UI context that belongs to the previous document.

    Delegates to :mod:`ui.context`, which owns the key inventory. Authentication
    and unrelated preferences are preserved.
    """

    clear_document_context(st.session_state)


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
    # Project changed (or was invalid): drop the previous project's document
    # context so a stale document is never reused with the new project.
    transition_project(st.session_state, previous, selected)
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
    transition_project(st.session_state, previous, new_id)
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
            execute_page(
                selection,
                lambda: renderer(trusted, project),
                report=_report_render_error,
                stop=st.stop,
            )
    elif selection == "Settings":
        render_settings(trusted, project)
    else:
        render_dashboard(trusted, project)
