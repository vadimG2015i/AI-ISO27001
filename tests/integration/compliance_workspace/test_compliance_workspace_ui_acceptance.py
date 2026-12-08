"""TASK 7.6.2.5 - Compliance workspace UI acceptance.

The Streamlit runtime is optional in CI; when it is unavailable the render check is
skipped rather than failed (environment limitation, not a product defect). The
pure presentational helpers are always exercised because they carry the
acceptance-relevant behaviour (progress, per-stage affordances, context hand-off).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from iso_assistant.journey.contracts import (
    JourneyState,
    JourneyStatus,
    StageId,
    StageState,
    StageStatus,
)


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


def test_stage_routes_open_pages_with_the_required_domain_actions():
    from ui import compliance_workspace_helpers as H

    assert H.STAGE_PAGE == {
        StageId.J2_UPLOAD: "Evidence",
        StageId.J3_INTELLIGENCE: "Document Workspace",
        StageId.J4_SCOPE: "Document Workspace",
        StageId.J5_EVIDENCE_DISCOVERY: "Document Workspace",
        StageId.J6_EVIDENCE_VERIFICATION: "Document Workspace",
        StageId.J7_ASSESSMENT: "Document Workspace",
        StageId.J8_HUMAN_REVIEW: "Document Workspace",
        StageId.J9_RISK_TREATMENT: "Risk Register",
        StageId.J10_REPORT: "Reports",
    }
    assert H.nav_updates("Evidence", "document-1") == {
        "workspace_document_id": "document-1",
        "evidence_selected_id": "document-1",
    }
    assert H.nav_updates("Document Workspace", "document-1") == {
        "workspace_document_id": "document-1",
    }


def test_human_gate_needs_explicit_domain_verification():
    from ui import compliance_workspace_helpers as H

    state = JourneyState(
        journey_id="j",
        project_id="p",
        document_id="d",
        assessment_id=None,
        report_id=None,
        current_stage=StageId.J8_HUMAN_REVIEW,
        status=JourneyStatus.RUNNING,
        stage_statuses=tuple(
            StageState(
                stage=stage,
                status=(
                    StageStatus.RUNNING
                    if stage == StageId.J8_HUMAN_REVIEW
                    else StageStatus.PENDING
                ),
            )
            for stage in StageId
        ),
        state_version=1,
        revision=1,
        started_by="u",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        completed_at=None,
        last_error=None,
    )

    assert H.can_complete(state, StageId.J8_HUMAN_REVIEW) is False
    assert H.can_confirm_human_gate(state, StageId.J8_HUMAN_REVIEW) is True
    assert H.can_confirm_human_gate(state, StageId.J6_EVIDENCE_VERIFICATION) is False

    risk_state = state.model_copy(
        update={
            "current_stage": StageId.J9_RISK_TREATMENT,
            "stage_statuses": tuple(
                StageState(
                    stage=stage,
                    status=(
                        StageStatus.RUNNING
                        if stage == StageId.J9_RISK_TREATMENT
                        else StageStatus.PENDING
                    ),
                )
                for stage in StageId
            ),
        }
    )
    assert H.can_complete(risk_state, StageId.J9_RISK_TREATMENT) is False
    assert H.can_skip(risk_state, StageId.J9_RISK_TREATMENT) is True