"""Core contracts for the Universal Automation Engine.

Defines Pydantic models used to describe tasks and their execution context.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Protocol, runtime_checkable

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    field_validator,
)

# ---------------------------------------------------------------------------
# Execution context
# ---------------------------------------------------------------------------

class ExecutionContext(BaseModel):
    """Minimal context passed to a task handler.

    Contains only identifiers – no credentials or DB sessions – to keep the
    contract stateless and safe for transport.
    """

    run_id: uuid.UUID = Field(..., description="Identifier for the overall run")
    task_run_id: uuid.UUID = Field(..., description="Identifier for this task execution")
    project_id: uuid.UUID = Field(..., description="Project in which the task runs")
    actor_user_id: uuid.UUID = Field(..., description="User that triggered the task")
    correlation_id: uuid.UUID | None = Field(
        None, description="Optional correlation identifier for tracing"
    )

    @field_validator(
        "run_id",
        "task_run_id",
        "project_id",
        "actor_user_id",
        "correlation_id",
        mode="before",
    )
    @classmethod
    def ensure_uuid(cls, v):
        if isinstance(v, uuid.UUID):
            return v
        try:
            return uuid.UUID(str(v))
        except Exception as exc:
            raise ValueError("must be a valid UUID") from exc

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

# ---------------------------------------------------------------------------
# Task handler protocol
# ---------------------------------------------------------------------------

@runtime_checkable
class TaskHandler(Protocol):
    """Callable protocol for task handlers.

    Must accept an :class:`ExecutionContext` and an input ``BaseModel`` instance
    and return an output ``BaseModel`` instance.
    """

    def __call__(self, context: ExecutionContext, input_model: BaseModel) -> BaseModel: ...

# ---------------------------------------------------------------------------
# Retry policy model
# ---------------------------------------------------------------------------

class RetryPolicy(BaseModel):
    """Typed retry policy for task execution.

    * ``max_retries`` – non‑negative integer.
    * ``backoff_seconds`` – non‑negative float.
    """

    max_retries: StrictInt = Field(..., ge=0, description="Maximum number of retries")
    backoff_seconds: StrictFloat = Field(..., ge=0, description="Back‑off time in seconds")

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

# ---------------------------------------------------------------------------
# Task metadata
# ---------------------------------------------------------------------------

SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")

class TaskMetadata(BaseModel):
    """Declarative description of a task type.

    The ``handler`` callable receives ``ExecutionContext`` and an input model
    instance and must return an output model instance.
    """

    task_type: str = Field(..., min_length=1, description="Unique task type identifier")
    version: str = Field(..., description="Semantic version, e.g. '1.2.3'")
    name: str = Field(..., min_length=1, description="Human readable name")
    description: str = Field(..., min_length=1, description="Long description")
    input_schema: type[BaseModel] = Field(..., description="Pydantic model class for input")
    output_schema: type[BaseModel] = Field(..., description="Pydantic model class for output")
    required_permissions: list[str] = Field(default_factory=list, description="Permissions needed")
    retry_policy: RetryPolicy | None = Field(
        None, description="Optional retry configuration supplied to the executor"
    )
    handler: Any = Field(
        ..., description="Function that performs the task"
    )

    @field_validator("version")
    @classmethod
    def version_must_be_semver(cls, v: str) -> str:
        if not SEMVER_PATTERN.match(v):
            raise ValueError("version must follow semantic versioning X.Y.Z")
        return v

    @field_validator("task_type", "name", "description")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if isinstance(v, str) and v.strip() == "":
            raise ValueError("must not be blank or whitespace only")
        return v

    @field_validator("input_schema", "output_schema")
    @classmethod
    def schema_must_be_basemodel(cls, v: type[BaseModel]) -> type[BaseModel]:
        if not issubclass(v, BaseModel):
            raise TypeError("schema must be a subclass of pydantic.BaseModel")
        return v

    @field_validator("handler")
    @classmethod
    def handler_must_be_callable(cls, v: Any) -> Any:
        if not callable(v):
            raise TypeError("handler must be callable")
        return v

    @field_validator("required_permissions", mode="before")
    @classmethod
    def permissions_non_empty(cls, v: list[str]) -> list[str]:
        if any(not isinstance(p, str) or not p.strip() for p in v):
            raise ValueError("permissions must be non‑empty, non‑whitespace strings")
        return v

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

# ---------------------------------------------------------------------------
# Safe metadata DTO (no handler)
# ---------------------------------------------------------------------------

class TaskMetadataDTO(BaseModel):
    """Serializable view of task metadata without the handler.

    Used for safe public listing from the registry.
    """

    task_type: str
    version: str
    name: str
    description: str
    required_permissions: list[str]
    retry_policy: RetryPolicy | None = None

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)
