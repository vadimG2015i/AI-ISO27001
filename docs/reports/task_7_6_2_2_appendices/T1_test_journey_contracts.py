"""Journey contract tests (TASK 7.6.2.2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from iso_assistant.journey.contracts import (
    JOURNEY_ACTIVE_STATUSES,
    STAGE_ORDER,
    JourneyState,
    JourneyStatus,
    StageId,
    StageState,
    StageStatus,
)


def test_stage_order_excludes_j1_and_is_ordered():
    assert StageId.J2_UPLOAD.value == "J2_UPLOAD"
    assert STAGE_ORDER[0] == StageId.J2_UPLOAD
    assert STAGE_ORDER[-1] == StageId.J10_REPORT
    assert not hasattr(StageId, "J1_PROJECT")


def test_active_statuses_exclude_terminal_and_draft():
    assert JourneyStatus.COMPLETED not in JOURNEY_ACTIVE_STATUSES
    assert JourneyStatus.CANCELLED not in JOURNEY_ACTIVE_STATUSES
    assert JourneyStatus.DRAFT not in JOURNEY_ACTIVE_STATUSES
    assert JourneyStatus.RUNNING in JOURNEY_ACTIVE_STATUSES


def test_stage_state_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        StageState(
            stage=StageId.J2_UPLOAD,
            status=StageStatus.PENDING,
            unexpected="x",
        )


def test_stage_state_invalid_enum_rejected():
    with pytest.raises(ValidationError):
        StageState(stage="J2_UPLOAD", status="BOGUS")


def test_journey_state_roundtrip_json():
    state = JourneyState(
        journey_id="j1",
        project_id="p1",
        document_id=None,
        assessment_id=None,
        report_id=None,
        current_stage=StageId.J2_UPLOAD,
        status=JourneyStatus.READY,
        stage_statuses=(
            StageState(stage=StageId.J2_UPLOAD, status=StageStatus.PENDING),
        ),
        state_version=1,
        revision=1,
        started_by="u1",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
        completed_at=None,
        last_error=None,
    )
    dumped = state.model_dump(mode="json")
    restored = JourneyState.model_validate(dumped)
    assert restored == state


def test_journey_state_no_orm_fields():
    fields = set(JourneyState.model_fields)
    assert "orm" not in fields
    assert "db" not in fields