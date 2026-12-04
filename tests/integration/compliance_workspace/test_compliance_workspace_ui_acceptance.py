"""TASK 7.6.2.5 - Compliance workspace UI acceptance.

The Streamlit runtime is optional in CI; when it is unavailable the render check is
skipped rather than failed (environment limitation, not a product defect). The
pure presentational helpers are always exercised because they carry the
acceptance-relevant behaviour (progress, per-stage affordances, context hand-off).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from iso_assistant.journey.contracts import JourneyState, JourneyStatus, StageId


def test_workspace_renders_empty_state_without_error():
    pytest.importorskip("streamlit", reason="streamlit not installed")
    from ui.compliance_workspace import render_compliance_workspace

    # No project selected -> renders an informational empty state and returns.
    render_compliance_workspace(None, None)


def test_workspace_progress_and_affordances():
    from ui import compliance_workspace_helpers as H

    state = JourneyState(
        journey_id="j",
        project_id="p",
        document_id=None,
        assessment_id=None,
        report_id=None,
        current_stage=StageId.J2_UPLOAD,
        status=JourneyStatus.READY,
        stage_statuses=[],
        state_version=1,
        revision=1,
        started_by="u",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        completed_at=None,
        last_error=None,
    )
    assert H.overall_progress(state) == 0
    # "Start" is offered only when no journey exists yet.
    assert H.can_start(None) is True
    assert H.can_start(state) is False
    assert H.can_pause(state) is False
    assert H.can_resume(state) is False
    assert H.can_cancel(state) is True