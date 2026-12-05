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
    assert widget_key("project", "A", "doc", "1") == "project|A|doc|1"
    assert widget_key("project", "A", "doc", "1") == widget_key(
        "project", "A", "doc", "1"
    )
    assert widget_key("project", "A") != widget_key("project", "B")
    assert widget_key("doc", "1") != widget_key("doc", "2")


def test_widget_key_ignores_empty_parts() -> None:
    assert widget_key("project", None, "", "A") == "project|A"


def test_widget_key_requires_a_part() -> None:
    with pytest.raises(ValueError):
        widget_key(None, "")