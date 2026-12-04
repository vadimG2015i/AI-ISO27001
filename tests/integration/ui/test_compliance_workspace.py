"""Compliance Workspace UI smoke test (TASK 7.6.2.3).

Skipped when Streamlit is not installed (environment limitation). The behavioural
guarantees are covered by the orchestrator suite and the pure helper tests.
"""

from __future__ import annotations

import pytest

pytest.importorskip("streamlit")


def test_module_imports_and_exposes_render():
    from ui.compliance_workspace import render_compliance_workspace

    assert callable(render_compliance_workspace)


def test_helpers_expose_action_predicates():
    from ui import compliance_workspace_helpers as H

    for name in (
        "can_start", "can_pause", "can_resume", "can_cancel", "can_recover",
        "can_begin", "can_complete", "can_skip", "can_retry",
    ):
        assert callable(getattr(H, name))