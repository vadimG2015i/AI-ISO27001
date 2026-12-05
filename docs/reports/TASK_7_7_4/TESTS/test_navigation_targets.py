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