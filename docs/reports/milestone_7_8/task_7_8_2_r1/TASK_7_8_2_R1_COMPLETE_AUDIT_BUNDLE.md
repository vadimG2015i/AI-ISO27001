# TASK 7.8.2-R1 - Complete Audit Bundle

Byte-identical embedding of all R1 source, test and raw log artifacts.
Each section records the repository path, appendix path and SHA-256.

## [SOURCE] ui\runtime.py

Appendix: `appendices\A1_ui_runtime.py`  
SHA-256: `B13804851C3174F306B2883824FE801CBB661C3115A99958CB330DE5BA694CAF`

```
"""UI runtime error boundaries (TASK 7.8.2 Work Package A).

The pure helpers in this module are deliberately free of Streamlit imports so the
classification and message-safety rules can be unit-tested without a UI runtime.
The thin ``execute_*`` wrappers accept injected ``report``/``stop`` callables and
only log; ``ui/auth.py`` supplies the Streamlit-specific reporter.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from enum import Enum
from typing import TypeVar

from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from iso_assistant.domain_config import (
    DomainValidationError,
    UnauthorizedActionError,
)
from ui.navigation import NavigationTargetError

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ErrorSeverity(str, Enum):
    """Recovery boundary for an exception raised during rendering."""

    COMPONENT = "component"
    PAGE = "page"
    CRITICAL = "critical"


# Failures that must never be presented as a recoverable component error: they
# indicate a data-integrity or persistence problem that the caller must roll back
# and that must not be silently swallowed.
_CRITICAL_TYPES: tuple[type[BaseException], ...] = (
    IntegrityError,
    OperationalError,
    SQLAlchemyError,
)

# Failures that are safe to present as a controlled page-level message.
_PAGE_TYPES: tuple[type[BaseException], ...] = (
    DomainValidationError,
    UnauthorizedActionError,
    NavigationTargetError,
)

_FALLBACK_MESSAGE = "This information is not available right now."
_ACCESS_MESSAGE = "You do not have access to the requested project or action."
_SESSION_MESSAGE = "Your session is no longer valid. Please sign in again."


def classify_exception(exc: BaseException) -> ErrorSeverity:
    """Classify ``exc`` into a recovery boundary.

    * CRITICAL — persistence/integrity failure; never swallowed.
    * PAGE — validation, authorization or navigation failure; safe to report.
    * COMPONENT — any other unexpected failure in a single component.
    """

    if isinstance(exc, _CRITICAL_TYPES):
        return ErrorSeverity.CRITICAL
    if isinstance(exc, _PAGE_TYPES):
        return ErrorSeverity.PAGE
    return ErrorSeverity.COMPONENT


def safe_user_message(exc: BaseException, fallback: str = _FALLBACK_MESSAGE) -> str:
    """Return a user-facing message that never leaks internal details.

    Only authored validation messages are surfaced verbatim. Authorization,
    navigation and unexpected failures are mapped to fixed, non-sensitive text.
    """

    if isinstance(exc, DomainValidationError):
        return str(exc)
    if isinstance(exc, UnauthorizedActionError):
        return _ACCESS_MESSAGE
    if isinstance(exc, NavigationTargetError):
        return _FALLBACK_MESSAGE
    if isinstance(exc, (IntegrityError, OperationalError, SQLAlchemyError)):
        return fallback
    return fallback


def diagnostic_summary(exc: BaseException) -> str:
    """Internal diagnostic string (never shown to end users)."""

    return f"{type(exc).__name__}: {exc}"


def execute_component(
    name: str,
    func: Callable[[], T],
    *,
    report: Callable[[str, ErrorSeverity, str], None] | None = None,
    fallback: T | None = None,
) -> T | None:
    """Run a non-critical component, containing recoverable failures.

    CRITICAL failures are logged and re-raised so they are not swallowed.
    """

    try:
        return func()
    except Exception as exc:  # noqa: BLE001 - boundary is the point
        severity = classify_exception(exc)
        logger.exception("UI component %s failed", name)
        if report is not None:
            report(name, severity, safe_user_message(exc))
        if severity is ErrorSeverity.CRITICAL:
            raise
        return fallback


def execute_page(
    name: str,
    func: Callable[[], T],
    *,
    report: Callable[[str, ErrorSeverity, str], None] | None = None,
    stop: Callable[[], None] | None = None,
) -> T | None:
    """Run a page renderer, containing recoverable page failures.

    COMPONENT and PAGE failures are reported and the page is stopped (when a
    ``stop`` callable is supplied). CRITICAL failures are logged and re-raised.
    """

    try:
        return func()
    except Exception as exc:  # noqa: BLE001 - boundary is the point
        severity = classify_exception(exc)
        if severity is ErrorSeverity.COMPONENT:
            severity = ErrorSeverity.PAGE
        logger.exception("UI page %s failed", name)
        if report is not None:
            report(name, severity, safe_user_message(exc))
        if severity is ErrorSeverity.CRITICAL:
            raise
        if stop is not None:
            stop()
        return None
```

## [SOURCE] ui\context.py

Appendix: `appendices\A2_ui_context.py`  
SHA-256: `C9B6649BCFEB341DA8CDE4A6C329214987590C0179B0DE85C49F44E0742A1957`

```
"""Session-state ownership and context transitions (TASK 7.8.2 Work Package E).

Pure helpers over a mutable mapping (normally ``st.session_state``) so the
lifecycle rules are unit-testable without Streamlit. No business data is stored
here and no authorization decision is made here; callers revalidate access via
the service layer before transitioning.
"""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import TypeVar

from ui.navigation import PROJECT_SCOPED_STATE_KEYS

K = TypeVar("K")
V = TypeVar("V")

State = MutableMapping[str, object]

# Prefixes owned by a project. Any key with one of these prefixes is derived from
# the active project and must be dropped when the project changes. Global UI keys
# (``nav_selection``, ``__project_selector``) are intentionally excluded.
PROJECT_SCOPED_KEY_PREFIXES: tuple[str, ...] = (
    "ws_",
    "ar_",
    "fr_",
    "risk_",
    "asset_",
    "automation_",
    "hist_",
    "dep_",
    "del_",
    "recon_",
    "ext_",
    "view_run",
)

# Document-scoped keys are a subset of project-scoped state: they must also be
# dropped when the active document changes, without touching global preferences.
DOCUMENT_SCOPED_STATE_KEYS: tuple[str, ...] = (
    "workspace_document_id",
    "evidence_selected_id",
)

DOCUMENT_SCOPED_KEY_PREFIXES: tuple[str, ...] = (
    "ws_evidence_",
    "ws_passage_",
    "ws_open_",
    "ws_assessment_",
    "ws_classification_",
    "ws_source_",
    "ws_set_",
    "ext_",
)


def is_project_scoped(key: str) -> bool:
    """Return True when ``key`` belongs to the active project."""

    if key in PROJECT_SCOPED_STATE_KEYS:
        return True
    return key.startswith(PROJECT_SCOPED_KEY_PREFIXES)


def is_document_scoped(key: str) -> bool:
    """Return True when ``key`` belongs to the active document."""

    if key in DOCUMENT_SCOPED_STATE_KEYS:
        return True
    return key.startswith(DOCUMENT_SCOPED_KEY_PREFIXES)


def clear_project_context(state: State) -> list[str]:
    """Drop every project-scoped key and return the keys removed."""

    removed = [key for key in list(state) if is_project_scoped(key)]
    for key in removed:
        state.pop(key, None)
    return removed


def clear_document_context(state: State) -> list[str]:
    """Drop every document-scoped key and return the keys removed."""

    removed = [key for key in list(state) if is_document_scoped(key)]
    for key in removed:
        state.pop(key, None)
    return removed


def transition_project(state: State, previous_id: str | None, new_id: str | None) -> bool:
    """Invalidate project context when the active project changes.

    Returns True when the context was cleared. The caller is responsible for
    authorizing ``new_id`` before calling this function.
    """

    if previous_id == new_id:
        return False
    clear_project_context(state)
    return True


def widget_key(*parts: object) -> str:
    """Build a deterministic, collision-resistant widget key.

    Each non-empty part is encoded as ``<length>:<value>`` and the encodings are
    concatenated. Length-prefixing makes the representation unambiguous: no two
    different part sequences can produce the same key, even when a part contains
    the separator or another part's text. Empty parts are ignored. Display names
    must not be used as the only identity for persistent entities; callers pass
    stable database identifiers.
    """

    rendered = [str(part) for part in parts if part is not None and str(part) != ""]
    if not rendered:
        raise ValueError("widget_key requires at least one non-empty part")
    return "".join(f"{len(value)}:{value}" for value in rendered)
```

## [SOURCE] ui\auth.py

Appendix: `appendices\A3_ui_auth.py`  
SHA-256: `38B96F6E71343FC2620093DD53F5538EA62DCE2A937F000092C0D5E59CCEDF16`

```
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
from ui.context import (
    clear_document_context,
    clear_project_context,
    transition_project,
)
from ui.navigation import (
    MAIN_PAGE_TARGETS,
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
    except SQLAlchemyError:
        # Database infrastructure failure is not a logout: log it and let it
        # propagate to the CRITICAL runtime boundary. Never expose details.
        logger.exception("Database failure while resolving session")
        raise
    except (
        InvalidSessionError,
        AuthenticationError,
        UserManagementError,
        UnauthorizedActionError,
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
        # No accessible projects: drop all project- and document-scoped context
        # while preserving global/authentication state.
        clear_project_context(st.session_state)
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
        clear_project_context(st.session_state)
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

    try:
        renderer = resolve_renderer(selection, MAIN_PAGE_TARGETS)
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
```

## [SOURCE] ui\navigation.py

Appendix: `appendices\A4_ui_navigation.py`  
SHA-256: `B15892F8011687E1FF44C44C74ACFD44F5D3EB9684B54A0378463CEF73DA2038`

```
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

# Every main page renderer, including pages that are not in NAV_PAGE_TARGETS. The
# single dispatch loop in ``ui/auth.py::run_app`` resolves and executes all of
# these through ``execute_page`` so no page bypasses the runtime boundary.
MAIN_PAGE_TARGETS: dict[str, tuple[str, str]] = {
    **NAV_PAGE_TARGETS,
    "Dashboard": ("ui.auth", "render_dashboard"),
    "Compliance Workspace": ("ui.compliance_workspace", "render_compliance_workspace"),
    "Evidence": ("ui.evidence", "render_evidence_page"),
    "Document Workspace": ("ui.document_workspace", "render_document_workspace"),
    "Control Monitoring": ("ui.control_monitoring", "render_control_monitoring"),
    "Asset Inventory": ("ui.asset_inventory", "render_asset_inventory"),
    "Automation Center": ("ui.automation_center", "render_automation_center"),
    "Backup & Restore": ("ui.backup_restore", "render_backup_restore"),
    "Data Integrity": ("ui.data_integrity", "render_data_integrity"),
    "Settings": ("ui.auth", "render_settings"),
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
        renderer = getattr(module, func_name)
    except (ImportError, AttributeError) as exc:  # missing module or renderer
        raise NavigationTargetError(
            f"Navigation target {label!r} is unavailable."
        ) from exc
    if not callable(renderer):
        raise NavigationTargetError(
            f"Navigation target {label!r} is not callable."
        )
    return renderer
```

## [TEST] tests\unit\ui\test_runtime.py

Appendix: `appendices\A5_test_runtime.py`  
SHA-256: `5AAE1F606153C8EFEC18200F97859690138CE6F742C926F0161486F33B8112DD`

```
"""Tests for UI runtime error boundaries (TASK 7.8.2 Work Package A)."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from ui.navigation import NavigationTargetError
from ui.runtime import (
    ErrorSeverity,
    classify_exception,
    diagnostic_summary,
    execute_component,
    execute_page,
    safe_user_message,
)


def _integrity() -> IntegrityError:
    return IntegrityError("INSERT", None, Exception("duplicate"))


def test_classify_validation_is_page() -> None:
    assert classify_exception(DomainValidationError("bad")) is ErrorSeverity.PAGE


def test_classify_authorization_is_page() -> None:
    assert classify_exception(UnauthorizedActionError("no")) is ErrorSeverity.PAGE


def test_classify_navigation_is_page() -> None:
    assert classify_exception(NavigationTargetError("missing")) is ErrorSeverity.PAGE


def test_classify_integrity_is_critical() -> None:
    assert classify_exception(_integrity()) is ErrorSeverity.CRITICAL


def test_classify_operational_is_critical() -> None:
    assert classify_exception(OperationalError("stmt", None, Exception("db"))) is (
        ErrorSeverity.CRITICAL
    )


def test_classify_unexpected_is_component() -> None:
    assert classify_exception(ValueError("boom")) is ErrorSeverity.COMPONENT


def test_safe_message_validation_is_preserved() -> None:
    assert safe_user_message(DomainValidationError("Name is required.")) == (
        "Name is required."
    )


def test_safe_message_authorization_does_not_leak() -> None:
    message = safe_user_message(UnauthorizedActionError("secret project X"))
    assert "secret" not in message.lower()
    assert message == "You do not have access to the requested project or action."


def test_safe_message_integrity_uses_fallback() -> None:
    assert safe_user_message(_integrity(), "fallback") == "fallback"


def test_diagnostic_summary_is_internal() -> None:
    assert diagnostic_summary(ValueError("boom")) == "ValueError: boom"


def test_execute_component_success() -> None:
    assert execute_component("c", lambda: 7) == 7


def test_execute_component_recovers_and_reports() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []

    def boom() -> int:
        raise ValueError("boom")

    result = execute_component(
        "c", boom, report=lambda *a: seen.append(a), fallback=0
    )
    assert result == 0
    assert seen[0][0] == "c"
    assert seen[0][1] is ErrorSeverity.COMPONENT


def test_execute_component_reraises_critical() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []

    def boom() -> int:
        raise _integrity()

    with pytest.raises(IntegrityError):
        execute_component("c", boom, report=lambda *a: seen.append(a))
    assert seen[0][1] is ErrorSeverity.CRITICAL


def test_execute_page_reports_and_stops() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []
    stopped: list[bool] = []

    def boom() -> int:
        raise ValueError("boom")

    execute_page(
        "p",
        boom,
        report=lambda *a: seen.append(a),
        stop=lambda: stopped.append(True),
    )
    assert seen[0][1] is ErrorSeverity.PAGE
    assert stopped == [True]


def test_execute_page_reraises_critical_without_stop() -> None:
    stopped: list[bool] = []

    def boom() -> int:
        raise _integrity()

    with pytest.raises(IntegrityError):
        execute_page("p", boom, stop=lambda: stopped.append(True))
    assert stopped == []

@pytest.mark.parametrize(
    "exc",
    [
        IntegrityError("INSERT", None, Exception("duplicate")),
        OperationalError("SELECT", None, Exception("db")),
        SQLAlchemyError("generic"),
    ],
)
def test_database_infrastructure_errors_are_critical(exc):
    assert classify_exception(exc) is ErrorSeverity.CRITICAL
    assert safe_user_message(exc, "fallback") == "fallback"


def test_database_error_is_not_a_logout_message():
    message = safe_user_message(OperationalError("SELECT", None, Exception("db")))
    assert "session" not in message.lower()
    assert "not authorized" not in message.lower()
```

## [TEST] tests\unit\ui\test_context.py

Appendix: `appendices\A6_test_context.py`  
SHA-256: `AE37005963472B747CA1359B539FFA3A343818AF365180F7ABC758FB8AF0A065`

```
"""Tests for session-state ownership and context transitions (TASK 7.8.2)."""

from __future__ import annotations

import pytest

from ui.context import (
    clear_document_context,
    clear_project_context,
    is_document_scoped,
    is_project_scoped,
    transition_project,
    widget_key,
)


def test_project_scoped_detection() -> None:
    assert is_project_scoped("ws_open_run")
    assert is_project_scoped("ar_open")
    assert is_project_scoped("risk_selected_id")
    assert not is_project_scoped("nav_selection")
    assert not is_project_scoped("__project_selector")
    assert not is_project_scoped("auth_session_token")


def test_document_scoped_detection() -> None:
    assert is_document_scoped("workspace_document_id")
    assert is_document_scoped("ws_evidence_passage")
    assert not is_document_scoped("risk_selected_id")
    assert not is_document_scoped("nav_selection")


def test_clear_project_context_preserves_global_preferences() -> None:
    state = {
        "nav_selection": "Reports",
        "auth_session_token": "opaque",
        "ws_open_run": "run-1",
        "ar_open": "report-1",
        "risk_selected_id": "risk-1",
    }
    removed = clear_project_context(state)
    assert set(removed) == {"ws_open_run", "ar_open", "risk_selected_id"}
    assert state == {"nav_selection": "Reports", "auth_session_token": "opaque"}


def test_clear_document_context_keeps_project_selection() -> None:
    state = {
        "workspace_document_id": "doc-a",
        "evidence_selected_id": "ev-1",
        "ws_evidence_passage": "p-1",
        "risk_selected_id": "risk-1",
        "nav_selection": "Gap Analysis",
    }
    removed = clear_document_context(state)
    assert set(removed) == {
        "workspace_document_id",
        "evidence_selected_id",
        "ws_evidence_passage",
    }
    assert state == {"risk_selected_id": "risk-1", "nav_selection": "Gap Analysis"}


def test_transition_project_clears_previous_context() -> None:
    state = {
        "selected_project_id": "A",
        "workspace_document_id": "doc-a",
        "ws_open_run": "run-a",
        "nav_selection": "Reports",
    }
    changed = transition_project(state, "A", "B")
    assert changed is True
    assert "workspace_document_id" not in state
    assert "ws_open_run" not in state
    assert state["nav_selection"] == "Reports"


def test_transition_project_same_id_is_noop() -> None:
    state = {"workspace_document_id": "doc-a", "nav_selection": "Reports"}
    assert transition_project(state, "A", "A") is False
    assert state["workspace_document_id"] == "doc-a"


def test_repeated_switching_does_not_accumulate_state() -> None:
    state: dict[str, object] = {"nav_selection": "Reports"}
    for project in ("A", "B", "C", "B"):
        state["selected_project_id"] = project
        state["ws_open_run"] = f"run-{project}"
        transition_project(state, None, project)
    assert "ws_open_run" not in state
    assert state == {"selected_project_id": "B", "nav_selection": "Reports"}


def test_widget_key_is_deterministic_and_distinct() -> None:
    expected = "7:project1:A3:doc1:1"
    assert widget_key("project", "A", "doc", "1") == expected
    assert widget_key("project", "A", "doc", "1") == widget_key(
        "project", "A", "doc", "1"
    )
    assert widget_key("project", "A") != widget_key("project", "B")
    assert widget_key("doc", "1") != widget_key("doc", "2")


def test_widget_key_is_unambiguous_with_delimiters() -> None:
    assert widget_key("a|b", "c") != widget_key("a", "b|c")
    assert widget_key("a|b", "c") == "3:a|b1:c"
    assert widget_key("a", "b|c") == "1:a3:b|c"


def test_widget_key_handles_unicode_and_empty_parts() -> None:
    assert widget_key("проект", "док") == "6:проект3:док"
    assert widget_key("project", None, "", "A") == "7:project1:A"
    assert widget_key("x", "y", "z") != widget_key("xy", "z")
    assert widget_key("x", "y", "z") != widget_key("x", "yz")


def test_no_accessible_projects_clears_project_and_document_state() -> None:
    state = {
        "selected_project_id": "A",
        "workspace_document_id": "doc-a",
        "evidence_selected_id": "ev-1",
        "ws_open_run": "run-a",
        "ar_open": "report-a",
        "risk_selected_id": "risk-a",
        "nav_selection": "Reports",
        "auth_session_token": "opaque",
    }
    clear_project_context(state)
    assert state == {
        "selected_project_id": "A",
        "nav_selection": "Reports",
        "auth_session_token": "opaque",
    }


def test_access_revoked_transition_clears_scoped_state() -> None:
    state = {
        "selected_project_id": "A",
        "workspace_document_id": "doc-a",
        "ws_evidence_passage": "p-1",
        "nav_selection": "Reports",
    }
    assert transition_project(state, "A", None) is True
    assert state == {"selected_project_id": "A", "nav_selection": "Reports"}


def test_first_login_without_project_preserves_global_state() -> None:
    state = {"nav_selection": "Dashboard", "auth_session_token": "opaque"}
    assert transition_project(state, None, "A") is True
    assert state == {
        "nav_selection": "Dashboard",
        "auth_session_token": "opaque",
    }


def test_widget_key_requires_a_part() -> None:
    with pytest.raises(ValueError):
        widget_key(None, "")
```

## [TEST] tests\unit\ui\test_navigation_targets.py

Appendix: `appendices\A7_test_navigation_targets.py`  
SHA-256: `37A85AF22FCBE3D1A94233B6E283CE244E7CA6D135D6DF393F36E6E2B52CE2BC`

```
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


def test_resolve_renderer_missing_attribute_raises_nav_error():
    targets = {"Broken": ("ui.navigation", "does_not_exist")}
    with pytest.raises(NavigationTargetError):
        resolve_renderer("Broken", targets)


def test_resolve_renderer_non_callable_raises_nav_error():
    # NAV_PAGE_TARGETS is a dict (exists, not callable).
    targets = {"Broken": ("ui.navigation", "NAV_PAGE_TARGETS")}
    with pytest.raises(NavigationTargetError):
        resolve_renderer("Broken", targets)


def test_resolve_renderer_valid_returns_callable_without_executing():
    # Resolution must return the callable and must NOT invoke it.
    targets = {"Good": ("ui.navigation", "resolve_renderer")}
    renderer = resolve_renderer("Good", targets)
    assert callable(renderer)

def test_main_page_targets_cover_every_main_page():
    from ui.navigation import MAIN_PAGE_TARGETS

    expected = {
        "Dashboard",
        "Compliance Workspace",
        "Evidence",
        "Document Workspace",
        "Control Monitoring",
        "Asset Inventory",
        "Automation Center",
        "Backup & Restore",
        "Data Integrity",
        "Settings",
        "ISO Controls",
        "Gap Analysis",
        "Risk Register",
        "Reports",
    }
    assert expected.issubset(MAIN_PAGE_TARGETS)


def test_nav_page_targets_are_a_subset_of_main_page_targets():
    from ui.navigation import MAIN_PAGE_TARGETS, NAV_PAGE_TARGETS

    assert set(NAV_PAGE_TARGETS.items()).issubset(set(MAIN_PAGE_TARGETS.items()))


def test_run_app_dispatches_every_page_through_execute_page():
    from pathlib import Path

    source = Path("ui/auth.py").read_text(encoding="utf-8")
    body = source.split("def run_app(", 1)[1]
    assert "execute_page(" in body
    assert "resolve_renderer(selection, MAIN_PAGE_TARGETS)" in body
    # No direct page-renderer calls may remain in the dispatch body.
    for call in (
        "render_dashboard(trusted, project)",
        "render_compliance_workspace(trusted, project)",
        "render_evidence_page(trusted, project)",
        "render_document_workspace(trusted, project)",
        "render_control_monitoring(trusted, project)",
        "render_asset_inventory(trusted, project)",
        "render_automation_center(trusted, project)",
        "render_backup_restore(trusted, project)",
        "render_data_integrity(trusted, project)",
        "render_settings(trusted, project)",
    ):
        assert call not in body
```

## [LOG] 

Appendix: `appendices\C1_targeted.txt`  
SHA-256: `78056771C8C980E2A4380426FA48951A0B01FA8B5A9EA3C8ADD1A82F3EDB3B6D`

```
��. . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .                                     [ 1 0 0 % ]  
 5 5   p a s s e d   i n   0 . 2 7 s  
 
```

## [LOG] 

Appendix: `appendices\C2_full_regression.txt`  
SHA-256: `99AE9DF11924EAA6277D986B13F0FAE900F4D9EDA2B84AEE9D76B262AA7C1646`

