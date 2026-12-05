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


def test_navigation_entries_map_to_existing_pages():
    assert set(NAV_PAGE_TARGETS) == {
        "ISO Controls",
        "Gap Analysis",
        "Risk Register",
        "Reports",
        "ISMS Governance",
    }
    expected = {
        "ISO Controls": ("ui.control_monitoring", "render_control_monitoring"),
        "Gap Analysis": ("ui.document_workspace", "render_document_workspace"),
        "Risk Register": ("ui.risk_register", "render_risk_register"),
        "Reports": ("ui.assessment_reports", "render_assessment_reports"),
        "ISMS Governance": ("ui.isms_governance", "render_isms_governance"),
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
        "ISMS Governance",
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
