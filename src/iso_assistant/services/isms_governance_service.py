"""Project-scoped ISMS objective and performance measurement service.

All mutations are caller-transaction-owned: this service flushes domain rows and
AuditLog records but never commits. Read and write boundaries revalidate the live
session, role permission and project membership. Measurements are append-only;
verification is a separate, attributable action.
"""

from __future__ import annotations

import json
import math
import re
from datetime import UTC, date, datetime
from typing import Iterable

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    Document,
    GapAssessment,
    InformationAsset,
    ISMSObjective,
    ISMSObjectiveLink,
    ISMSObjectiveMeasurement,
    ISMSObjectiveMetric,
    ISMSObjectiveRevision,
    ISOControl,
    LocalUser,
    ProjectMembership,
    Risk,
    StatementOfApplicabilityItem,
)
from iso_assistant.domain_config import DomainValidationError, UserContext, require_trusted_context
from iso_assistant.governance.contracts import (
    MetricPerformanceView,
    ObjectiveDashboardView,
    ObjectiveMeasurementView,
    ObjectiveMetricView,
    ObjectiveRevisionView,
    ObjectiveView,
)
from iso_assistant.governance.errors import (
    ISMSGovernanceConflictError,
    ISMSMeasurementNotFoundError,
    ISMSMetricNotFoundError,
    ISMSObjectiveNotFoundError,
)
from iso_assistant.security.audit_logger import AuditLogger

_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9._-]{0,63}$")
_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
_OBJECTIVE_STATUSES = {"DRAFT", "ACTIVE", "ON_HOLD", "ACHIEVED", "CANCELLED"}
_TARGET_OPERATORS = {"AT_LEAST", "AT_MOST", "EQUALS"}
_FREQUENCIES = {"WEEKLY", "MONTHLY", "QUARTERLY", "ANNUALLY", "AD_HOC"}
_AGGREGATIONS = {"LATEST", "AVERAGE", "SUM", "MIN", "MAX"}
_LINK_TYPES = {
    "ASSET": InformationAsset,
    "RISK": Risk,
    "GAP_ASSESSMENT": GapAssessment,
    "SOA_ITEM": StatementOfApplicabilityItem,
    "DOCUMENT": Document,
    "CONTROL": ISOControl,
}
_ALLOWED_TRANSITIONS = {
    "DRAFT": {"CANCELLED"},
    "ACTIVE": {"ON_HOLD", "ACHIEVED", "CANCELLED"},
    "ON_HOLD": {"ACTIVE", "CANCELLED"},
    "ACHIEVED": {"ACTIVE"},
    "CANCELLED": set(),
}


def _now() -> datetime:
    return datetime.now(UTC)


def _finite(value: float | int | None, field: str) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise DomainValidationError(f"{field} must be a number.") from exc
    if not math.isfinite(result):
        raise DomainValidationError(f"{field} must be finite.")
    return result


def _json_ids(value: str | None) -> tuple[str, ...]:
    try:
        parsed = json.loads(value or "[]")
    except (TypeError, ValueError):
        return ()
    if not isinstance(parsed, list):
        return ()
    return tuple(item for item in parsed if isinstance(item, str))


