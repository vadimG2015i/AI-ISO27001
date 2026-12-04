"""Controlled data lifecycle management (Milestone 6.4.4).

Implements the *mutating* half of Milestone 6.4.4 behind explicit,
fail-closed, administrator-only entry points:

* a static lifecycle map of the persistent entities and their file references;
* dependency analysis before any deletion;
* controlled deletion with a preview plan and an exact typed confirmation;
* safe reconciliation that can only *quarantine* orphan files (never delete)
  and only after a fresh re-verification of the inventory.

Nothing in this module deletes data automatically. Deletion requires an
explicit plan, an exact confirmation phrase and a re-check that the target is
still safe to delete. Reconciliation never destroys data: orphan files are
moved into a quarantine directory for manual review.
"""

from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.domain_config import UserContext, require_admin_permission
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.services.backup_set_service import (
    _lstat_regular_file,
    _path_is_symlink_or_reparse,
)
from iso_assistant.services.data_integrity_service import (
    DataIntegrityService,
    IntegrityInventory,
    IntegrityIssue,
    IntegrityIssueCode,
)

_ENTITY_DOCUMENT = "document"
_ENTITY_EXPORT = "assessment_report_export"

# Actions emitted by a deletion plan.
ACTION_DELETE_ROW = "DELETE_ROW"
ACTION_DELETE_FILE = "DELETE_FILE"

# Reconciliation actions.
RECONCILE_QUARANTINE = "QUARANTINE_ORPHAN_FILE"
RECONCILE_REPORT_ONLY = "REPORT_ONLY"


@dataclass(frozen=True)
class DependentEdge:
    """One declared dependency of an entity on another table."""

    entity_type: str
    field: str
    on_delete: str
    blocking: bool


@dataclass(frozen=True)
class LifecycleEntity:
    """Static lifecycle descriptor for one persistent entity."""

    entity_type: str
    table: str
    file_field: str | None
    storage_root: str | None
    dependents: tuple[DependentEdge, ...]


