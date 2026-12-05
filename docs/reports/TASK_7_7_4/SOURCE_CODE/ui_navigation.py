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