"""Legacy report snapshot compatibility checks for TASK 7.4.2."""

from __future__ import annotations

from datetime import UTC, datetime

from iso_assistant.reports.contracts import AssessmentReportSnapshot, ReportAssessmentSnapshot
from iso_assistant.services.assessment_report_service import (
    LEGACY_IMPLEMENTATION_SNAPSHOT_VERSION,
    SNAPSHOT_VERSION,
    ReportSnapshotBuilder,
)
from tests.unit.reports.test_export_renderers import _snapshot

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _assessment() -> ReportAssessmentSnapshot:
    return ReportAssessmentSnapshot(
        snapshot_id="snapshot-1",
        control_id="A.5.15",
        control_title="Access control",
        snapshot_version=1,
        schema_version="7.0.0",
        algorithm_version="rule-engine-1",
        status="COMPLIANT",
        rationale="Reviewed evidence.",
        evidence_fingerprint="a" * 64,
        approval_status="APPROVED",
        approved_by="admin",
        approved_at=NOW,
        created_by="admin",
        created_at=NOW,
        supersedes_snapshot_id=None,
        implementation_fingerprint="b" * 64,
        implementation_status="Implemented",
        control_owner_id="owner",
        effectiveness_result="Effective",
    )


def test_legacy_6_snapshot_without_implementation_fields_is_readable():
    current = _snapshot().model_copy(
        update={
            "snapshot_version": LEGACY_IMPLEMENTATION_SNAPSHOT_VERSION,
            "assessment_snapshots": [_assessment()],
        }
    )
    data = current.model_dump(mode="json")
    for assessment in data["assessment_snapshots"]:
        for field in (
            "implementation_fingerprint",
            "implementation_status",
            "control_owner_id",
            "effectiveness_result",
        ):
            assessment.pop(field, None)

    legacy = AssessmentReportSnapshot.model_validate(data)
    assert legacy.snapshot_version == LEGACY_IMPLEMENTATION_SNAPSHOT_VERSION
    embedded = legacy.assessment_snapshots[0]
    assert embedded.implementation_status is None
    assert embedded.effectiveness_result is None
    assert len(ReportSnapshotBuilder.fingerprint(legacy)) == 64


def test_current_7_snapshot_fingerprint_includes_implementation_fields():
    current = _snapshot().model_copy(
        update={
            "snapshot_version": SNAPSHOT_VERSION,
            "assessment_snapshots": [_assessment()],
        }
    )
    changed = current.model_copy(
        update={
            "assessment_snapshots": [
                _assessment().model_copy(
                    update={"effectiveness_result": "Ineffective"}
                )
            ]
        }
    )
    assert ReportSnapshotBuilder.fingerprint(current) != ReportSnapshotBuilder.fingerprint(
        changed
    )