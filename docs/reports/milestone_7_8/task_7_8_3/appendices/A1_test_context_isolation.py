"""Project/document context isolation tests (TASK 7.8.3, Workstream B).

These tests prove that state derived from one project or document can never be
observed after a switch to another project or document, while global UI and
authentication state is preserved.
"""

from __future__ import annotations

import pytest

from ui.context import (
    DOCUMENT_SCOPED_STATE_KEYS,
    PROJECT_SCOPED_KEY_PREFIXES,
    clear_document_context,
    clear_project_context,
    is_document_scoped,
    is_project_scoped,
    transition_project,
    widget_key,
)

GLOBAL_STATE: dict[str, object] = {
    "nav_selection": "Reports",
    "auth_session_token": "opaque-token",
    "__project_selector": "Project A (Org A)",
}

PROJECT_A_STATE: dict[str, object] = {
    "selected_project_id": "project-a",
    "workspace_document_id": "doc-a",
    "evidence_selected_id": "evidence-a",
    "ws_open_run": "run-a",
    "ws_evidence_passage": "passage-a",
    "ar_open": "report-a",
    "fr_open": "finding-a",
    "risk_selected_id": "risk-a",
    "asset_codes": ["asset-a"],
    "automation_selected_run_id": "automation-a",
    "hist_open": "history-a",
    "dep_open": "dependency-a",
    "del_open": "delete-a",
    "recon_open": "recon-a",
    "ext_open": "external-a",
    "view_run": "view-a",
}


def _seed(state: dict[str, object], project_id: str, document_id: str) -> None:
    state.update(PROJECT_A_STATE)
    state["selected_project_id"] = project_id
    state["workspace_document_id"] = document_id
    for key in list(state):
        if key.startswith(("ws_", "ar_", "fr_", "risk_", "asset_", "automation_")):
            state[key] = f"{key}-{project_id}"


def test_switch_from_a_to_b_removes_every_a_scoped_key() -> None:
    state: dict[str, object] = {**GLOBAL_STATE}
    _seed(state, "project-a", "doc-a")
    a_scoped = {key for key in state if is_project_scoped(key)}

    assert transition_project(state, "project-a", "project-b") is True

    assert a_scoped
    assert not (a_scoped & set(state))
    # ``selected_project_id`` is the selector value, not derived project state.
    assert state == {**GLOBAL_STATE, "selected_project_id": "project-a"}


def test_switch_to_b_does_not_expose_a_document() -> None:
    state: dict[str, object] = {**GLOBAL_STATE}
    _seed(state, "project-a", "doc-a")

    transition_project(state, "project-a", "project-b")

    assert "workspace_document_id" not in state
    assert "evidence_selected_id" not in state
    assert not any(key.endswith("-project-a") for key in state)


def test_global_and_auth_state_survive_every_switch() -> None:
    state: dict[str, object] = {**GLOBAL_STATE}
    _seed(state, "project-a", "doc-a")

    for project in ("project-b", "project-c", "project-a"):
        transition_project(state, state.get("selected_project_id"), project)
        state["selected_project_id"] = project
        assert state["nav_selection"] == "Reports"
        assert state["auth_session_token"] == "opaque-token"
        assert state["__project_selector"] == "Project A (Org A)"


def test_document_switch_isolates_document_state_but_keeps_project() -> None:
    state: dict[str, object] = {**GLOBAL_STATE}
    _seed(state, "project-a", "doc-a")
    project_keys_before = {
        key: value
        for key, value in state.items()
        if is_project_scoped(key) and not is_document_scoped(key)
    }

    removed = clear_document_context(state)

    assert "workspace_document_id" in removed
    assert "evidence_selected_id" in removed
    assert "ws_evidence_passage" in removed
    for key, value in project_keys_before.items():
        assert state[key] == value
    assert state["nav_selection"] == "Reports"


def test_widget_keys_are_isolated_per_project_and_document() -> None:
    a = widget_key("project", "project-a", "doc", "doc-a")
    b = widget_key("project", "project-b", "doc", "doc-b")
    a_other_doc = widget_key("project", "project-a", "doc", "doc-b")

    assert a != b
    assert a != a_other_doc
    assert b != a_other_doc
    assert widget_key("project", "project-a", "doc", "doc-a") == a


@pytest.mark.parametrize(
    "sequence",
    [
        ("project-a", "project-b"),
        ("project-a", "project-b", "project-a"),
        ("project-a", "project-b", "project-c", "project-b"),
    ],
)
def test_repeated_switches_never_accumulate_scoped_state(sequence: tuple[str, ...]) -> None:
    state: dict[str, object] = {**GLOBAL_STATE}
    previous: str | None = None
    for project in sequence:
        _seed(state, project, f"doc-{project}")
        transition_project(state, previous, project)
        previous = project

    assert not any(key.endswith(tuple(f"-{p}" for p in sequence)) for key in state)
    assert state["nav_selection"] == "Reports"
    assert state["auth_session_token"] == "opaque-token"


def test_clear_project_context_is_idempotent() -> None:
    state: dict[str, object] = {**GLOBAL_STATE}
    _seed(state, "project-a", "doc-a")

    first = clear_project_context(state)
    second = clear_project_context(state)

    assert first
    assert second == []
    assert state == {**GLOBAL_STATE, "selected_project_id": "project-a"}


def test_every_inventoried_prefix_is_detected() -> None:
    for prefix in PROJECT_SCOPED_KEY_PREFIXES:
        assert is_project_scoped(f"{prefix}sample")
    for key in DOCUMENT_SCOPED_STATE_KEYS:
        assert is_document_scoped(key)
        assert is_project_scoped(key)


def test_unknown_keys_are_not_treated_as_scoped() -> None:
    assert not is_project_scoped("nav_selection")
    assert not is_project_scoped("__project_selector")
    assert not is_project_scoped("auth_session_token")
    assert not is_document_scoped("nav_selection")
    assert not is_document_scoped("risk_selected_id")