"""Compliance Workspace helper tests (TASK 7.6.2.3).

Pure logic only (no Streamlit import), so these run in the standard test stack.
"""

from __future__ import annotations

from datetime import UTC, datetime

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
    assert H.nav_updates("Evidence", "d1") == {"workspace_document_id": "d1"}
    assert H.nav_updates("Control Monitoring", "d1") == {}
    assert H.nav_updates("Document Workspace", None) == {}


def test_default_document_index():
    ids = ["a", "b", "c"]
    assert H.default_document_index(ids, "b") == 1
    assert H.default_document_index(ids, "missing") == 0
    assert H.default_document_index(ids, None) == 0