```
��. . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [     3 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [     7 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   1 0 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   1 4 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   1 7 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   2 1 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   2 4 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   2 8 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   3 2 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   3 5 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . F F F   [   3 9 % ]  
 F F F . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   4 2 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   4 6 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . s . . . . . . . . . . . . . . s s s . . . . . . s . . . . . . . . . .   [   4 9 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . F . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   5 3 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . s . . . . . . . . . . . . . . . . s s s . . . . . . . . . . .   [   5 7 % ]  
 . . . . . . . . . . . . . . . . . . . . . F . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   6 0 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . s s . . .   [   6 4 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   6 7 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   7 1 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   7 4 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   7 8 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . E E E E E E E E s . . . . . . . . . . .   [   8 2 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . s s s s . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   8 5 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   8 9 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   9 2 % ]  
 . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . s . . . . . . . . . .   [   9 6 % ]  
 . . . . . . . . . . . . . . . . . s . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . . .   [   9 9 % ]  
 . . .                                                                                                                                             [ 1 0 0 % ]  
 = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =   E R R O R S   = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =  
 _ _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / l l m / t e s t _ o l l a m a _ a d a p t e r . p y   _ _ _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ l l m \ t e s t _ o l l a m a _ a d a p t e r . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ l l m \ t e s t _ o l l a m a _ a d a p t e r . p y : 6 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ a i _ p r o v i d e r _ s e l e c t i o n . p y   _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ a i _ p r o v i d e r _ s e l e c t i o n . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ a i _ p r o v i d e r _ s e l e c t i o n . p y : 7 :   i n   < m o d u l e >  
         f r o m   i s o _ a s s i s t a n t . a i . o l l a m a _ p r o v i d e r   i m p o r t   O l l a m a P r o v i d e r  
 s r c \ i s o _ a s s i s t a n t \ a i \ o l l a m a _ p r o v i d e r . p y : 1 6 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ c o n f i g . p y   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ c o n f i g . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ c o n f i g . p y : 1 1 :   i n   < m o d u l e >  
         f r o m   i s o _ a s s i s t a n t . a i . o l l a m a _ p r o v i d e r   i m p o r t   O l l a m a P r o v i d e r  
 s r c \ i s o _ a s s i s t a n t \ a i \ o l l a m a _ p r o v i d e r . p y : 1 6 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ e 2 e 0 8 _ c l e a n u p _ h e l p e r s . p y   _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ e 2 e 0 8 _ c l e a n u p _ h e l p e r s . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ e 2 e 0 8 _ c l e a n u p _ h e l p e r s . p y : 5 :   i n   < m o d u l e >  
         f r o m   d o c s . r e p o r t s . e v i d e n c e _ 0 5 _ 6 b _ e 2 e _ s t a b i l i z a t i o n . r u n _ e 2 e 0 8 _ i n v a l i d _ f i l e s   i m p o r t   (  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' d o c s . r e p o r t s . e v i d e n c e _ 0 5 _ 6 b _ e 2 e _ s t a b i l i z a t i o n '  
 _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ e 2 e 0 8 _ r u n t i m e _ c o n t e x t . p y   _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ e 2 e 0 8 _ r u n t i m e _ c o n t e x t . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ e 2 e 0 8 _ r u n t i m e _ c o n t e x t . p y : 6 :   i n   < m o d u l e >  
         f r o m   d o c s . r e p o r t s . e v i d e n c e _ 0 5 _ 6 b _ e 2 e _ s t a b i l i z a t i o n . r u n _ e 2 e 0 8 _ i n v a l i d _ f i l e s   i m p o r t   (  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' d o c s . r e p o r t s . e v i d e n c e _ 0 5 _ 6 b _ e 2 e _ s t a b i l i z a t i o n '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ e 2 e 0 8 _ s m o k e . p y   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ e 2 e 0 8 _ s m o k e . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ e 2 e 0 8 _ s m o k e . p y : 5 :   i n   < m o d u l e >  
         f r o m   d o c s . r e p o r t s . e v i d e n c e _ 0 5 _ 6 b _ e 2 e _ s t a b i l i z a t i o n . r u n _ e 2 e 0 8 _ i n v a l i d _ f i l e s   i m p o r t   (  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' d o c s . r e p o r t s . e v i d e n c e _ 0 5 _ 6 b _ e 2 e _ s t a b i l i z a t i o n '  
 _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ e 2 e _ h a r n e s s _ i n t e g r i t y . p y   _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ e 2 e _ h a r n e s s _ i n t e g r i t y . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ e 2 e _ h a r n e s s _ i n t e g r i t y . p y : 2 0 :   i n   < m o d u l e >  
         f r o m   s q l i t e _ e v i d e n c e   i m p o r t   s q l i t e _ s n a p s h o t _ c o p y  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s q l i t e _ e v i d e n c e '  
 _ _ _ _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ o l l a m a _ p r o v i d e r . p y   _ _ _ _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ o l l a m a _ p r o v i d e r . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ o l l a m a _ p r o v i d e r . p y : 5 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ t a s k _ 0 5 _ 4 _ a i _ i n t e g r i t y . p y   _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ t a s k _ 0 5 _ 4 _ a i _ i n t e g r i t y . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ t a s k _ 0 5 _ 4 _ a i _ i n t e g r i t y . p y : 9 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / u n i t / t e s t _ w o r k f l o w _ c o r r e l a t i o n . p y   _ _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ u n i t \ t e s t _ w o r k f l o w _ c o r r e l a t i o n . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ u n i t \ t e s t _ w o r k f l o w _ c o r r e l a t i o n . p y : 9 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ a s s e s s m e n t _ r e p o r t s _ u i . p y   _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ a s s e s s m e n t _ r e p o r t s _ u i . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ a s s e s s m e n t _ r e p o r t s _ u i . p y : 3 5 :   i n   < m o d u l e >  
         f r o m   u i   i m p o r t   a s s e s s m e n t _ r e p o r t s  
 u i \ a s s e s s m e n t _ r e p o r t s . p y : 1 5 :   i n   < m o d u l e >  
         i m p o r t   s t r e a m l i t   a s   s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ b a c k u p _ r e s t o r e _ u i . p y   _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ b a c k u p _ r e s t o r e _ u i . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ b a c k u p _ r e s t o r e _ u i . p y : 9 :   i n   < m o d u l e >  
         f r o m   u i   i m p o r t   b a c k u p _ r e s t o r e  
 u i \ b a c k u p _ r e s t o r e . p y : 1 3 :   i n   < m o d u l e >  
         i m p o r t   s t r e a m l i t   a s   s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ d a t a _ i n t e g r i t y _ u i . p y   _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ d a t a _ i n t e g r i t y _ u i . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ d a t a _ i n t e g r i t y _ u i . p y : 9 :   i n   < m o d u l e >  
         f r o m   u i   i m p o r t   d a t a _ i n t e g r i t y  
 u i \ d a t a _ i n t e g r i t y . p y : 1 2 :   i n   < m o d u l e >  
         i m p o r t   s t r e a m l i t   a s   s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ f i n d i n g s _ r e v i e w _ u i . p y   _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ f i n d i n g s _ r e v i e w _ u i . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ f i n d i n g s _ r e v i e w _ u i . p y : 3 2 :   i n   < m o d u l e >  
         f r o m   u i   i m p o r t   f i n d i n g s _ r e v i e w  
 u i \ f i n d i n g s _ r e v i e w . p y : 1 5 :   i n   < m o d u l e >  
         i m p o r t   s t r e a m l i t   a s   s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ r i s k _ r e g i s t e r _ u i . p y   _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ r i s k _ r e g i s t e r _ u i . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ r i s k _ r e g i s t e r _ u i . p y : 1 7 :   i n   < m o d u l e >  
         f r o m   u i   i m p o r t   r i s k _ r e g i s t e r  
 u i \ r i s k _ r e g i s t e r . p y : 1 4 :   i n   < m o d u l e >  
         i m p o r t   s t r e a m l i t   a s   s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ t a s k _ 0 5 _ 6 a _ s t r e a m l i t _ s h e l l . p y   _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ t a s k _ 0 5 _ 6 a _ s t r e a m l i t _ s h e l l . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ t a s k _ 0 5 _ 6 a _ s t r e a m l i t _ s h e l l . p y : 1 5 :   i n   < m o d u l e >  
         f r o m   s t r e a m l i t . t e s t i n g . v 1   i m p o r t   A p p T e s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ t a s k _ 0 5 _ 6 b _ e 2 e _ 0 8 c 2 _ v a l i d _ p d f . p y   _ _ _  
 E       F i l e N o t F o u n d E r r o r :   [ E r r n o   2 ]   N o   s u c h   f i l e   o r   d i r e c t o r y :   ' C : \ \ p r o j e c t s \ \ b a c k u p \ \ 1 5 1 1 \ \ A I - I S O 2 7 0 0 1 \ \ d o c s \ \ r e p o r t s \ \ e v i d e n c e _ 0 5 _ 6 b _ e 2 e _ s t a b i l i z a t i o n \ \ h a r n e s s . p y '  
 _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ t a s k _ 0 5 _ 6 b _ e v i d e n c e _ u i . p y   _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ t a s k _ 0 5 _ 6 b _ e v i d e n c e _ u i . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ t a s k _ 0 5 _ 6 b _ e v i d e n c e _ u i . p y : 1 9 :   i n   < m o d u l e >  
         f r o m   s t r e a m l i t . t e s t i n g . v 1   i m p o r t   A p p T e s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _ _ _ _ _ _ _ _ _ _ _ _   E R R O R   c o l l e c t i n g   t e s t s / i n t e g r a t i o n / t e s t _ u i _ r b a c . p y   _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 I m p o r t E r r o r   w h i l e   i m p o r t i n g   t e s t   m o d u l e   ' C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ t e s t _ u i _ r b a c . p y ' .  
 H i n t :   m a k e   s u r e   y o u r   t e s t   m o d u l e s / p a c k a g e s   h a v e   v a l i d   P y t h o n   n a m e s .  
 T r a c e b a c k :  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 t e s t s \ i n t e g r a t i o n \ t e s t _ u i _ r b a c . p y : 7 :   i n   < m o d u l e >  
         f r o m   u i   i m p o r t   a s s e s s m e n t _ r e p o r t s ,   f i n d i n g s _ r e v i e w ,   r i s k _ r e g i s t e r  
 u i \ a s s e s s m e n t _ r e p o r t s . p y : 1 5 :   i n   < m o d u l e >  
         i m p o r t   s t r e a m l i t   a s   s t  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' s t r e a m l i t '  
 _ _ _ _ _ _ _ _ _ _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ a d m i n _ b a c k u p _ r e s t o r e _ j o u r n e y   _ _ _ _ _ _ _ _ _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :   C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ p y t h o n . e x e :   N o   m o d u l e   n a m e d   s t r e a m l i t  
 _ _ _ _ _ _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ a u d i t o r _ c a n n o t _ a c c e s s _ a d m i n _ c o n t r o l s   _ _ _ _ _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :   C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ p y t h o n . e x e :   N o   m o d u l e   n a m e d   s t r e a m l i t  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ b r o w s e r _ s m o k e _ a l l _ m o d u l e s   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :   C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ p y t h o n . e x e :   N o   m o d u l e   n a m e d   s t r e a m l i t  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ a d m i n _ f u l l _ b r o w s e r _ j o u r n e y   _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :  
 _ _ _ _ _ _ _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ p e r s i s t e d _ d o c u m e n t _ b r o w s e r _ j o u r n e y   _ _ _ _ _ _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :  
 _ _ _ _ _ _ _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ d o c u m e n t _ w o r k s p a c e _ b r o w s e r _ j o u r n e y   _ _ _ _ _ _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :  
 _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ d o c u m e n t _ w o r k s p a c e _ r e a d _ o n l y _ b r o w s e r _ s c e n a r i o   _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :  
 _ _ _ _ _ _ _ _ _   E R R O R   a t   s e t u p   o f   t e s t _ r b a c _ a n d _ n e g a t i v e _ b r o w s e r _ s c e n a r i o s   _ _ _ _ _ _ _ _ _ _  
 E       R u n t i m e E r r o r :   S t r e a m l i t   e x i t e d   e a r l y :  
 = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =   F A I L U R E S   = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ s r c \ i s o _ a s s i s t a n t \ a i \ o l l a m a _ p r o v i d e r . p y : 1 6 :   M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
  
 T h e   a b o v e   e x c e p t i o n   w a s   t h e   d i r e c t   c a u s e   o f   t h e   f o l l o w i n g   e x c e p t i o n :  
 E       I m p o r t E r r o r :   i m p o r t   e r r o r   i n   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ s i t e - p a c k a g e s \ _ p y t e s t \ m o n k e y p a t c h . p y : 8 8 :   I m p o r t E r r o r :   i m p o r t   e r r o r   i n   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =   w a r n i n g s   s u m m a r y   = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =  
 t e s t s / i n t e g r a t i o n / a u t o m a t i o n / t e s t _ i s o _ w o r k f l o w . p y : : t e s t _ f u l l _ i s o _ w o r k f l o w _ i n v a l i d _ c h u n k _ o v e r l a p  
     C : \ p r o j e c t s \ b a c k u p \ 1 5 1 1 \ A I - I S O 2 7 0 0 1 \ t e s t s \ i n t e g r a t i o n \ a u t o m a t i o n \ t e s t _ i s o _ w o r k f l o w . p y : 2 2 4 :   P y d a n t i c D e p r e c a t e d S i n c e 2 0 :   T h e   ` c o p y `   m e t h o d   i s   d e p r e c a t e d ;   u s e   ` m o d e l _ c o p y `   i n s t e a d .   S e e   t h e   d o c s t r i n g   o f   ` B a s e M o d e l . c o p y `   f o r   d e t a i l s   a b o u t   h o w   t o   h a n d l e   ` i n c l u d e `   a n d   ` e x c l u d e ` .   D e p r e c a t e d   i n   P y d a n t i c   V 2 . 0   t o   b e   r e m o v e d   i n   V 3 . 0 .   S e e   P y d a n t i c   V 2   M i g r a t i o n   G u i d e   a t   h t t p s : / / e r r o r s . p y d a n t i c . d e v / 2 . 1 4 / m i g r a t i o n /  
         d e f i n i t i o n   =   d e f i n i t i o n . c o p y ( u p d a t e = { " n o d e s " :   t u p l e ( n o d e s ) } )  
  
 - -   D o c s :   h t t p s : / / d o c s . p y t e s t . o r g / e n / s t a b l e / h o w - t o / c a p t u r e - w a r n i n g s . h t m l  
 = = = = = = = = = = = = = = = = = = = = = = = = = = =   s h o r t   t e s t   s u m m a r y   i n f o   = = = = = = = = = = = = = = = = = = = = = = = = = = =  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ m o c k _ p r o v i d e r _ f a i l s _ c l o s e d  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ u n s u p p o r t e d _ p r o v i d e r _ f a i l s _ c l o s e d  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ o l l a m a _ p r o v i d e r _ b u i l d s _ a n a l y z e r  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ o l l a m a _ r e q u i r e s _ b a s e _ u r l  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ o l l a m a _ r e q u i r e s _ m o d e l  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ i n v a l i d _ p r o v i d e r _ v a l u e _ f a i l s _ c l o s e d  
 F A I L E D   t e s t s / u n i t / t e s t _ c o n f i g _ s a f e t y . p y : : t e s t _ i n v a l i d _ o l l a m a _ u r l _ i s _ r e j e c t e d _ w i t h o u t _ l e a k i n g _ s e c r e t  
 F A I L E D   t e s t s / u n i t / t e s t _ d i a g n o s t i c s _ s e r v i c e . p y : : t e s t _ a i _ c o n f i g u r a t i o n _ c h e c k _ d o e s _ n o t _ u s e _ n e t w o r k  
 E R R O R   t e s t s / u n i t / l l m / t e s t _ o l l a m a _ a d a p t e r . p y  
 E R R O R   t e s t s / u n i t / t e s t _ a i _ p r o v i d e r _ s e l e c t i o n . p y  
 E R R O R   t e s t s / u n i t / t e s t _ c o n f i g . p y  
 E R R O R   t e s t s / u n i t / t e s t _ e 2 e 0 8 _ c l e a n u p _ h e l p e r s . p y  
 E R R O R   t e s t s / u n i t / t e s t _ e 2 e 0 8 _ r u n t i m e _ c o n t e x t . p y  
 E R R O R   t e s t s / u n i t / t e s t _ e 2 e 0 8 _ s m o k e . p y  
 E R R O R   t e s t s / u n i t / t e s t _ e 2 e _ h a r n e s s _ i n t e g r i t y . p y  
 E R R O R   t e s t s / u n i t / t e s t _ o l l a m a _ p r o v i d e r . p y  
 E R R O R   t e s t s / u n i t / t e s t _ t a s k _ 0 5 _ 4 _ a i _ i n t e g r i t y . p y  
 E R R O R   t e s t s / u n i t / t e s t _ w o r k f l o w _ c o r r e l a t i o n . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ a s s e s s m e n t _ r e p o r t s _ u i . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ b a c k u p _ r e s t o r e _ u i . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ d a t a _ i n t e g r i t y _ u i . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ f i n d i n g s _ r e v i e w _ u i . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ r i s k _ r e g i s t e r _ u i . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ t a s k _ 0 5 _ 6 a _ s t r e a m l i t _ s h e l l . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ t a s k _ 0 5 _ 6 b _ e 2 e _ 0 8 c 2 _ v a l i d _ p d f . p y   -   F i l e N o t F o u n d E . . .  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ t a s k _ 0 5 _ 6 b _ e v i d e n c e _ u i . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / t e s t _ u i _ r b a c . p y  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ b a c k u p _ r e s t o r e _ b r o w s e r _ j o u r n e y s . p y : : t e s t _ a d m i n _ b a c k u p _ r e s t o r e _ j o u r n e y  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ b a c k u p _ r e s t o r e _ b r o w s e r _ j o u r n e y s . p y : : t e s t _ a u d i t o r _ c a n n o t _ a c c e s s _ a d m i n _ c o n t r o l s  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ s t r e a m l i t _ b r o w s e r _ s m o k e . p y : : t e s t _ b r o w s e r _ s m o k e _ a l l _ m o d u l e s  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ t a s k _ 6 _ 3 _ 5 _ b r o w s e r _ j o u r n e y s . p y : : t e s t _ a d m i n _ f u l l _ b r o w s e r _ j o u r n e y  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ t a s k _ 6 _ 3 _ 5 _ b r o w s e r _ j o u r n e y s . p y : : t e s t _ p e r s i s t e d _ d o c u m e n t _ b r o w s e r _ j o u r n e y  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ t a s k _ 6 _ 3 _ 5 _ b r o w s e r _ j o u r n e y s . p y : : t e s t _ d o c u m e n t _ w o r k s p a c e _ b r o w s e r _ j o u r n e y  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ t a s k _ 6 _ 3 _ 5 _ b r o w s e r _ j o u r n e y s . p y : : t e s t _ d o c u m e n t _ w o r k s p a c e _ r e a d _ o n l y _ b r o w s e r _ s c e n a r i o  
 E R R O R   t e s t s / i n t e g r a t i o n / b r o w s e r / t e s t _ t a s k _ 6 _ 3 _ 5 _ b r o w s e r _ j o u r n e y s . p y : : t e s t _ r b a c _ a n d _ n e g a t i v e _ b r o w s e r _ s c e n a r i o s  
 8   f a i l e d ,   1 9 8 5   p a s s e d ,   2 1   s k i p p e d ,   1   w a r n i n g ,   2 7   e r r o r s   i n   5 8 5 . 5 0 s   ( 0 : 0 9 : 4 5 )  
 
```

## [LOG] 

Appendix: `appendices\C3_failure_details.txt`  
SHA-256: `6DE88C6342D34E5BC9FFC191FFD6085281EBBE790F3B2B1F9C59E3D11F687239`

```
��F F F F F F F F                                                                                                                                   [ 1 0 0 % ]  
 = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =   F A I L U R E S   = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = = =  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   t e s t _ m o c k _ p r o v i d e r _ f a i l s _ c l o s e d   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 t e s t s \ u n i t \ r u n t i m e \ t e s t _ d e f a u l t _ a n a l y z e r . p y : 1 4 :   i n   t e s t _ m o c k _ p r o v i d e r _ f a i l s _ c l o s e d  
         c r e a t e _ d e f a u l t _ a n a l y z e r ( )  
 s r c \ i s o _ a s s i s t a n t \ r u n t i m e \ c o m p o s i t i o n . p y : 2 0 3 :   i n   c r e a t e _ d e f a u l t _ a n a l y z e r  
         f r o m   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r   i m p o r t   O l l a m a A d a p t e r  
 s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   t e s t _ u n s u p p o r t e d _ p r o v i d e r _ f a i l s _ c l o s e d   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 t e s t s \ u n i t \ r u n t i m e \ t e s t _ d e f a u l t _ a n a l y z e r . p y : 2 0 :   i n   t e s t _ u n s u p p o r t e d _ p r o v i d e r _ f a i l s _ c l o s e d  
         c r e a t e _ d e f a u l t _ a n a l y z e r ( )  
 s r c \ i s o _ a s s i s t a n t \ r u n t i m e \ c o m p o s i t i o n . p y : 2 0 3 :   i n   c r e a t e _ d e f a u l t _ a n a l y z e r  
         f r o m   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r   i m p o r t   O l l a m a A d a p t e r  
 s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   t e s t _ o l l a m a _ p r o v i d e r _ b u i l d s _ a n a l y z e r   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 t e s t s \ u n i t \ r u n t i m e \ t e s t _ d e f a u l t _ a n a l y z e r . p y : 2 7 :   i n   t e s t _ o l l a m a _ p r o v i d e r _ b u i l d s _ a n a l y z e r  
         a n a l y z e r   =   c r e a t e _ d e f a u l t _ a n a l y z e r ( )  
                               ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 s r c \ i s o _ a s s i s t a n t \ r u n t i m e \ c o m p o s i t i o n . p y : 2 0 3 :   i n   c r e a t e _ d e f a u l t _ a n a l y z e r  
         f r o m   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r   i m p o r t   O l l a m a A d a p t e r  
 s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   t e s t _ o l l a m a _ r e q u i r e s _ b a s e _ u r l   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 t e s t s \ u n i t \ r u n t i m e \ t e s t _ d e f a u l t _ a n a l y z e r . p y : 3 6 :   i n   t e s t _ o l l a m a _ r e q u i r e s _ b a s e _ u r l  
         c r e a t e _ d e f a u l t _ a n a l y z e r ( )  
 s r c \ i s o _ a s s i s t a n t \ r u n t i m e \ c o m p o s i t i o n . p y : 2 0 3 :   i n   c r e a t e _ d e f a u l t _ a n a l y z e r  
         f r o m   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r   i m p o r t   O l l a m a A d a p t e r  
 s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   t e s t _ o l l a m a _ r e q u i r e s _ m o d e l   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 t e s t s \ u n i t \ r u n t i m e \ t e s t _ d e f a u l t _ a n a l y z e r . p y : 4 4 :   i n   t e s t _ o l l a m a _ r e q u i r e s _ m o d e l  
         c r e a t e _ d e f a u l t _ a n a l y z e r ( )  
 s r c \ i s o _ a s s i s t a n t \ r u n t i m e \ c o m p o s i t i o n . p y : 2 0 3 :   i n   c r e a t e _ d e f a u l t _ a n a l y z e r  
         f r o m   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r   i m p o r t   O l l a m a A d a p t e r  
 s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _   t e s t _ i n v a l i d _ p r o v i d e r _ v a l u e _ f a i l s _ c l o s e d   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 t e s t s \ u n i t \ r u n t i m e \ t e s t _ d e f a u l t _ a n a l y z e r . p y : 5 0 :   i n   t e s t _ i n v a l i d _ p r o v i d e r _ v a l u e _ f a i l s _ c l o s e d  
         c r e a t e _ d e f a u l t _ a n a l y z e r ( )  
 s r c \ i s o _ a s s i s t a n t \ r u n t i m e \ c o m p o s i t i o n . p y : 2 0 3 :   i n   c r e a t e _ d e f a u l t _ a n a l y z e r  
         f r o m   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r   i m p o r t   O l l a m a A d a p t e r  
 s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _   t e s t _ i n v a l i d _ o l l a m a _ u r l _ i s _ r e j e c t e d _ w i t h o u t _ l e a k i n g _ s e c r e t   _ _ _ _ _ _ _ _ _ _  
 t e s t s \ u n i t \ t e s t _ c o n f i g _ s a f e t y . p y : 1 5 2 :   i n   t e s t _ i n v a l i d _ o l l a m a _ u r l _ i s _ r e j e c t e d _ w i t h o u t _ l e a k i n g _ s e c r e t  
         A I C l i e n t ( )  
 s r c \ i s o _ a s s i s t a n t \ a i \ c l i e n t . p y : 1 3 8 :   i n   _ _ i n i t _ _  
         s e l f . p r o v i d e r :   A b s t r a c t L L M P r o v i d e r   =   p r o v i d e r   o r   s e l f . _ r e s o l v e _ p r o v i d e r ( )  
                                                                                                           ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 s r c \ i s o _ a s s i s t a n t \ a i \ c l i e n t . p y : 1 5 9 :   i n   _ r e s o l v e _ p r o v i d e r  
         f r o m   i s o _ a s s i s t a n t . a i . o l l a m a _ p r o v i d e r   i m p o r t   O l l a m a P r o v i d e r  
 s r c \ i s o _ a s s i s t a n t \ a i \ o l l a m a _ p r o v i d e r . p y : 1 6 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 _ _ _ _ _ _ _ _ _ _ _ _ _ _   t e s t _ a i _ c o n f i g u r a t i o n _ c h e c k _ d o e s _ n o t _ u s e _ n e t w o r k   _ _ _ _ _ _ _ _ _ _ _ _ _ _ _  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ i m p o r t l i b \ _ _ i n i t _ _ . p y : 8 8 :   i n   i m p o r t _ m o d u l e  
         r e t u r n   _ b o o t s t r a p . _ g c d _ i m p o r t ( n a m e [ l e v e l : ] ,   p a c k a g e ,   l e v e l )  
                       ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 s r c \ i s o _ a s s i s t a n t \ l l m \ o l l a m a _ a d a p t e r . p y : 1 8 :   i n   < m o d u l e >  
         i m p o r t   h t t p x  
 E       M o d u l e N o t F o u n d E r r o r :   N o   m o d u l e   n a m e d   ' h t t p x '  
  
 T h e   a b o v e   e x c e p t i o n   w a s   t h e   d i r e c t   c a u s e   o f   t h e   f o l l o w i n g   e x c e p t i o n :  
 t e s t s \ u n i t \ t e s t _ d i a g n o s t i c s _ s e r v i c e . p y : 3 6 9 :   i n   t e s t _ a i _ c o n f i g u r a t i o n _ c h e c k _ d o e s _ n o t _ u s e _ n e t w o r k  
         m o n k e y p a t c h . s e t a t t r (  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ s i t e - p a c k a g e s \ _ p y t e s t \ m o n k e y p a t c h . p y : 1 0 7 :   i n   d e r i v e _ i m p o r t p a t h  
         t a r g e t   =   r e s o l v e ( m o d u l e )  
                           ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^ ^  
 C : \ U s e r s \ h o m e \ A p p D a t a \ L o c a l \ P r o g r a m s \ P y t h o n \ P y t h o n 3 1 4 \ L i b \ s i t e - p a c k a g e s \ _ p y t e s t \ m o n k e y p a t c h . p y : 8 8 :   i n   r e s o l v e  
         r a i s e   I m p o r t E r r o r ( f " i m p o r t   e r r o r   i n   { u s e d } :   { e x } " )   f r o m   e x  
 E       I m p o r t E r r o r :   i m p o r t   e r r o r   i n   i s o _ a s s i s t a n t . l l m . o l l a m a _ a d a p t e r :   N o   m o d u l e   n a m e d   ' h t t p x '  
 = = = = = = = = = = = = = = = = = = = = = = = = = = =   s h o r t   t e s t   s u m m a r y   i n f o   = = = = = = = = = = = = = = = = = = = = = = = = = = =  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ m o c k _ p r o v i d e r _ f a i l s _ c l o s e d  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ u n s u p p o r t e d _ p r o v i d e r _ f a i l s _ c l o s e d  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ o l l a m a _ p r o v i d e r _ b u i l d s _ a n a l y z e r  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ o l l a m a _ r e q u i r e s _ b a s e _ u r l  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ o l l a m a _ r e q u i r e s _ m o d e l  
 F A I L E D   t e s t s / u n i t / r u n t i m e / t e s t _ d e f a u l t _ a n a l y z e r . p y : : t e s t _ i n v a l i d _ p r o v i d e r _ v a l u e _ f a i l s _ c l o s e d  
 F A I L E D   t e s t s / u n i t / t e s t _ c o n f i g _ s a f e t y . p y : : t e s t _ i n v a l i d _ o l l a m a _ u r l _ i s _ r e j e c t e d _ w i t h o u t _ l e a k i n g _ s e c r e t  
 F A I L E D   t e s t s / u n i t / t e s t _ d i a g n o s t i c s _ s e r v i c e . p y : : t e s t _ a i _ c o n f i g u r a t i o n _ c h e c k _ d o e s _ n o t _ u s e _ n e t w o r k  
 8   f a i l e d   i n   2 . 8 0 s  
 
```

## [LOG] 

Appendix: `appendices\C4_collect_only.txt`  
SHA-256: `6BB0281A5F77CCE62540CA63556A42EE59F4BC0D27F045B2CB39272058589F7D`