def lifecycle_map() -> tuple[LifecycleEntity, ...]:
    """Return the declared lifecycle map (static, read-only)."""

    return (
        LifecycleEntity(
            entity_type=_ENTITY_DOCUMENT,
            table="documents",
            file_field="stored_path",
            storage_root="upload",
            dependents=(
                DependentEdge("evidence", "document_id", "SET NULL", False),
                DependentEdge("evidence_source_location", "document_id", "SET NULL", False),
                DependentEdge("finding", "document_id", "SET NULL", False),
                DependentEdge("semantic_analysis_run", "document_id", "SET NULL", False),
                DependentEdge("control_evidence_link", "evidence_id", "CASCADE", True),
            ),
        ),
        LifecycleEntity(
            entity_type=_ENTITY_EXPORT,
            table="assessment_report_exports",
            file_field="storage_path",
            storage_root="export",
            dependents=(),
        ),
        LifecycleEntity(
            entity_type="assessment_report",
            table="assessment_reports",
            file_field=None,
            storage_root=None,
            dependents=(DependentEdge("assessment_report_export", "report_id", "CASCADE", True),),
        ),
        LifecycleEntity(
            entity_type="finding",
            table="findings",
            file_field=None,
            storage_root=None,
            dependents=(DependentEdge("evidence", "finding_id", "CASCADE", True),),
        ),
        LifecycleEntity(
            entity_type="evidence",
            table="evidence",
            file_field=None,
            storage_root=None,
            dependents=(
                DependentEdge("evidence_source_location", "evidence_id", "CASCADE", True),
            ),
        ),
        LifecycleEntity(
            entity_type="workflow_run",
            table="workflow_runs",
            file_field=None,
            storage_root=None,
            dependents=(
                DependentEdge("workflow_node_run", "run_id", "CASCADE", True),
                DependentEdge("semantic_analysis_run", "workflow_run_id", "SET NULL", False),
                DependentEdge("finding", "workflow_run_id", "SET NULL", False),
            ),
        ),
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class DependencyCount:
    entity_type: str
    field: str
    count: int
    blocking: bool


@dataclass(frozen=True)
class DependencyReport:
    entity_type: str
    entity_id: str
    project_id: str | None
    exists: bool
    checked_at: str
    dependencies: tuple[DependencyCount, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def blocking_count(self) -> int:
        return sum(dep.count for dep in self.dependencies if dep.blocking)

    @property
    def safe_to_delete(self) -> bool:
        return self.exists and self.blocking_count == 0


@dataclass(frozen=True)
class PlannedAction:
    action: str
    entity_type: str
    entity_id: str
    path: str | None
    detail: str


@dataclass(frozen=True)
class DeletionPlan:
    plan_id: str
    entity_type: str
    entity_id: str
    project_id: str | None
    created_at: str
    actions: tuple[PlannedAction, ...]
    safe: bool
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class DeletionResult:
    plan_id: str
    entity_type: str
    entity_id: str
    executed_at: str
    status: str
    actions_taken: tuple[str, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReconciliationAction:
    code: str
    action: str
    entity_type: str
    entity_id: str
    path: str | None
    detail: str


@dataclass(frozen=True)
class ReconciliationPlan:
    plan_id: str
    run_id: str
    created_at: str
    actions: tuple[ReconciliationAction, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReconciliationResult:
    plan_id: str
    executed_at: str
    status: str
    quarantined: tuple[str, ...]
    skipped: tuple[str, ...]
    warnings: tuple[str, ...] = ()


def deletion_confirmation(entity_type: str, entity_id: str) -> str:
    return f"DELETE {entity_type} {entity_id}"


def reconciliation_confirmation(run_id: str) -> str:
    return f"RECONCILE {run_id}"


def _entity(entity_type: str) -> LifecycleEntity | None:
    for item in lifecycle_map():
        if item.entity_type == entity_type:
            return item
    return None


class DataLifecycleService:
    """Dependency analysis, controlled deletion and safe reconciliation."""

    def __init__(
        self,
        upload_dir: Path,
        export_dir: Path,
        quarantine_dir: Path,
        integrity_service: DataIntegrityService | None = None,
    ) -> None:
        self.upload_dir = Path(os.path.abspath(upload_dir.expanduser())).resolve(strict=False)
        self.export_dir = Path(os.path.abspath(export_dir.expanduser())).resolve(strict=False)
        self.quarantine_dir = Path(
            os.path.abspath(quarantine_dir.expanduser())
        ).resolve(strict=False)
        self.integrity = integrity_service or DataIntegrityService(
            self.upload_dir, self.export_dir
        )

    # -- dependency analysis ------------------------------------------------

    def dependency_report(
        self,
        db: Session,
        user_context: UserContext | None,
        entity_type: str,
        entity_id: str,
        project_id: str | None = None,
    ) -> DependencyReport:
        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        descriptor = _entity(entity_type)
        if descriptor is None:
            raise ValueError(f"Unknown entity type: {entity_type!r}")

        exists = self._entity_exists(db, descriptor, entity_id)
        if project_id is not None:
            context.require_project_access(project_id)

        dependencies: list[DependencyCount] = []
        warnings: list[str] = []
        if exists:
            for edge in descriptor.dependents:
                count = self._count_dependents(db, edge, entity_id)
                dependencies.append(
                    DependencyCount(
                        entity_type=edge.entity_type,
                        field=edge.field,
                        count=count,
                        blocking=edge.blocking,
                    )
                )
        else:
            warnings.append("entity_not_found")

        return DependencyReport(
            entity_type=entity_type,
            entity_id=entity_id,
            project_id=project_id,
            exists=exists,
            checked_at=_now(),
            dependencies=tuple(dependencies),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _entity_exists(db: Session, descriptor: LifecycleEntity, entity_id: str) -> bool:
        model = _model_for(descriptor.table)
        return db.query(model.id).filter(model.id == entity_id).first() is not None

    @staticmethod
    def _count_dependents(db: Session, edge: DependentEdge, entity_id: str) -> int:
        model = _model_for(_table_for_entity(edge.entity_type))
        return db.query(model.id).filter(getattr(model, edge.field) == entity_id).count()

    # -- controlled deletion ------------------------------------------------

    def plan_deletion(
        self,
        db: Session,
        user_context: UserContext | None,
        entity_type: str,
        entity_id: str,
        project_id: str | None = None,
    ) -> DeletionPlan:
        require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        if entity_type not in {_ENTITY_DOCUMENT, _ENTITY_EXPORT}:
            raise ValueError(
                "Controlled deletion is only supported for document and "
                "assessment_report_export entities."
            )
        report = self.dependency_report(
            db, user_context, entity_type, entity_id, project_id
        )
        actions: list[PlannedAction] = []
        warnings: list[str] = list(report.warnings)
        if report.exists:
            actions.append(
                PlannedAction(
                    action=ACTION_DELETE_ROW,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    path=None,
                    detail="Delete the database record.",
                )
            )
            raw_path = self._stored_path(db, entity_type, entity_id)
            if raw_path:
                actions.append(
                    PlannedAction(
                        action=ACTION_DELETE_FILE,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        path=raw_path,
                        detail="Delete the stored file inside its storage root.",
                    )
                )
        if report.blocking_count > 0:
            warnings.append("blocking_dependencies_present")
        if not report.safe_to_delete:
            warnings.append("not_safe_to_delete")
        return DeletionPlan(
            plan_id=uuid.uuid4().hex,
            entity_type=entity_type,
            entity_id=entity_id,
            project_id=project_id,
            created_at=_now(),
            actions=tuple(actions),
            safe=report.safe_to_delete,
            warnings=tuple(warnings),
        )

    def execute_deletion(
        self,
        db: Session,
        plan: DeletionPlan,
        confirmation: str,
        user_context: UserContext | None,
    ) -> DeletionResult:
        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        expected = deletion_confirmation(plan.entity_type, plan.entity_id)
        if confirmation != expected:
            raise PermissionError("The deletion confirmation phrase does not match.")

        # Re-verify dependencies at execution time; never trust the preview.
        fresh = self.dependency_report(
            db, context, plan.entity_type, plan.entity_id, plan.project_id
        )
        if not fresh.safe_to_delete:
            raise PermissionError(
                "Deletion refused: the entity is missing or has blocking dependencies."
            )

        actions_taken: list[str] = []
        warnings: list[str] = []
        if plan.entity_type == _ENTITY_DOCUMENT:
            from iso_assistant.services.document_service import DocumentService

            DocumentService.delete_document(
                db,
                plan.entity_id,
                delete_stored_file=True,
                user_context=context,
            )
            actions_taken.extend([ACTION_DELETE_ROW, ACTION_DELETE_FILE])
        else:
            self._delete_export(db, plan, context)
            actions_taken.extend([ACTION_DELETE_ROW, ACTION_DELETE_FILE])

        return DeletionResult(
            plan_id=plan.plan_id,
            entity_type=plan.entity_type,
            entity_id=plan.entity_id,
            executed_at=_now(),
            status="completed",
            actions_taken=tuple(actions_taken),
            warnings=tuple(warnings),
        )

    def _stored_path(
        self, db: Session, entity_type: str, entity_id: str
    ) -> str | None:
        if entity_type == _ENTITY_DOCUMENT:
            from iso_assistant.db.models import Document

            row = db.query(Document.stored_path).filter(Document.id == entity_id).first()
        else:
            from iso_assistant.db.models import AssessmentReportExport

            row = (
                db.query(AssessmentReportExport.storage_path)
                .filter(AssessmentReportExport.id == entity_id)
                .first()
            )
        return row[0] if row else None

    def _delete_export(
        self, db: Session, plan: DeletionPlan, context: UserContext
    ) -> None:
        from iso_assistant.db.models import AssessmentReportExport

        row = (
            db.query(AssessmentReportExport)
            .filter(AssessmentReportExport.id == plan.entity_id)
            .first()
        )
        if row is None:
            raise PermissionError("Export no longer exists.")
        raw_path = str(row.storage_path) if row.storage_path else None
        project_id = str(row.project_id)
        filename = row.filename
        export_format = row.format
        try:
            db.delete(row)
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=AuditAction.DATA_LIFECYCLE_DELETION,
                entity_type="AssessmentReportExport",
                entity_id=plan.entity_id,
                performed_by=context.user_id,
                previous_state={"filename": filename, "format": export_format},
                comment="Controlled deletion of an assessment report export.",
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        self._remove_stored_file(self.export_dir, raw_path)

    @staticmethod
    def _remove_stored_file(root: Path, raw_path: str | None) -> None:
        if not raw_path:
            return
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return
        if not resolved.is_relative_to(root) or not _lstat_regular_file(resolved):
            return
        if _path_is_symlink_or_reparse(resolved):
            return
        try:
            resolved.unlink(missing_ok=True)
        except OSError:
            return

    # -- safe reconciliation ------------------------------------------------

    def plan_reconciliation(self, inventory: IntegrityInventory) -> ReconciliationPlan:
        actions: list[ReconciliationAction] = []
        warnings: list[str] = list(inventory.warnings)
        for issue in inventory.issues:
            if issue.code == IntegrityIssueCode.ORPHAN_FILE and issue.path:
                actions.append(
                    ReconciliationAction(
                        code=issue.code.value,
                        action=RECONCILE_QUARANTINE,
                        entity_type=issue.entity_type,
                        entity_id=issue.entity_id,
                        path=issue.path,
                        detail="Move the orphan file into the quarantine directory.",
                    )
                )
            else:
                actions.append(
                    ReconciliationAction(
                        code=issue.code.value,
                        action=RECONCILE_REPORT_ONLY,
                        entity_type=issue.entity_type,
                        entity_id=issue.entity_id,
                        path=issue.path,
                        detail="No automatic action; manual investigation required.",
                    )
                )
        if not actions:
            warnings.append("no_issues")
        return ReconciliationPlan(
            plan_id=uuid.uuid4().hex,
            run_id=inventory.run_id,
            created_at=_now(),
            actions=tuple(actions),
            warnings=tuple(warnings),
        )

    def execute_reconciliation(
        self,
        db: Session,
        plan: ReconciliationPlan,
        confirmation: str,
        user_context: UserContext | None,
        project_id: str | None = None,
    ) -> ReconciliationResult:
        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        expected = reconciliation_confirmation(plan.run_id)
        if confirmation != expected:
            raise PermissionError(
                "The reconciliation confirmation phrase does not match."
            )

        # Re-verify the inventory from scratch; only still-present orphans are
        # eligible for quarantine.
        fresh = self.integrity.inventory(db, context, project_id)
        orphans = {
            issue.path: issue
            for issue in fresh.issues
            if issue.code == IntegrityIssueCode.ORPHAN_FILE and issue.path
        }

        quarantined: list[str] = []
        skipped: list[str] = []
        warnings: list[str] = []
        audited = False
        for action in plan.actions:
            if action.action != RECONCILE_QUARANTINE or not action.path:
                continue
            issue = orphans.get(action.path)
            if issue is None:
                skipped.append(action.path)
                continue
            moved = self._quarantine(db, issue, context)
            if moved is None:
                skipped.append(action.path)
            else:
                quarantined.append(moved)
                audited = audited or issue.project_id is not None
        if audited:
            db.commit()

        return ReconciliationResult(
            plan_id=plan.plan_id,
            executed_at=_now(),
            status="completed",
            quarantined=tuple(quarantined),
            skipped=tuple(skipped),
            warnings=tuple(warnings),
        )

    def _quarantine(
        self, db: Session, issue: IntegrityIssue, context: UserContext
    ) -> str | None:
        assert issue.path is not None
        category, _, relative = issue.path.partition("/")
        root = self.upload_dir if category == "document" else self.export_dir
        if not relative:
            return None
        candidate = root / relative
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return None
        if not resolved.is_relative_to(root) or not _lstat_regular_file(resolved):
            return None
        if _path_is_symlink_or_reparse(resolved):
            return None

        self.quarantine_dir.mkdir(parents=True, exist_ok=True)
        destination = self.quarantine_dir / f"{category}__{relative.replace('/', '_')}"
        if destination.exists():
            return None
        try:
            shutil.move(str(resolved), str(destination))
        except OSError:
            return None
        if issue.project_id:
            AuditLogger.log_action(
                db=db,
                project_id=issue.project_id,
                action=AuditAction.DATA_FILE_QUARANTINED,
                entity_type="File",
                entity_id=issue.entity_id,
                performed_by=context.user_id,
                new_state={"quarantined": destination.name},
                comment="Orphan file quarantined for manual review.",
            )
        return destination.name


def _model_for(table: str):
    from iso_assistant.db import models

    for model in (
        models.Document,
        models.AssessmentReportExport,
        models.AssessmentReport,
        models.Finding,
        models.Evidence,
        models.EvidenceSourceLocation,
        models.WorkflowRun,
        models.WorkflowNodeRun,
        models.SemanticAnalysisRun,
        models.ControlEvidenceLink,
    ):
        if model.__tablename__ == table:
            return model
    raise ValueError(f"No model registered for table {table!r}")


def _table_for_entity(entity_type: str) -> str:
    mapping = {
        "evidence": "evidence",
        "evidence_source_location": "evidence_source_locations",
        "finding": "findings",
        "semantic_analysis_run": "semantic_analysis_runs",
        "control_evidence_link": "control_evidence_links",
        "assessment_report_export": "assessment_report_exports",
        "workflow_node_run": "workflow_node_runs",
    }
    try:
        return mapping[entity_type]
    except KeyError:
        raise ValueError(f"Unknown dependent entity type: {entity_type!r}") from None