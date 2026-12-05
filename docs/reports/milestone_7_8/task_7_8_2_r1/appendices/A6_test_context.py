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