```
﻿tests/unit/analysis/test_analyzer_adapter.py::test_satisfies_document_analyzer_protocol
tests/unit/analysis/test_analyzer_adapter.py::test_uses_filename_from_context
tests/unit/analysis/test_analyzer_adapter.py::test_falls_back_to_configured_filename
tests/unit/analysis/test_analyzer_adapter.py::test_findings_pass_handler_traceability_validation
tests/unit/analysis/test_analyzer_adapter.py::test_empty_chunks_no_llm_call
tests/unit/analysis/test_analyzer_adapter.py::test_absolute_offsets_preserved
tests/unit/analysis/test_analyzer_adapter.py::test_context_filename_rejects_blank
tests/unit/analysis/test_contracts.py::test_ref_rejects_end_not_greater_than_start
tests/unit/analysis/test_contracts.py::test_ref_rejects_blank_quote
tests/unit/analysis/test_contracts.py::test_ref_forbids_extra_fields
tests/unit/analysis/test_contracts.py::test_finding_requires_at_least_one_source_ref
tests/unit/analysis/test_contracts.py::test_finding_rejects_blank_statement
tests/unit/analysis/test_contracts.py::test_finding_rejects_unknown_category
tests/unit/analysis/test_contracts.py::test_result_rejects_duplicate_finding_ids
tests/unit/analysis/test_contracts.py::test_insufficient_context_must_not_have_findings
tests/unit/analysis/test_contracts.py::test_result_forbids_extra_fields
tests/unit/analysis/test_contracts.py::test_result_is_json_serializable
tests/unit/analysis/test_contracts.py::test_input_builds_from_chunk_batch
tests/unit/analysis/test_contracts.py::test_input_rejects_blank_filename
tests/unit/analysis/test_engine.py::test_single_chunk_single_finding
tests/unit/analysis/test_engine.py::test_absolute_offsets_from_chunk_start
tests/unit/analysis/test_engine.py::test_empty_findings_array_is_valid
tests/unit/analysis/test_engine.py::test_multiple_chunks_aggregate
tests/unit/analysis/test_engine.py::test_empty_chunks_return_insufficient_context_without_llm
tests/unit/analysis/test_engine.py::test_oversized_chunk_is_skipped_with_warning
tests/unit/analysis/test_engine.py::test_provider_timeout_wrapped
tests/unit/analysis/test_engine.py::test_invalid_json_raises_response_error
tests/unit/analysis/test_engine.py::test_empty_response_raises_response_error
tests/unit/analysis/test_engine.py::test_schema_violation_raises_response_error
tests/unit/analysis/test_engine.py::test_quote_mismatch_rejected_as_warning
tests/unit/analysis/test_engine.py::test_out_of_range_offset_rejected_as_warning
tests/unit/analysis/test_engine.py::test_unknown_requirement_ref_dropped_with_warning
tests/unit/analysis/test_engine.py::test_requirement_refs_disabled_without_catalog
tests/unit/analysis/test_engine.py::test_document_text_is_framed_as_untrusted
tests/unit/analysis/test_engine.py::test_document_delimiters_cannot_break_untrusted_framing
tests/unit/analysis/test_engine.py::test_request_uses_configured_model_and_temperature
tests/unit/analysis/test_engine.py::test_requires_llm_client
tests/unit/analysis/test_engine.py::test_requires_model
tests/unit/analysis/test_persistence.py::test_save_and_get_roundtrip
tests/unit/analysis/test_persistence.py::test_list_for_project
tests/unit/analysis/test_persistence.py::test_project_isolation
tests/unit/analysis/test_persistence.py::test_save_requires_project_id
tests/unit/analysis/test_persistence.py::test_model_table_exists
tests/unit/analysis/test_profile.py::test_default_profile_uses_existing_catalog
tests/unit/analysis/test_profile.py::test_default_profile_identity
tests/unit/analysis/test_profile.py::test_profile_is_immutable
tests/unit/analysis/test_profile.py::test_profile_instructions_mention_untrusted_data
tests/unit/analysis/test_profile.py::test_empty_catalog_is_supported_without_fabrication
tests/unit/analysis/test_profile.py::test_custom_catalog_override
tests/unit/analysis/test_profile.py::test_load_known_version
tests/unit/analysis/test_profile.py::test_load_unknown_version_raises
tests/unit/analysis/test_profile.py::test_profile_version_is_configurable
tests/unit/automation/bootstrap/test_bootstrap.py::test_default_registry_contains_all_tasks
tests/unit/automation/bootstrap/test_bootstrap.py::test_registries_are_independent
tests/unit/automation/bootstrap/test_bootstrap.py::test_create_runtime_shares_registry
tests/unit/automation/bootstrap/test_bootstrap.py::test_run_minimal_workflow_success
tests/unit/automation/bootstrap/test_bootstrap.py::test_invalid_workflow_raises
tests/unit/automation/execution/test_input_resolver.py::test_resolve_string_literal
tests/unit/automation/execution/test_input_resolver.py::test_resolve_integer_literal
tests/unit/automation/execution/test_input_resolver.py::test_resolve_boolean_literal
tests/unit/automation/execution/test_input_resolver.py::test_resolve_float_literal
tests/unit/automation/execution/test_input_resolver.py::test_resolve_none_literal
tests/unit/automation/execution/test_input_resolver.py::test_resolve_nested_list_literal
tests/unit/automation/execution/test_input_resolver.py::test_resolve_nested_mapping_literal
tests/unit/automation/execution/test_input_resolver.py::test_frozen_mappingproxy_thawed_to_dict
tests/unit/automation/execution/test_input_resolver.py::test_original_frozen_value_unchanged
tests/unit/automation/execution/test_input_resolver.py::test_resolve_node_output_reference
tests/unit/automation/execution/test_input_resolver.py::test_resolve_node_output_from_multiple_upstream_nodes
tests/unit/automation/execution/test_input_resolver.py::test_missing_node_output_raises
tests/unit/automation/execution/test_input_resolver.py::test_missing_output_field_raises
tests/unit/automation/execution/test_input_resolver.py::test_invalid_node_output_raises
tests/unit/automation/execution/test_input_resolver.py::test_resolve_returns_expected_input_model
tests/unit/automation/execution/test_input_resolver.py::test_missing_required_input_field_raises
tests/unit/automation/execution/test_input_resolver.py::test_invalid_literal_type_raises
tests/unit/automation/execution/test_input_resolver.py::test_pydantic_validation_error_wrapped_with_cause
tests/unit/automation/execution/test_input_resolver.py::test_default_values_for_unmapped_optional_fields
tests/unit/automation/execution/test_input_resolver.py::test_default_values_for_unmapped_optional_fields_with_defaults
tests/unit/automation/execution/test_input_resolver.py::test_resolver_does_not_mutate_compiled_node_mapping
tests/unit/automation/execution/test_input_resolver.py::test_resolver_does_not_mutate_node_outputs
tests/unit/automation/execution/test_input_resolver.py::test_repeated_calls_do_not_share_mutable_resolved_data
tests/unit/automation/execution/test_input_resolver.py::test_resolver_does_not_invoke_handler
tests/unit/automation/execution/test_input_resolver.py::test_resolver_does_not_access_registry
tests/unit/automation/execution/test_input_resolver.py::test_resolve_external_input_from_pydantic_model
tests/unit/automation/execution/test_input_resolver.py::test_resolve_external_input_from_dict
tests/unit/automation/execution/test_input_resolver.py::test_missing_external_input_key_raises
tests/unit/automation/execution/test_input_resolver.py::test_none_external_inputs_raises
tests/unit/automation/execution/test_input_resolver.py::test_missing_external_input_field_raises
tests/unit/automation/execution/test_input_resolver.py::test_missing_external_input_field_dict_raises
tests/unit/automation/execution/test_input_resolver.py::test_external_input_resolver_does_not_mutate_external_inputs
tests/unit/automation/execution/test_observer_contracts.py::test_observer_error_immutable_and_fields
tests/unit/automation/execution/test_observer_contracts.py::test_observer_error_optional_node_id
tests/unit/automation/execution/test_observer_contracts.py::test_dummy_observer_is_protocol_instance
tests/unit/automation/execution/test_observer_integration.py::test_executor_without_observer_has_no_observer_errors
tests/unit/automation/execution/test_observer_integration.py::test_callback_order_on_success
tests/unit/automation/execution/test_observer_integration.py::test_workflow_and_node_identifiers
tests/unit/automation/execution/test_observer_integration.py::test_task_run_id_available_and_distinct_per_node
tests/unit/automation/execution/test_observer_integration.py::test_observer_failure_on_workflow_start_isolated
tests/unit/automation/execution/test_observer_integration.py::test_observer_failure_on_node_start_isolated
tests/unit/automation/execution/test_observer_integration.py::test_observer_failure_on_node_success_isolated
tests/unit/automation/execution/test_observer_integration.py::test_observer_failure_on_node_failure_preserves_original_error
tests/unit/automation/execution/test_observer_integration.py::test_observer_failure_on_workflow_finish_still_reported
tests/unit/automation/execution/test_observer_integration.py::test_multiple_observer_failures_accumulate_including_finish
tests/unit/automation/execution/test_observer_integration.py::test_resolution_failure_reports_resolution_stage_without_context
tests/unit/automation/execution/test_observer_integration.py::test_handler_failure_reports_execution_stage
tests/unit/automation/execution/test_observer_integration.py::test_output_validation_failure_reports_execution_stage
tests/unit/automation/execution/test_observer_integration.py::test_original_error_and_observer_errors_coexist
tests/unit/automation/execution/test_observer_integration.py::test_execution_result_observer_errors_default_empty
tests/unit/automation/execution/test_observer_integration.py::test_execution_result_observer_errors_is_immutable_tuple
tests/unit/automation/execution/test_sequential_executor.py::test_single_node_workflow_succeeds
tests/unit/automation/execution/test_sequential_executor.py::test_multi_node_workflow_succeeds
tests/unit/automation/execution/test_sequential_executor.py::test_handler_receives_typed_input_model
tests/unit/automation/execution/test_sequential_executor.py::test_output_passed_to_next_node
tests/unit/automation/execution/test_sequential_executor.py::test_nodes_executed_in_execution_order
tests/unit/automation/execution/test_sequential_executor.py::test_independent_nodes_executed_sequentially
tests/unit/automation/execution/test_sequential_executor.py::test_handler_error_marks_failed
tests/unit/automation/execution/test_sequential_executor.py::test_subsequent_nodes_not_executed_after_error
tests/unit/automation/execution/test_sequential_executor.py::test_resolver_error_marks_workflow_failed
tests/unit/automation/execution/test_sequential_executor.py::test_handler_exception_preserves_type
tests/unit/automation/execution/test_sequential_executor.py::test_wrong_output_type_not_saved
tests/unit/automation/execution/test_sequential_executor.py::test_empty_workflow
tests/unit/automation/execution/test_sequential_executor.py::test_compiled_plan_not_modified
tests/unit/automation/execution/test_sequential_executor.py::test_resolver_error_leaves_node_pending
tests/unit/automation/execution/test_sequential_executor.py::test_registry_error_marks_workflow_failed
tests/unit/automation/execution/test_sequential_executor.py::test_diagnostic_error_info_recorded
tests/unit/automation/execution/test_sequential_executor.py::test_resolver_diagnostic_error_info_recorded
tests/unit/automation/execution/test_sequential_executor.py::test_execution_order_matches_plan_execution_order
tests/unit/automation/execution/test_sequential_executor.py::test_resolver_failure_node_id_populated
tests/unit/automation/execution/test_sequential_executor.py::test_registry_failure_node_id_populated
tests/unit/automation/execution/test_sequential_executor.py::test_handler_failure_node_id_populated
tests/unit/automation/execution/test_sequential_executor.py::test_partial_outputs_survive_later_failure
tests/unit/automation/execution/test_sequential_executor.py::test_failed_node_output_excluded
tests/unit/automation/execution/test_sequential_executor.py::test_node_outputs_immutable
tests/unit/automation/execution/test_sequential_executor.py::test_node_outputs_defensive_copy
tests/unit/automation/execution/test_sequential_executor.py::test_repeated_execution_independent_runs
tests/unit/automation/execution/test_sequential_executor.py::test_different_workflow_runs_no_cross_contamination
tests/unit/automation/execution/test_sequential_executor.py::test_failure_isolation_subsequent_run_unaffected
tests/unit/automation/execution/test_sequential_executor.py::test_keyboard_interrupt_not_swallowed
tests/unit/automation/execution/test_sequential_executor.py::test_system_exit_not_swallowed
tests/unit/automation/execution/test_sequential_executor.py::test_failure_before_workflow_initialization_propagates
tests/unit/automation/execution/test_sequential_executor.py::test_external_input_injected_into_handler
tests/unit/automation/execution/test_sequential_executor.py::test_external_input_missing_key_marks_failed
tests/unit/automation/execution/test_sequential_executor.py::test_external_inputs_not_in_compiled_plan_nodes
tests/unit/automation/execution/test_sequential_executor.py::test_execute_without_external_inputs_still_works
tests/unit/automation/execution/test_sequential_executor.py::test_compiled_plan_reusable_across_executions_with_different_external_inputs
tests/unit/automation/execution/test_sequential_executor.py::test_error_message_does_not_contain_raw_external_input_values
tests/unit/automation/execution/test_state.py::test_workflow_run_status_values
tests/unit/automation/execution/test_state.py::test_node_run_status_values
tests/unit/automation/execution/test_state.py::test_node_execution_state_defaults
tests/unit/automation/execution/test_state.py::test_node_execution_state_is_frozen
tests/unit/automation/execution/test_state.py::test_node_execution_state_equality
tests/unit/automation/execution/test_state.py::test_node_execution_state_naive_started_at_rejected
tests/unit/automation/execution/test_state.py::test_node_execution_state_naive_finished_at_rejected
tests/unit/automation/execution/test_state.py::test_node_execution_state_aware_started_at_normalized_to_utc
tests/unit/automation/execution/test_state.py::test_node_execution_state_aware_finished_at_normalized_to_utc
tests/unit/automation/execution/test_state.py::test_node_execution_state_none_timestamps_stay_none
tests/unit/automation/execution/test_state.py::test_from_plan_creates_all_nodes_pending
tests/unit/automation/execution/test_state.py::test_from_plan_accepts_string_run_id
tests/unit/automation/execution/test_state.py::test_from_plan_is_independent_of_plan
tests/unit/automation/execution/test_state.py::test_node_state_returns_tracked_state
tests/unit/automation/execution/test_state.py::test_node_state_unknown_node_raises_key_error
tests/unit/automation/execution/test_state.py::test_workflow_execution_state_is_frozen
tests/unit/automation/execution/test_state.py::test_direct_construction_copies_nodes_mapping
tests/unit/automation/execution/test_state.py::test_direct_construction_validates_key_matches_node_id
tests/unit/automation/execution/test_state.py::test_direct_creation_sets_created_at
tests/unit/automation/execution/test_state.py::test_direct_construction_copies_execution_order
tests/unit/automation/execution/test_state.py::test_original_state_unchanged_after_transition
tests/unit/automation/execution/test_state.py::test_start_workflow_transitions_pending_to_running
tests/unit/automation/execution/test_state.py::test_start_workflow_twice_raises
tests/unit/automation/execution/test_state.py::test_start_workflow_from_terminal_raises
tests/unit/automation/execution/test_state.py::test_complete_workflow_transitions_running_to_succeeded
tests/unit/automation/execution/test_state.py::test_complete_workflow_not_running_raises
tests/unit/automation/execution/test_state.py::test_complete_workflow_with_pending_nodes_raises
tests/unit/automation/execution/test_state.py::test_complete_workflow_with_running_nodes_raises
tests/unit/automation/execution/test_state.py::test_complete_workflow_with_failed_nodes_raises
tests/unit/automation/execution/test_state.py::test_complete_workflow_with_skipped_nodes_raises
tests/unit/automation/execution/test_state.py::test_complete_workflow_all_nodes_succeeded
tests/unit/automation/execution/test_state.py::test_complete_workflow_from_terminal_raises
tests/unit/automation/execution/test_state.py::test_fail_workflow_transitions_running_to_failed
tests/unit/automation/execution/test_state.py::test_fail_workflow_from_pending_raises
tests/unit/automation/execution/test_state.py::test_fail_workflow_from_terminal_raises
tests/unit/automation/execution/test_state.py::test_start_node_while_workflow_pending_raises
tests/unit/automation/execution/test_state.py::test_start_node_after_workflow_succeeded_raises
tests/unit/automation/execution/test_state.py::test_start_node_after_workflow_failed_raises
tests/unit/automation/execution/test_state.py::test_start_node_transitions_pending_to_running
tests/unit/automation/execution/test_state.py::test_start_node_not_pending_raises
tests/unit/automation/execution/test_state.py::test_complete_node_transitions_running_to_succeeded
tests/unit/automation/execution/test_state.py::test_complete_node_not_running_raises
tests/unit/automation/execution/test_state.py::test_complete_node_after_workflow_complete_raises
tests/unit/automation/execution/test_state.py::test_fail_node_transitions_running_to_failed
tests/unit/automation/execution/test_state.py::test_fail_node_from_pending_raises
tests/unit/automation/execution/test_state.py::test_fail_node_after_workflow_failed_raises
tests/unit/automation/execution/test_state.py::test_skip_node_transitions_pending_to_skipped
tests/unit/automation/execution/test_state.py::test_skip_node_not_pending_raises
tests/unit/automation/execution/test_state.py::test_start_without_timestamp_uses_utc_now
tests/unit/automation/execution/test_state.py::test_timestamp_must_be_timezone_aware
tests/unit/automation/execution/test_state.py::test_aware_timestamp_normalized_to_utc
tests/unit/automation/execution/test_state.py::test_created_at_is_utc
tests/unit/automation/execution/test_state.py::test_finished_at_set_on_complete
tests/unit/automation/execution/test_state.py::test_finished_at_set_on_fail
tests/unit/automation/execution/test_state.py::test_workflow_execution_state_naive_created_at_rejected
tests/unit/automation/execution/test_state.py::test_workflow_execution_state_naive_started_at_rejected
tests/unit/automation/execution/test_state.py::test_workflow_execution_state_naive_finished_at_rejected
tests/unit/automation/execution/test_state.py::test_workflow_execution_state_aware_created_at_normalized_to_utc
tests/unit/automation/execution/test_state.py::test_workflow_execution_state_aware_started_at_normalized_to_utc
tests/unit/automation/execution/test_state.py::test_workflow_execution_state_created_at_none_initialized_to_utc
tests/unit/automation/execution/test_state.py::test_invalid_execution_state_transition_error_inheritance
tests/unit/automation/execution/test_state.py::test_invalid_execution_state_transition_error_attributes
tests/unit/automation/execution/test_state.py::test_build_context_returns_execution_context
tests/unit/automation/execution/test_state.py::test_build_context_with_correlation_id
tests/unit/automation/execution/test_state.py::test_execution_result_succeeded_no_error_accepted
tests/unit/automation/execution/test_state.py::test_execution_result_failed_with_error_accepted
tests/unit/automation/execution/test_state.py::test_execution_result_partial_failed_with_outputs_accepted
tests/unit/automation/execution/test_state.py::test_execution_result_empty_successful_accepted
tests/unit/automation/execution/test_state.py::test_execution_result_succeeded_with_error_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_failed_without_error_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_output_for_pending_node_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_output_for_failed_node_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_succeeded_missing_output_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_pending_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_running_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_failed_missing_succeeded_node_output_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_failed_all_outputs_accepted
tests/unit/automation/execution/test_state.py::test_execution_result_failed_partial_outputs_missing_success_node_rejected
tests/unit/automation/execution/test_state.py::test_execution_result_output_for_unknown_node_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_type_enum_values
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_type_serializes_to_string
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_valid
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_negative_index_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_empty_text_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_whitespace_text_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_negative_start_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_end_not_greater_than_start_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_end_less_than_start_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_offset_span_mismatch_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_input_extra_field_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_valid
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_empty_chunks
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_empty_filename_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_blank_filename_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_extra_field_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_chunk_index_not_sequential_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_chunk_index_not_starting_at_zero_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_chunks_not_ordered_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_valid
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_empty_id_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_blank_id_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_empty_statement_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_invalid_type_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_empty_source_filename_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_negative_chunk_index_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_end_not_greater_than_start_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_empty_quote_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_confidence_above_one_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_confidence_below_zero_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_confidence_none_allowed
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_confidence_boundary_values
tests/unit/automation/tasks/test_document_analysis_handler.py::test_finding_extra_field_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_output_valid
tests/unit/automation/tasks/test_document_analysis_handler.py::test_output_finding_count_mismatch_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_output_negative_finding_count_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_output_negative_analyzed_chunk_count_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_output_findings_not_ordered_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_output_extra_field_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_task_metadata_fields
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_empty_document
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_no_findings
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_with_findings
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_analyzer_error_wrapped
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_finding_wrong_filename_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_finding_unknown_chunk_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_finding_offset_outside_chunk_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_finding_wrong_quote_rejected
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_analyzer_receives_chunks
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_missing_analyzer_raises_error
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_configured_analyzer_no_findings
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_analyzer_error_preserves_cause
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_output_matches_declared_schema
tests/unit/automation/tasks/test_document_analysis_handler.py::test_handler_invalid_finding_from_dict
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunking_output_and_analysis_input_share_same_chunk_type
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_rejects_extra_field
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_output_rejects_extra_field
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunking_output_rejects_extra_field
tests/unit/automation/tasks/test_document_analysis_handler.py::test_analysis_input_rejects_invalid_chunk
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_model_rejects_blank_text
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_model_rejects_invalid_offsets
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_batch_valid
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_batch_empty
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_batch_default_empty
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_batch_rejects_invalid_chunk
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_batch_rejects_extra_field
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_batch_rejects_non_sequential_index
tests/unit/automation/tasks/test_document_analysis_handler.py::test_chunk_batch_rejects_out_of_order_offsets
tests/unit/automation/tasks/test_document_extraction_handler.py::test_input_model_valid
tests/unit/automation/tasks/test_document_extraction_handler.py::test_input_model_missing_filename
tests/unit/automation/tasks/test_document_extraction_handler.py::test_input_model_missing_content_b64
tests/unit/automation/tasks/test_document_extraction_handler.py::test_input_model_extra_field_rejected
tests/unit/automation/tasks/test_document_extraction_handler.py::test_output_model_valid
tests/unit/automation/tasks/test_document_extraction_handler.py::test_output_model_defaults
tests/unit/automation/tasks/test_document_extraction_handler.py::test_task_metadata_fields
tests/unit/automation/tasks/test_document_extraction_handler.py::test_task_metadata_version_semver
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_pdf_extraction_success
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_docx_extraction_success
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_xlsx_extraction_success
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_invalid_base64_rejected
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_unsupported_extension_rejected
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_corrupted_document_rejected
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_empty_content_rejected
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_output_matches_declared_schema
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_receives_execution_context
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_with_correlation_id
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_exact_limit_accepted
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_padding_single_accepted
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_padding_double_accepted
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_one_byte_over_rejected
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_exceeds_after_decode_rejected
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_excessive_base64_rejected_before_decode
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_extractor_not_called_when_size_exceeded
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_normal_pdf_still_works
tests/unit/automation/tasks/test_document_extraction_handler.py::test_handler_invalid_base64_still_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_valid
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_empty_filename_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_blank_filename_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_negative_chunk_size_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_zero_chunk_size_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_negative_overlap_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_overlap_ge_chunk_size_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_input_extra_field_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_valid
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_chunk_count_mismatch_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_chunk_start_ge_end_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_character_count_mismatch_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_extra_field_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_original_character_count_negative_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_is_empty_true_with_chunks_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_is_empty_false_no_chunks_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_chunk_index_non_sequential_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_offsets_exceed_original_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_chunks_not_ordered_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_full_coverage_with_overlap
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_gap_at_beginning_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_gap_between_chunks_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_gap_at_end_rejected
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_single_chunk_full_coverage
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_output_model_empty_result_for_whitespace_only
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_empty_input
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_whitespace_only_input
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_text_shorter_than_chunk_size
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_text_exactly_chunk_size
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_first_chunk_starts_at_zero
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_last_chunk_ends_at_text_length
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_chunk_indices_sequential
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_character_counts_match
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_substring_correspondence
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_no_missing_characters
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_deterministic
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_paragraph_boundary_expected_offset
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_line_boundary_expected_offset
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_sentence_boundary_expected_offset
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_word_boundary_expected_offset
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_hard_boundary_expected_offset
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_paragraph_boundary_preferred_over_hard
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_boundary_reduced_chunk_with_overlap
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_chunk_length_smaller_than_overlap
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_guaranteed_forward_progress
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_no_infinite_loop
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_source_coverage_complete
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_deterministic_large_overlap
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_unicode_text
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_very_long_text
tests/unit/automation/tasks/test_document_text_chunking_handler.py::test_handler_very_large_text_no_per_character_array
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_input_model_valid
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_input_model_missing_filename
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_input_model_missing_raw_text
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_input_model_extra_field_rejected
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_input_model_wrong_type_rejected
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_output_model_valid
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_output_model_defaults
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_task_metadata_fields
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_crlf_normalized
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_cr_normalized
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_trailing_spaces_removed_per_line
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_trailing_tabs_removed_per_line
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_empty_lines_collapsed
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_empty_lines_collapsed_exactly_three
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_empty_lines_preserved_when_two
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_leading_trailing_whitespace_removed
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_case_preserved
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_punctuation_preserved
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_content_lines_preserved
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_counters_correct
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_empty_source_text
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_text_becomes_empty_after_normalization
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_only_newlines_collapsed_and_stripped
tests/unit/automation/tasks/test_document_text_preparation_handler.py::test_handler_output_matches_declared_schema
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_one_chunk_one_finding
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_one_chunk_multiple_findings
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_multiple_chunks_findings_from_each
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_local_to_absolute_offset_conversion
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_source_filename_and_chunk_index_preserved
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_source_quote_matches_chunk_text
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_confidence_handling
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_empty_findings_array
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_empty_input_chunks_zero_llm_calls
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_deterministic_finding_ids_and_order
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_llm_request_has_model_and_temperature
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_invalid_json_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_response_without_findings_field_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_findings_not_a_list_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_unknown_finding_type_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_missing_required_field_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_empty_statement_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_negative_local_start_offset_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_local_end_not_greater_than_start_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_local_end_beyond_chunk_bounds_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_source_quote_mismatch_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_confidence_below_zero_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_confidence_above_one_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_empty_llm_response_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_llm_client_error_wrapped
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_llm_client_error_preserves_cause
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_no_network_access
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_implements_document_analyzer_protocol
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_constructor_rejects_empty_model
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_constructor_rejects_empty_filename
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_instances_are_independent
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_request_system_contains_system_instructions
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_request_prompt_contains_document_and_chunk_info
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_chunk_text_not_in_system_prompt
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_response_with_empty_findings_array_passes
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_bool_offset_rejected
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_float_offset_rejected
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_whitespace_only_statement_raises
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_document_chunk_rejects_empty_text
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_document_chunk_rejects_whitespace_text
tests/unit/automation/tasks/test_llm_document_analyzer.py::test_document_finding_validation_error_wrapped
tests/unit/automation/test_task_registry.py::test_successful_registration_and_lookup
tests/unit/automation/test_task_registry.py::test_duplicate_registration_raises
tests/unit/automation/test_task_registry.py::test_unknown_task_error
tests/unit/automation/test_task_registry.py::test_unknown_version_error
tests/unit/automation/test_task_registry.py::test_output_validation_failure
tests/unit/automation/test_task_registry.py::test_input_validation_success
tests/unit/automation/test_task_registry.py::test_input_schema_validation_error
tests/unit/automation/test_task_registry.py::test_output_schema_validation_error
tests/unit/automation/test_task_registry.py::test_invalid_task_metadata
tests/unit/automation/test_task_registry.py::test_handler_contract_enforcement
tests/unit/automation/test_task_registry.py::test_retry_policy_validation
tests/unit/automation/test_task_registry.py::test_safe_metadata_listing
tests/unit/automation/workflow/test_compiler.py::test_valid_workflow_compiles
tests/unit/automation/workflow/test_compiler.py::test_compiled_plan_is_deeply_immutable
tests/unit/automation/workflow/test_compiler.py::test_compilation_is_deterministic
tests/unit/automation/workflow/test_compiler.py::test_compilation_deterministic_regardless_of_input_ordering
tests/unit/automation/workflow/test_compiler.py::test_invalid_workflow_cannot_compile
tests/unit/automation/workflow/test_compiler.py::test_compilation_never_invokes_task_handlers
tests/unit/automation/workflow/test_compiler.py::test_compiled_plan_contains_no_handler_objects
tests/unit/automation/workflow/test_compiler.py::test_compilation_error_is_workflow_error
tests/unit/automation/workflow/test_compiler.py::test_registry_isolation
tests/unit/automation/workflow/test_compiler.py::test_changing_source_workflow_after_compile_does_not_affect_plan
tests/unit/automation/workflow/test_compiler.py::test_changing_source_literal_value_after_compile_does_not_affect_plan
tests/unit/automation/workflow/test_compiler.py::test_changing_source_mapping_after_compile_does_not_affect_plan
tests/unit/automation/workflow/test_compiler.py::test_plan_mapping_entry_cannot_be_replaced
tests/unit/automation/workflow/test_compiler.py::test_plan_literal_value_list_cannot_be_mutated
tests/unit/automation/workflow/test_compiler.py::test_plan_literal_value_dict_cannot_be_mutated
tests/unit/automation/workflow/test_compiler.py::test_compiled_plan_does_not_share_mutable_literal_references
tests/unit/automation/workflow/test_compiler.py::test_changing_source_dict_after_compile_does_not_affect_plan
tests/unit/automation/workflow/test_compiler.py::test_changing_source_nested_list_after_compile_does_not_affect_plan
tests/unit/automation/workflow/test_compiler.py::test_node_output_reference_copied_independently
tests/unit/automation/workflow/test_dag_validation.py::test_valid_task_type_and_version_lookup
tests/unit/automation/workflow/test_dag_validation.py::test_unknown_task_type_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_unknown_task_version_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_errors_share_workflow_error_base
tests/unit/automation/workflow/test_dag_validation.py::test_valid_dependency_edge
tests/unit/automation/workflow/test_dag_validation.py::test_missing_source_node_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_missing_target_node_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_simple_linear_workflow
tests/unit/automation/workflow/test_dag_validation.py::test_branching_workflow
tests/unit/automation/workflow/test_dag_validation.py::test_independent_nodes_lexicographic_order
tests/unit/automation/workflow/test_dag_validation.py::test_cycle_detected
tests/unit/automation/workflow/test_dag_validation.py::test_longer_cycle_detected
tests/unit/automation/workflow/test_dag_validation.py::test_self_edge_rejected_by_validator
tests/unit/automation/workflow/test_dag_validation.py::test_duplicate_node_ids_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_duplicate_edges_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_empty_graph_is_valid
tests/unit/automation/workflow/test_dag_validation.py::test_deterministic_topological_ordering_regardless_of_input_order
tests/unit/automation/workflow/test_dag_validation.py::test_external_input_reference_valid_with_declaration
tests/unit/automation/workflow/test_dag_validation.py::test_external_input_reference_without_declaration_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_external_input_reference_unknown_key_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_external_input_reference_type_mismatch_rejected
tests/unit/automation/workflow/test_dag_validation.py::test_workflow_with_external_inputs_compiles
tests/unit/automation/workflow/test_input_mapping.py::test_valid_literal_mapping
tests/unit/automation/workflow/test_input_mapping.py::test_invalid_literal_type
tests/unit/automation/workflow/test_input_mapping.py::test_valid_upstream_output_reference
tests/unit/automation/workflow/test_input_mapping.py::test_unknown_source_node_in_mapping
tests/unit/automation/workflow/test_input_mapping.py::test_reference_to_non_ancestor_node
tests/unit/automation/workflow/test_input_mapping.py::test_unknown_output_field
tests/unit/automation/workflow/test_input_mapping.py::test_unknown_target_input_field
tests/unit/automation/workflow/test_input_mapping.py::test_missing_required_input_field
tests/unit/automation/workflow/test_input_mapping.py::test_incompatible_source_and_target_types
tests/unit/automation/workflow/test_input_mapping.py::test_mapping_errors_share_workflow_error_base
tests/unit/automation/workflow/test_input_mapping.py::test_validation_accepts_list_str_literal
tests/unit/automation/workflow/test_input_mapping.py::test_validation_accepts_dict_str_int_literal
tests/unit/automation/workflow/test_input_mapping.py::test_validation_nested_list_dict_checked_correctly
tests/unit/automation/workflow/test_input_mapping.py::test_validation_rejects_incompatible_types
tests/unit/automation/workflow/test_input_mapping.py::test_validation_strict_validation_preserved
tests/unit/automation/workflow/test_workflow_errors.py::test_workflow_error_inherits_automation_error
tests/unit/automation/workflow/test_workflow_errors.py::test_all_workflow_errors_inherit_workflow_error
tests/unit/automation/workflow/test_workflow_errors.py::test_each_error_carries_a_useful_message
tests/unit/automation/workflow/test_workflow_errors.py::test_errors_are_catchable_through_common_base
tests/unit/automation/workflow/test_workflow_errors.py::test_errors_do_not_rely_on_generic_exception
tests/unit/automation/workflow/test_workflow_models.py::test_frozen_models_reject_field_assignment
tests/unit/automation/workflow/test_workflow_models.py::test_frozen_definition_rejects_field_assignment
tests/unit/automation/workflow/test_workflow_models.py::test_nodes_tuple_is_immutable
tests/unit/automation/workflow/test_workflow_models.py::test_input_mapping_is_immutable
tests/unit/automation/workflow/test_workflow_models.py::test_literal_value_list_is_deep_frozen
tests/unit/automation/workflow/test_workflow_models.py::test_literal_value_dict_is_deep_frozen
tests/unit/automation/workflow/test_workflow_models.py::test_valid_workflow_definition
tests/unit/automation/workflow/test_workflow_models.py::test_empty_workflow_id_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_whitespace_only_name_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_whitespace_only_description_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_invalid_workflow_version_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_blank_node_id_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_blank_task_type_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_blank_task_version_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_blank_edge_source_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_blank_edge_target_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_blank_node_output_reference_fields_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_blank_input_mapping_keys_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_duplicate_node_ids_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_unknown_fields_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_duplicate_edges_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_self_edge_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_invalid_input_mapping_model_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_input_mapping_missing_discriminator_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_node_output_reference_missing_field_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_accepts_none
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_accepts_bool
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_accepts_int
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_accepts_finite_float
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_accepts_str
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_accepts_list
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_accepts_nested_dict
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_source_list_independence
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_source_dict_independence
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_mapping_proxy_type_independent_copy
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_nested_list_inside_mapping_frozen
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_tuple
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_set
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_frozenset
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_bytearray
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_bytes
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_custom_object
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_non_str_dict_keys
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_whitespace_dict_key
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_nan
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_infinity
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_negative_infinity
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_cyclic_structure
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_rejects_cyclic_dict
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_idempotent_freeze
tests/unit/automation/workflow/test_workflow_models.py::test_literal_input_serialization_nested
tests/unit/automation/workflow/test_workflow_models.py::test_workflow_node_serialization
tests/unit/automation/workflow/test_workflow_models.py::test_workflow_definition_serialization
tests/unit/automation/workflow/test_workflow_models.py::test_input_mapping_literal_entry_serializes_as_dict
tests/unit/automation/workflow/test_workflow_models.py::test_input_mapping_node_output_entry_serializes_as_dict
tests/unit/automation/workflow/test_workflow_models.py::test_input_mapping_no_pydantic_model_instances
tests/unit/automation/workflow/test_workflow_models.py::test_input_mapping_serialization_python_mode
tests/unit/automation/workflow/test_workflow_models.py::test_input_mapping_serialization_json_mode
tests/unit/automation/workflow/test_workflow_models.py::test_serialization_does_not_mutate_frozen_model
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_field_valid
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_field_blank_name_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_field_extra_field_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_field_frozen
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_declaration_valid
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_declaration_duplicate_field_names_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_declaration_empty_default
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_declaration_extra_field_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_declaration_frozen
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_reference_valid
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_reference_blank_fields_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_reference_extra_field_rejected
tests/unit/automation/workflow/test_workflow_models.py::test_external_input_reference_frozen
tests/unit/automation/workflow/test_workflow_models.py::test_input_entry_accepts_external_input_reference
tests/unit/automation/workflow/test_workflow_models.py::test_input_entry_discriminates_external_input_reference
tests/unit/automation/workflow/test_workflow_models.py::test_input_entry_rejects_unknown_kind
tests/unit/automation/workflow/test_workflow_models.py::test_workflow_definition_external_inputs_optional
tests/unit/automation/workflow/test_workflow_models.py::test_workflow_definition_external_inputs_set
tests/unit/automation/workflow/test_workflow_models.py::test_workflow_definition_external_inputs_serialization
tests/unit/journey/test_journey_contracts.py::test_stage_order_excludes_j1_and_is_ordered
tests/unit/journey/test_journey_contracts.py::test_active_statuses_exclude_terminal_and_draft
tests/unit/journey/test_journey_contracts.py::test_stage_state_rejects_unexpected_fields
tests/unit/journey/test_journey_contracts.py::test_stage_state_invalid_enum_rejected
tests/unit/journey/test_journey_contracts.py::test_journey_state_roundtrip_json
tests/unit/journey/test_journey_contracts.py::test_journey_state_no_orm_fields
tests/unit/journey/test_journey_transitions.py::test_completed_is_terminal
tests/unit/journey/test_journey_transitions.py::test_running_can_wait_and_pause
tests/unit/journey/test_journey_transitions.py::test_failed_can_only_retry_or_cancel
tests/unit/journey/test_journey_transitions.py::test_stage_completed_and_skipped_terminal
tests/unit/journey/test_journey_transitions.py::test_stage_pending_can_run_or_skip
tests/unit/llm/test_contracts.py::test_llm_request_defaults
tests/unit/llm/test_contracts.py::test_llm_request_full_values
tests/unit/llm/test_contracts.py::test_llm_request_rejects_empty_prompt
tests/unit/llm/test_contracts.py::test_llm_request_rejects_bad_temperature
tests/unit/llm/test_contracts.py::test_llm_request_rejects_zero_max_tokens
tests/unit/llm/test_contracts.py::test_llm_response_defaults
tests/unit/llm/test_contracts.py::test_llm_response_full_values
tests/unit/llm/test_contracts.py::test_llm_response_rejects_empty_text
tests/unit/llm/test_contracts.py::test_llm_client_protocol_satisfied_by_duck_typing
tests/unit/llm/test_contracts.py::test_llm_client_protocol_rejects_missing_complete
tests/unit/llm/test_evaluation_dataset.py::test_dataset_files_exist
tests/unit/llm/test_evaluation_dataset.py::test_dataset_ids_unique
tests/unit/llm/test_evaluation_dataset.py::test_dataset_version_non_empty
tests/unit/llm/test_evaluation_dataset.py::test_filename_non_empty
tests/unit/llm/test_evaluation_dataset.py::test_source_text_non_empty
tests/unit/llm/test_evaluation_dataset.py::test_expected_findings_non_empty_list
tests/unit/llm/test_evaluation_dataset.py::test_dataset_minimum_findings
tests/unit/llm/test_evaluation_dataset.py::test_dataset_covers_all_finding_types
tests/unit/llm/test_evaluation_dataset.py::test_finding_required_fields
tests/unit/llm/test_evaluation_dataset.py::test_finding_type_valid
tests/unit/llm/test_evaluation_dataset.py::test_offsets_are_integers_not_bool
tests/unit/llm/test_evaluation_dataset.py::test_start_offset_non_negative
tests/unit/llm/test_evaluation_dataset.py::test_end_offset_gt_start_offset
tests/unit/llm/test_evaluation_dataset.py::test_end_offset_within_text_length
tests/unit/llm/test_evaluation_dataset.py::test_source_quote_exact_match
tests/unit/llm/test_evaluation_dataset.py::test_no_category_markers_in_source_text
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_matches_golden_dataset_perfectly
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_preserves_finding_types
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_preserves_source_filename
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_computes_absolute_offsets
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_rejects_empty_llm_response_text
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_rejects_invalid_json
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_rejects_missing_quote_match
tests/unit/llm/test_evaluation_dataset.py::test_analyzer_handles_empty_findings
tests/unit/llm/test_evaluation_dataset.py::test_fake_client_call_count
tests/unit/llm/test_evaluation_dataset.py::test_fake_client_request_history
tests/unit/llm/test_evaluation_dataset.py::test_fake_client_is_deterministic
tests/unit/llm/test_evaluation_dataset.py::test_multi_chunk_analyzer_regression
tests/unit/llm/test_evaluation_dataset.py::test_metrics_full_match
tests/unit/llm/test_evaluation_dataset.py::test_metrics_one_missed
tests/unit/llm/test_evaluation_dataset.py::test_metrics_one_extra
tests/unit/llm/test_evaluation_dataset.py::test_metrics_wrong_category
tests/unit/llm/test_evaluation_dataset.py::test_metrics_wrong_start_offset
tests/unit/llm/test_evaluation_dataset.py::test_metrics_wrong_end_offset
tests/unit/llm/test_evaluation_dataset.py::test_metrics_wrong_source_quote
tests/unit/llm/test_evaluation_dataset.py::test_metrics_one_expected_three_actual_same
tests/unit/llm/test_evaluation_dataset.py::test_metrics_two_expected_one_actual
tests/unit/llm/test_evaluation_dataset.py::test_metrics_both_empty
tests/unit/llm/test_evaluation_dataset.py::test_metrics_empty_expected_nonempty_actual
tests/unit/llm/test_evaluation_dataset.py::test_metrics_nonempty_expected_empty_actual
tests/unit/llm/test_evaluation_dataset.py::test_metrics_actual_order_independence
tests/unit/llm/test_evaluation_dataset.py::test_metrics_expected_order_independence
tests/unit/llm/test_exceptions.py::test_base_llm_error_is_exception
tests/unit/llm/test_exceptions.py::test_all_specialized_inherit_base
tests/unit/llm/test_exceptions.py::test_base_error_carry_message
tests/unit/llm/test_exceptions.py::test_configuration_error_message
tests/unit/llm/test_exceptions.py::test_provider_error_message
tests/unit/llm/test_exceptions.py::test_timeout_error_message
tests/unit/llm/test_exceptions.py::test_authentication_error_message
tests/unit/llm/test_exceptions.py::test_rate_limit_error_message
tests/unit/llm/test_exceptions.py::test_catch_specialized_as_base
tests/unit/llm/test_exceptions.py::test_catch_specialized_as_own_type
tests/unit/llm/test_exceptions.py::test_raises_and_chains
tests/unit/llm/test_exceptions.py::test_no_leakage_of_sensitive_content
tests/unit/llm/test_fake.py::test_fake_returns_expected_text
tests/unit/llm/test_fake.py::test_fake_response_is_llm_response
tests/unit/llm/test_fake.py::test_fake_satisfies_llm_client_protocol
tests/unit/llm/test_fake.py::test_call_count_increments
tests/unit/llm/test_fake.py::test_request_history_preserves_order
tests/unit/llm/test_fake.py::test_request_history_isolated_from_caller_mutation
tests/unit/llm/test_fake.py::test_request_history_returned_list_is_copy
tests/unit/llm/test_fake.py::test_returned_history_objects_are_deeply_isolated
tests/unit/llm/test_fake.py::test_original_request_mutation_after_complete_is_isolated
tests/unit/llm/test_fake.py::test_response_can_be_replaced_between_calls
tests/unit/llm/test_fake.py::test_configured_error_is_raised
tests/unit/llm/test_fake.py::test_configured_error_preserves_type
tests/unit/llm/test_fake.py::test_invalid_request_is_not_converted_to_success
tests/unit/llm/test_fake.py::test_clear_resets_history_and_count
tests/unit/llm/test_fake.py::test_instances_are_independent
tests/unit/llm/test_fake.py::test_fake_uses_no_network
tests/unit/llm/test_fake.py::test_fake_rejects_empty_response_text
tests/unit/llm/test_fake.py::test_set_response_rejects_empty_text
tests/unit/llm/test_fake.py::test_usage_is_returned
tests/unit/llm/test_fake.py::test_error_can_be_changed_after_construction
tests/unit/llm/test_fake.py::test_default_finish_reason_is_none_when_not_configured
tests/unit/llm/test_openai_adapter.py::test_implements_llm_client_protocol
tests/unit/llm/test_openai_adapter.py::test_uses_injected_client_without_creating_second
tests/unit/llm/test_openai_adapter.py::test_timeout_validation_positive
tests/unit/llm/test_openai_adapter.py::test_timeout_validation_zero_rejected
tests/unit/llm/test_openai_adapter.py::test_timeout_validation_negative_rejected
tests/unit/llm/test_openai_adapter.py::test_timeout_validation_nan_rejected
tests/unit/llm/test_openai_adapter.py::test_timeout_validation_inf_rejected
tests/unit/llm/test_openai_adapter.py::test_client_creation_error_wrapped
tests/unit/llm/test_openai_adapter.py::test_close_closes_own_client
tests/unit/llm/test_openai_adapter.py::test_close_does_not_close_injected_client
tests/unit/llm/test_openai_adapter.py::test_model_passed_correctly
tests/unit/llm/test_openai_adapter.py::test_prompt_passed_as_input
tests/unit/llm/test_openai_adapter.py::test_system_passed_as_instructions
tests/unit/llm/test_openai_adapter.py::test_system_not_concatenated_with_prompt
tests/unit/llm/test_openai_adapter.py::test_temperature_passed_correctly
tests/unit/llm/test_openai_adapter.py::test_max_tokens_mapped_to_max_output_tokens
tests/unit/llm/test_openai_adapter.py::test_system_none_instructions_absent
tests/unit/llm/test_openai_adapter.py::test_system_set_instructions_present
tests/unit/llm/test_openai_adapter.py::test_max_tokens_none_max_output_tokens_absent
tests/unit/llm/test_openai_adapter.py::test_max_tokens_set_max_output_tokens_present
tests/unit/llm/test_openai_adapter.py::test_both_optional_none_both_absent
tests/unit/llm/test_openai_adapter.py::test_both_optional_set_both_present
tests/unit/llm/test_openai_adapter.py::test_store_false
tests/unit/llm/test_openai_adapter.py::test_stream_false
tests/unit/llm/test_openai_adapter.py::test_stream_true_rejected_before_sdk_call
tests/unit/llm/test_openai_adapter.py::test_sdk_called_exactly_once
tests/unit/llm/test_openai_adapter.py::test_output_text_mapped_to_text
tests/unit/llm/test_openai_adapter.py::test_model_from_response
tests/unit/llm/test_openai_adapter.py::test_request_id_from_response
tests/unit/llm/test_openai_adapter.py::test_provider_is_openai
tests/unit/llm/test_openai_adapter.py::test_usage_tokens_mapped
tests/unit/llm/test_openai_adapter.py::test_missing_usage_handled
tests/unit/llm/test_openai_adapter.py::test_empty_response_rejected
tests/unit/llm/test_openai_adapter.py::test_unfinished_response_rejected
tests/unit/llm/test_openai_adapter.py::test_completed_response_finish_reason
tests/unit/llm/test_openai_adapter.py::test_api_timeout_error_mapped
tests/unit/llm/test_openai_adapter.py::test_authentication_error_mapped
tests/unit/llm/test_openai_adapter.py::test_rate_limit_error_mapped
tests/unit/llm/test_openai_adapter.py::test_api_connection_error_mapped
tests/unit/llm/test_openai_adapter.py::test_api_status_error_mapped
tests/unit/llm/test_openai_adapter.py::test_original_exception_preserved_as_cause
tests/unit/llm/test_openai_adapter.py::test_error_message_no_api_key
tests/unit/llm/test_openai_adapter.py::test_error_message_no_prompt
tests/unit/llm/test_openai_adapter.py::test_unknown_sdk_error_mapped_to_provider_error
tests/unit/llm/test_openai_adapter.py::test_no_network_modules_imported
tests/unit/reports/test_export_renderers.py::test_pdf_has_all_sections_and_cyrillic
tests/unit/reports/test_export_renderers.py::test_pdf_long_quote_not_truncated
tests/unit/reports/test_export_renderers.py::test_pdf_without_coordinates_says_fragment_only
tests/unit/reports/test_export_renderers.py::test_docx_sections_styles_and_cyrillic
tests/unit/reports/test_export_renderers.py::test_xlsx_sheets_counts_and_formula_injection
tests/unit/reports/test_export_renderers.py::test_xlsx_formula_injection_is_text
tests/unit/reports/test_export_renderers.py::test_xlsx_empty_values_are_safe
tests/unit/reports/test_export_renderers.py::test_snapshot_unchanged_by_renderers
tests/unit/reports/test_report_snapshot_7_4_2.py::test_legacy_6_snapshot_without_implementation_fields_is_readable
tests/unit/reports/test_report_snapshot_7_4_2.py::test_current_7_snapshot_fingerprint_includes_implementation_fields
tests/unit/reports/test_report_snapshot_7_5_1.py::test_risk_snapshot_fields_and_fingerprint
tests/unit/reports/test_report_snapshot_7_5_1.py::test_legacy_7_snapshot_without_risk_fields_is_readable
tests/unit/reports/test_report_snapshot_7_5_1.py::test_risk_fields_are_rendered_in_pdf_and_xlsx
tests/unit/reports/test_report_snapshot_7_5_3.py::test_governance_fields_are_fingerprinted
tests/unit/reports/test_report_snapshot_7_5_3.py::test_legacy_8_snapshot_without_governance_fields_is_readable
tests/unit/reports/test_report_snapshot_7_5_3.py::test_governance_fields_are_rendered_in_pdf_and_xlsx
tests/unit/reports/test_report_snapshot_7_6_1.py::test_asset_context_is_fingerprinted
tests/unit/reports/test_report_snapshot_7_6_1.py::test_legacy_9_snapshot_without_assets_is_readable
tests/unit/reports/test_report_snapshot_7_6_1.py::test_asset_context_rendered_in_pdf_and_xlsx
tests/unit/reports/test_report_snapshot_7_6_1.py::test_asset_context_rendered_in_docx
tests/unit/reports/test_report_snapshot_7_6_1.py::test_docx_without_asset_context_still_exports
tests/unit/reports/test_report_snapshot_builder.py::test_executive_summary_counts_and_no_percentage
tests/unit/reports/test_report_snapshot_builder.py::test_category_and_status_are_separate
tests/unit/reports/test_report_snapshot_builder.py::test_human_review_note_does_not_assert_conformity
tests/unit/reports/test_report_snapshot_builder.py::test_missing_evidence_is_explicit
tests/unit/reports/test_report_snapshot_builder.py::test_unknown_requirement_is_a_limitation
tests/unit/reports/test_report_snapshot_builder.py::test_missing_document_is_a_limitation
tests/unit/reports/test_report_snapshot_builder.py::test_analysis_warning_and_insufficient_context_are_limitations
tests/unit/reports/test_report_snapshot_builder.py::test_fingerprint_is_reproducible_and_status_sensitive
tests/unit/reports/test_report_snapshot_builder.py::test_evidence_register_and_source_coordinates
tests/unit/reports/test_report_snapshot_builder.py::test_snapshot_rejects_unknown_fields
tests/unit/reports/test_report_snapshot_builder.py::test_report_snapshot_error_is_importable
tests/unit/reports/test_snapshot_provenance.py::test_snapshot_embeds_report_id_and_provenance
tests/unit/reports/test_snapshot_provenance.py::test_legacy_fingerprint_ignores_new_snapshot_fields
tests/unit/risk/test_risk_profiles.py::test_demo_profile_is_explicitly_an_example
tests/unit/risk/test_risk_profiles.py::test_profile_registry_returns_versioned_copy
tests/unit/risk/test_risk_profiles.py::test_unknown_profile_fails_closed
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[1-1-LOW]
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[1-4-LOW]
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[1-5-MEDIUM]
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[3-3-MEDIUM]
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[2-5-HIGH]
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[4-4-HIGH]
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[4-5-CRITICAL]
tests/unit/risk/test_risk_profiles.py::test_calculate_risk_level_is_deterministic[5-5-CRITICAL]
tests/unit/risk/test_risk_profiles.py::test_rating_outside_scale_is_rejected[0]
tests/unit/risk/test_risk_profiles.py::test_rating_outside_scale_is_rejected[6]
tests/unit/risk/test_risk_profiles.py::test_rating_outside_scale_is_rejected[-1]
tests/unit/risk/test_risk_profiles.py::test_non_integer_rating_is_rejected
tests/unit/risk/test_risk_profiles.py::test_profile_scale_has_all_five_levels
tests/unit/runtime/test_composition.py::test_register_iso27001_tasks_registers_all_four_task_types
tests/unit/runtime/test_composition.py::test_registered_metadata_matches_existing_constants
tests/unit/runtime/test_composition.py::test_registration_does_not_create_duplicate_metadata_objects
tests/unit/runtime/test_composition.py::test_duplicate_registration_follows_registry_behavior
tests/unit/runtime/test_composition.py::test_importing_registration_module_has_no_side_effects
tests/unit/runtime/test_composition.py::test_runtime_factory_returns_all_required_components
tests/unit/runtime/test_composition.py::test_all_four_task_handlers_available_through_returned_registry
tests/unit/runtime/test_composition.py::test_compiler_and_executor_share_same_registry_instance
tests/unit/runtime/test_composition.py::test_supplied_analyzer_is_configured_correctly
tests/unit/runtime/test_composition.py::test_runtime_construction_works_with_deterministic_fake_analyzer
tests/unit/runtime/test_composition.py::test_runtime_construction_requires_no_openai_credentials_or_network
tests/unit/runtime/test_composition.py::test_two_runtime_instances_show_global_analyzer_contamination
tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed
tests/unit/runtime/test_default_analyzer.py::test_unsupported_provider_fails_closed
tests/unit/runtime/test_default_analyzer.py::test_ollama_provider_builds_analyzer
tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_base_url
tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_model
tests/unit/runtime/test_default_analyzer.py::test_invalid_provider_value_fails_closed
tests/unit/services/test_compliance_assessment_service.py::test_no_evidence_is_information_absent_not_non_compliant
tests/unit/services/test_compliance_assessment_service.py::test_proposed_link_is_not_accepted_evidence
tests/unit/services/test_compliance_assessment_service.py::test_accepted_evidence_without_criteria_is_insufficient_not_partial
tests/unit/services/test_compliance_assessment_service.py::test_snapshot_is_immutable_and_version_is_unique
tests/unit/services/test_compliance_assessment_service.py::test_not_applicable_requires_verified_soa
tests/unit/services/test_compliance_assessment_service.py::test_cross_project_access_is_denied
tests/unit/services/test_compliance_assessment_service.py::test_stale_evidence_cannot_be_accepted
tests/unit/services/test_compliance_assessment_service.py::test_criterion_decisions_drive_partial_and_compliant_status
tests/unit/services/test_compliance_assessment_service.py::test_non_compliant_requires_contradicted_criterion_not_a_finding
tests/unit/services/test_compliance_assessment_service.py::test_stale_evidence_blocks_human_approval
tests/unit/services/test_compliance_assessment_service.py::test_analyst_cannot_approve_and_auditor_cannot_run
tests/unit/services/test_criterion_provenance.py::test_unverified_normative_claim_cannot_produce_compliant
tests/unit/services/test_criterion_provenance.py::test_incomplete_set_cannot_produce_compliant
tests/unit/services/test_criterion_provenance.py::test_complete_verified_normative_set_can_produce_compliant_draft
tests/unit/services/test_criterion_provenance.py::test_partial_support_of_complete_set_is_partial
tests/unit/services/test_criterion_provenance.py::test_verified_contradiction_is_non_compliant_draft
tests/unit/services/test_criterion_provenance.py::test_unresolved_conflict_is_insufficient
tests/unit/services/test_criterion_provenance.py::test_criteria_without_evidence_are_insufficient
tests/unit/services/test_criterion_provenance.py::test_other_project_evidence_cannot_be_accepted
tests/unit/services/test_criterion_provenance.py::test_stale_evidence_blocks_approval
tests/unit/services/test_criterion_provenance.py::test_source_and_completeness_changes_change_fingerprint
tests/unit/services/test_criterion_provenance.py::test_evidence_association_change_changes_fingerprint
tests/unit/services/test_criterion_provenance.py::test_reviewer_permissions_and_audit
tests/unit/services/test_criterion_provenance.py::test_non_normative_source_cannot_be_compliant
tests/unit/services/test_findings_service.py::test_persist_creates_finding_and_evidence
tests/unit/services/test_findings_service.py::test_persist_is_idempotent
tests/unit/services/test_findings_service.py::test_quote_mismatch_rolls_back
tests/unit/services/test_findings_service.py::test_unknown_requirement_refs_dropped
tests/unit/services/test_findings_service.py::test_multiple_evidence_per_finding
tests/unit/services/test_findings_service.py::test_persist_requires_run_analysis_permission
tests/unit/services/test_findings_service.py::test_list_isolated_by_project
tests/unit/services/test_findings_service.py::test_transition_new_to_under_review
tests/unit/services/test_findings_service.py::test_accept_requires_approve_permission
tests/unit/services/test_findings_service.py::test_invalid_transition_rejected
tests/unit/services/test_findings_service.py::test_get_finding_not_found
tests/unit/services/test_findings_service.py::test_filter_by_requirement
tests/unit/services/test_findings_service.py::test_pagination
tests/unit/services/test_findings_service.py::test_sort_newest_first
tests/unit/services/test_findings_service.py::test_allowed_transitions_admin
tests/unit/services/test_findings_service.py::test_allowed_transitions_analyst_none
tests/unit/services/test_findings_service.py::test_review_history_records_decision
tests/unit/services/test_findings_service.py::test_concurrent_persist_no_duplicate
tests/unit/services/test_project_service.py::test_create_project_grants_membership_and_audits
tests/unit/services/test_project_service.py::test_create_project_requires_admin
tests/unit/services/test_project_service.py::test_create_project_validation[-Org]
tests/unit/services/test_project_service.py::test_create_project_validation[Name-]
tests/unit/services/test_project_service.py::test_create_project_validation[   -Org]
tests/unit/services/test_project_service.py::test_create_project_validation[name3-Org]
tests/unit/services/test_project_service.py::test_create_project_validation[Name-org4]
tests/unit/services/test_project_service.py::test_create_project_rejects_duplicate
tests/unit/services/test_project_service.py::test_db_level_duplicate_is_translated_and_chained
tests/unit/services/test_project_service.py::test_create_project_rejects_when_duplicates_already_exist
tests/unit/services/test_project_service.py::test_create_project_does_not_commit
tests/unit/services/test_project_service.py::test_create_project_rolls_back_on_audit_failure
tests/unit/services/test_project_service.py::test_membership_fk_violation_is_not_reported_as_duplicate
tests/unit/services/test_project_service.py::test_audit_integrity_failure_is_not_reported_as_duplicate
tests/unit/services/test_project_service.py::test_create_project_does_not_own_transaction
tests/unit/services/test_project_service.py::test_failed_transaction_recovers_after_caller_rollback
tests/unit/test_ai_schema_migration.py::test_additive_migration_adds_gap_assessment_ai_provenance_columns
tests/unit/test_authentication.py::TestPasswordHasher::test_hash_is_argon2id_and_does_not_contain_password
tests/unit/test_authentication.py::TestPasswordHasher::test_correct_password_verifies_and_wrong_password_is_rejected
tests/unit/test_authentication.py::TestPasswordHasher::test_same_password_produces_different_hashes
tests/unit/test_authentication.py::TestPasswordHasher::test_empty_short_and_too_long_passwords_are_rejected
tests/unit/test_authentication.py::TestPasswordHasher::test_verify_rejects_empty_and_malformed_hash
tests/unit/test_authentication.py::TestPasswordHasher::test_needs_rehash_detects_older_parameters
tests/unit/test_authentication.py::TestPasswordHasher::test_policy_error_does_not_include_password
tests/unit/test_authentication.py::TestLogin::test_successful_login_creates_hashed_session_and_event
tests/unit/test_authentication.py::TestLogin::test_wrong_password_increments_counter_and_records_failure
tests/unit/test_authentication.py::TestLogin::test_unknown_username_records_failure_without_user_id
tests/unit/test_authentication.py::TestLogin::test_inactive_user_is_rejected_generically
tests/unit/test_authentication.py::TestLogin::test_locked_account_rejects_even_correct_password
tests/unit/test_authentication.py::TestLogin::test_threshold_lockout_and_lock_expiry_resets_counter
tests/unit/test_authentication.py::TestLogin::test_successful_login_resets_failed_counter
tests/unit/test_authentication.py::TestLogin::test_unknown_user_and_wrong_password_share_external_message
tests/unit/test_authentication.py::TestLogin::test_username_is_normalized_before_lookup
tests/unit/test_authentication.py::TestLogin::test_non_local_identity_is_rejected
tests/unit/test_authentication.py::TestSessionValidation::test_raw_token_is_not_stored
tests/unit/test_authentication.py::TestSessionValidation::test_valid_token_returns_trusted_context
tests/unit/test_authentication.py::TestSessionValidation::test_unknown_token_is_rejected
tests/unit/test_authentication.py::TestSessionValidation::test_expired_session_is_rejected
tests/unit/test_authentication.py::TestSessionValidation::test_revoked_session_is_rejected
tests/unit/test_authentication.py::TestSessionValidation::test_inactive_user_session_is_rejected
tests/unit/test_authentication.py::TestSessionValidation::test_no_active_membership_yields_empty_project_ids
tests/unit/test_authentication.py::TestSessionValidation::test_multiple_active_memberships_are_included
tests/unit/test_authentication.py::TestSessionValidation::test_non_active_memberships_are_excluded
tests/unit/test_authentication.py::TestSessionValidation::test_membership_role_cannot_elevate_global_role
tests/unit/test_authentication.py::TestSessionValidation::test_global_role_change_is_reflected_on_next_validation
tests/unit/test_authentication.py::TestSessionValidation::test_validation_does_not_auto_extend_expiry
tests/unit/test_authentication.py::TestSessionValidation::test_forged_role_and_project_ids_cannot_be_passed_to_public_api
tests/unit/test_authentication.py::TestLogout::test_logout_revokes_session
tests/unit/test_authentication.py::TestLogout::test_repeated_logout_is_safe_and_does_not_duplicate_event
tests/unit/test_authentication.py::TestLogout::test_unknown_token_logout_is_noop
tests/unit/test_authentication.py::TestPasswordChange::test_password_change_updates_hash_and_event
tests/unit/test_authentication.py::TestPasswordChange::test_old_password_stops_working_and_new_password_works
tests/unit/test_authentication.py::TestPasswordChange::test_wrong_current_password_is_rejected_without_changes
tests/unit/test_authentication.py::TestPasswordChange::test_other_sessions_are_revoked_and_current_is_preserved
tests/unit/test_authentication.py::TestPasswordChange::test_password_change_without_token_revokes_all_sessions
tests/unit/test_authentication.py::TestPasswordChange::test_inactive_user_cannot_change_password
tests/unit/test_authentication.py::TestPasswordChange::test_weak_new_password_is_rejected
tests/unit/test_authentication.py::TestPasswordChange::test_revoke_all_user_sessions_returns_count
tests/unit/test_authentication.py::TestTransactionAtomicity::test_failed_login_rolls_back_counter_when_event_write_fails
tests/unit/test_authentication.py::TestTransactionAtomicity::test_successful_login_rolls_back_session_and_event_on_failure
tests/unit/test_authentication.py::TestTransactionAtomicity::test_password_change_rolls_back_on_event_failure
tests/unit/test_authentication.py::TestAuthenticationSecurityProperties::test_session_token_has_sufficient_entropy_and_uniqueness
tests/unit/test_authentication.py::TestAuthenticationSecurityProperties::test_passwords_hashes_and_tokens_are_absent_from_logs
tests/unit/test_authentication.py::TestAuthenticationSecurityProperties::test_passwords_hashes_and_tokens_are_absent_from_security_events
tests/unit/test_authentication.py::TestAuthenticationSecurityProperties::test_consecutive_failed_logins_enforce_lockout_without_bypass
tests/unit/test_authentication.py::TestAuthenticationSecurityProperties::test_username_normalization_is_trim_and_lowercase
tests/unit/test_authentication.py::test_unknown_user_uses_dummy_verification
tests/unit/test_automation_center_service.py::test_catalogue_lists_authorized_workflow
tests/unit/test_automation_center_service.py::test_catalogue_permission_visibility
tests/unit/test_automation_center_service.py::test_empty_catalogue_shows_no_workflows
tests/unit/test_automation_center_service.py::test_execute_success
tests/unit/test_automation_center_service.py::test_execute_failed_workflow
tests/unit/test_automation_center_service.py::test_missing_workflow_registration
tests/unit/test_automation_center_service.py::test_unauthorized_user_cannot_execute
tests/unit/test_automation_center_service.py::test_validate_external_inputs
tests/unit/test_automation_center_service.py::test_document_context_is_validated_and_propagated
tests/unit/test_automation_center_service.py::test_document_context_rejects_missing_and_cross_project
tests/unit/test_automation_center_service.py::test_document_context_rejects_workflow_without_document_contract
tests/unit/test_automation_center_service.py::test_legacy_execution_without_document_still_works
tests/unit/test_automation_center_service.py::test_document_context_is_isolated_between_sequential_executions
tests/unit/test_automation_center_service.py::test_history_list_and_detail
tests/unit/test_automation_center_service.py::test_history_project_isolation
tests/unit/test_automation_center_service.py::test_history_pagination_and_status_filter
tests/unit/test_automation_center_service.py::test_observer_warning_surfaced
tests/unit/test_automation_service.py::test_authorized_user_executes_valid_workflow
tests/unit/test_automation_service.py::test_user_without_project_access_is_rejected
tests/unit/test_automation_service.py::test_user_without_required_permission_is_rejected
tests/unit/test_automation_service.py::test_user_with_required_permission_is_allowed
tests/unit/test_automation_service.py::test_execution_context_contains_correct_identifiers
tests/unit/test_automation_service.py::test_unknown_task_registration_is_rejected
tests/unit/test_automation_service.py::test_workflow_cycle_is_rejected
tests/unit/test_automation_service.py::test_invalid_workflow_definition_type_is_rejected
tests/unit/test_automation_service.py::test_handler_failure_returns_failed_result
tests/unit/test_automation_service.py::test_observer_errors_are_preserved
tests/unit/test_automation_service.py::test_successful_run_has_empty_observer_errors
tests/unit/test_automation_service.py::test_invalid_execution_context_is_reported
tests/unit/test_automation_service.py::test_missing_user_context_fails_closed
tests/unit/test_backup_cli.py::test_create_requires_offline_confirmation
tests/unit/test_backup_cli.py::test_stage_requires_operator_confirmation
tests/unit/test_backup_cli.py::test_activate_requires_maintenance_confirmation
tests/unit/test_backup_cli.py::test_activate_requires_exact_confirmation
tests/unit/test_backup_cli.py::test_non_admin_is_rejected
tests/unit/test_backup_cli.py::test_verify_returns_nonzero_when_not_verified
tests/unit/test_backup_cli.py::test_create_prints_no_secret
tests/unit/test_backup_cli.py::test_inspect_is_read_only_and_returns_zero
tests/unit/test_backup_cli.py::test_parser_exposes_backup_and_restore
tests/unit/test_backup_operations_service.py::test_daily_due_slot_and_next_run
tests/unit/test_backup_operations_service.py::test_daily_due_slot_before_time_uses_previous_day
tests/unit/test_backup_operations_service.py::test_weekly_next_run_is_seven_days_after_slot
tests/unit/test_backup_operations_service.py::test_timezone_affects_slot
tests/unit/test_backup_operations_service.py::test_operations_log_chain_intact
tests/unit/test_backup_operations_service.py::test_operations_log_detects_tampering
tests/unit/test_backup_operations_service.py::test_notification_dedup
tests/unit/test_backup_operations_service.py::test_notification_distinct_keys_not_deduped
tests/unit/test_backup_operations_service.py::test_lock_registry_mutual_exclusion
tests/unit/test_backup_operations_service.py::test_lock_guard_raises_when_busy
tests/unit/test_backup_operations_service.py::test_retention_disabled_never_deletes
tests/unit/test_backup_operations_service.py::test_retention_preserves_newest_and_min_count
tests/unit/test_backup_operations_service.py::test_retention_never_selects_last_verified
tests/unit/test_backup_operations_service.py::test_retention_skips_in_use_and_unfinished
tests/unit/test_backup_operations_service.py::test_retention_execute_requires_admin
tests/unit/test_backup_operations_service.py::test_drill_requires_admin_when_not_system
tests/unit/test_backup_restore_app_service.py::test_require_admin_rejects_none
tests/unit/test_backup_restore_app_service.py::test_require_admin_rejects_untrusted
tests/unit/test_backup_restore_app_service.py::test_require_admin_rejects_non_admin
tests/unit/test_backup_restore_app_service.py::test_require_admin_accepts_admin
tests/unit/test_backup_restore_app_service.py::test_confirmation_phrase_exact
tests/unit/test_backup_restore_app_service.py::test_list_backups_missing_root
tests/unit/test_backup_restore_app_service.py::test_list_backups_skips_invalid
tests/unit/test_backup_restore_app_service.py::test_double_activation_guard
tests/unit/test_backup_restore_app_service.py::test_activation_lock_is_per_backup_set
tests/unit/test_backup_set_service.py::test_inventory_includes_uploads_exports_and_marks_orphans
tests/unit/test_backup_set_service.py::test_inventory_marks_database_referenced_files
tests/unit/test_backup_set_service.py::test_missing_referenced_file_is_incomplete
tests/unit/test_backup_set_service.py::test_empty_directories_are_supported
tests/unit/test_backup_set_service.py::test_temporary_files_are_excluded
tests/unit/test_backup_set_service.py::test_symlink_source_is_rejected
tests/unit/test_backup_set_service.py::test_safe_relative_path_rejects_traversal_absolute_and_unc
tests/unit/test_backup_set_service.py::test_duplicate_relative_path_is_rejected
tests/unit/test_backup_set_service.py::test_unsafe_root_configuration_is_rejected
tests/unit/test_backup_set_service.py::test_existing_destination_is_rejected
tests/unit/test_backup_set_service.py::test_changed_source_during_copy_is_detected
tests/unit/test_backup_set_service.py::test_inventory_failure_is_safe
tests/unit/test_backup_set_service.py::test_snapshot_failure_is_safe
tests/unit/test_backup_set_service.py::test_publication_failure_is_safe
tests/unit/test_backup_set_service.py::test_post_publication_failure_removes_only_new_set
tests/unit/test_backup_set_service.py::test_verification_failure_is_safe
tests/unit/test_backup_set_service.py::test_manifest_write_failure_is_safe
tests/unit/test_backup_set_service.py::test_sidecar_write_failure_is_safe
tests/unit/test_backup_set_service.py::test_fsync_failure_is_safe
tests/unit/test_backup_set_service.py::test_cleanup_failure_does_not_publish
tests/unit/test_backup_set_service.py::test_upload_root_symlink_is_rejected
tests/unit/test_backup_set_service.py::test_export_root_symlink_is_rejected
tests/unit/test_backup_set_service.py::test_source_root_parent_symlink_is_rejected
tests/unit/test_backup_set_service.py::test_destination_equal_to_upload_root_is_rejected
tests/unit/test_backup_set_service.py::test_destination_inside_upload_root_is_rejected
tests/unit/test_backup_set_service.py::test_destination_equal_to_export_root_is_rejected
tests/unit/test_backup_set_service.py::test_destination_inside_export_root_is_rejected
tests/unit/test_backup_set_service.py::test_destination_sibling_is_allowed
tests/unit/test_backup_set_service.py::test_directory_is_not_treated_as_regular_file
tests/unit/test_backup_set_service.py::test_hash_rejects_final_symlink_without_lstat
tests/unit/test_bootstrap.py::TestBootstrapSuccess::test_first_bootstrap_creates_active_administrator
tests/unit/test_bootstrap.py::TestBootstrapSuccess::test_password_is_stored_only_as_argon2id_hash
tests/unit/test_bootstrap.py::TestBootstrapSuccess::test_must_change_password_is_set
tests/unit/test_bootstrap.py::TestBootstrapSuccess::test_active_membership_is_created
tests/unit/test_bootstrap.py::TestBootstrapSuccess::test_default_project_is_created_when_missing
tests/unit/test_bootstrap.py::TestBootstrapSuccess::test_admin_bootstrapped_event_is_recorded
tests/unit/test_bootstrap.py::TestBootstrapSuccess::test_existing_project_and_audit_log_are_preserved
tests/unit/test_bootstrap.py::TestBootstrapRefusal::test_repeated_bootstrap_is_refused
tests/unit/test_bootstrap.py::TestBootstrapRefusal::test_bootstrap_is_refused_when_active_admin_exists
tests/unit/test_bootstrap.py::TestBootstrapRefusal::test_inactive_admin_does_not_block_bootstrap
tests/unit/test_bootstrap.py::TestBootstrapRefusal::test_duplicate_username_is_rejected_before_project_creation
tests/unit/test_bootstrap.py::TestBootstrapRefusal::test_invalid_usernames_are_rejected
tests/unit/test_bootstrap.py::TestBootstrapRefusal::test_weak_password_is_rejected_before_any_write
tests/unit/test_bootstrap.py::TestBootstrapRefusal::test_mismatched_password_confirmation_is_rejected
tests/unit/test_bootstrap.py::TestBootstrapAtomicity::test_security_event_failure_rolls_back_everything
tests/unit/test_bootstrap.py::TestBootstrapAtomicity::test_membership_failure_rolls_back_everything
tests/unit/test_bootstrap.py::TestBootstrapAtomicity::test_project_failure_rolls_back_user_creation
tests/unit/test_bootstrap.py::TestBootstrapAtomicity::test_user_failure_rolls_back_project_creation
tests/unit/test_bootstrap.py::TestBootstrapAtomicity::test_password_and_hash_are_not_in_logs_or_errors
tests/unit/test_bootstrap.py::TestBootstrapConcurrency::test_concurrent_bootstrap_creates_exactly_one_admin
tests/unit/test_bootstrap.py::TestBootstrapCli::test_cli_does_not_accept_password_argument
tests/unit/test_bootstrap.py::TestBootstrapCli::test_cli_prompts_for_username_and_hidden_password
tests/unit/test_bootstrap.py::TestBootstrapCli::test_cli_mismatched_password_does_not_touch_database
tests/unit/test_bootstrap.py::TestBootstrapCli::test_cli_closes_session_before_printing_username
tests/unit/test_cli_startup.py::test_cli_help_exits_successfully
tests/unit/test_cli_startup.py::test_cli_invalid_argument_exits_with_usage_error
tests/unit/test_cli_startup.py::test_cli_missing_required_argument_exits_with_usage_error
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[DATABASE_URL-database_url-]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[MAX_FILE_SIZE_BYTES-max_file_size_bytes-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[LLM_TEMPERATURE-llm_temperature--0.1]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[LLM_REQUEST_TIMEOUT-llm_request_timeout-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_MAX_FAILED_LOGINS-auth_max_failed_logins-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_LOCKOUT_MINUTES-auth_lockout_minutes-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_SESSION_TTL_MINUTES-auth_session_ttl_minutes-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_ARGON2_TIME_COST-auth_argon2_time_cost-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_ARGON2_MEMORY_COST_KIB-auth_argon2_memory_cost_kib-7]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_ARGON2_PARALLELISM-auth_argon2_parallelism-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_ARGON2_HASH_LEN-auth_argon2_hash_len-15]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[AUTH_ARGON2_SALT_LEN-auth_argon2_salt_len-7]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[OLLAMA_CONNECT_TIMEOUT-ollama_connect_timeout-0]
tests/unit/test_config_safety.py::test_invalid_numeric_or_empty_values_are_rejected[OLLAMA_READ_TIMEOUT-ollama_read_timeout-0]
tests/unit/test_config_safety.py::test_password_length_order_is_validated_without_secret_values
tests/unit/test_config_safety.py::test_empty_provider_is_rejected_by_provider_construction
tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret
tests/unit/test_config_safety.py::test_schema_error_does_not_include_database_url_or_log_secret
tests/unit/test_config_safety.py::test_config_import_has_no_filesystem_side_effects
tests/unit/test_config_safety.py::test_db_connection_import_creates_configured_parent_directory_only
tests/unit/test_config_safety.py::test_invalid_database_url_is_converted_to_safe_configuration_error
tests/unit/test_config_safety.py::test_cli_invalid_database_url_uses_safe_configuration_error
tests/unit/test_control_implementation_migration.py::test_control_implementation_migration_backfills_existing_approved_soa
tests/unit/test_control_implementation_service.py::test_ownership_plan_block_and_monitor
tests/unit/test_control_implementation_service.py::test_owner_must_be_active_project_member
tests/unit/test_control_implementation_service.py::test_evidence_link_effectiveness_and_stale_detection
tests/unit/test_control_implementation_service.py::test_effectiveness_requires_implemented_control
tests/unit/test_control_implementation_service.py::test_implementation_permissions_and_project_isolation
tests/unit/test_control_mapping.py::test_control_catalog_dataset_structure_and_counts
tests/unit/test_control_mapping.py::test_seed_database_standards_idempotency
tests/unit/test_control_mapping.py::test_map_evidence_to_control_success_and_idempotency
tests/unit/test_control_mapping.py::test_bidirectional_mapping_queries
tests/unit/test_control_mapping.py::test_automated_mapping_discovery_from_document_text
tests/unit/test_control_mapping.py::test_human_review_workflow_accept_and_reject
tests/unit/test_control_mapping.py::test_invalid_control_or_document_rejected
tests/unit/test_control_mapping.py::test_unauthorized_user_cannot_map_or_review
tests/unit/test_control_monitoring_service.py::test_read_methods_do_not_create_or_audit
tests/unit/test_control_monitoring_service.py::test_explicit_create_is_controlled_and_audited
tests/unit/test_control_monitoring_service.py::test_monitor_filtering_and_grouping
tests/unit/test_control_monitoring_service.py::test_effectiveness_history_is_read_only
tests/unit/test_control_monitoring_service.py::test_mutations_require_update_soa_permission
tests/unit/test_control_monitoring_service.py::test_effectiveness_change_invalidates_fingerprint
tests/unit/test_correlation.py::test_context_can_be_set_and_read
tests/unit/test_correlation.py::test_previous_value_is_restored
tests/unit/test_correlation.py::test_sequential_operations_do_not_inherit_id
tests/unit/test_correlation.py::test_nested_context_restores_outer_value
tests/unit/test_correlation.py::test_empty_context_is_safe
tests/unit/test_data_integrity_app_service.py::test_non_admin_is_denied
tests/unit/test_data_integrity_app_service.py::test_admin_inventory_and_lifecycle_map
tests/unit/test_data_integrity_app_service.py::test_facade_deletion_flow
tests/unit/test_data_integrity_app_service.py::test_facade_reconciliation_flow
tests/unit/test_data_integrity_service.py::test_clean_inventory_has_no_issues
tests/unit/test_data_integrity_service.py::test_missing_file_detected
tests/unit/test_data_integrity_service.py::test_hash_and_size_mismatch_detected
tests/unit/test_data_integrity_service.py::test_invalid_path_outside_root_detected
tests/unit/test_data_integrity_service.py::test_orphan_file_detected
tests/unit/test_data_integrity_service.py::test_broken_document_reference_detected
tests/unit/test_data_integrity_service.py::test_duplicate_reference_detected
tests/unit/test_data_integrity_service.py::test_export_missing_file_and_broken_report
tests/unit/test_data_integrity_service.py::test_non_admin_is_denied
tests/unit/test_data_integrity_service.py::test_wrong_project_is_denied
tests/unit/test_data_lifecycle_service.py::test_lifecycle_map_has_file_bearing_entities
tests/unit/test_data_lifecycle_service.py::test_dependency_report_blocks_document_with_control_link
tests/unit/test_data_lifecycle_service.py::test_dependency_report_allows_export
tests/unit/test_data_lifecycle_service.py::test_export_deletion_removes_row_and_file
tests/unit/test_data_lifecycle_service.py::test_export_deletion_wrong_confirmation_is_refused
tests/unit/test_data_lifecycle_service.py::test_document_deletion_blocked_by_control_link
tests/unit/test_data_lifecycle_service.py::test_document_deletion_succeeds_without_dependents
tests/unit/test_data_lifecycle_service.py::test_reconciliation_quarantines_orphan_without_deleting
tests/unit/test_data_lifecycle_service.py::test_reconciliation_wrong_confirmation_is_refused
tests/unit/test_data_lifecycle_service.py::test_reconciliation_skips_missing_file
tests/unit/test_data_lifecycle_service.py::test_lifecycle_requires_admin
tests/unit/test_database_backup_service.py::test_successful_complete_snapshot_publication
tests/unit/test_database_backup_service.py::test_snapshot_uses_wal_mode_and_verifies
tests/unit/test_database_backup_service.py::test_open_source_connection_does_not_establish_quiescence
tests/unit/test_database_backup_service.py::test_memory_database_is_rejected
tests/unit/test_database_backup_service.py::test_same_source_and_destination_is_rejected
tests/unit/test_database_backup_service.py::test_existing_destination_is_never_overwritten
tests/unit/test_database_backup_service.py::test_offline_confirmation_is_required
tests/unit/test_database_backup_service.py::test_checksum_and_integrity_are_verified
tests/unit/test_database_backup_service.py::test_corrupted_artifact_is_detected
tests/unit/test_database_backup_service.py::test_changed_artifact_is_detected
tests/unit/test_database_backup_service.py::test_corrupted_metadata_sidecar_is_detected
tests/unit/test_database_backup_service.py::test_interrupted_creation_before_publication_leaves_no_snapshot
tests/unit/test_database_backup_service.py::test_failure_during_publication_leaves_no_snapshot
tests/unit/test_database_backup_service.py::test_unsupported_format_version_is_rejected
tests/unit/test_database_backup_service.py::test_metadata_artifact_name_mismatch_is_rejected
tests/unit/test_database_backup_service.py::test_unsafe_artifact_names_are_rejected[../database.sqlite3]
tests/unit/test_database_backup_service.py::test_unsafe_artifact_names_are_rejected[nested/database.sqlite3]
tests/unit/test_database_backup_service.py::test_absolute_artifact_name_is_rejected
tests/unit/test_database_backup_service.py::test_invalid_database_type_status_or_offline_flag_is_rejected[database_type-postgresql]
tests/unit/test_database_backup_service.py::test_invalid_database_type_status_or_offline_flag_is_rejected[status-completed]
tests/unit/test_database_backup_service.py::test_invalid_database_type_status_or_offline_flag_is_rejected[offline_confirmed-False]
tests/unit/test_database_backup_service.py::test_missing_checksum_sidecar_is_rejected
tests/unit/test_database_backup_service.py::test_invalid_sha256_metadata_is_rejected
tests/unit/test_database_backup_service.py::test_invalid_integrity_metadata_is_rejected
tests/unit/test_database_backup_service.py::test_symbolic_link_artifact_is_rejected_where_supported
tests/unit/test_database_backup_service.py::test_verification_does_not_modify_snapshot
tests/unit/test_database_backup_service.py::test_malformed_metadata_returns_structured_invalid_result
tests/unit/test_database_backup_service.py::test_unexpected_extra_component_is_not_verified
tests/unit/test_database_backup_service.py::test_missing_component_is_not_verified
tests/unit/test_database_backup_service.py::test_public_result_and_logs_do_not_leak_paths_or_secrets
tests/unit/test_database_backup_service.py::test_missing_parent_directory_is_rejected
tests/unit/test_database_backup_service.py::test_snapshot_does_not_call_init_db
tests/unit/test_database_backup_service.py::test_snapshot_schema_mismatch_is_rejected[DROP TABLE projects]
tests/unit/test_database_backup_service.py::test_snapshot_schema_mismatch_is_rejected[ALTER TABLE projects DROP COLUMN scope_description]
tests/unit/test_database_backup_service.py::test_snapshot_schema_mismatch_is_rejected[ALTER TABLE projects RENAME COLUMN id TO project_id]
tests/unit/test_database_backup_service.py::test_snapshot_schema_mismatch_is_rejected[ALTER TABLE audit_logs RENAME COLUMN project_id TO project_ref]
tests/unit/test_database_backup_service.py::test_metadata_extra_field_is_rejected
tests/unit/test_database_backup_service.py::test_metadata_strict_types_are_rejected[size_bytes-1]
tests/unit/test_database_backup_service.py::test_metadata_strict_types_are_rejected[created_at-not-a-date]
tests/unit/test_database_backup_service.py::test_metadata_strict_types_are_rejected[created_at-2026-01-01T00:00:00]
tests/unit/test_database_backup_service.py::test_metadata_strict_types_are_rejected[offline_confirmed-1]
tests/unit/test_database_backup_service.py::test_symlink_metadata_is_rejected_without_reading_target
tests/unit/test_database_backup_service.py::test_symlink_sidecar_is_rejected_without_reading_target
tests/unit/test_database_backup_service.py::test_symlink_snapshot_directory_is_rejected
tests/unit/test_database_backup_service.py::test_directory_instead_of_component_is_rejected
tests/unit/test_database_backup_service.py::test_temp_directory_creation_failure_is_safe
tests/unit/test_database_backup_service.py::test_checkpoint_failure_is_safe
tests/unit/test_database_backup_service.py::test_metadata_write_failure_is_safe
tests/unit/test_database_backup_service.py::test_post_publication_verification_failure_removes_new_snapshot
tests/unit/test_database_backup_service.py::test_verification_does_not_call_init_db_or_create_schema
tests/unit/test_db.py::test_create_project_and_relationships
tests/unit/test_diagnostics_cli.py::test_cli_diagnostics_pass_returns_zero
tests/unit/test_diagnostics_cli.py::test_cli_diagnostics_warning_returns_zero
tests/unit/test_diagnostics_cli.py::test_cli_diagnostics_failure_returns_nonzero
tests/unit/test_diagnostics_cli.py::test_cli_diagnostics_does_not_request_connectivity_by_default
tests/unit/test_diagnostics_cli.py::test_cli_diagnostics_requests_connectivity_with_explicit_flag
tests/unit/test_diagnostics_cli.py::test_cli_database_error_does_not_print_secret_or_traceback
tests/unit/test_diagnostics_cli.py::test_cli_diagnostics_output_is_safe_and_has_no_traceback
tests/unit/test_diagnostics_runtime_smoke.py::test_cli_help_lists_diagnostics
tests/unit/test_diagnostics_runtime_smoke.py::test_cli_default_run_does_not_request_ai_connectivity
tests/unit/test_diagnostics_runtime_smoke.py::test_cli_explicit_connectivity_flag_is_visible_without_network
tests/unit/test_diagnostics_runtime_smoke.py::test_cli_failure_returns_nonzero
tests/unit/test_diagnostics_runtime_smoke.py::test_cli_diagnostics_do_not_create_schema
tests/unit/test_diagnostics_service.py::test_report_has_structured_checks_and_aggregation
tests/unit/test_diagnostics_service.py::test_overall_status_aggregation_prefers_fail_then_warning
tests/unit/test_diagnostics_service.py::test_valid_configuration_passes_config_check
tests/unit/test_diagnostics_service.py::test_mock_provider_is_warning_not_failure
tests/unit/test_diagnostics_service.py::test_unsupported_provider_fails_configuration_check
tests/unit/test_diagnostics_service.py::test_missing_required_settings_fail_configuration_check
tests/unit/test_diagnostics_service.py::test_database_success_uses_existing_diagnostics
tests/unit/test_diagnostics_service.py::test_database_connection_error_is_reported_as_failure
tests/unit/test_diagnostics_service.py::test_database_issue_values_are_sanitized
tests/unit/test_diagnostics_service.py::test_database_check_has_no_side_effects
tests/unit/test_diagnostics_service.py::test_workflow_diagnostics_aggregate_states
tests/unit/test_diagnostics_service.py::test_workflow_statistics_are_exact_above_1000_and_project_scoped
tests/unit/test_diagnostics_service.py::test_workflow_diagnostics_do_not_change_records
tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network
tests/unit/test_diagnostics_service.py::test_ai_connectivity_check_only_runs_when_requested
tests/unit/test_diagnostics_service.py::test_ai_connectivity_timeout_and_unavailable_fail[error0-LLMTimeoutError]
tests/unit/test_diagnostics_service.py::test_ai_connectivity_timeout_and_unavailable_fail[error1-LLMProviderError]
tests/unit/test_diagnostics_service.py::test_diagnostics_do_not_call_recovery_writes_or_workflow_execution
tests/unit/test_diagnostics_service.py::test_diagnostics_output_does_not_contain_secrets_or_document_content
tests/unit/test_document_intelligence_service.py::test_taxonomy_rejects_unknown_category
tests/unit/test_document_intelligence_service.py::test_keyword_classifier_is_deterministic
tests/unit/test_document_intelligence_service.py::test_process_document_classifies_and_indexes
tests/unit/test_document_intelligence_service.py::test_reprocessing_is_idempotent
tests/unit/test_document_intelligence_service.py::test_ai_classification_is_validated
tests/unit/test_document_intelligence_service.py::test_ai_failure_falls_back_to_rules
tests/unit/test_document_intelligence_service.py::test_manual_correction_requires_review_permission
tests/unit/test_document_intelligence_service.py::test_retrieve_is_lexical_and_filtered
tests/unit/test_document_intelligence_service.py::test_retrieve_enforces_project_isolation
tests/unit/test_document_intelligence_service.py::test_missing_document_raises_not_found
tests/unit/test_document_pipeline.py::test_valid_synthetic_pdf_extraction
tests/unit/test_document_pipeline.py::test_valid_synthetic_docx_extraction
tests/unit/test_document_pipeline.py::test_valid_synthetic_xlsx_extraction
tests/unit/test_document_pipeline.py::test_unsupported_file_extension
tests/unit/test_document_pipeline.py::test_incorrect_file_signature
tests/unit/test_document_pipeline.py::test_empty_file_rejected
tests/unit/test_document_pipeline.py::test_oversized_file_rejected
tests/unit/test_document_pipeline.py::test_malformed_document_graceful_handling
tests/unit/test_document_pipeline.py::test_path_traversal_sanitization
tests/unit/test_document_pipeline.py::test_successful_database_persistence
tests/unit/test_document_pipeline.py::test_duplicate_document_detection
tests/unit/test_document_pipeline.py::test_extraction_failure_recording
tests/unit/test_document_pipeline.py::test_failed_extraction_status_is_never_persisted[True]
tests/unit/test_document_pipeline.py::test_failed_extraction_status_is_never_persisted[False]
tests/unit/test_document_pipeline.py::test_unknown_extraction_status_fails_closed
tests/unit/test_document_pipeline.py::test_extractor_exception_is_redacted_and_preserved_as_cause
tests/unit/test_document_pipeline.py::test_empty_extraction_status_is_persisted_as_empty
tests/unit/test_document_pipeline.py::test_database_failure_message_is_redacted_and_rolls_back
tests/unit/test_document_pipeline.py::test_legacy_document_delete_audit_record_remains_readable
tests/unit/test_document_pipeline.py::test_partial_file_write_is_cleaned_without_touching_existing_files
tests/unit/test_document_pipeline.py::test_partial_write_cleanup_failure_preserves_original_error_and_foreign_file
tests/unit/test_domain_config.py::test_5x5_risk_score_and_levels
tests/unit/test_domain_config.py::test_risk_assessment_model_rejects_out_of_range
tests/unit/test_domain_config.py::test_risk_assessment_model_rejects_inconsistent_score
tests/unit/test_domain_config.py::test_likelihood_and_impact_descriptions
tests/unit/test_domain_config.py::test_inherent_and_residual_risk_evaluation
tests/unit/test_domain_config.py::test_unverified_residual_reduction_rejected
tests/unit/test_domain_config.py::test_user_roles_and_permissions
tests/unit/test_domain_config.py::test_domain_config_summary_contains_all_phase3_statuses
tests/unit/test_export_download_path.py::test_download_path_inside_root_is_resolved
tests/unit/test_export_download_path.py::test_download_path_escape_is_rejected
tests/unit/test_export_download_path.py::test_download_path_traversal_is_rejected
tests/unit/test_extractors.py::test_extractor_factory_resolution
tests/unit/test_extractors.py::test_unsupported_file_extension_raises_error
tests/unit/test_gap_analysis.py::test_gap_assessment_state_separation
tests/unit/test_gap_analysis_service.py::test_ai_draft_with_zero_evidence
tests/unit/test_gap_analysis_service.py::test_ai_draft_with_linked_evidence
tests/unit/test_gap_analysis_service.py::test_invalid_evidence_reference_rejected
tests/unit/test_gap_analysis_service.py::test_cross_project_evidence_isolation
tests/unit/test_gap_analysis_service.py::test_ai_draft_cannot_overwrite_approved_human
tests/unit/test_gap_analysis_service.py::test_human_review_authorization_and_workflow
tests/unit/test_gap_analysis_service.py::test_human_rejection_workflow
tests/unit/test_gap_analysis_service.py::test_audit_history_and_details_query
tests/unit/test_gap_analysis_service.py::test_compliance_and_coverage_metrics
tests/unit/test_gap_analysis_service.py::test_atomic_rollback_on_failure
tests/unit/test_identity_models.py::TestIdentityModelCreation::test_create_all_four_models
tests/unit/test_identity_models.py::TestIdentityModelCreation::test_uuid_primary_keys_are_unique_valid_uuids
tests/unit/test_identity_models.py::TestIdentityModelCreation::test_membership_relationships
tests/unit/test_identity_models.py::TestIdentityModelCreation::test_auth_session_relationship
tests/unit/test_identity_models.py::TestIdentityModelCreation::test_security_event_relationship
tests/unit/test_identity_models.py::TestIdentityUniqueConstraints::test_username_is_unique
tests/unit/test_identity_models.py::TestIdentityUniqueConstraints::test_membership_user_project_is_unique
tests/unit/test_identity_models.py::TestIdentityUniqueConstraints::test_token_hash_is_unique
tests/unit/test_identity_models.py::TestIdentityStatusAndValueConstraints::test_all_membership_status_values_are_accepted
tests/unit/test_identity_models.py::TestIdentityStatusAndValueConstraints::test_invalid_membership_status_is_rejected
tests/unit/test_identity_models.py::TestIdentityStatusAndValueConstraints::test_invalid_global_role_is_rejected
tests/unit/test_identity_models.py::TestIdentityStatusAndValueConstraints::test_invalid_auth_method_is_rejected
tests/unit/test_identity_models.py::TestIdentityStatusAndValueConstraints::test_failed_login_count_must_be_non_negative
tests/unit/test_identity_models.py::TestIdentityNullableFields::test_local_user_optional_fields_default_to_null
tests/unit/test_identity_models.py::TestIdentityNullableFields::test_membership_optional_fields_default_to_null
tests/unit/test_identity_models.py::TestIdentityNullableFields::test_auth_session_optional_fields_default_to_null
tests/unit/test_identity_models.py::TestIdentityNullableFields::test_security_event_optional_fields_default_to_null
tests/unit/test_identity_models.py::TestIdentityRetentionBehaviour::test_deactivation_preserves_user_and_security_history
tests/unit/test_identity_models.py::TestIdentityRetentionBehaviour::test_deleting_user_nulls_security_event_user_id_but_keeps_event
tests/unit/test_identity_models.py::TestIdentityRetentionBehaviour::test_deleting_user_cascades_memberships_and_sessions
tests/unit/test_identity_models.py::TestProjectRelationshipRules::test_membership_relationship_has_no_delete_orphan
tests/unit/test_identity_models.py::TestProjectRelationshipRules::test_project_deletion_with_audit_does_not_delete_audit_or_membership
tests/unit/test_identity_models.py::TestProjectRelationshipRules::test_project_deletion_without_audit_cascades_membership
tests/unit/test_identity_models.py::TestIdentitySchemaCompatibility::test_create_all_adds_identity_tables_without_data_loss
tests/unit/test_identity_models.py::TestIdentitySchemaCompatibility::test_create_all_does_not_rewrite_existing_audit_rows
tests/unit/test_logging.py::test_get_logger_returns_named_logger_without_child_handler
tests/unit/test_logging.py::test_repeated_configuration_does_not_duplicate_handlers
tests/unit/test_logging.py::test_repeated_get_logger_does_not_increase_handlers
tests/unit/test_logging.py::test_different_named_loggers_emit_one_record_once
tests/unit/test_logging.py::test_default_output_is_stdout
tests/unit/test_logging.py::test_supported_levels_are_parsed[DEBUG-10]
tests/unit/test_logging.py::test_supported_levels_are_parsed[INFO-20]
tests/unit/test_logging.py::test_supported_levels_are_parsed[WARNING-30]
tests/unit/test_logging.py::test_supported_levels_are_parsed[ERROR-40]
tests/unit/test_logging.py::test_supported_levels_are_parsed[CRITICAL-50]
tests/unit/test_logging.py::test_supported_levels_are_parsed[warning-30]
tests/unit/test_logging.py::test_debug_overrides_log_level
tests/unit/test_logging.py::test_invalid_log_level_falls_back_to_info_with_warning
tests/unit/test_logging.py::test_text_format_contains_expected_diagnostic_fields
tests/unit/test_logging.py::test_json_format_is_valid_json_with_expected_fields
tests/unit/test_logging.py::test_invalid_log_format_falls_back_to_text_with_warning
tests/unit/test_logging.py::test_text_format_includes_correlation_id
tests/unit/test_logging.py::test_json_format_includes_correlation_id_field
tests/unit/test_logging.py::test_log_without_correlation_context_is_safe
tests/unit/test_logging.py::test_exception_does_not_emit_synthetic_secret[text]
tests/unit/test_logging.py::test_exception_does_not_emit_synthetic_secret[json]
tests/unit/test_migration_and_safety.py::TestDatabaseInitialization::test_clean_db_creates_all_tables_and_columns
tests/unit/test_migration_and_safety.py::TestDatabaseInitialization::test_unique_constraint_created_on_clean_db
tests/unit/test_migration_and_safety.py::TestDatabaseInitialization::test_init_db_safe_to_call_repeatedly
tests/unit/test_migration_and_safety.py::TestDatabaseInitialization::test_orm_operations_on_clean_db
tests/unit/test_migration_and_safety.py::TestDatabaseInitialization::test_outdated_schema_raises_error_without_modifying_db
tests/unit/test_migration_and_safety.py::TestDatabaseLevelDeduplication::test_db_rejects_duplicate_hash_same_project
tests/unit/test_migration_and_safety.py::TestDatabaseLevelDeduplication::test_same_hash_allowed_across_different_projects
tests/unit/test_migration_and_safety.py::TestStoredPathValidation::test_delete_refuses_path_outside_upload_dir
tests/unit/test_migration_and_safety.py::TestStoredPathValidation::test_delete_removes_file_inside_upload_dir
tests/unit/test_migration_and_safety.py::TestStoredPathValidation::test_delete_relative_path_handled_safely
tests/unit/test_migration_and_safety.py::TestStoredPathValidation::test_delete_symlink_mocked_logic
tests/unit/test_migration_and_safety.py::TestStoredPathValidation::test_delete_symlink_pointing_outside_refused
tests/unit/test_migration_and_safety.py::TestStoredPathValidation::test_delete_symlink_inside_upload_dir_deletes_link_not_target
tests/unit/test_migration_and_safety.py::TestOrphanFileCleanup::test_orphan_file_removed_on_db_failure
tests/unit/test_migration_and_safety.py::TestOrphanFileCleanup::test_name_conflict_prevents_overwriting_preexisting_file
tests/unit/test_migrations.py::test_fresh_database_reports_version_zero
tests/unit/test_migrations.py::test_apply_migrations_records_baseline
tests/unit/test_migrations.py::test_reapply_is_idempotent
tests/unit/test_migrations.py::test_migrations_apply_in_ascending_order
tests/unit/test_migrations.py::test_failed_migration_leaves_no_record
tests/unit/test_migrations.py::test_downgrade_is_rejected
tests/unit/test_migrations.py::test_dry_run_does_not_apply
tests/unit/test_migrations.py::test_duplicate_versions_rejected
tests/unit/test_migrations.py::test_pending_migrations_listing
tests/unit/test_migrations.py::test_verify_integrity_ok_on_fresh_database
tests/unit/test_passage_evidence_service.py::test_create_from_passage_preserves_provenance
tests/unit/test_passage_evidence_service.py::test_create_rejects_missing_and_cross_project_passage
tests/unit/test_passage_evidence_service.py::test_stale_and_missing_source_are_reported
tests/unit/test_passage_evidence_service.py::test_review_lifecycle_and_permissions
tests/unit/test_passage_evidence_service.py::test_suggestions_are_deterministic_and_deduplicated
tests/unit/test_passage_evidence_service.py::test_unknown_control_and_duplicate_association
tests/unit/test_passage_evidence_service.py::test_create_from_passage_key_is_project_scoped
tests/unit/test_passage_evidence_service.py::test_section_change_marks_source_stale
tests/unit/test_passage_evidence_service.py::test_legacy_document_level_links_remain_readable
tests/unit/test_passage_evidence_service.py::test_manual_reviewer_association_can_be_accepted_but_analyst_cannot
tests/unit/test_provenance_extraction.py::test_pdf_segments_have_pages
tests/unit/test_provenance_extraction.py::test_docx_segments_have_paragraphs_headings_and_cells
tests/unit/test_provenance_extraction.py::test_xlsx_segments_have_sheets_and_cells
tests/unit/test_readiness_service.py::test_ready_when_schema_current_and_admin_exists
tests/unit/test_readiness_service.py::test_warning_when_no_admin
tests/unit/test_readiness_service.py::test_warning_when_schema_behind
tests/unit/test_readiness_service.py::test_not_ready_when_schema_newer
tests/unit/test_readiness_service.py::test_not_ready_when_config_missing
tests/unit/test_restore_activation_service.py::test_missing_trusted_context_is_rejected
tests/unit/test_restore_activation_service.py::test_non_administrator_is_rejected
tests/unit/test_restore_activation_service.py::test_wrong_confirmation_is_rejected
tests/unit/test_restore_activation_service.py::test_maintenance_confirmation_is_required
tests/unit/test_restore_activation_service.py::test_unverified_staging_is_rejected
tests/unit/test_restore_activation_service.py::test_journal_is_created_exclusively
tests/unit/test_restore_activation_service.py::test_journal_records_operation_id
tests/unit/test_restore_activation_service.py::test_physical_move_tracked_before_completion_record
tests/unit/test_restore_activation_service.py::test_rename_failure_before_move_records_nothing
tests/unit/test_restore_activation_service.py::test_db_set_move_relocates_sidecars_as_a_unit
tests/unit/test_restore_activation_service.py::test_new_db_sidecars_are_rolled_back
tests/unit/test_restore_activation_service.py::test_inspect_recovery_states
tests/unit/test_restore_activation_service.py::test_inspect_recovery_rejects_mixed_operations
tests/unit/test_restore_activation_service.py::test_inspect_recovery_rejects_malformed_trailing_record
tests/unit/test_restore_activation_service.py::test_inspect_recovery_detects_unresolved_rename
tests/unit/test_restore_activation_service.py::test_inspect_recovery_ambiguous_rename_requires_investigation
tests/unit/test_restore_activation_service.py::test_inspect_recovery_is_read_only
tests/unit/test_restore_staging_service.py::test_verified_backup_is_staged
tests/unit/test_restore_staging_service.py::test_operator_confirmation_is_required
tests/unit/test_restore_staging_service.py::test_tampered_backup_is_rejected
tests/unit/test_restore_staging_service.py::test_database_target_inside_upload_target_is_rejected
tests/unit/test_restore_staging_service.py::test_staging_parent_overlapping_source_is_rejected
tests/unit/test_restore_staging_service.py::test_database_target_directory_is_rejected
tests/unit/test_restore_staging_service.py::test_insufficient_free_space_is_rejected
tests/unit/test_restore_staging_service.py::test_existing_staging_destination_failure_is_safe
tests/unit/test_restore_staging_service.py::test_unsafe_manifest_path_is_rejected
tests/unit/test_restore_staging_service.py::test_staged_verification_failure_is_not_reported_as_verified
tests/unit/test_restore_staging_service.py::test_rejected_source_is_not_manifest_reread
tests/unit/test_risk_service.py::test_create_risk_manual
tests/unit/test_risk_service.py::test_create_risk_from_gap_assessment
tests/unit/test_risk_service.py::test_project_isolation
tests/unit/test_risk_service.py::test_invalid_project_rejected
tests/unit/test_risk_service.py::test_5x5_score_boundaries
tests/unit/test_risk_service.py::test_invalid_likelihood_impact
tests/unit/test_risk_service.py::test_residual_not_set_on_creation
tests/unit/test_risk_service.py::test_cannot_verify_effectiveness_in_wrong_status
tests/unit/test_risk_service.py::test_full_lifecycle_with_effectiveness_verification
tests/unit/test_risk_service.py::test_residual_cannot_exceed_inherent
tests/unit/test_risk_service.py::test_accept_risk_requires_permission
tests/unit/test_risk_service.py::test_accept_risk_requires_justification
tests/unit/test_risk_service.py::test_accept_risk_happy_path
tests/unit/test_risk_service.py::test_accept_risk_from_in_progress
tests/unit/test_risk_service.py::test_transition_status_cannot_set_accepted
tests/unit/test_risk_service.py::test_transition_status_cannot_set_treated
tests/unit/test_risk_service.py::test_effectiveness_verification_requires_completed_treatment_planned
tests/unit/test_risk_service.py::test_effectiveness_verification_requires_completed_treatment_in_progress
tests/unit/test_risk_service.py::test_effectiveness_verification_rejects_empty_notes
tests/unit/test_risk_service.py::test_effectiveness_verification_after_completed_treatment
tests/unit/test_risk_service.py::test_update_treatment_cannot_set_verified
tests/unit/test_risk_service.py::test_invalid_treatment_status_rejected
tests/unit/test_risk_service.py::test_invalid_transition_rejected
tests/unit/test_risk_service.py::test_audit_history_recorded
tests/unit/test_risk_service.py::test_treatment_audit_includes_due_date
tests/unit/test_risk_service.py::test_treatment_plan_update
tests/unit/test_risk_service.py::test_valid_treatment_strategies_accepted
tests/unit/test_risk_service.py::test_invalid_treatment_strategy_rejected
tests/unit/test_risk_service.py::test_atomic_rollback_on_audit_failure
tests/unit/test_risk_service.py::test_risk_metrics_and_overdue
tests/unit/test_risk_service.py::test_viewer_cannot_create_risk
tests/unit/test_risk_service.py::test_invalid_mapped_control
tests/unit/test_risk_service.py::test_ai_risk_draft_returns_validated_drafts
tests/unit/test_risk_service.py::test_ai_risk_draft_requires_run_analysis_permission
tests/unit/test_risk_service.py::test_cross_project_risk_history_isolation
tests/unit/test_risk_service.py::test_cross_project_metrics_isolation
tests/unit/test_risk_treatment_migration.py::test_risk_treatment_effectiveness_migration_is_idempotent
tests/unit/test_risk_treatment_migration.py::test_risk_review_workflow_migration_is_idempotent
tests/unit/test_risk_treatment_migration.py::test_risk_governance_migration_is_idempotent
tests/unit/test_security.py::test_sanitize_filename_prevents_traversal
tests/unit/test_security.py::test_empty_file_rejected
tests/unit/test_security.py::test_magic_bytes_detection_prevents_spoofing
tests/unit/test_security.py::test_valid_synthetic_pdf_header_accepted
tests/unit/test_security.py::test_audit_logger_records_change_history
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_create_risk_requires_user_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_transition_status_requires_user_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_run_ai_assessment_requires_user_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_approve_assessment_requires_user_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_map_evidence_requires_user_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_ingest_document_requires_user_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_delete_document_requires_user_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_invalid_role_is_rejected
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_empty_user_id_is_rejected
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_string_project_scopes_are_rejected
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_invalid_permission_type_is_rejected
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_missing_permission_is_rejected
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_approver_identity_comes_from_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_uploader_identity_comes_from_context
tests/unit/test_security_regression.py::TestMandatoryAuthorization::test_invalid_compliance_status_is_rejected
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_read_project_b_risk
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_update_project_b_risk
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_accept_project_b_risk
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_verify_effectiveness_of_project_b_risk
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_read_project_b_document
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_list_project_b_documents
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_delete_project_b_document
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_approve_project_b_assessment
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_inspect_project_b_assessment
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_read_project_b_compliance_metrics
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_review_project_b_mapping
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_read_project_b_evidence
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_create_risk_in_project_b
tests/unit/test_security_regression.py::TestProjectIsolation::test_cannot_run_ai_assessment_in_project_b
tests/unit/test_security_regression.py::TestAtomicAuditTransactions::test_log_action_does_not_commit_pending_changes
tests/unit/test_security_regression.py::TestAtomicAuditTransactions::test_audit_failure_rolls_back_risk_creation
tests/unit/test_security_regression.py::TestAtomicAuditTransactions::test_audit_failure_rolls_back_risk_update
tests/unit/test_security_regression.py::TestAtomicAuditTransactions::test_audit_failure_rolls_back_mapping_review
tests/unit/test_security_regression.py::TestAtomicAuditTransactions::test_business_change_and_audit_commit_together
tests/unit/test_security_regression.py::TestAtomicAuditTransactions::test_rollback_leaves_neither_change_nor_audit
tests/unit/test_security_regression.py::TestAtomicAuditTransactions::test_audit_failure_rolls_back_document_ingest
tests/unit/test_security_regression.py::TestAuditRetentionOnProjectDeletion::test_delete_project_refuses_when_audit_history_exists
tests/unit/test_security_regression.py::TestAuditRetentionOnProjectDeletion::test_direct_orm_delete_does_not_remove_audit_history
tests/unit/test_security_regression.py::TestAuditRetentionOnProjectDeletion::test_delete_project_without_audit_history_succeeds
tests/unit/test_security_regression.py::TestAuditRetentionOnProjectDeletion::test_delete_project_requires_admin_permission
tests/unit/test_security_regression.py::TestAuditRetentionOnProjectDeletion::test_delete_project_requires_project_access
tests/unit/test_security_regression.py::TestAuditRetentionOnProjectDeletion::test_audit_history_is_ordered_and_complete_after_retains
tests/unit/test_soa.py::test_valid_soa_entry
tests/unit/test_soa.py::test_soa_entry_rejects_insufficient_justification
tests/unit/test_soa_lifecycle.py::test_draft_creation_and_approval_are_versioned
tests/unit/test_soa_lifecycle.py::test_exclusion_requires_substantive_justification
tests/unit/test_soa_lifecycle.py::test_exclusion_conflict_with_risk_blocks_approval
tests/unit/test_soa_lifecycle.py::test_revision_and_diff
tests/unit/test_soa_lifecycle.py::test_soa_permissions
tests/unit/test_soa_lifecycle.py::test_approved_version_is_readable_history
tests/unit/test_task_05_5_db_integrity.py::TestDatabaseDiagnostics::test_diagnostics_report_integrity_and_audit_fk_for_current_schema
tests/unit/test_task_05_5_db_integrity.py::TestDatabaseDiagnostics::test_detects_legacy_audit_logs_cascade_fk
tests/unit/test_task_05_5_db_integrity.py::TestProjectDeletionAuditDurability::test_delete_project_refuses_when_legacy_audit_fk_is_cascade
tests/unit/test_task_05_5_db_integrity.py::TestRepositoryTransactionOwnership::test_save_risk_defaults_to_flush_without_commit
tests/unit/test_task_05_5_db_integrity.py::TestRepositoryTransactionOwnership::test_upsert_ai_assessment_defaults_to_flush_without_commit
tests/unit/test_task_05_5_db_integrity.py::TestSQLiteBackupRestore::test_backup_and_restore_preserve_data_and_audit_records
tests/unit/test_task_05_5_db_integrity.py::TestSQLiteBackupRestore::test_backup_rejects_same_path_memory_and_existing_destination
tests/unit/test_task_05_5_db_integrity.py::TestSQLiteBackupRestore::test_restore_validates_inputs
tests/unit/test_task_05_6b_e2e_34_session_revocation.py::test_session_revocation_scenario
tests/unit/test_upgrade_service.py::test_preflight_blocked_without_verified_backup
tests/unit/test_upgrade_service.py::test_preflight_ready_with_verified_backup
tests/unit/test_upgrade_service.py::test_run_applies_baseline_and_completes
tests/unit/test_upgrade_service.py::test_run_dry_run_does_not_apply
tests/unit/test_upgrade_service.py::test_downgrade_is_blocked
tests/unit/test_upgrade_service.py::test_missing_config_blocks_upgrade
tests/unit/test_upgrade_service.py::test_boolean_without_backup_set_is_blocked
tests/unit/test_upgrade_service.py::test_failed_backup_verification_blocks
tests/unit/test_user_context_factory.py::test_creates_active_membership
tests/unit/test_user_context_factory.py::test_reuses_existing_active_membership
tests/unit/test_user_context_factory.py::test_preserves_inactive_membership
tests/unit/test_user_context_factory.py::test_authentication_contract
tests/unit/test_user_management.py::TestUserCreation::test_admin_can_create_user_with_normalization_and_memberships
tests/unit/test_user_management.py::TestUserCreation::test_user_created_without_projects_has_no_memberships
tests/unit/test_user_management.py::TestUserCreation::test_duplicate_normalized_username_is_rejected
tests/unit/test_user_management.py::TestUserCreation::test_create_user_rejects_unknown_role_missing_project_and_weak_password
tests/unit/test_user_management.py::TestUserCreation::test_create_user_rolls_back_on_security_event_failure
tests/unit/test_user_management.py::TestUserCreation::test_create_user_rolls_back_on_membership_failure
tests/unit/test_user_management.py::TestPasswordOperations::test_change_own_password_preserves_current_session_and_revokes_others
tests/unit/test_user_management.py::TestPasswordOperations::test_change_own_password_rejects_wrong_current_password
tests/unit/test_user_management.py::TestPasswordOperations::test_admin_reset_password_sets_temporary_flags_and_revokes_all_sessions
tests/unit/test_user_management.py::TestPasswordOperations::test_admin_cannot_reset_own_password
tests/unit/test_user_management.py::TestPasswordOperations::test_password_operations_roll_back_on_event_failure
tests/unit/test_user_management.py::TestActivationAndDeactivation::test_deactivate_revokes_sessions_and_preserves_data
tests/unit/test_user_management.py::TestActivationAndDeactivation::test_reactivation_does_not_restore_sessions_or_revoked_memberships
tests/unit/test_user_management.py::TestActivationAndDeactivation::test_activation_rolls_back_on_event_failure
tests/unit/test_user_management.py::TestLastAdminProtection::test_cannot_deactivate_demote_or_remove_required_access_of_last_active_admin
tests/unit/test_user_management.py::TestLastAdminProtection::test_last_admin_operations_allowed_when_another_active_admin_exists
tests/unit/test_user_management.py::TestLastAdminProtection::test_concurrent_last_admin_deactivation_leaves_one_active_admin
tests/unit/test_user_management.py::TestLastAdminProtection::test_concurrent_last_admin_demotion_leaves_one_active_admin
tests/unit/test_user_management.py::TestMembershipManagement::test_grant_revoke_and_restore_membership
tests/unit/test_user_management.py::TestMembershipManagement::test_membership_checks_and_authorization
tests/unit/test_user_management.py::TestMembershipManagement::test_membership_operations_roll_back_on_event_failure
tests/unit/test_user_management.py::TestAuthorizationAndSafety::test_requires_trusted_admin_context
tests/unit/test_user_management.py::TestAuthorizationAndSafety::test_user_cannot_access_other_accounts_or_memberships
tests/unit/test_user_management.py::TestAuthorizationAndSafety::test_role_change_rules_and_event
tests/unit/test_user_management.py::TestAuthorizationAndSafety::test_no_secrets_in_security_event_details
tests/unit/test_user_management_cli.py::test_password_arguments_are_not_accepted_by_cli
tests/unit/test_user_management_cli.py::test_create_user_uses_getpass_confirmation_and_service
tests/unit/test_user_management_cli.py::test_list_users_hides_secrets_and_uses_admin_session
tests/unit/test_user_management_cli.py::test_admin_command_refuses_invalid_credentials
tests/unit/test_user_management_cli.py::test_admin_command_refuses_non_administrator
tests/unit/test_user_management_cli.py::test_deactivate_requires_confirmation
tests/unit/test_user_management_cli.py::test_change_password_preserves_verified_session
tests/unit/test_user_management_cli.py::test_reset_user_password_rejects_mismatch_and_service_auth_error
tests/unit/test_user_management_cli.py::test_membership_commands_use_service
tests/unit/test_workflow_history_and_concurrency.py::test_concurrent_executions_isolated
tests/unit/test_workflow_history_and_concurrency.py::test_concurrent_observer_failure_isolated
tests/unit/test_workflow_history_and_concurrency.py::test_list_and_get_run
tests/unit/test_workflow_history_and_concurrency.py::test_get_node_runs
tests/unit/test_workflow_history_and_concurrency.py::test_reject_other_project_access
tests/unit/test_workflow_history_and_concurrency.py::test_reject_untrusted_and_inactive_user
tests/unit/test_workflow_history_and_concurrency.py::test_pagination_and_filters
tests/unit/test_workflow_history_and_concurrency.py::test_missing_run_and_truncated_output
tests/unit/test_workflow_history_and_concurrency.py::test_history_does_not_expose_sensitive_fields
tests/unit/test_workflow_history_and_concurrency.py::test_running_run_is_not_reported_terminal
tests/unit/test_workflow_persistence.py::test_successful_workflow_persists_run_and_node
tests/unit/test_workflow_persistence.py::test_failed_workflow_persists_error
tests/unit/test_workflow_persistence.py::test_resolution_failure_has_no_task_run_id
tests/unit/test_workflow_persistence.py::test_multiple_nodes_distinct_task_run_ids
tests/unit/test_workflow_persistence.py::test_observer_persistence_error_isolated_and_session_usable
tests/unit/test_workflow_persistence.py::test_audit_log_records_lifecycle
tests/unit/test_workflow_persistence.py::test_rich_output_serialization
tests/unit/test_workflow_persistence.py::test_external_inputs_not_persisted
tests/unit/test_workflow_persistence.py::test_project_isolation
tests/unit/test_workflow_persistence.py::test_service_result_unchanged_with_persistence
tests/unit/test_workflow_persistence.py::test_persist_false_skips_persistence
tests/unit/test_workflow_recovery_service.py::test_terminal_run_is_none
tests/unit/test_workflow_recovery_service.py::test_failed_run_is_none
tests/unit/test_workflow_recovery_service.py::test_active_run_with_live_lease
tests/unit/test_workflow_recovery_service.py::test_interrupted_run_with_expired_lease
tests/unit/test_workflow_recovery_service.py::test_unknown_run_without_activity_metadata
tests/unit/test_workflow_recovery_service.py::test_find_unfinished_runs_excludes_terminal
tests/unit/test_workflow_recovery_service.py::test_check_active
tests/unit/test_workflow_recovery_service.py::test_reconcile_persists_and_is_idempotent
tests/unit/test_workflow_recovery_service.py::test_reconcile_active_stays_active
tests/unit/test_workflow_recovery_service.py::test_reconcile_all
tests/unit/test_workflow_recovery_service.py::test_project_isolation
tests/unit/test_workflow_recovery_service.py::test_unauthorized_and_untrusted
tests/unit/test_workflow_recovery_service.py::test_history_exposes_recovery_fields_and_filter
tests/unit/test_workflow_recovery_service.py::test_observer_records_activity_metadata
tests/unit/test_workflow_recovery_service.py::test_concurrent_reconcile_is_safe
tests/unit/test_workflow_recovery_service.py::test_additive_migration_adds_recovery_columns
tests/unit/ui/test_compliance_workspace_helpers.py::test_can_start_only_when_no_journey
tests/unit/ui/test_compliance_workspace_helpers.py::test_pause_resume_cancel_recover
tests/unit/ui/test_compliance_workspace_helpers.py::test_can_begin_only_current_pending_or_failed
tests/unit/ui/test_compliance_workspace_helpers.py::test_can_complete_excludes_human_gated_and_j9
tests/unit/ui/test_compliance_workspace_helpers.py::test_can_skip_only_j9_current
tests/unit/ui/test_compliance_workspace_helpers.py::test_can_retry_failed_current
tests/unit/ui/test_compliance_workspace_helpers.py::test_overall_progress_and_rows
tests/unit/ui/test_compliance_workspace_helpers.py::test_nav_updates_only_for_document_pages
tests/unit/ui/test_compliance_workspace_helpers.py::test_default_document_index
tests/unit/ui/test_context.py::test_project_scoped_detection
tests/unit/ui/test_context.py::test_document_scoped_detection
tests/unit/ui/test_context.py::test_clear_project_context_preserves_global_preferences
tests/unit/ui/test_context.py::test_clear_document_context_keeps_project_selection
tests/unit/ui/test_context.py::test_transition_project_clears_previous_context
tests/unit/ui/test_context.py::test_transition_project_same_id_is_noop
tests/unit/ui/test_context.py::test_repeated_switching_does_not_accumulate_state
tests/unit/ui/test_context.py::test_widget_key_is_deterministic_and_distinct
tests/unit/ui/test_context.py::test_widget_key_is_unambiguous_with_delimiters
tests/unit/ui/test_context.py::test_widget_key_handles_unicode_and_empty_parts
tests/unit/ui/test_context.py::test_no_accessible_projects_clears_project_and_document_state
tests/unit/ui/test_context.py::test_access_revoked_transition_clears_scoped_state
tests/unit/ui/test_context.py::test_first_login_without_project_preserves_global_state
tests/unit/ui/test_context.py::test_widget_key_requires_a_part
tests/unit/ui/test_navigation_targets.py::test_four_entries_map_to_existing_pages
tests/unit/ui/test_navigation_targets.py::test_no_placeholder_targets_remain
tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_cover_stale_selections
tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_preserve_auth_and_nav
tests/unit/ui/test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle
tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_unknown_label_raises
tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_missing_module_raises_nav_error
tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_missing_attribute_raises_nav_error
tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_non_callable_raises_nav_error
tests/unit/ui/test_navigation_targets.py::test_resolve_renderer_valid_returns_callable_without_executing
tests/unit/ui/test_navigation_targets.py::test_main_page_targets_cover_every_main_page
tests/unit/ui/test_navigation_targets.py::test_nav_page_targets_are_a_subset_of_main_page_targets
tests/unit/ui/test_navigation_targets.py::test_run_app_dispatches_every_page_through_execute_page
tests/unit/ui/test_runtime.py::test_classify_validation_is_page
tests/unit/ui/test_runtime.py::test_classify_authorization_is_page
tests/unit/ui/test_runtime.py::test_classify_navigation_is_page
tests/unit/ui/test_runtime.py::test_classify_integrity_is_critical
tests/unit/ui/test_runtime.py::test_classify_operational_is_critical
tests/unit/ui/test_runtime.py::test_classify_unexpected_is_component
tests/unit/ui/test_runtime.py::test_safe_message_validation_is_preserved
tests/unit/ui/test_runtime.py::test_safe_message_authorization_does_not_leak
tests/unit/ui/test_runtime.py::test_safe_message_integrity_uses_fallback
tests/unit/ui/test_runtime.py::test_diagnostic_summary_is_internal
tests/unit/ui/test_runtime.py::test_execute_component_success
tests/unit/ui/test_runtime.py::test_execute_component_recovers_and_reports
tests/unit/ui/test_runtime.py::test_execute_component_reraises_critical
tests/unit/ui/test_runtime.py::test_execute_page_reports_and_stops
tests/unit/ui/test_runtime.py::test_execute_page_reraises_critical_without_stop
tests/unit/ui/test_runtime.py::test_database_infrastructure_errors_are_critical[exc0]
tests/unit/ui/test_runtime.py::test_database_infrastructure_errors_are_critical[exc1]
tests/unit/ui/test_runtime.py::test_database_infrastructure_errors_are_critical[exc2]
tests/unit/ui/test_runtime.py::test_database_error_is_not_a_logout_message
tests/integration/analysis/test_semantic_workflow.py::test_full_workflow_with_semantic_analysis
tests/integration/analysis/test_semantic_workflow.py::test_workflow_analysis_fails_closed_without_analyzer
tests/integration/automation/tasks/test_document_analysis_workflow.py::test_prepare_chunk_analyze_workflow_succeeds
tests/integration/automation/tasks/test_document_analysis_workflow.py::test_prepare_chunk_analyze_workflow_chunk_batch_via_node_output_reference
tests/integration/automation/tasks/test_document_analysis_workflow.py::test_prepare_chunk_analyze_workflow_empty_text
tests/integration/automation/tasks/test_document_analysis_workflow.py::test_prepare_chunk_analyze_workflow_analyzer_not_registered
tests/integration/automation/tasks/test_document_analysis_workflow.py::test_chunk_failure_skips_analysis
tests/integration/automation/tasks/test_document_analysis_workflow.py::test_compiler_rejects_unknown_analysis_output_field
tests/integration/automation/tasks/test_document_analysis_workflow.py::test_compiler_rejects_non_ancestor_analysis_reference
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_full_workflow_pdf_extraction_succeeds
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_full_workflow_docx_extraction_succeeds
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_full_workflow_corrupted_document_fails
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_handler_registered_and_retrievable
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_unknown_task_type_rejected
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_compiler_produces_compiled_plan
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_execution_context_fields_preserved
tests/integration/automation/tasks/test_document_extraction_workflow.py::test_multi_node_workflow_task_run_id_unique_per_node
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_prepare_chunk_workflow_succeeds
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_prepare_chunk_workflow_prepared_text_via_node_output_reference
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_prepare_chunk_workflow_configurable_chunk_params
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_prepare_chunk_workflow_empty_prepared_text
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_prepare_failure_skips_chunking
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_chunk_failure_prepare_succeeded
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_compiler_rejects_unknown_output_field
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_compiler_rejects_non_ancestor_reference
tests/integration/automation/tasks/test_document_text_chunking_workflow.py::test_unknown_task_type_rejected
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_two_node_workflow_succeeds
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_two_node_workflow_raw_text_via_node_output_reference
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_two_node_workflow_docx
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_first_node_failure_marks_workflow_failed
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_second_node_failure_marks_workflow_failed_first_succeeded
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_compiler_rejects_unknown_output_field
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_compiler_rejects_non_ancestor_reference
tests/integration/automation/tasks/test_document_text_preparation_workflow.py::test_unknown_task_type_rejected
tests/integration/automation/test_iso_document_processing_workflow.py::test_catalogue_contains_real_workflow
tests/integration/automation/test_iso_document_processing_workflow.py::test_ui_orchestration_uses_same_catalogue_and_service_path
tests/integration/automation/test_iso_document_processing_workflow.py::test_end_to_end_success
tests/integration/automation/test_iso_document_processing_workflow.py::test_invalid_external_input_not_executed
tests/integration/automation/test_iso_document_processing_workflow.py::test_incompatible_version_not_available
tests/integration/automation/test_iso_document_processing_workflow.py::test_handler_error_reflected
tests/integration/automation/test_iso_document_processing_workflow.py::test_history_isolated_by_project
tests/integration/automation/test_iso_document_processing_workflow.py::test_observer_error_not_false_status
tests/integration/automation/test_iso_workflow.py::test_full_iso_workflow_success
tests/integration/automation/test_iso_workflow.py::test_full_iso_workflow_invalid_chunk_overlap
tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey
tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls
tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules
tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey
tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey
tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey
tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario
tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios
tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py::test_workspace_renders_empty_state_without_error
tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py::test_workspace_progress_and_affordances
tests/integration/compliance_workspace/test_full_journey.py::test_full_journey_j2_through_j10
tests/integration/compliance_workspace/test_journey_human_gates.py::test_j6_blocks_until_every_evidence_reviewed
tests/integration/compliance_workspace/test_journey_human_gates.py::test_j8_blocks_until_snapshot_approved
tests/integration/compliance_workspace/test_journey_human_gates.py::test_unprivileged_role_cannot_drive_human_stage
tests/integration/compliance_workspace/test_journey_project_isolation.py::test_journey_not_visible_across_projects
tests/integration/compliance_workspace/test_journey_project_isolation.py::test_outsider_cannot_start
tests/integration/compliance_workspace/test_journey_project_isolation.py::test_cross_project_document_rejected
tests/integration/compliance_workspace/test_journey_recovery.py::test_clean_recovery_resumes
tests/integration/compliance_workspace/test_journey_recovery.py::test_recovery_blocked_by_inflight_operation
tests/integration/compliance_workspace/test_journey_recovery.py::test_idempotent_complete_reconciles_orphan_running_op
tests/integration/compliance_workspace/test_journey_transaction_integrity.py::test_orchestrator_never_calls_commit
tests/integration/compliance_workspace/test_journey_transaction_integrity.py::test_orchestrator_source_has_no_commit_call
tests/integration/llm/test_llm_evaluation_regression.py::test_full_pipeline_matches_golden_dataset[iso_policy_sample.json]
tests/integration/llm/test_llm_evaluation_regression.py::test_full_pipeline_matches_golden_dataset[iso_access_control_sample.json]
tests/integration/llm/test_llm_evaluation_regression.py::test_full_pipeline_matches_golden_dataset[iso_incident_management_sample.json]
tests/integration/llm/test_llm_evaluation_regression.py::test_pipeline_is_deterministic[iso_policy_sample.json]
tests/integration/llm/test_llm_evaluation_regression.py::test_pipeline_is_deterministic[iso_access_control_sample.json]
tests/integration/llm/test_llm_evaluation_regression.py::test_pipeline_is_deterministic[iso_incident_management_sample.json]
tests/integration/llm/test_llm_evaluation_regression.py::test_pipeline_all_finding_types
tests/integration/llm/test_llm_evaluation_regression.py::test_pipeline_multi_chunk_absolute_offsets
tests/integration/llm/test_llm_evaluation_regression.py::test_handler_raises_when_no_analyzer_registered
tests/integration/llm/test_llm_evaluation_regression.py::test_handler_returns_empty_output_for_empty_findings
tests/integration/llm/test_llm_evaluation_regression.py::test_handler_validates_traceability
tests/integration/llm/test_openai_adapter_integration.py::test_adapter_creates_real_openai_client_when_not_injected
tests/integration/llm/test_openai_adapter_integration.py::test_adapter_uses_injected_real_client_directly
tests/integration/llm/test_openai_adapter_integration.py::test_complete_end_to_end_with_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_complete_uses_real_sdk_call_args
tests/integration/llm/test_openai_adapter_integration.py::test_complete_sdk_called_exactly_once_per_call_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_output_text_mapped_to_text_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_model_from_response_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_provider_is_openai_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_usage_tokens_mapped_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_missing_usage_handled_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_empty_response_rejected_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_unfinished_response_rejected_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_api_timeout_error_mapped_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_authentication_error_mapped_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_rate_limit_error_mapped_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_api_connection_error_mapped_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_api_status_error_mapped_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_unknown_api_error_mapped_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_original_exception_preserved_as_cause_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_stream_true_rejected_before_sdk_call_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_timeout_validation_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_invalid_timeout_rejected_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_close_closes_real_owned_client
tests/integration/llm/test_openai_adapter_integration.py::test_close_does_not_close_injected_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_adapter_implements_llm_client_protocol_real_client
tests/integration/llm/test_openai_adapter_integration.py::test_no_real_network_call_made
tests/integration/llm/test_openai_adapter_integration.py::test_adapter_module_no_network_imports
tests/integration/llm_live/test_openai_live_integration.py::test_openai_adapter_complete_live
tests/integration/llm_live/test_openai_live_integration.py::test_llm_document_analyzer_live
tests/integration/llm_live/test_openai_live_integration.py::test_document_analysis_handler_live
tests/integration/llm_live/test_openai_live_integration.py::test_llm_document_analyzer_multi_chunk_live
tests/integration/services/test_assessment_report_export_service.py::test_export_all_formats_creates_real_files
tests/integration/services/test_assessment_report_export_service.py::test_export_is_bound_to_report_version
tests/integration/services/test_assessment_report_export_service.py::test_re_export_creates_new_artifact
tests/integration/services/test_assessment_report_export_service.py::test_snapshot_is_not_modified_by_export
tests/integration/services/test_assessment_report_export_service.py::test_audit_records_export_and_download
tests/integration/services/test_assessment_report_export_service.py::test_corrupt_snapshot_is_refused
tests/integration/services/test_assessment_report_export_service.py::test_fingerprint_mismatch_is_refused
tests/integration/services/test_assessment_report_export_service.py::test_unknown_snapshot_version_is_refused
tests/integration/services/test_assessment_report_export_service.py::test_storage_write_error_leaves_no_artifact
tests/integration/services/test_assessment_report_export_service.py::test_download_checksum_mismatch_is_refused
tests/integration/services/test_assessment_report_export_service.py::test_project_isolation_and_id_substitution
tests/integration/services/test_assessment_report_export_service.py::test_rbac_auditor_cannot_export
tests/integration/services/test_assessment_report_service.py::test_generate_single_document_report
tests/integration/services/test_assessment_report_service.py::test_generate_multi_document_report
tests/integration/services/test_assessment_report_service.py::test_scope_by_document
tests/integration/services/test_assessment_report_service.py::test_get_list_and_sources
tests/integration/services/test_assessment_report_service.py::test_new_version_is_immutable_and_reflects_changes
tests/integration/services/test_assessment_report_service.py::test_reproducible_content_for_unchanged_data
tests/integration/services/test_assessment_report_service.py::test_audit_records_generation
tests/integration/services/test_assessment_report_service.py::test_unknown_requirement_is_limitation_not_error
tests/integration/services/test_assessment_report_service.py::test_missing_evidence_is_limitation
tests/integration/services/test_assessment_report_service.py::test_foreign_analysis_is_rejected
tests/integration/services/test_assessment_report_service.py::test_foreign_document_is_rejected
tests/integration/services/test_assessment_report_service.py::test_corrupt_evidence_project_is_rejected
tests/integration/services/test_assessment_report_service.py::test_corrupt_source_location_document_is_rejected
tests/integration/services/test_assessment_report_service.py::test_project_isolation_and_report_id_substitution
tests/integration/services/test_assessment_report_service.py::test_rbac_auditor_cannot_generate
tests/integration/services/test_assessment_report_service.py::test_snapshot_version_is_validated
tests/integration/services/test_assessment_report_service.py::test_risk_overview_is_included_and_old_snapshots_remain_valid
tests/integration/services/test_asset_inventory_service.py::test_create_and_get_asset
tests/integration/services/test_asset_inventory_service.py::test_update_asset
tests/integration/services/test_asset_inventory_service.py::test_status_transition_valid
tests/integration/services/test_asset_inventory_service.py::test_status_transition_invalid_rejected
tests/integration/services/test_asset_inventory_service.py::test_archive_asset
tests/integration/services/test_asset_inventory_service.py::test_disposed_asset_editable_rejected
tests/integration/services/test_asset_inventory_service.py::test_owner_must_be_active_member
tests/integration/services/test_asset_inventory_service.py::test_owner_from_other_org_rejected
tests/integration/services/test_asset_inventory_service.py::test_inactive_user_owner_rejected
tests/integration/services/test_asset_inventory_service.py::test_add_and_remove_relationship
tests/integration/services/test_asset_inventory_service.py::test_relationship_cross_tenant_rejected
tests/integration/services/test_asset_inventory_service.py::test_parent_child_cycle_rejected
tests/integration/services/test_asset_inventory_service.py::test_relationship_unknown_type_rejected
tests/integration/services/test_asset_inventory_service.py::test_one_asset_many_risks
tests/integration/services/test_asset_inventory_service.py::test_one_risk_many_assets
tests/integration/services/test_asset_inventory_service.py::test_link_risk_creates_reassessment_trigger
tests/integration/services/test_asset_inventory_service.py::test_material_change_triggers_reassessment
tests/integration/services/test_asset_inventory_service.py::test_nonmaterial_change_no_trigger
tests/integration/services/test_asset_inventory_service.py::test_unlink_risk
tests/integration/services/test_asset_inventory_service.py::test_link_and_unlink_control
tests/integration/services/test_asset_inventory_service.py::test_link_and_unlink_evidence
tests/integration/services/test_asset_inventory_service.py::test_link_control_orphan_rejected
tests/integration/services/test_asset_inventory_service.py::test_readonly_role_cannot_create
tests/integration/services/test_asset_inventory_service.py::test_cross_tenant_asset_access_rejected
tests/integration/services/test_asset_inventory_service.py::test_audit_written_on_create
tests/integration/services/test_asset_inventory_service.py::test_duplicate_code_rejected
tests/integration/services/test_asset_inventory_service.py::test_history
tests/integration/services/test_asset_remediation_service.py::test_create_accepts_every_supported_criticality[Very Low]
tests/integration/services/test_asset_remediation_service.py::test_create_accepts_every_supported_criticality[Low]
tests/integration/services/test_asset_remediation_service.py::test_create_accepts_every_supported_criticality[Medium]
tests/integration/services/test_asset_remediation_service.py::test_create_accepts_every_supported_criticality[High]
tests/integration/services/test_asset_remediation_service.py::test_create_accepts_every_supported_criticality[Critical]
tests/integration/services/test_asset_remediation_service.py::test_create_rejects_invalid_criticality
tests/integration/services/test_asset_remediation_service.py::test_create_allows_empty_criticality_for_legacy
tests/integration/services/test_asset_remediation_service.py::test_update_rejects_invalid_criticality
tests/integration/services/test_asset_remediation_service.py::test_update_accepts_valid_criticality
tests/integration/services/test_asset_remediation_service.py::test_assign_and_replace_owner
tests/integration/services/test_asset_remediation_service.py::test_clear_owner
tests/integration/services/test_asset_remediation_service.py::test_clear_custodian
tests/integration/services/test_asset_remediation_service.py::test_clear_both
tests/integration/services/test_asset_remediation_service.py::test_omitted_owner_unchanged
tests/integration/services/test_asset_remediation_service.py::test_clear_and_assign_conflict_rejected
tests/integration/services/test_asset_remediation_service.py::test_assign_inactive_user_rejected
tests/integration/services/test_asset_remediation_service.py::test_owner_change_triggers_reassessment
tests/integration/services/test_asset_remediation_service.py::test_list_linkable_risks
tests/integration/services/test_asset_remediation_service.py::test_list_linkable_risks_isolated
tests/integration/services/test_asset_remediation_service.py::test_control_link_valid
tests/integration/services/test_asset_remediation_service.py::test_control_link_nonexistent
tests/integration/services/test_asset_remediation_service.py::test_control_implementation_status_projected
tests/integration/services/test_asset_remediation_service.py::test_unlink_control_does_not_damage_implementation
tests/integration/services/test_asset_remediation_service.py::test_double_link_rejected
tests/integration/services/test_asset_remediation_service.py::test_unlink_one_asset_keeps_others
tests/integration/services/test_asset_remediation_service.py::test_affected_assets_json_in_sync
tests/integration/services/test_asset_transaction_integrity.py::test_risk_engine_failure_rolls_back_material_change
tests/integration/services/test_asset_transaction_integrity.py::test_audit_logger_failure_rolls_back_create
tests/integration/services/test_asset_transaction_integrity.py::test_link_sync_failure_rolls_back_link
tests/integration/services/test_asset_transaction_integrity.py::test_unlink_sync_failure_keeps_link_consistent
tests/integration/services/test_asset_transaction_integrity.py::test_persisted_snapshot_immutable_after_asset_change
tests/integration/services/test_compliance_assessment_report_integration.py::test_report_snapshot_embeds_latest_assessment_and_exports_use_it
tests/integration/services/test_document_intelligence_service.py::test_migration_is_idempotent_and_retrieval_works
tests/integration/services/test_document_workspace_service.py::test_document_workspace_aggregates_existing_relationships
tests/integration/services/test_document_workspace_service.py::test_document_workspace_rejects_other_project_document
tests/integration/services/test_document_workspace_service.py::test_document_workspace_allows_unlinked_legacy_document
tests/integration/services/test_document_workspace_service.py::test_processing_failure_is_current_processing_stage
tests/integration/services/test_document_workspace_service.py::test_new_document_starts_at_analysis
tests/integration/services/test_document_workspace_service.py::test_failed_analysis_does_not_complete_workflow
tests/integration/services/test_document_workspace_service.py::test_rejected_finding_completes_review_stage
tests/integration/services/test_document_workspace_service.py::test_treatment_in_progress_is_current_treatment
tests/integration/services/test_document_workspace_service.py::test_under_review_is_current_review
tests/integration/services/test_document_workspace_service.py::test_needs_more_evidence_is_current_review
tests/integration/services/test_document_workspace_service.py::test_mixed_finding_states_keep_review_current
tests/integration/services/test_document_workspace_service.py::test_treated_risk_without_progress_is_current_treatment
tests/integration/services/test_document_workspace_service.py::test_accepted_risk_completes_treatment
tests/integration/services/test_document_workspace_service.py::test_report_without_export_is_current_export
tests/integration/services/test_document_workspace_service.py::test_all_stages_complete_with_export
tests/integration/services/test_findings_persistence.py::test_analysis_persists_findings_and_evidence
tests/integration/services/test_findings_persistence.py::test_findings_visible_through_service
tests/integration/services/test_findings_persistence.py::test_observer_error_does_not_lose_findings
tests/integration/services/test_findings_persistence.py::test_findings_failure_does_not_remove_workflow
tests/integration/services/test_findings_persistence.py::test_persisted_document_handoff_links_analysis_findings_and_evidence
tests/integration/services/test_journey_orchestrator_hardening.py::test_concurrent_start_single_active
tests/integration/services/test_journey_orchestrator_hardening.py::test_db_rejects_second_active_for_same_document
tests/integration/services/test_journey_orchestrator_hardening.py::test_stale_revision_across_sessions
tests/integration/services/test_journey_orchestrator_hardening.py::test_repeated_success_is_idempotent
tests/integration/services/test_journey_orchestrator_hardening.py::test_running_operation_blocks_and_failed_reclaims
tests/integration/services/test_journey_orchestrator_hardening.py::test_completed_stage_reconciles_lingering_running_op
tests/integration/services/test_journey_orchestrator_hardening.py::test_recover_blocked_by_running_op_but_not_by_failed
tests/integration/services/test_journey_orchestrator_hardening.py::test_waiting_is_not_approval_and_real_state_required
tests/integration/services/test_journey_orchestrator_hardening.py::test_start_rejects_foreign_document
tests/integration/services/test_journey_orchestrator_hardening.py::test_non_member_denied_on_all_public_methods
tests/integration/services/test_journey_orchestrator_hardening.py::test_stage_permission_enforced
tests/integration/services/test_journey_orchestrator_hardening.py::test_illegal_transitions_rejected
tests/integration/services/test_journey_orchestrator_hardening.py::test_safe_retry_after_failure
tests/integration/services/test_journey_orchestrator_hardening.py::test_completed_stage_not_reexecuted
tests/integration/services/test_journey_orchestrator_hardening.py::test_result_refs_is_immutable_and_serializes
tests/integration/services/test_journey_orchestrator_service.py::test_start_and_get_persists
tests/integration/services/test_journey_orchestrator_service.py::test_start_is_idempotent
tests/integration/services/test_journey_orchestrator_service.py::test_list_journeys
tests/integration/services/test_journey_orchestrator_service.py::test_non_member_cannot_start
tests/integration/services/test_journey_orchestrator_service.py::test_cross_project_journey_hidden
tests/integration/services/test_journey_orchestrator_service.py::test_complete_j2_requires_document
tests/integration/services/test_journey_orchestrator_service.py::test_complete_j2_with_document
tests/integration/services/test_journey_orchestrator_service.py::test_complete_j3_requires_classification
tests/integration/services/test_journey_orchestrator_service.py::test_complete_is_idempotent
tests/integration/services/test_journey_orchestrator_service.py::test_stale_revision_rejected
tests/integration/services/test_journey_orchestrator_service.py::test_double_begin_stage_conflicts
tests/integration/services/test_journey_orchestrator_service.py::test_wait_for_user_then_complete
tests/integration/services/test_journey_orchestrator_service.py::test_skip_only_risk_stage
tests/integration/services/test_journey_orchestrator_service.py::test_pause_resume_cancel
tests/integration/services/test_journey_orchestrator_service.py::test_completed_is_terminal
tests/integration/services/test_journey_orchestrator_service.py::test_recover_requires_intervention_when_operation_in_flight
tests/integration/services/test_journey_orchestrator_service.py::test_audit_events_recorded
tests/integration/services/test_journey_stage_integrity.py::test_cannot_act_on_future_stage
tests/integration/services/test_journey_stage_integrity.py::test_cannot_skip_j9_before_mandatory_stages
tests/integration/services/test_journey_stage_integrity.py::test_cannot_modify_completed_stage_or_terminal_journey
tests/integration/services/test_journey_stage_integrity.py::test_j9_cannot_be_completed_only_skipped
tests/integration/services/test_journey_stage_integrity.py::test_j6_requires_all_evidence_reviewed
tests/integration/services/test_journey_stage_integrity.py::test_j8_requires_current_snapshot_decision
tests/integration/services/test_passage_evidence_service.py::test_migration_is_idempotent_and_evidence_is_traceable
tests/integration/services/test_passage_evidence_service.py::test_legacy_document_link_survives_migration
tests/integration/services/test_project_integrity.py::test_db_uniqueness_rejects_duplicate
tests/integration/services/test_project_integrity.py::test_db_uniqueness_allows_same_name_different_org
tests/integration/services/test_project_integrity.py::test_migration_creates_single_unique_index_on_fresh_db
tests/integration/services/test_project_integrity.py::test_migration_rejects_legacy_duplicates
tests/integration/services/test_project_integrity.py::test_migration_applies_to_clean_legacy_db
tests/integration/services/test_project_integrity.py::test_service_translates_integrity_error
tests/integration/services/test_project_integrity.py::test_concurrent_duplicate_creation_one_winner
tests/integration/services/test_risk_assessment_service.py::test_create_risk_is_independent_from_findings
tests/integration/services/test_risk_assessment_service.py::test_assess_risk_uses_versioned_profile
tests/integration/services/test_risk_assessment_service.py::test_assess_risk_rejects_out_of_scale_rating
tests/integration/services/test_risk_assessment_service.py::test_link_and_unlink_findings_are_project_scoped
tests/integration/services/test_risk_assessment_service.py::test_create_risk_rejects_empty_title
tests/integration/services/test_risk_assessment_service.py::test_full_treatment_lifecycle
tests/integration/services/test_risk_assessment_service.py::test_review_rework_returns_to_in_progress
tests/integration/services/test_risk_assessment_service.py::test_accept_requires_residual_level_and_comment
tests/integration/services/test_risk_assessment_service.py::test_close_requires_owner_treatment_and_acceptance_review
tests/integration/services/test_risk_assessment_service.py::test_invalid_transition_is_rejected
tests/integration/services/test_risk_assessment_service.py::test_rbac_and_project_isolation
tests/integration/services/test_risk_assessment_service.py::test_list_and_summary_filters
tests/integration/services/test_risk_assessment_service.py::test_audit_rows_are_written_for_creation_and_assessment
tests/integration/services/test_risk_assessment_service.py::test_risk_rows_are_isolated_by_project
tests/integration/services/test_risk_governance_service.py::test_profile_and_criterion_lifecycle_is_immutable_after_approval
tests/integration/services/test_risk_governance_service.py::test_risk_acceptance_uses_approved_criterion_and_fails_closed
tests/integration/services/test_risk_governance_service.py::test_methodology_versioning_is_selective_and_preserves_old_assessment
tests/integration/services/test_risk_governance_service.py::test_governance_rbac_and_project_isolation
tests/integration/services/test_risk_monitoring_service.py::test_treatment_action_lifecycle_and_progress
tests/integration/services/test_risk_monitoring_service.py::test_blocked_and_cancelled_require_reason
tests/integration/services/test_risk_monitoring_service.py::test_invalid_action_transition_is_rejected
tests/integration/services/test_risk_monitoring_service.py::test_overdue_action_is_computed_not_assigned
tests/integration/services/test_risk_monitoring_service.py::test_review_scheduling_and_performance
tests/integration/services/test_risk_monitoring_service.py::test_residual_risk_does_not_rewrite_initial
tests/integration/services/test_risk_monitoring_service.py::test_residual_risk_requires_justification_and_known_actions
tests/integration/services/test_risk_monitoring_service.py::test_notifications_are_deduplicated
tests/integration/services/test_risk_monitoring_service.py::test_mark_notification_read
tests/integration/services/test_risk_monitoring_service.py::test_escalation_lifecycle
tests/integration/services/test_risk_monitoring_service.py::test_monitoring_rbac_and_project_isolation
tests/integration/services/test_risk_monitoring_service.py::test_risk_summary_contains_monitoring_fields
tests/integration/services/test_risk_review_workflow_service.py::test_review_lifecycle_schedule_start_complete_and_queue
tests/integration/services/test_risk_review_workflow_service.py::test_review_scheduling_requires_update_permission
tests/integration/services/test_risk_review_workflow_service.py::test_trigger_acknowledge_and_resolve
tests/integration/services/test_risk_review_workflow_service.py::test_control_effectiveness_change_creates_reassessment_trigger
tests/integration/services/test_risk_treatment_effectiveness_service.py::test_effectiveness_residual_and_acceptance_workflow
tests/integration/services/test_risk_treatment_effectiveness_service.py::test_insufficient_effectiveness_does_not_create_supported_residual
tests/integration/services/test_risk_treatment_effectiveness_service.py::test_risk_acceptance_rbac_and_project_isolation
tests/integration/services/test_risk_treatment_effectiveness_service.py::test_risk_change_invalidates_linked_control_implementation
tests/integration/services/test_snapshot_provenance_integration.py::test_snapshot_embeds_passage_provenance_and_is_immutable
tests/integration/services/test_snapshot_provenance_integration.py::test_legacy_snapshot_without_provenance_is_readable_and_exportable
tests/integration/services/test_snapshot_provenance_integration.py::test_all_formats_use_same_snapshot_and_reexport_is_stable
tests/integration/services/test_source_locations.py::test_single_source_location
tests/integration/services/test_source_locations.py::test_multiple_source_locations_ordered
tests/integration/services/test_source_locations.py::test_legacy_record_without_segments
tests/integration/services/test_source_locations.py::test_missing_document_is_safe
tests/integration/services/test_source_locations.py::test_source_locations_project_isolation
tests/integration/services/test_stage2_document_traceability.py::test_concurrent_persisted_documents_keep_context_and_integrity
tests/integration/services/test_stage2_document_traceability.py::test_revoked_membership_blocks_persisted_document_context
tests/integration/services/test_stage2_document_traceability.py::test_cross_project_document_context_is_rejected_without_findings
tests/integration/services/test_stage2_document_traceability.py::test_legacy_external_input_workflow_remains_unlinked
tests/integration/test_backup_cli.py::test_cli_backup_create_and_verify
tests/integration/test_backup_cli.py::test_cli_stage_restore
tests/integration/test_backup_cli.py::test_cli_activation_requires_confirmation
tests/integration/test_backup_cli.py::test_cli_rejects_non_admin
tests/integration/test_backup_cli.py::test_service_level_rbac_rejects_non_admin
tests/integration/test_backup_cli.py::test_cli_inspect_reports_evidence
tests/integration/test_backup_operations_service.py::test_scheduler_runs_once_per_slot
tests/integration/test_backup_operations_service.py::test_scheduler_disabled_by_default
tests/integration/test_backup_operations_service.py::test_scheduler_requires_admin_enablement
tests/integration/test_backup_operations_service.py::test_scheduler_busy_lock
tests/integration/test_backup_operations_service.py::test_retention_preview_and_safe_delete
tests/integration/test_backup_operations_service.py::test_retention_rejects_last_verified
tests/integration/test_backup_operations_service.py::test_retention_requires_enabled_policy
tests/integration/test_backup_operations_service.py::test_manual_drill_full_activation
tests/integration/test_backup_operations_service.py::test_system_drill_staging_only
tests/integration/test_backup_operations_service.py::test_drill_failure_keeps_artifacts
tests/integration/test_backup_operations_service.py::test_audit_evidence_survives_db_replacement
tests/integration/test_backup_operations_service.py::test_unfinished_operation_is_not_auto_resumed
tests/integration/test_backup_operations_service.py::test_concurrent_backup_lock_blocks_second
tests/integration/test_backup_restore_workspace.py::test_full_backup_restore_cycle
tests/integration/test_backup_restore_workspace.py::test_activation_rejects_non_admin
tests/integration/test_backup_restore_workspace.py::test_inspect_is_read_only
tests/integration/test_backup_set_service.py::test_complete_backup_set_with_database_and_files
tests/integration/test_backup_set_service.py::test_tampered_file_is_detected
tests/integration/test_backup_set_service.py::test_tampered_manifest_is_detected
tests/integration/test_backup_set_service.py::test_missing_file_is_detected
tests/integration/test_backup_set_service.py::test_extra_component_is_detected
tests/integration/test_backup_set_service.py::test_symlink_target_is_never_read
tests/integration/test_backup_set_service.py::test_verification_is_read_only
tests/integration/test_backup_set_service.py::test_existing_destination_remains_unchanged
tests/integration/test_backup_set_service.py::test_failed_operation_cleans_only_own_temporary_artifacts
tests/integration/test_backup_set_service.py::test_snapshot_added_reference_is_rejected
tests/integration/test_backup_set_service.py::test_snapshot_removed_reference_is_rejected
tests/integration/test_backup_set_service.py::test_snapshot_changed_reference_is_rejected
tests/integration/test_compliance_assessment_e2e.py::test_e2e_assessment_snapshot_report_and_export
tests/integration/test_control_implementation_chain.py::test_soa_implementation_assessment_report_chain
tests/integration/test_criterion_provenance_e2e.py::test_criterion_provenance_e2e_and_legacy_report_read
tests/integration/test_data_integrity_workspace.py::test_full_cycle
tests/integration/test_data_integrity_workspace.py::test_non_admin_cannot_run_inventory
tests/integration/test_deployment_upgrade.py::test_clean_install
tests/integration/test_deployment_upgrade.py::test_repeated_initialization_is_safe
tests/integration/test_deployment_upgrade.py::test_upgrade_from_pre_versioning_schema
tests/integration/test_deployment_upgrade.py::test_upgrade_on_current_schema_is_noop
tests/integration/test_deployment_upgrade.py::test_migration_failure_is_explicit
tests/integration/test_deployment_upgrade.py::test_incompatible_schema_blocks_startup
tests/integration/test_deployment_upgrade.py::test_upgrade_blocked_without_backup
tests/integration/test_deployment_upgrade.py::test_backup_and_restore_roundtrip
tests/integration/test_deployment_upgrade.py::test_startup_after_upgrade
tests/integration/test_deployment_upgrade.py::test_old_version_on_new_schema_is_rejected
tests/integration/test_deployment_upgrade.py::test_bad_configuration_reports_not_ready
tests/integration/test_e2e_assessment_pipeline.py::test_full_e2e_pipeline
tests/integration/test_e2e_assessment_pipeline.py::test_document_matrix
tests/integration/test_e2e_assessment_pipeline.py::test_multi_document_report_and_missing_coordinates
tests/integration/test_e2e_assessment_pipeline.py::test_project_isolation_and_substitution
tests/integration/test_e2e_assessment_pipeline.py::test_export_failure_leaves_no_orphan
tests/integration/test_e2e_assessment_pipeline.py::test_live_llm_smoke_not_run_by_default
tests/integration/test_operational_acceptance.py::test_ac01_clean_installation
tests/integration/test_operational_acceptance.py::test_ac02_normal_operations_and_audit
tests/integration/test_operational_acceptance.py::test_ac03_backup_and_verification
tests/integration/test_operational_acceptance.py::test_ac03_backup_rejects_unsafe_components
tests/integration/test_operational_acceptance.py::test_ac04_restore_drill
tests/integration/test_operational_acceptance.py::test_ac05_retention_and_quarantine
tests/integration/test_operational_acceptance.py::test_ac06_data_integrity_and_rbac
tests/integration/test_operational_acceptance.py::test_ac07_upgrade_with_verified_backup
tests/integration/test_operational_acceptance.py::test_ac07_upgrade_blocks_incompatible_version
tests/integration/test_operational_acceptance.py::test_ac08_failed_upgrade_and_recovery
tests/integration/test_operational_acceptance.py::test_ac08_recovery_required_on_integrity_failure
tests/integration/test_operational_acceptance.py::test_ac09_rbac_and_forged_context
tests/integration/test_operational_acceptance.py::test_ac09_revoked_membership_denied
tests/integration/test_operational_acceptance.py::test_ac10_single_host_readiness_is_read_only
tests/integration/test_pipeline.py::test_offline_mock_pipeline_flow
tests/integration/test_restore_activation_service.py::test_successful_activation_replaces_live_state_and_keeps_safety
tests/integration/test_restore_activation_service.py::test_safety_backup_failure_leaves_live_untouched
tests/integration/test_restore_activation_service.py::test_missing_sidecars_activation_and_rollback
tests/integration/test_restore_activation_service.py::test_post_activation_failure_rolls_back
tests/integration/test_restore_activation_service.py::test_failure_during_upload_install_rolls_back
tests/integration/test_restore_activation_service.py::test_failure_after_old_db_moved_before_new_db
tests/integration/test_restore_activation_service.py::test_error_on_each_individual_rename
tests/integration/test_restore_activation_service.py::test_journal_completion_failure_after_rename_rolls_back
tests/integration/test_restore_activation_service.py::test_activation_failed_append_failure_still_rolls_back
tests/integration/test_restore_activation_service.py::test_rollback_started_append_failure_still_rolls_back
tests/integration/test_restore_activation_service.py::test_journal_failure_during_rollback_is_degraded
tests/integration/test_restore_activation_service.py::test_final_rollback_record_failure_reported_separately
tests/integration/test_restore_activation_service.py::test_rollback_failure_preserves_artifacts
tests/integration/test_restore_activation_service.py::test_partial_rollback_preserves_artifacts_and_reports
tests/integration/test_restore_activation_service.py::test_recovery_inspection_after_simulated_crash
tests/integration/test_restore_activation_service.py::test_crash_during_activation_is_incomplete_activation
tests/integration/test_restore_activation_service.py::test_existing_journal_path_is_rejected
tests/integration/test_restore_activation_service.py::test_two_operations_cannot_share_a_journal
tests/integration/test_restore_activation_service.py::test_rollback_verification_failure_preserves_artifacts[_verify_live_database]
tests/integration/test_restore_activation_service.py::test_rollback_verification_failure_preserves_artifacts[_verify_live_files]
tests/integration/test_restore_activation_service.py::test_rollback_verification_failure_preserves_artifacts[_verify_live_references]
tests/integration/test_restore_activation_service.py::test_database_target_on_another_volume_is_rejected
tests/integration/test_restore_activation_service.py::test_journal_inside_staging_is_rejected
tests/integration/test_restore_activation_service.py::test_unexpected_sidecar_type_is_rejected
tests/integration/test_restore_activation_service.py::test_rollback_dir_creation_failure_returns_controlled_result
tests/integration/test_restore_activation_service.py::test_activation_first_intent_write_failure_blocks_rename
tests/integration/test_restore_activation_service.py::test_activation_second_intent_write_failure_rolls_back_first
tests/integration/test_restore_activation_service.py::test_activation_first_intent_fsync_failure_blocks_rename
tests/integration/test_restore_activation_service.py::test_activation_subsequent_intent_fsync_failure_rolls_back_previous
tests/integration/test_restore_activation_service.py::test_rollback_intent_write_failure_still_restores
tests/integration/test_restore_activation_service.py::test_rollback_intent_fsync_failure_still_restores
tests/integration/test_restore_staging_service.py::test_complete_staging_preserves_nested_paths_and_does_not_touch_live
tests/integration/test_restore_staging_service.py::test_tampered_backup_is_rejected_before_staging
tests/integration/test_restore_staging_service.py::test_database_copy_failure_cleans_only_staging
tests/integration/test_restore_staging_service.py::test_upload_copy_failure_cleans_only_staging
tests/integration/test_restore_staging_service.py::test_export_copy_failure_cleans_only_staging
tests/integration/test_restore_staging_service.py::test_hash_verification_failure_is_not_verified
tests/integration/test_restore_staging_service.py::test_final_verification_failure_is_not_verified
tests/integration/test_restore_staging_service.py::test_staged_reference_mismatch_is_detected
tests/integration/test_risk_e2e_journey.py::test_risk_management_e2e_journey
tests/integration/test_soa_assessment_integration.py::test_soa_approval_changes_assessment_fingerprint
tests/integration/test_task_6_3_8_operator_journey.py::test_complete_operator_journey_and_integrity

=================================== ERRORS ====================================
___________ ERROR collecting tests/unit/llm/test_ollama_adapter.py ____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\llm\test_ollama_adapter.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\llm\test_ollama_adapter.py:6: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_ai_provider_selection.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ai_provider_selection.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ai_provider_selection.py:7: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________________ ERROR collecting tests/unit/test_config.py __________________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_config.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_config.py:11: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_e2e08_cleanup_helpers.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_cleanup_helpers.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_cleanup_helpers.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e08_runtime_context.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_runtime_context.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_runtime_context.py:6: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
_______________ ERROR collecting tests/unit/test_e2e08_smoke.py _______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_smoke.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_smoke.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e_harness_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e_harness_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e_harness_integrity.py:20: in <module>
    from sqlite_evidence import sqlite_snapshot_copy
E   ModuleNotFoundError: No module named 'sqlite_evidence'
_____________ ERROR collecting tests/unit/test_ollama_provider.py _____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ollama_provider.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ollama_provider.py:5: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________ ERROR collecting tests/unit/test_task_05_4_ai_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_task_05_4_ai_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_task_05_4_ai_integrity.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_workflow_correlation.py ___________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_workflow_correlation.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_workflow_correlation.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
______ ERROR collecting tests/integration/test_assessment_reports_ui.py _______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_assessment_reports_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_assessment_reports_ui.py:35: in <module>
    from ui import assessment_reports
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_backup_restore_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_backup_restore_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_backup_restore_ui.py:9: in <module>
    from ui import backup_restore
ui\backup_restore.py:13: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_data_integrity_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_data_integrity_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_data_integrity_ui.py:9: in <module>
    from ui import data_integrity
ui\data_integrity.py:12: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_findings_review_ui.py ________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_findings_review_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_findings_review_ui.py:32: in <module>
    from ui import findings_review
ui\findings_review.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
_________ ERROR collecting tests/integration/test_risk_register_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_risk_register_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_risk_register_ui.py:17: in <module>
    from ui import risk_register
ui\risk_register.py:14: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
____ ERROR collecting tests/integration/test_task_05_6a_streamlit_shell.py ____
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6a_streamlit_shell.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6a_streamlit_shell.py:15: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
__ ERROR collecting tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py ___
E   FileNotFoundError: [Errno 2] No such file or directory: 'C:\\projects\\backup\\1511\\AI-ISO27001\\docs\\reports\\evidence_05_6b_e2e_stabilization\\harness.py'
______ ERROR collecting tests/integration/test_task_05_6b_evidence_ui.py ______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6b_evidence_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6b_evidence_ui.py:19: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
_____________ ERROR collecting tests/integration/test_ui_rbac.py ______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_ui_rbac.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_ui_rbac.py:7: in <module>
    from ui import assessment_reports, findings_review, risk_register
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
=========================== short test summary info ===========================
ERROR tests/unit/llm/test_ollama_adapter.py
ERROR tests/unit/test_ai_provider_selection.py
ERROR tests/unit/test_config.py
ERROR tests/unit/test_e2e08_cleanup_helpers.py
ERROR tests/unit/test_e2e08_runtime_context.py
ERROR tests/unit/test_e2e08_smoke.py
ERROR tests/unit/test_e2e_harness_integrity.py
ERROR tests/unit/test_ollama_provider.py
ERROR tests/unit/test_task_05_4_ai_integrity.py
ERROR tests/unit/test_workflow_correlation.py
ERROR tests/integration/test_assessment_reports_ui.py
ERROR tests/integration/test_backup_restore_ui.py
ERROR tests/integration/test_data_integrity_ui.py
ERROR tests/integration/test_findings_review_ui.py
ERROR tests/integration/test_risk_register_ui.py
ERROR tests/integration/test_task_05_6a_streamlit_shell.py
ERROR tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py - FileNotFoundE...
ERROR tests/integration/test_task_05_6b_evidence_ui.py
ERROR tests/integration/test_ui_rbac.py
2019 tests collected, 19 errors in 6.61s
```

