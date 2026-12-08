"""Compliance Workspace helper tests (TASK 7.6.2.3).

Pure logic only (no Streamlit import), so these run in the standard test stack.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from iso_assistant.journey.contracts import (
    STAGE_ORDER,
    JourneyState,
    JourneyStatus,
    StageId,
    StageState,
    StageStatus,
)
from ui import compliance_workspace_helpers as H

_NOW = datetime.now(UTC)


def _states(mapping):
    return tuple(
        StageState(stage=s, status=mapping.get(s, StageStatus.PENDING)) for s in STAGE_ORDER
    )


def _state(status, current, mapping):
    return JourneyState(
        journey_id="j1", project_id="p1", document_id=None, assessment_id=None,
        report_id=None, current_stage=current, status=status,
        stage_statuses=_states(mapping), state_version=1, revision=1, started_by="u",
        created_at=_NOW, updated_at=_NOW, completed_at=None, last_error=None,
    )


def test_can_start_only_when_no_journey():
    assert H.can_start(None) is True
    assert H.can_start(_state(JourneyStatus.READY, StageId.J2_UPLOAD, {})) is False


def test_pause_resume_cancel_recover():
    running = _state(JourneyStatus.RUNNING, StageId.J2_UPLOAD, {StageId.J2_UPLOAD: StageStatus.RUNNING})
    assert H.can_pause(running) and not H.can_resume(running)
    paused = _state(JourneyStatus.PAUSED, StageId.J2_UPLOAD, {})
    assert H.can_resume(paused) and not H.can_pause(paused)
    rec = _state(JourneyStatus.RECOVERY_REQUIRED, StageId.J2_UPLOAD, {})
    assert H.can_recover(rec)
    completed = _state(JourneyStatus.COMPLETED, StageId.J10_REPORT, {})
    assert not H.can_cancel(completed)
    assert H.can_cancel(running)


def test_can_begin_only_current_pending_or_failed():
    st = _state(JourneyStatus.RUNNING, StageId.J3_INTELLIGENCE,
                {StageId.J2_UPLOAD: StageStatus.COMPLETED})
    assert H.can_begin(st, StageId.J3_INTELLIGENCE) is True   # current, PENDING
    assert H.can_begin(st, StageId.J4_SCOPE) is False          # future
    assert H.can_begin(st, StageId.J2_UPLOAD) is False         # completed


def test_can_complete_excludes_human_gated_and_j9():
    base = {StageId.J2_UPLOAD: StageStatus.RUNNING}
    st = _state(JourneyStatus.RUNNING, StageId.J2_UPLOAD, base)
    assert H.can_complete(st, StageId.J2_UPLOAD) is True
    j6 = _state(JourneyStatus.RUNNING, StageId.J6_EVIDENCE_VERIFICATION,
                {StageId.J6_EVIDENCE_VERIFICATION: StageStatus.RUNNING})
    assert H.can_complete(j6, StageId.J6_EVIDENCE_VERIFICATION) is False
    j8 = _state(JourneyStatus.RUNNING, StageId.J8_HUMAN_REVIEW,
                {StageId.J8_HUMAN_REVIEW: StageStatus.RUNNING})
    assert H.can_complete(j8, StageId.J8_HUMAN_REVIEW) is False
    j9 = _state(JourneyStatus.RUNNING, StageId.J9_RISK_TREATMENT,
                {StageId.J9_RISK_TREATMENT: StageStatus.RUNNING})
    assert H.can_complete(j9, StageId.J9_RISK_TREATMENT) is False
    assert H.can_complete(st, StageId.J4_SCOPE) is False  # future


def test_can_skip_only_j9_current():
    j9 = _state(JourneyStatus.RUNNING, StageId.J9_RISK_TREATMENT, {})
    assert H.can_skip(j9, StageId.J9_RISK_TREATMENT) is True
    j2 = _state(JourneyStatus.RUNNING, StageId.J2_UPLOAD, {})
    assert H.can_skip(j2, StageId.J9_RISK_TREATMENT) is False  # not current
    assert H.can_skip(j9, StageId.J2_UPLOAD) is False          # not J9


def test_can_retry_failed_current():
    st = _state(JourneyStatus.FAILED, StageId.J2_UPLOAD,
                {StageId.J2_UPLOAD: StageStatus.FAILED})
    assert H.can_retry(st, StageId.J2_UPLOAD) is True
    ok = _state(JourneyStatus.RUNNING, StageId.J2_UPLOAD,
                {StageId.J2_UPLOAD: StageStatus.RUNNING})
    assert H.can_retry(ok, StageId.J2_UPLOAD) is False


def test_overall_progress_and_rows():
    mapping = {s: StageStatus.COMPLETED for s in STAGE_ORDER[:4]}
    mapping[StageId.J9_RISK_TREATMENT] = StageStatus.SKIPPED
    st = _state(JourneyStatus.RUNNING, StageId.J10_REPORT, mapping)
    assert H.overall_progress(st) == round(100 * 5 / len(STAGE_ORDER))
    rows = H.stage_rows(st)
    assert [r["stage"] for r in rows] == list(STAGE_ORDER)
    current = [r for r in rows if r["is_current"]]
    assert len(current) == 1 and current[0]["stage"] == StageId.J10_REPORT


def test_nav_updates_only_for_document_pages():
    assert H.nav_updates("Document Workspace", "d1") == {"workspace_document_id": "d1"}
    assert H.nav_updates("Evidence", "d1") == {
        "workspace_document_id": "d1",
        "evidence_selected_id": "d1",
    }
    assert H.nav_updates("Control Monitoring", "d1") == {}
    assert H.nav_updates("Document Workspace", None) == {}


def test_nav_updates_preserves_evidence_selected_id():
    """D2 regression: Evidence navigation must carry evidence_selected_id so the
    Evidence page can bind the selected document context."""
    updates = H.nav_updates("Evidence", "doc-42")
    assert updates["workspace_document_id"] == "doc-42"
    assert updates["evidence_selected_id"] == "doc-42"

    # Non-document pages must not inject document-scoped state.
    assert H.nav_updates("Risk Register", "doc-42") == {}
    assert H.nav_updates("Reports", "doc-42") == {}


def test_journey_stage_routes_resolve_to_registered_domain_renderers():
    pytest.importorskip(
        "streamlit", reason="streamlit not installed; renderer import requires UI runtime"
    )
    from ui.navigation import PAGE_REGISTRY, resolve_renderer

    expected = {
        StageId.J8_HUMAN_REVIEW: (
            "Document Workspace",
            "ui.document_workspace",
            "render_document_workspace",
        ),
        StageId.J9_RISK_TREATMENT: (
            "Risk Register",
            "ui.risk_register",
            "render_risk_register",
        ),
        StageId.J10_REPORT: (
            "Reports",
            "ui.assessment_reports",
            "render_assessment_reports",
        ),
    }

    for stage, (label, module, renderer_name) in expected.items():
        assert H.STAGE_PAGE[stage] == label
        definition = PAGE_REGISTRY[label]
        assert definition.target == (module, renderer_name)
        renderer = resolve_renderer(label)
        assert renderer.__module__ == module
        assert renderer.__name__ == renderer_name
        expected_updates = (
            {"workspace_document_id": "doc-1"}
            if stage == StageId.J8_HUMAN_REVIEW
            else {}
        )
        assert H.nav_updates(label, "doc-1") == expected_updates


def test_default_document_index():
    ids = ["a", "b", "c"]
    assert H.default_document_index(ids, "b") == 1
    assert H.default_document_index(ids, "missing") == 0
    assert H.default_document_index(ids, None) == 0