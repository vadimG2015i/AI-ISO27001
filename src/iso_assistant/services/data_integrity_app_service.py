"""Application-service facade for the Data Integrity dashboard (Milestone 6.4.4).

The Streamlit UI talks to this module only. Every function is fail-closed: it
requires a trusted administrator ``UserContext`` (revalidated against the
database) and delegates all business logic to ``DataIntegrityService`` and
``DataLifecycleService``. The UI never opens the database directly for
integrity work, never touches the file system and never computes hashes.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import Permission
from iso_assistant.domain_config import (
    UserContext,
    require_admin_permission,
)
from iso_assistant.services.data_integrity_service import (
    DataIntegrityService,
    IntegrityInventory,
)
from iso_assistant.services.data_lifecycle_service import (
    DataLifecycleService,
    DeletionPlan,
    DeletionResult,
    DependencyReport,
    ReconciliationPlan,
    ReconciliationResult,
    deletion_confirmation,
    lifecycle_map,
    reconciliation_confirmation,
)


class DataIntegrityAccessError(PermissionError):
    """Raised when the caller is not a trusted administrator."""


def _require_admin(context: UserContext | None, db: Session) -> UserContext:
    if context is None:
        raise DataIntegrityAccessError("Authentication required.")
    try:
        return require_admin_permission(context, Permission.ADMIN_CONFIG, db=db)
    except PermissionError as exc:
        raise DataIntegrityAccessError(
            "Administrator access with ADMIN_CONFIG is required."
        ) from exc


def _integrity_service() -> DataIntegrityService:
    return DataIntegrityService(settings.upload_dir, settings.export_dir)


def _lifecycle_service() -> DataLifecycleService:
    return DataLifecycleService(
        settings.upload_dir,
        settings.export_dir,
        settings.data_integrity_quarantine_dir,
    )


# -- read-only inventory ----------------------------------------------------


def inventory(
    context: UserContext | None, db: Session, project_id: str | None = None
) -> IntegrityInventory:
    _require_admin(context, db)
    return _integrity_service().inventory(db, context, project_id)


def get_lifecycle_map(context: UserContext | None, db: Session) -> tuple[Any, ...]:
    _require_admin(context, db)
    return lifecycle_map()


def dependency_report(
    context: UserContext | None,
    db: Session,
    entity_type: str,
    entity_id: str,
    project_id: str | None = None,
) -> DependencyReport:
    _require_admin(context, db)
    return _lifecycle_service().dependency_report(
        db, context, entity_type, entity_id, project_id
    )


# -- controlled deletion ----------------------------------------------------


def plan_deletion(
    context: UserContext | None,
    db: Session,
    entity_type: str,
    entity_id: str,
    project_id: str | None = None,
) -> DeletionPlan:
    _require_admin(context, db)
    return _lifecycle_service().plan_deletion(
        db, context, entity_type, entity_id, project_id
    )


def execute_deletion(
    context: UserContext | None,
    db: Session,
    plan: DeletionPlan,
    confirmation: str,
) -> DeletionResult:
    _require_admin(context, db)
    return _lifecycle_service().execute_deletion(db, plan, confirmation, context)


def deletion_confirmation_phrase(entity_type: str, entity_id: str) -> str:
    return deletion_confirmation(entity_type, entity_id)


def is_valid_deletion_confirmation(
    entity_type: str, entity_id: str, confirmation: str
) -> bool:
    return confirmation == deletion_confirmation(entity_type, entity_id)


# -- safe reconciliation ----------------------------------------------------


def plan_reconciliation(
    context: UserContext | None, db: Session, project_id: str | None = None
) -> ReconciliationPlan:
    _require_admin(context, db)
    inventory_result = _integrity_service().inventory(db, context, project_id)
    return _lifecycle_service().plan_reconciliation(inventory_result)


def execute_reconciliation(
    context: UserContext | None,
    db: Session,
    plan: ReconciliationPlan,
    confirmation: str,
    project_id: str | None = None,
) -> ReconciliationResult:
    _require_admin(context, db)
    return _lifecycle_service().execute_reconciliation(
        db, plan, confirmation, context, project_id
    )


def reconciliation_confirmation_phrase(run_id: str) -> str:
    return reconciliation_confirmation(run_id)


def is_valid_reconciliation_confirmation(run_id: str, confirmation: str) -> bool:
    return confirmation == reconciliation_confirmation(run_id)