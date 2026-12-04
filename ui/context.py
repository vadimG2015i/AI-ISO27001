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