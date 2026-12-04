"""Journey transition-table tests (TASK 7.6.2.2)."""

from __future__ import annotations

from iso_assistant.journey.contracts import (
    JOURNEY_TRANSITIONS,
    STAGE_TRANSITIONS,
    JourneyStatus,
    StageStatus,
)


def test_completed_is_terminal():
    assert JOURNEY_TRANSITIONS[JourneyStatus.COMPLETED] == frozenset()
    assert JOURNEY_TRANSITIONS[JourneyStatus.CANCELLED] == frozenset()


def test_running_can_wait_and_pause():
    running = JOURNEY_TRANSITIONS[JourneyStatus.RUNNING]
    assert JourneyStatus.WAITING_FOR_USER in running
    assert JourneyStatus.PAUSED in running
    assert JourneyStatus.COMPLETED in running


def test_failed_can_only_retry_or_cancel():
    failed = JOURNEY_TRANSITIONS[JourneyStatus.FAILED]
    assert failed == frozenset({JourneyStatus.RUNNING, JourneyStatus.CANCELLED})


def test_stage_completed_and_skipped_terminal():
    assert STAGE_TRANSITIONS[StageStatus.COMPLETED] == frozenset()
    assert STAGE_TRANSITIONS[StageStatus.SKIPPED] == frozenset()


def test_stage_pending_can_run_or_skip():
    pending = STAGE_TRANSITIONS[StageStatus.PENDING]
    assert StageStatus.RUNNING in pending
    assert StageStatus.SKIPPED in pending