"""ISO 27001 scheduled Backup task handler (Stage 5.3).

This is the single Automation Engine task that creates a Backup Set. It contains
no scheduling, retention, or RBAC logic: the scheduler decides *when* to run and
the application service enforces *who* may run. The handler only:

* reads the server-side configuration (backup root, upload/export roots);
* delegates all backup business rules, hashing, verification, and atomic
  publication to the existing :class:`BackupSetService`;
* returns a typed, JSON-serialisable output model.

The handler is a pure function with respect to the Automation Core contract. It
never starts workflows, never performs authorization, and never touches the
network. It is invoked through the existing ``SequentialWorkflowExecutor`` so no
parallel task queue is introduced.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.config import settings


class BackupTaskInput(BaseModel):
    """Input for the scheduled/manual Backup task.

    ``destination_name`` is a single path component (no separators) resolved
    under the configured backup root. When omitted a timestamp-based name is
    generated. ``offline_confirmed`` is asserted by the scheduler policy and is
    never derived from untrusted workflow data.
    """

    destination_name: str | None = Field(
        default=None,
        description="Optional single path component under the backup root",
    )
    offline_confirmed: bool = Field(
        default=True,
        description="Operator/scheduler offline assertion (not a write gate)",
    )

    model_config = {"extra": "forbid"}


class BackupTaskOutput(BaseModel):
    """Output from a Backup task execution."""

    backup_set_id: str = Field(description="Identifier of the created Backup Set")
    backup_set_name: str = Field(description="Directory name of the Backup Set")
    status: str = Field(description="Backup Set status after creation")
    file_count: int = Field(description="Number of copied files")
    total_size_bytes: int = Field(description="Total Backup Set size in bytes")
    database_snapshot_status: str = Field(
        description="Embedded database snapshot status"
    )

    model_config = {"extra": "forbid"}


def _resolve_destination(destination_name: str | None) -> Path:
    root = Path(settings.backup_root)
    if destination_name is None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        return root / f"backup-{stamp}"
    name = destination_name.strip()
    if (
        not name
        or "/" in name
        or "\\" in name
        or ":" in name
        or name in {".", ".."}
        or Path(name).is_absolute()
    ):
        raise ValueError("destination_name must be a single safe path component.")
    return root / name


def backup_create_handler(
    context: ExecutionContext, input_model: BackupTaskInput
) -> BackupTaskOutput:
    """Create a verified Backup Set via the existing BackupSetService."""

    from iso_assistant.db.connection import engine
    from iso_assistant.services.backup_set_service import BackupSetService

    destination = _resolve_destination(input_model.destination_name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = BackupSetService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=bool(input_model.offline_confirmed),
        upload_dir=settings.upload_dir,
        export_dir=settings.export_dir,
    )
    return BackupTaskOutput(
        backup_set_id=result.backup_set_id,
        backup_set_name=result.backup_set_name,
        status=result.status,
        file_count=result.file_count,
        total_size_bytes=result.total_size_bytes,
        database_snapshot_status=result.database_snapshot_status,
    )


BACKUP_TASK_METADATA = TaskMetadata(
    task_type="iso27001.backup_create",
    version="1.0.0",
    name="Scheduled Backup",
    description=(
        "Creates a verified directory-based Backup Set via the existing "
        "BackupSetService. Invoked by the Backup scheduler or an administrator."
    ),
    input_schema=BackupTaskInput,
    output_schema=BackupTaskOutput,
    required_permissions=["RESTORE_EXECUTE"],
    retry_policy=None,
    handler=backup_create_handler,
)