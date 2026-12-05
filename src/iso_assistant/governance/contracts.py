"""Immutable read contracts for ISMS objective governance."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class _FrozenView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ObjectiveView(_FrozenView):
    id: str
    project_id: str
    objective_code: str
    title: str
    description: str
    intended_outcome: str
    scope: str
    owner_user_id: str | None
    priority: str
    status: str
    revision_number: int
    start_date: date | None
    due_date: date | None
    approved_by: str | None
    approved_at: datetime | None
    closed_at: datetime | None
    created_by: str
    created_at: datetime
    updated_at: datetime


class ObjectiveRevisionView(_FrozenView):
    id: str
    project_id: str
    objective_id: str
    revision_number: int
    snapshot: dict[str, object]
    change_reason: str
    changed_by: str
    created_at: datetime


class ObjectiveMetricView(_FrozenView):
    id: str
    project_id: str
    objective_id: str
    metric_code: str
    name: str
    description: str
    unit: str
    baseline_value: float | None
    target_value: float
    target_operator: str
    frequency: str
    aggregation: str
    is_active: bool
    created_by: str
    created_at: datetime
    updated_at: datetime


class ObjectiveMeasurementView(_FrozenView):
    id: str
    project_id: str
    objective_id: str
    metric_id: str
    measured_value: float
    period_start: date
    period_end: date
    measured_at: datetime
    source: str
    notes: str
    evidence_document_ids: tuple[str, ...]
    recorded_by: str
    verified_by: str | None
    verified_at: datetime | None
    created_at: datetime


class MetricPerformanceView(_FrozenView):
    metric: ObjectiveMetricView
    latest_measurement: ObjectiveMeasurementView | None
    evaluated_value: float | None
    performance_status: str
    variance: float | None


class ObjectiveDashboardView(_FrozenView):
    project_id: str
    total_objectives: int
    draft_objectives: int
    active_objectives: int
    on_hold_objectives: int
    achieved_objectives: int
    overdue_objectives: int
    total_metrics: int
    metrics_on_target: int
    metrics_off_target: int
    metrics_without_verified_data: int
    generated_at: datetime
