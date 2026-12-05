"""Project lifecycle service (TASK 7.7.2).

Creates a project and grants the creating administrator an ACTIVE membership so the
project is immediately visible and selectable. The service is caller-transaction
owned: it flushes but never commits.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, MembershipStatus, Permission
from iso_assistant.db.models import Project, ProjectMembership
from iso_assistant.domain_config import (
    DomainValidationError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.security.audit_logger import AuditLogger

_MAX_NAME = 128

_PROJECT_UNIQUE_CONSTRAINT = "uq_projects_name_org"
_UNIQUE_ERROR_NAMES = frozenset(
    {"SQLITE_CONSTRAINT_UNIQUE", "SQLITE_CONSTRAINT_PRIMARYKEY"}
)


def _is_project_duplicate_integrity_error(exc: IntegrityError) -> bool:
    """Return True only for a ``projects(name, organization_name)`` unique violation.

    Classification is based on the driver error name when available (SQLite
    exposes ``sqlite_errorname``) and is additionally constrained to the
    ``projects`` table so that a unique violation in any other table is never
    reported as a duplicate project. The constraint name is checked first, then
    the SQLite column list, because SQLite reports the column list rather than
    the constraint name in its message.
    """

    orig = exc.orig
    error_name = getattr(orig, "sqlite_errorname", None)
    if error_name is not None and error_name not in _UNIQUE_ERROR_NAMES:
        return False

    message = f"{orig} {exc}".lower()
    if _PROJECT_UNIQUE_CONSTRAINT in message:
        return True
    return "projects.name" in message and "organization_name" in message


class ProjectView(BaseModel):
    """Read model for a created project."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    organization_name: str
    scope_description: str | None
    created_at: datetime


class ProjectService:
    """Project creation with RBAC, validation and audit (TASK 7.7.2)."""

    @staticmethod
    def create_project(
        db: Session,
        user_context: UserContext,
        *,
        name: str,
        organization_name: str,
        scope_description: str | None = None,
    ) -> ProjectView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.ADMIN_CONFIG)

        clean_name = (name or "").strip()
        clean_org = (organization_name or "").strip()
        if not clean_name:
            raise DomainValidationError("Project name is required.")
        if not clean_org:
            raise DomainValidationError("Organization name is required.")
        if len(clean_name) > _MAX_NAME:
            raise DomainValidationError(
                f"Project name must be {_MAX_NAME} characters or fewer."
            )
        if len(clean_org) > _MAX_NAME:
            raise DomainValidationError(
                f"Organization name must be {_MAX_NAME} characters or fewer."
            )
        scope = (scope_description or "").strip() or None

        duplicate = (
            db.query(Project)
            .filter(
                Project.name == clean_name,
                Project.organization_name == clean_org,
            )
            .first()
        )
        if duplicate is not None:
            raise DomainValidationError(
                "A project with this name and organization already exists."
            )

        project = Project(
            name=clean_name,
            organization_name=clean_org,
            scope_description=scope,
        )
        try:
            db.add(project)
            db.flush()

            db.add(
                ProjectMembership(
                    user_id=trusted.user_id,
                    project_id=project.id,
                    status=MembershipStatus.ACTIVE.value,
                    added_by=trusted.user_id,
                )
            )
            AuditLogger.log_action(
                db,
                project.id,
                AuditAction.PROJECT_CREATED,
                "Project",
                project.id,
                trusted.user_id,
                new_state={
                    "name": clean_name,
                    "organization_name": clean_org,
                },
            )
            db.flush()
        except IntegrityError as exc:
            # The database constraint is the final authority (protects against races
            # that the application-level pre-check cannot). Only the projects
            # uniqueness violation is a duplicate project; every other integrity
            # failure (foreign key, not null, check, another table's unique index)
            # is re-raised unchanged so the caller can roll back and report the
            # real cause. The caller owns the transaction.
            if _is_project_duplicate_integrity_error(exc):
                raise DomainValidationError(
                    "A project with this name and organization already exists."
                ) from exc
            raise

        return ProjectView(
            id=project.id,
            name=project.name,
            organization_name=project.organization_name,
            scope_description=project.scope_description,
            created_at=project.created_at or datetime.now(UTC),
        )