class ISMSGovernanceService:
    """Business operations for objectives, KPIs and evidence-backed measurements."""

    @staticmethod
    def _authorize(db: Session, context: UserContext, project_id: str, permission: Permission) -> UserContext:
        trusted = require_trusted_context(context, db=db)
        trusted.require_permission(permission)
        trusted.require_project_access(project_id)
        return trusted

    @staticmethod
    def _objective(db: Session, project_id: str, objective_id: str) -> ISMSObjective:
        row = db.query(ISMSObjective).filter(
            ISMSObjective.id == objective_id,
            ISMSObjective.project_id == project_id,
        ).one_or_none()
        if row is None:
            raise ISMSObjectiveNotFoundError("Objective was not found in this project.")
        return row

    @staticmethod
    def _metric(db: Session, project_id: str, objective_id: str, metric_id: str) -> ISMSObjectiveMetric:
        row = db.query(ISMSObjectiveMetric).filter(
            ISMSObjectiveMetric.id == metric_id,
            ISMSObjectiveMetric.objective_id == objective_id,
            ISMSObjectiveMetric.project_id == project_id,
        ).one_or_none()
        if row is None:
            raise ISMSMetricNotFoundError("Metric was not found for this objective.")
        return row

    @staticmethod
    def _validate_code(value: str, field: str) -> str:
        clean = (value or "").strip().upper()
        if not _CODE_RE.fullmatch(clean):
            raise DomainValidationError(f"{field} must be 1â€“64 characters: A-Z, 0-9, dot, underscore or hyphen.")
        return clean

    @staticmethod
    def _validate_owner(db: Session, project_id: str, owner_user_id: str | None) -> None:
        if owner_user_id is None:
            return
        valid = (
            db.query(ProjectMembership.id)
            .join(LocalUser, LocalUser.id == ProjectMembership.user_id)
            .filter(
                ProjectMembership.project_id == project_id,
                ProjectMembership.user_id == owner_user_id,
                ProjectMembership.status == "ACTIVE",
                LocalUser.is_active.is_(True),
            )
            .first()
        )
        if valid is None:
            raise DomainValidationError("Objective owner must be an active member of this project.")

    @staticmethod
    def _objective_view(row: ISMSObjective) -> ObjectiveView:
        return ObjectiveView(
            id=row.id, project_id=row.project_id, objective_code=row.objective_code,
            title=row.title, description=row.description, intended_outcome=row.intended_outcome,
            scope=row.scope, owner_user_id=row.owner_user_id, priority=row.priority,
            status=row.status, revision_number=row.revision_number,
            start_date=row.start_date, due_date=row.due_date,
            approved_by=row.approved_by, approved_at=row.approved_at, closed_at=row.closed_at,
            created_by=row.created_by, created_at=row.created_at, updated_at=row.updated_at,
        )

    @staticmethod
    def _revision_snapshot(row: ISMSObjective) -> dict[str, object]:
        return {
            "objective_code": row.objective_code,
            "title": row.title,
            "description": row.description,
            "intended_outcome": row.intended_outcome,
            "scope": row.scope,
            "owner_user_id": row.owner_user_id,
            "priority": row.priority,
            "status": row.status,
            "start_date": row.start_date.isoformat() if row.start_date else None,
            "due_date": row.due_date.isoformat() if row.due_date else None,
        }

    @staticmethod
    def _record_revision(db: Session, row: ISMSObjective, actor: str, reason: str) -> None:
        db.add(ISMSObjectiveRevision(
            project_id=row.project_id,
            objective_id=row.id,
            revision_number=row.revision_number,
            snapshot_json=json.dumps(ISMSGovernanceService._revision_snapshot(row), sort_keys=True),
            change_reason=(reason or "").strip(),
            changed_by=actor,
        ))

    @staticmethod
    def _revision_view(row: ISMSObjectiveRevision) -> ObjectiveRevisionView:
        try:
            snapshot = json.loads(row.snapshot_json)
        except (TypeError, ValueError):
            snapshot = {}
        return ObjectiveRevisionView(
            id=row.id, project_id=row.project_id, objective_id=row.objective_id,
            revision_number=row.revision_number, snapshot=snapshot,
            change_reason=row.change_reason, changed_by=row.changed_by, created_at=row.created_at,
        )

    @staticmethod
    def _metric_view(row: ISMSObjectiveMetric) -> ObjectiveMetricView:
        return ObjectiveMetricView(
            id=row.id, project_id=row.project_id, objective_id=row.objective_id,
            metric_code=row.metric_code, name=row.name, description=row.description,
            unit=row.unit, baseline_value=row.baseline_value, target_value=row.target_value,
            target_operator=row.target_operator, frequency=row.frequency,
            aggregation=row.aggregation, is_active=row.is_active, created_by=row.created_by,
            created_at=row.created_at, updated_at=row.updated_at,
        )

    @staticmethod
    def _measurement_view(row: ISMSObjectiveMeasurement) -> ObjectiveMeasurementView:
        return ObjectiveMeasurementView(
            id=row.id, project_id=row.project_id, objective_id=row.objective_id,
            metric_id=row.metric_id, measured_value=row.measured_value,
            period_start=row.period_start, period_end=row.period_end,
            measured_at=row.measured_at, source=row.source, notes=row.notes,
            evidence_document_ids=_json_ids(row.evidence_document_ids_json),
            recorded_by=row.recorded_by, verified_by=row.verified_by,
            verified_at=row.verified_at, created_at=row.created_at,
        )

    @staticmethod
    def create_objective(
        db: Session, user_context: UserContext, project_id: str, *,
        objective_code: str, title: str, description: str = "",
        intended_outcome: str = "", scope: str = "", owner_user_id: str | None = None,
        priority: str = "MEDIUM", start_date: date | None = None, due_date: date | None = None,
    ) -> ObjectiveView:
        trusted = ISMSGovernanceService._authorize(
            db, user_context, project_id, Permission.MANAGE_ISMS_GOVERNANCE
        )
        code = ISMSGovernanceService._validate_code(objective_code, "Objective code")
        clean_title = (title or "").strip()
        if not clean_title or len(clean_title) > 255:
            raise DomainValidationError("Objective title is required and must not exceed 255 characters.")
        if priority not in _PRIORITIES:
            raise DomainValidationError(f"Unknown objective priority: {priority}.")
        if start_date and due_date and due_date < start_date:
            raise DomainValidationError("Objective due date cannot precede its start date.")
        ISMSGovernanceService._validate_owner(db, project_id, owner_user_id)
        if db.query(ISMSObjective.id).filter(
            ISMSObjective.project_id == project_id, ISMSObjective.objective_code == code
        ).first():
            raise DomainValidationError(f"Objective code '{code}' already exists in this project.")
        row = ISMSObjective(
            project_id=project_id, objective_code=code, title=clean_title,
            description=(description or "").strip(), intended_outcome=(intended_outcome or "").strip(),
            scope=(scope or "").strip(), owner_user_id=owner_user_id, priority=priority,
            status="DRAFT", start_date=start_date, due_date=due_date, created_by=trusted.user_id,
        )
        db.add(row)
        db.flush()
        ISMSGovernanceService._record_revision(db, row, trusted.user_id, "Initial objective definition")
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_OBJECTIVE_CREATED, "ISMSObjective", row.id,
            trusted.user_id, new_state={"objective_code": code, "title": clean_title, "status": row.status},
        )
        db.flush()
        return ISMSGovernanceService._objective_view(row)

    @staticmethod
    def update_objective(
        db: Session, user_context: UserContext, project_id: str, objective_id: str, *,
        title: str | None = None, description: str | None = None,
        intended_outcome: str | None = None, scope: str | None = None,
        owner_user_id: str | None = None, priority: str | None = None,
        start_date: date | None = None, due_date: date | None = None,
        change_reason: str = "",
    ) -> ObjectiveView:
        trusted = ISMSGovernanceService._authorize(db, user_context, project_id, Permission.MANAGE_ISMS_GOVERNANCE)
        row = ISMSGovernanceService._objective(db, project_id, objective_id)
        if row.status in {"ACHIEVED", "CANCELLED"}:
            raise ISMSGovernanceConflictError("Closed objectives cannot be edited.")
        previous_snapshot = ISMSGovernanceService._revision_snapshot(row)
        previous = {"title": row.title, "priority": row.priority, "owner_user_id": row.owner_user_id,
                    "start_date": row.start_date.isoformat() if row.start_date else None,
                    "due_date": row.due_date.isoformat() if row.due_date else None}
        if title is not None:
            clean = title.strip()
            if not clean or len(clean) > 255:
                raise DomainValidationError("Objective title is required and must not exceed 255 characters.")
            row.title = clean
        for field, value in (("description", description), ("intended_outcome", intended_outcome), ("scope", scope)):
            if value is not None:
                setattr(row, field, value.strip())
        if owner_user_id is not None:
            ISMSGovernanceService._validate_owner(db, project_id, owner_user_id)
            row.owner_user_id = owner_user_id
        if priority is not None:
            if priority not in _PRIORITIES:
                raise DomainValidationError(f"Unknown objective priority: {priority}.")
            row.priority = priority
        if start_date is not None:
            row.start_date = start_date
        if due_date is not None:
            row.due_date = due_date
        if row.start_date and row.due_date and row.due_date < row.start_date:
            raise DomainValidationError("Objective due date cannot precede its start date.")
        if ISMSGovernanceService._revision_snapshot(row) == previous_snapshot:
            raise DomainValidationError("No objective changes were supplied.")
        row.revision_number += 1
        row.updated_at = _now()
        db.flush()
        ISMSGovernanceService._record_revision(db, row, trusted.user_id, change_reason)
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_OBJECTIVE_UPDATED, "ISMSObjective", row.id,
            trusted.user_id, previous_state=previous,
            new_state={"title": row.title, "priority": row.priority, "owner_user_id": row.owner_user_id,
                        "start_date": row.start_date.isoformat() if row.start_date else None,
                        "due_date": row.due_date.isoformat() if row.due_date else None},
        )
        db.flush()
        return ISMSGovernanceService._objective_view(row)

    @staticmethod
    def list_revisions(
        db: Session, user_context: UserContext, project_id: str, objective_id: str,
    ) -> list[ObjectiveRevisionView]:
        ISMSGovernanceService._authorize(db, user_context, project_id, Permission.VIEW_PROJECT)
        ISMSGovernanceService._objective(db, project_id, objective_id)
        rows = db.query(ISMSObjectiveRevision).filter(
            ISMSObjectiveRevision.project_id == project_id,
            ISMSObjectiveRevision.objective_id == objective_id,
        ).order_by(ISMSObjectiveRevision.revision_number.desc()).all()
        return [ISMSGovernanceService._revision_view(row) for row in rows]

    @staticmethod
    def list_objectives(
        db: Session, user_context: UserContext, project_id: str, *, status: str | None = None,
    ) -> list[ObjectiveView]:
        ISMSGovernanceService._authorize(db, user_context, project_id, Permission.VIEW_PROJECT)
        query = db.query(ISMSObjective).filter(ISMSObjective.project_id == project_id)
        if status is not None:
            if status not in _OBJECTIVE_STATUSES:
                raise DomainValidationError(f"Unknown objective status: {status}.")
            query = query.filter(ISMSObjective.status == status)
        return [ISMSGovernanceService._objective_view(row) for row in query.order_by(ISMSObjective.due_date, ISMSObjective.objective_code).all()]

    @staticmethod
    def approve_objective(db: Session, user_context: UserContext, project_id: str, objective_id: str) -> ObjectiveView:
        trusted = ISMSGovernanceService._authorize(db, user_context, project_id, Permission.REVIEW_ISMS_GOVERNANCE)
        row = ISMSGovernanceService._objective(db, project_id, objective_id)
        if row.status != "DRAFT":
            raise ISMSGovernanceConflictError("Only draft objectives can be approved.")
        if trusted.user_id in {row.created_by, row.owner_user_id}:
            raise DomainValidationError("Objective approval must be performed by someone other than its creator and owner.")
        if not row.owner_user_id or not row.due_date:
            raise DomainValidationError("Objective approval requires an owner and a due date.")
        if db.query(ISMSObjectiveMetric.id).filter(
            ISMSObjectiveMetric.objective_id == row.id,
            ISMSObjectiveMetric.project_id == project_id,
            ISMSObjectiveMetric.is_active.is_(True),
        ).count() == 0:
            raise DomainValidationError("At least one active performance metric is required before approval.")
        row.status = "ACTIVE"
        row.approved_by = trusted.user_id
        row.approved_at = _now()
        row.updated_at = _now()
        db.flush()
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_OBJECTIVE_APPROVED, "ISMSObjective", row.id,
            trusted.user_id, previous_state={"status": "DRAFT"}, new_state={"status": "ACTIVE"},
        )
        db.flush()
        return ISMSGovernanceService._objective_view(row)

    @staticmethod
    def change_objective_status(
        db: Session, user_context: UserContext, project_id: str, objective_id: str,
        new_status: str, *, comment: str = "",
    ) -> ObjectiveView:
        trusted = ISMSGovernanceService._authorize(db, user_context, project_id, Permission.MANAGE_ISMS_GOVERNANCE)
        row = ISMSGovernanceService._objective(db, project_id, objective_id)
        if new_status not in _OBJECTIVE_STATUSES or new_status not in _ALLOWED_TRANSITIONS.get(row.status, set()):
            raise ISMSGovernanceConflictError(f"Objective transition {row.status} -> {new_status} is not allowed.")
        if new_status == "ACHIEVED":
            metrics = db.query(ISMSObjectiveMetric).filter(
                ISMSObjectiveMetric.project_id == project_id,
                ISMSObjectiveMetric.objective_id == objective_id,
                ISMSObjectiveMetric.is_active.is_(True),
            ).all()
            if not metrics:
                raise DomainValidationError("An objective without active metrics cannot be marked achieved.")
            for metric in metrics:
                verified_rows = db.query(ISMSObjectiveMeasurement).filter(
                    ISMSObjectiveMeasurement.project_id == project_id,
                    ISMSObjectiveMeasurement.metric_id == metric.id,
                    ISMSObjectiveMeasurement.verified_at.is_not(None),
                ).order_by(ISMSObjectiveMeasurement.measured_at.desc()).all()
                aggregate = ISMSGovernanceService._aggregate_value(metric, verified_rows)
                if aggregate is None or not ISMSGovernanceService._on_target(metric, aggregate):
                    raise DomainValidationError(f"Metric '{metric.metric_code}' has no verified on-target measurement.")
        old_status = row.status
        row.status = new_status
        row.closed_at = _now() if new_status in {"ACHIEVED", "CANCELLED"} else None
        row.updated_at = _now()
        db.flush()
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_OBJECTIVE_STATUS_CHANGED, "ISMSObjective", row.id,
            trusted.user_id, previous_state={"status": old_status}, new_state={"status": new_status},
            comment=(comment or "").strip() or None,
        )
        db.flush()
        return ISMSGovernanceService._objective_view(row)

    @staticmethod
    def create_metric(
        db: Session, user_context: UserContext, project_id: str, objective_id: str, *,
        metric_code: str, name: str, unit: str, target_value: float,
        description: str = "", baseline_value: float | None = None,
        target_operator: str = "AT_LEAST", frequency: str = "MONTHLY",
        aggregation: str = "LATEST",
    ) -> ObjectiveMetricView:
        trusted = ISMSGovernanceService._authorize(db, user_context, project_id, Permission.MANAGE_ISMS_GOVERNANCE)
        objective = ISMSGovernanceService._objective(db, project_id, objective_id)
        if objective.status not in {"DRAFT", "ACTIVE"}:
            raise ISMSGovernanceConflictError("Metrics cannot be added to a closed or cancelled objective.")
        code = ISMSGovernanceService._validate_code(metric_code, "Metric code")
        clean_name, clean_unit = (name or "").strip(), (unit or "").strip()
        if not clean_name or len(clean_name) > 255 or not clean_unit or len(clean_unit) > 64:
            raise DomainValidationError("Metric name and unit are required (maximum 255 and 64 characters).")
        if target_operator not in _TARGET_OPERATORS or frequency not in _FREQUENCIES or aggregation not in _AGGREGATIONS:
            raise DomainValidationError("Unsupported metric target operator, frequency or aggregation.")
        target = _finite(target_value, "target_value")
        if target is None:
            raise DomainValidationError("target_value is required.")
        baseline = _finite(baseline_value, "baseline_value")
        if db.query(ISMSObjectiveMetric.id).filter(
            ISMSObjectiveMetric.project_id == project_id,
            ISMSObjectiveMetric.objective_id == objective_id,
            ISMSObjectiveMetric.metric_code == code,
        ).first():
            raise DomainValidationError(f"Metric code '{code}' already exists for this objective.")
        row = ISMSObjectiveMetric(
            project_id=project_id, objective_id=objective_id, metric_code=code,
            name=clean_name, description=(description or "").strip(), unit=clean_unit,
            baseline_value=baseline, target_value=target, target_operator=target_operator,
            frequency=frequency, aggregation=aggregation, is_active=True, created_by=trusted.user_id,
        )
        db.add(row)
        db.flush()
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_METRIC_CREATED, "ISMSObjectiveMetric", row.id,
            trusted.user_id, new_state={"objective_id": objective_id, "metric_code": code,
                                        "target_value": target, "target_operator": target_operator},
        )
        db.flush()
        return ISMSGovernanceService._metric_view(row)

    @staticmethod
    def list_metrics(db: Session, user_context: UserContext, project_id: str, objective_id: str) -> list[ObjectiveMetricView]:
        ISMSGovernanceService._authorize(db, user_context, project_id, Permission.VIEW_PROJECT)
        ISMSGovernanceService._objective(db, project_id, objective_id)
        rows = db.query(ISMSObjectiveMetric).filter(
            ISMSObjectiveMetric.project_id == project_id,
            ISMSObjectiveMetric.objective_id == objective_id,
        ).order_by(ISMSObjectiveMetric.metric_code).all()
        return [ISMSGovernanceService._metric_view(row) for row in rows]

    @staticmethod
    def _on_target(metric: ISMSObjectiveMetric, value: float) -> bool:
        if metric.target_operator == "AT_LEAST":
            return value >= metric.target_value
        if metric.target_operator == "AT_MOST":
            return value <= metric.target_value
        return math.isclose(value, metric.target_value, rel_tol=1e-9, abs_tol=1e-9)

    @staticmethod
    def _aggregate_value(metric: ISMSObjectiveMetric, rows: list[ISMSObjectiveMeasurement]) -> float | None:
        """Aggregate independently verified values according to the metric contract."""
        if not rows:
            return None
        values = [row.measured_value for row in rows]
        if metric.aggregation == "AVERAGE":
            return sum(values) / len(values)
        if metric.aggregation == "SUM":
            return sum(values)
        if metric.aggregation == "MIN":
            return min(values)
        if metric.aggregation == "MAX":
            return max(values)
        return rows[0].measured_value  # LATEST; rows are ordered newest first.

    @staticmethod
    def record_measurement(
        db: Session, user_context: UserContext, project_id: str, objective_id: str, metric_id: str, *,
        measured_value: float, period_start: date, period_end: date,
        measured_at: datetime | None = None, source: str = "MANUAL", notes: str = "",
        evidence_document_ids: Iterable[str] = (),
    ) -> ObjectiveMeasurementView:
        trusted = ISMSGovernanceService._authorize(db, user_context, project_id, Permission.MANAGE_ISMS_GOVERNANCE)
        objective = ISMSGovernanceService._objective(db, project_id, objective_id)
        metric = ISMSGovernanceService._metric(db, project_id, objective_id, metric_id)
        if objective.status != "ACTIVE":
            raise ISMSGovernanceConflictError("Measurements can only be recorded for active objectives.")
        if not metric.is_active:
            raise ISMSGovernanceConflictError("Measurements cannot be recorded for an inactive metric.")
        value = _finite(measured_value, "measured_value")
        if value is None:
            raise DomainValidationError("measured_value is required.")
        if period_end < period_start:
            raise DomainValidationError("Measurement period_end cannot precede period_start.")
        timestamp = measured_at or _now()
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        if not period_start <= timestamp.date() <= period_end:
            raise DomainValidationError("measured_at must fall within the declared measurement period.")
        ids = tuple(dict.fromkeys(item.strip() for item in evidence_document_ids if isinstance(item, str) and item.strip()))
        if len(ids) > 100:
            raise DomainValidationError("A measurement can reference at most 100 evidence documents.")
        if ids:
            found = {
                row[0] for row in db.query(Document.id).filter(
                    Document.project_id == project_id, Document.id.in_(ids)
                ).all()
            }
            missing = set(ids) - found
            if missing:
                raise DomainValidationError("One or more evidence documents are not available in this project.")
        row = ISMSObjectiveMeasurement(
            project_id=project_id, objective_id=objective_id, metric_id=metric_id,
            measured_value=value, period_start=period_start, period_end=period_end,
            measured_at=timestamp, source=(source or "MANUAL").strip()[:64] or "MANUAL",
            notes=(notes or "").strip(), evidence_document_ids_json=json.dumps(list(ids)),
            recorded_by=trusted.user_id,
        )
        db.add(row)
        db.flush()
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_MEASUREMENT_RECORDED, "ISMSObjectiveMeasurement", row.id,
            trusted.user_id, new_state={"objective_id": objective_id, "metric_id": metric_id,
                                        "measured_value": value, "period_start": period_start.isoformat(),
                                        "period_end": period_end.isoformat(), "evidence_count": len(ids)},
        )
        db.flush()
        return ISMSGovernanceService._measurement_view(row)

    @staticmethod
    def verify_measurement(
        db: Session, user_context: UserContext, project_id: str, measurement_id: str, *, comment: str = "",
    ) -> ObjectiveMeasurementView:
        trusted = ISMSGovernanceService._authorize(db, user_context, project_id, Permission.REVIEW_ISMS_GOVERNANCE)
        row = db.query(ISMSObjectiveMeasurement).filter(
            ISMSObjectiveMeasurement.id == measurement_id,
            ISMSObjectiveMeasurement.project_id == project_id,
        ).one_or_none()
        if row is None:
            raise ISMSMeasurementNotFoundError("Measurement was not found in this project.")
        if row.verified_at is not None:
            raise ISMSGovernanceConflictError("Measurement has already been verified.")
        if row.recorded_by == trusted.user_id:
            raise DomainValidationError("A measurement must be verified by a different user than its recorder.")
        row.verified_by = trusted.user_id
        row.verified_at = _now()
        db.flush()
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_MEASUREMENT_VERIFIED, "ISMSObjectiveMeasurement", row.id,
            trusted.user_id, new_state={"verified": True, "recorded_by": row.recorded_by},
            comment=(comment or "").strip() or None,
        )
        db.flush()
        return ISMSGovernanceService._measurement_view(row)

    @staticmethod
    def list_measurements(
        db: Session, user_context: UserContext, project_id: str, objective_id: str, metric_id: str | None = None,
    ) -> list[ObjectiveMeasurementView]:
        ISMSGovernanceService._authorize(db, user_context, project_id, Permission.VIEW_PROJECT)
        ISMSGovernanceService._objective(db, project_id, objective_id)
        query = db.query(ISMSObjectiveMeasurement).filter(
            ISMSObjectiveMeasurement.project_id == project_id,
            ISMSObjectiveMeasurement.objective_id == objective_id,
        )
        if metric_id is not None:
            ISMSGovernanceService._metric(db, project_id, objective_id, metric_id)
            query = query.filter(ISMSObjectiveMeasurement.metric_id == metric_id)
        rows = query.order_by(ISMSObjectiveMeasurement.measured_at.desc()).all()
        return [ISMSGovernanceService._measurement_view(row) for row in rows]

    @staticmethod
    def link_entity(
        db: Session, user_context: UserContext, project_id: str, objective_id: str, *,
        entity_type: str, entity_id: str, relationship: str = "SUPPORTS", rationale: str = "",
    ) -> str:
        trusted = ISMSGovernanceService._authorize(db, user_context, project_id, Permission.MANAGE_ISMS_GOVERNANCE)
        ISMSGovernanceService._objective(db, project_id, objective_id)
        kind = (entity_type or "").strip().upper()
        model = _LINK_TYPES.get(kind)
        if model is None:
            raise DomainValidationError(f"Unsupported objective link type: {entity_type}.")
        query = db.query(model.id).filter(model.id == entity_id)
        if kind != "CONTROL":
            query = query.filter(model.project_id == project_id)
        if query.first() is None:
            raise DomainValidationError("Linked entity was not found in this project.")
        relation = (relationship or "SUPPORTS").strip().upper()
        if relation not in {"SUPPORTS", "MEASURES", "MITIGATES", "DEPENDS_ON", "EVIDENCES"}:
            raise DomainValidationError("Unsupported objective relationship type.")
        existing = db.query(ISMSObjectiveLink).filter(
            ISMSObjectiveLink.project_id == project_id, ISMSObjectiveLink.objective_id == objective_id,
            ISMSObjectiveLink.entity_type == kind, ISMSObjectiveLink.entity_id == entity_id,
        ).first()
        if existing:
            raise ISMSGovernanceConflictError("This entity is already linked to the objective.")
        row = ISMSObjectiveLink(
            project_id=project_id, objective_id=objective_id, entity_type=kind, entity_id=entity_id,
            relationship=relation, rationale=(rationale or "").strip(), created_by=trusted.user_id,
        )
        db.add(row)
        db.flush()
        AuditLogger.log_action(
            db, project_id, AuditAction.ISMS_OBJECTIVE_LINKED, "ISMSObjectiveLink", row.id,
            trusted.user_id, new_state={"objective_id": objective_id, "entity_type": kind,
                                        "entity_id": entity_id, "relationship": relation},
        )
        db.flush()
        return row.id

    @staticmethod
    def performance_for_metric(
        db: Session, user_context: UserContext, project_id: str, objective_id: str, metric_id: str,
    ) -> MetricPerformanceView:
        ISMSGovernanceService._authorize(db, user_context, project_id, Permission.VIEW_PROJECT)
        metric = ISMSGovernanceService._metric(db, project_id, objective_id, metric_id)
        verified_rows = db.query(ISMSObjectiveMeasurement).filter(
            ISMSObjectiveMeasurement.project_id == project_id,
            ISMSObjectiveMeasurement.metric_id == metric_id,
            ISMSObjectiveMeasurement.verified_at.is_not(None),
        ).order_by(ISMSObjectiveMeasurement.measured_at.desc()).all()
        latest = verified_rows[0] if verified_rows else None
        aggregate = ISMSGovernanceService._aggregate_value(metric, verified_rows)
        if aggregate is None:
            status, variance = "NO_VERIFIED_DATA", None
        else:
            variance = aggregate - metric.target_value
            status = "ON_TARGET" if ISMSGovernanceService._on_target(metric, aggregate) else "OFF_TARGET"
        return MetricPerformanceView(
            metric=ISMSGovernanceService._metric_view(metric),
            latest_measurement=ISMSGovernanceService._measurement_view(latest) if latest else None,
            evaluated_value=aggregate, performance_status=status, variance=variance,
        )

    @staticmethod
    def dashboard(db: Session, user_context: UserContext, project_id: str) -> ObjectiveDashboardView:
        ISMSGovernanceService._authorize(db, user_context, project_id, Permission.VIEW_PROJECT)
        objectives = db.query(ISMSObjective).filter(ISMSObjective.project_id == project_id).all()
        metrics = db.query(ISMSObjectiveMetric).filter(
            ISMSObjectiveMetric.project_id == project_id, ISMSObjectiveMetric.is_active.is_(True)
        ).all()
        on_target = off_target = no_data = 0
        for metric in metrics:
            verified_rows = db.query(ISMSObjectiveMeasurement).filter(
                ISMSObjectiveMeasurement.project_id == project_id,
                ISMSObjectiveMeasurement.metric_id == metric.id,
                ISMSObjectiveMeasurement.verified_at.is_not(None),
            ).order_by(ISMSObjectiveMeasurement.measured_at.desc()).all()
            aggregate = ISMSGovernanceService._aggregate_value(metric, verified_rows)
            if aggregate is None:
                no_data += 1
            elif ISMSGovernanceService._on_target(metric, aggregate):
                on_target += 1
            else:
                off_target += 1
        today = date.today()
        return ObjectiveDashboardView(
            project_id=project_id, total_objectives=len(objectives),
            draft_objectives=sum(o.status == "DRAFT" for o in objectives),
            active_objectives=sum(o.status == "ACTIVE" for o in objectives),
            on_hold_objectives=sum(o.status == "ON_HOLD" for o in objectives),
            achieved_objectives=sum(o.status == "ACHIEVED" for o in objectives),
            overdue_objectives=sum(o.status == "ACTIVE" and o.due_date is not None and o.due_date < today for o in objectives),
            total_metrics=len(metrics), metrics_on_target=on_target, metrics_off_target=off_target,
            metrics_without_verified_data=no_data, generated_at=_now(),
        )
