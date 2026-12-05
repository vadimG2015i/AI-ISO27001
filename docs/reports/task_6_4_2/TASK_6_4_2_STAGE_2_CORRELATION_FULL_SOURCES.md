# TASK 6.4.2 Stage 2 Full Sources

## `src/iso_assistant/utils/correlation.py`

```python
"""Correlation context for a single application operation.

The correlation identifier is a technical tracing value. It is not an
authorization token and must never be used to grant access to a workflow,
document, or project.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_correlation_id: ContextVar[str | None] = ContextVar(
    "iso_assistant_correlation_id", default=None
)


def get_correlation_id() -> str | None:
    """Return the correlation ID for the current context, or None."""

    return _correlation_id.get()


@contextmanager
def use_correlation_id(
    correlation_id: str | uuid.UUID | None,
) -> Iterator[str | None]:
    """Set the correlation ID for the duration of the context block."""

    value = str(correlation_id).strip() if correlation_id is not None else ""
    if not value:
        yield None
        return

    token = _correlation_id.set(value)
    try:
        yield value
    finally:
        _correlation_id.reset(token)


__all__ = ["get_correlation_id", "use_correlation_id"]
```

## `src/iso_assistant/utils/logger.py`

```python
"""Centralized operational logging configuration for the ISO 27001 Assistant.

Operational logging is intentionally separate from the database-backed audit
trail. This module owns handler and formatter configuration only; it does not
write audit records and does not add retention or remote shipping.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
from datetime import UTC, datetime
from typing import Any

from iso_assistant.config import settings
from iso_assistant.utils.correlation import get_correlation_id

_OWNED_HANDLER_ATTR = "_iso_assistant_logging_handler"
_CONFIG_LOCK = threading.Lock()
_LAST_SIGNATURE: tuple[Any, ...] | None = None

_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
_FORMATS = {"text", "json"}
_TEXT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class CorrelationFilter(logging.Filter):
    """Attach the active correlation id to each record for downstream handlers."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id() or "-"
        return True


class TextFormatter(logging.Formatter):
    """Format one text record without appending exception details."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = self.formatTime(record, self.datefmt)
        correlation_id = (
            getattr(record, "correlation_id", None) or get_correlation_id() or "-"
        )
        return (
            f"{timestamp} | {record.levelname:<7} | "
            f"{record.name}:{record.funcName}:{record.lineno} | "
            f"correlation_id={correlation_id} - {record.getMessage()}"
        )


class JsonFormatter(logging.Formatter):
    """Format one log record as a single JSON object without exception bodies."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", None)
            or get_correlation_id(),
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _resolve_level() -> tuple[int, str | None]:
    if settings.debug:
        return logging.DEBUG, None
    raw = (settings.log_level or "").strip().upper()
    if raw in _LEVELS:
        return _LEVELS[raw], None
    return logging.INFO, raw or "<empty>"


def _resolve_format() -> tuple[str, str | None]:
    raw = (getattr(settings, "log_format", "text") or "text").strip().lower()
    if raw in _FORMATS:
        return raw, None
    return "text", raw or "<empty>"


def _configuration_signature() -> tuple[Any, ...]:
    level, invalid_level = _resolve_level()
    log_format, invalid_format = _resolve_format()
    return level, log_format, invalid_level, invalid_format


def _is_owned(handler: logging.Handler) -> bool:
    return bool(getattr(handler, _OWNED_HANDLER_ATTR, False))


def _remove_owned_handlers(root: logging.Logger) -> list[logging.Handler]:
    owned = [handler for handler in root.handlers if _is_owned(handler)]
    for handler in owned:
        root.removeHandler(handler)
        handler.close()
    return owned


def configure_logging(*, force: bool = False) -> logging.Logger:
    """Configure the root logger once and return it.

    Repeated calls are idempotent. A configuration change replaces only handlers
    owned by this module, leaving unrelated handlers such as pytest's capture
    handler intact.
    """

    global _LAST_SIGNATURE

    with _CONFIG_LOCK:
        signature = _configuration_signature()
        level, invalid_level = signature[0], signature[2]
        log_format, invalid_format = signature[1], signature[3]
        root = logging.getLogger()

        if (
            not force
            and signature == _LAST_SIGNATURE
            and any(_is_owned(handler) for handler in root.handlers)
        ):
            return root

        _remove_owned_handlers(root)

        handler: logging.Handler = logging.StreamHandler(sys.stdout)
        setattr(handler, _OWNED_HANDLER_ATTR, True)
        if log_format == "json":
            handler.setFormatter(JsonFormatter())
        else:
            handler.setFormatter(TextFormatter(datefmt=_TEXT_DATE_FORMAT))
        root.addHandler(handler)
        root.setLevel(level)
        _LAST_SIGNATURE = signature

        if invalid_level is not None:
            logging.getLogger(__name__).warning(
                "Invalid LOG_LEVEL %r; falling back to INFO.", invalid_level
            )
        if invalid_format is not None:
            logging.getLogger(__name__).warning(
                "Invalid LOG_FORMAT %r; falling back to text.", invalid_format
            )

        return root


def get_logger(name: str) -> logging.Logger:
    """Return a named logger that writes through the central root handler."""

    configure_logging()
    logger = logging.getLogger(name)
    logger.setLevel(logging.NOTSET)
    logger.propagate = True
    if not any(isinstance(item, CorrelationFilter) for item in logger.filters):
        logger.addFilter(CorrelationFilter())
    return logger


__all__ = [
    "CorrelationFilter",
    "JsonFormatter",
    "TextFormatter",
    "configure_logging",
    "get_logger",
]
```

## `src/iso_assistant/services/automation_service.py`

```python
"""Application-facing Automation Service Layer.

This module is the single, application-facing entry point that connects the
generic, Python-native Automation Core to the ISO Assistant application. It is
deliberately the *only* place where ISO Assistant authentication, project
isolation and RBAC are combined with generic workflow execution.

Design boundaries
-----------------
* Authentication and user identity come from the existing application context
  (:class:`~iso_assistant.domain_config.UserContext`), revalidated through the
  existing :func:`~iso_assistant.domain_config.require_trusted_context`.
* Project access and RBAC are enforced here, in the Service Layer, using the
  existing :class:`~iso_assistant.constants.Permission` model. The generic
  Automation Core stays independent of ISO-specific authorization.
* Task handlers never perform user authorization.
* Authorization is fully enforced *before* any task handler is invoked.
* Workflow execution logic is never duplicated: the service delegates to the
  existing validator, compiler and :class:`SequentialWorkflowExecutor`.

The service performs no workflow persistence and creates no database tables.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.execution.observer import PersistenceObserver
from iso_assistant.automation.execution.state import ExecutionResult
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import (
    CompiledPlan,
    WorkflowCompiler,
    WorkflowValidator,
)
from iso_assistant.automation.workflow.errors import InvalidWorkflowDefinitionError
from iso_assistant.automation.workflow.models import WorkflowDefinition
from iso_assistant.constants import Permission
from iso_assistant.domain_config import (
    UserContext,
    require_trusted_context,
)
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.services.workflow_persistence_observer import (
    DatabasePersistenceObserver,
)
from iso_assistant.utils.correlation import use_correlation_id
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "AutomationService",
    "AutomationServiceError",
    "InvalidExecutionContextError",
]


class AutomationServiceError(RuntimeError):
    """Base class for Service Layer configuration/usage errors.

    Authorization failures are *not* represented by this type; they surface as
    the existing :class:`~iso_assistant.domain_config.UnauthorizedActionError`
    so callers keep a single, consistent authorization contract.
    """


class InvalidExecutionContextError(AutomationServiceError):
    """Raised when a verified application identity cannot be mapped onto the
    generic :class:`ExecutionContext` contract (e.g. a non-UUID identifier)."""


class _ChainedObserver:
    """Delegates each lifecycle callback to a primary then a secondary observer.

    Used to combine an already-configured executor observer with the database
    persistence observer without discarding either. If the primary raises, the
    executor's isolation records an ``ObserverError`` and the secondary is
    skipped for that event.
    """

    def __init__(self, primary, secondary) -> None:
        self._primary = primary
        self._secondary = secondary

    def on_workflow_start(self, state) -> None:
        self._primary.on_workflow_start(state)
        self._secondary.on_workflow_start(state)

    def on_node_start(self, node_state, ctx) -> None:
        self._primary.on_node_start(node_state, ctx)
        self._secondary.on_node_start(node_state, ctx)

    def on_node_success(self, node_state, output, ctx) -> None:
        self._primary.on_node_success(node_state, output, ctx)
        self._secondary.on_node_success(node_state, output, ctx)

    def on_node_failure(self, node_state, error, ctx, stage: str = "execution") -> None:
        self._primary.on_node_failure(node_state, error, ctx, stage=stage)
        self._secondary.on_node_failure(node_state, error, ctx, stage=stage)

    def on_workflow_finish(self, result) -> None:
        self._primary.on_workflow_finish(result)
        self._secondary.on_workflow_finish(result)


def _default_runtime() -> ISO27001Runtime:
    """Build a default ISO 27001 runtime via the existing bootstrap factory.

    Uses :func:`~iso_assistant.automation.bootstrap.create_default_registry` so
    the registry, validator, compiler and executor all share one registry
    instance. No analyzer is registered here; document-analysis tasks require
    an analyzer to be registered by the caller's composition root.
    """
    from iso_assistant.automation.bootstrap import create_default_registry

    registry: TaskRegistry = create_default_registry()
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
    )


class AutomationService:
    """Executes workflows on behalf of an authenticated, authorized user.

    The service is the bridge between the application (identity, project scope,
    RBAC) and the generic Automation Core (validation, compilation, execution).
    A single instance may be reused across executions; the underlying runtime is
    created lazily on first use unless one is injected.
    """

    def __init__(self, runtime: ISO27001Runtime | None = None) -> None:
        self._runtime = runtime
        self._runtime_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Runtime access
    # ------------------------------------------------------------------

    def _get_runtime(self) -> ISO27001Runtime:
        if self._runtime is None:
            with self._runtime_lock:
                if self._runtime is None:
                    self._runtime = _default_runtime()
        return self._runtime

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute_workflow(
        self,
        db: Session,
        workflow_definition: WorkflowDefinition,
        project_id: str,
        user_context: UserContext,
        external_inputs: Mapping[str, Any] | None = None,
        correlation_id: uuid.UUID | str | None = None,
        persist: bool = True,
        persistence_observer: PersistenceObserver | None = None,
    ) -> ExecutionResult:
        """Authorize and execute ``workflow_definition`` for ``user_context``.

        The method enforces, in order: definition validity, trusted identity,
        project access, and the workflow's required task permissions. Only after
        all checks pass is the workflow compiled and executed. Any authorization
        or validation failure raises before a task handler runs; a workflow that
        starts and then fails is returned as a ``FAILED`` :class:`ExecutionResult`.

        When ``persist`` is True (the default) a
        :class:`~iso_assistant.services.workflow_persistence_observer.DatabasePersistenceObserver`
        is attached to the executor so that the run and its node history are
        written to durable storage and workflow lifecycle actions are audited.
        Persistence failures are isolated by the Automation Core and surfaced via
        ``ExecutionResult.observer_errors``; they never change the workflow status.

        Args:
            db: Active database session used to revalidate the trusted context and
                as the persistence transaction scope.
            workflow_definition: The workflow to execute.
            project_id: Identifier of the project the workflow runs in. Must be
                a member project of ``user_context``.
            user_context: The authenticated actor. Revalidated against ``db``.
            external_inputs: Optional external input values forwarded to the
                Automation Core unchanged. They are never persisted.
            correlation_id: Optional correlation identifier propagated onto the
                :class:`ExecutionContext` and stored on the workflow run.
            persist: When True (default), attach the database persistence observer.
            persistence_observer: Optional explicit observer overriding the default
                persistence observer (still subject to ``persist`` semantics when
                supplied directly).

        Returns:
            The :class:`ExecutionResult` produced by the Automation Core,
            including any ``observer_errors``.

        Raises:
            InvalidWorkflowDefinitionError: If ``workflow_definition`` is not a
                :class:`WorkflowDefinition`.
            UnauthorizedActionError: If the context is not trusted, the user is
                not a member of ``project_id``, or a required permission is
                missing.
            WorkflowError: If the definition is invalid or cannot be compiled
                (including unknown task registrations).
            InvalidExecutionContextError: If verified identifiers cannot be
                mapped onto the generic execution context.
        """
        # 1. Validate the incoming workflow definition (type contract).
        if not isinstance(workflow_definition, WorkflowDefinition):
            raise InvalidWorkflowDefinitionError(
                "workflow_definition must be a WorkflowDefinition instance."
            )

        # 2. Establish the authenticated, trusted user context (fail-closed).
        trusted = require_trusted_context(user_context, db=db)

        # 3. Verify access to the requested project (project isolation).
        trusted.require_project_access(project_id)

        runtime = self._get_runtime()

        # 4. Validate the workflow graph against the shared registry.
        runtime.validator.validate(workflow_definition)

        # 5. Resolve and enforce the workflow's required task permissions.
        self._require_workflow_permissions(runtime, workflow_definition, trusted)

        resolved_correlation_id = correlation_id or str(uuid.uuid4())

        # 6. Build the generic ExecutionContext from verified application data.
        context = self._build_execution_context(
            project_id=project_id,
            actor_user_id=trusted.user_id,
            correlation_id=resolved_correlation_id,
        )

        # 7. Compile the validated definition into an immutable plan.
        compiled_plan: CompiledPlan = runtime.compiler.compile(workflow_definition)

        # 8. Resolve the effective observer (persistence + any existing observer).
        observer = self._resolve_observer(
            db=db,
            project_id=project_id,
            actor_user_id=trusted.user_id,
            compiled_plan=compiled_plan,
            correlation_id=resolved_correlation_id,
            persist=persist,
            persistence_observer=persistence_observer,
            existing=getattr(runtime.executor, "_observer", None),
        )

        # 9. Execute via an ISOLATED per-invocation executor. A fresh executor is
        #    built from the shared, immutable registry and resolver so that the
        #    observer (and its error collection) belongs to this execution only.
        #    The shared runtime executor is never mutated, so concurrent
        #    executions cannot exchange lifecycle events.
        from iso_assistant.analysis.collector import use_collector

        executor = SequentialWorkflowExecutor(
            runtime.registry, runtime.resolver, observer
        )
        with use_correlation_id(resolved_correlation_id):
            logger.info(
                "Workflow execution started workflow_id=%s workflow_version=%s "
                "run_id=%s",
                workflow_definition.workflow_id,
                workflow_definition.version,
                context.run_id,
            )
            with use_collector() as collector:
                result: ExecutionResult = executor.execute(
                    compiled_plan, context, external_inputs
                )

            # 9b. Persist semantic analysis results into findings/evidence at the
            #     Service Layer (TASK 6.2.2). This is deliberately outside the
            #     generic Automation Core and isolated from observer errors: a
            #     persistence failure never changes the workflow status and never
            #     discards the successful execution result.
            result = self._persist_findings(
                db=db,
                trusted=trusted,
                project_id=project_id,
                workflow_run_id=str(context.run_id),
                collector=collector,
                persist=persist,
                result=result,
            )
            logger.info(
                "Workflow execution finished run_id=%s status=%s",
                context.run_id,
                result.state.status.value,
            )

        # 10. Return the consistent ExecutionResult (observer_errors preserved).
        return result

    @staticmethod
    def _persist_findings(
        *,
        db: Session,
        trusted: UserContext,
        project_id: str,
        workflow_run_id: str,
        collector,
        persist: bool,
        result: ExecutionResult,
    ) -> ExecutionResult:
        """Persist collected analysis results; surface failures as observer errors."""

        if not persist or not collector:
            return result
        from iso_assistant.automation.execution.observer import ObserverError
        from iso_assistant.services.findings_service import FindingsService

        try:
            FindingsService.persist_records(
                db,
                trusted,
                project_id,
                collector.records,
                workflow_run_id=workflow_run_id,
            )
            db.commit()
        except Exception as exc:  # noqa: BLE001 - isolated, surfaced not fatal
            db.rollback()
            logger.warning(
                "Findings persistence failed project=%s error=%s",
                project_id,
                type(exc).__name__,
            )
            error = ObserverError(
                event_name="findings_persistence",
                node_id=None,
                exception_type=type(exc).__name__,
                message="Semantic analysis findings could not be persisted.",
            )
            return replace(result, observer_errors=result.observer_errors + (error,))
        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_observer(
        *,
        db: Session,
        project_id: str,
        actor_user_id: str,
        compiled_plan: CompiledPlan,
        correlation_id: uuid.UUID | str | None,
        persist: bool,
        persistence_observer: PersistenceObserver | None,
        existing: PersistenceObserver | None,
    ) -> PersistenceObserver | None:
        """Build the effective observer, chaining persistence with any existing one."""
        if persistence_observer is not None:
            return persistence_observer
        if not persist:
            return existing

        node_tasks = {
            node.node_id: (node.task_type, node.task_version)
            for node in compiled_plan.nodes
        }
        persistence = DatabasePersistenceObserver(
            db,
            project_id=project_id,
            actor_user_id=actor_user_id,
            node_tasks=node_tasks,
            correlation_id=str(correlation_id) if correlation_id is not None else None,
        )
        if existing is not None:
            return _ChainedObserver(existing, persistence)
        return persistence

    @staticmethod
    def _require_workflow_permissions(
        runtime: ISO27001Runtime,
        definition: WorkflowDefinition,
        user_context: UserContext,
    ) -> None:
        """Enforce the union of every node task's ``required_permissions``.

        Permission names are never invented: each declared string must map onto
        an existing :class:`~iso_assistant.constants.Permission`. An unmappable
        name fails closed with :class:`AutomationServiceError`.
        """
        required: set[Permission] = set()
        for node in definition.nodes:
            metadata = runtime.registry.get(node.task_type, node.task_version)
            for raw_permission in metadata.required_permissions:
                try:
                    permission = Permission(raw_permission)
                except ValueError:
                    raise AutomationServiceError(
                        f"Task '{node.task_type}' v{node.task_version} declares "
                        f"unknown permission '{raw_permission}' that cannot be "
                        "mapped to an existing Permission."
                    ) from None
                required.add(permission)

        for permission in sorted(required, key=lambda p: p.value):
            user_context.require_permission(permission)

    @staticmethod
    def _build_execution_context(
        project_id: str,
        actor_user_id: str,
        correlation_id: uuid.UUID | str | None,
    ) -> ExecutionContext:
        """Build an :class:`ExecutionContext` from verified identifiers.

        ``run_id`` and ``task_run_id`` are freshly generated per execution.
        ``correlation_id`` is only forwarded when supplied, because the
        underlying contract rejects an explicit ``None`` for that field.
        """
        try:
            if correlation_id is not None:
                return ExecutionContext(
                    run_id=uuid.uuid4(),
                    task_run_id=uuid.uuid4(),
                    project_id=project_id,
                    actor_user_id=actor_user_id,
                    correlation_id=correlation_id,
                )
            return ExecutionContext(  # type: ignore[call-arg]
                run_id=uuid.uuid4(),
                task_run_id=uuid.uuid4(),
                project_id=project_id,
                actor_user_id=actor_user_id,
            )
        except Exception as exc:
            raise InvalidExecutionContextError(
                "Verified application identifiers could not be mapped onto the "
                f"execution context: {exc}"
            ) from exc
```

## `src/iso_assistant/services/workflow_persistence_observer.py`

```python
"""Database-backed :class:`PersistenceObserver` implementation.

Persists workflow lifecycle events into :class:`WorkflowRun` and
:class:`WorkflowNodeRun` records and emits :class:`AuditLog` entries for
workflow initiation and completion/failure.

Transaction strategy
--------------------
Each lifecycle callback runs in its own short transaction on the supplied
session and commits immediately. On any database error the transaction is rolled
back and the exception is re-raised, so the session is left usable for the next
callback. The Automation Core executor isolates these exceptions and records
them as ``ObserverError`` entries on ``ExecutionResult.observer_errors`` without
changing the workflow status. No single long-running transaction spans the whole
workflow execution.

Persistence policy
------------------
* ``external_inputs`` are never passed to the observer and never stored.
* Credentials, tokens and session secrets are never stored.
* Node outputs are stored only as size-bounded JSON via an explicit Pydantic
  serialization policy. When an output cannot be serialized or exceeds the size
  limit it is deliberately NOT stored and ``output_truncated`` is set True, so a
  stored result is never silently partial.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution.observer import PersistenceObserver
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeExecutionState,
    NodeRunStatus,
    WorkflowExecutionState,
    WorkflowRunStatus,
)
from iso_assistant.constants import AuditAction
from iso_assistant.db.models import WorkflowNodeRun, WorkflowRun
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["DEFAULT_MAX_OUTPUT_CHARS", "DatabasePersistenceObserver"]

# 64 KiB upper bound for a single node's serialized output.
DEFAULT_MAX_OUTPUT_CHARS = 64_000


def _now() -> datetime:
    return datetime.now(UTC)


def _json_default(value: Any) -> Any:
    """Fallback serializer for values not handled by ``model_dump(mode='json')``."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat() if value.tzinfo else value.isoformat()
    if hasattr(value, "value"):  # Enum-like
        return value.value
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return str(value)


class DatabasePersistenceObserver(PersistenceObserver):
    """Persists workflow execution lifecycle to durable storage.

    The observer writes through the caller-supplied ``db`` session and commits
    once per event. It never mutates generic Automation Core state.
    """

    def __init__(
        self,
        db: Session,
        *,
        project_id: str,
        actor_user_id: str,
        node_tasks: Mapping[str, tuple[str, str]],
        correlation_id: str | None = None,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
        audit: bool = True,
        lease_timeout_seconds: int = 30,
    ) -> None:
        self.db = db
        self.project_id = project_id
        self.actor_user_id = actor_user_id
        self._node_tasks = dict(node_tasks)
        self.correlation_id = correlation_id
        self.max_output_chars = max_output_chars
        self.audit = audit
        self._repo = WorkflowRunRepository()
        self._run_id: str | None = None
        # Per-execution owner identity and lease/heartbeat tracking (TASK 6.1.14).
        self.owner_id = str(uuid.uuid4())
        self.lease_timeout = timedelta(seconds=lease_timeout_seconds)

    def _touch(self, run: WorkflowRun) -> None:
        """Record a heartbeat and extend the lease on the owning run."""
        now = _now()
        run.owner_id = self.owner_id
        run.heartbeat_at = now
        run.lease_expires_at = now + self.lease_timeout

    # ------------------------------------------------------------------
    # Transaction helper
    # ------------------------------------------------------------------

    def _transaction(self, work) -> None:
        """Run ``work`` in a short transaction; roll back and re-raise on error."""
        try:
            work()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _task_for(self, node_id: str) -> tuple[str, str]:
        try:
            return self._node_tasks[node_id]
        except KeyError:
            # Unknown node (should not happen for compiled plans); record empty.
            return ("", "")

    def _serialize_output(self, output: BaseModel) -> tuple[str | None, bool]:
        """Return ``(json_text, truncated)`` under the explicit persistence policy."""
        try:
            dumped = output.model_dump(mode="json")
            text = json.dumps(dumped, default=_json_default)
        except Exception:  # noqa: BLE001 - unserializable output is not stored
            return None, True
        if len(text) > self.max_output_chars:
            return None, True
        return text, False

    # ------------------------------------------------------------------
    # PersistenceObserver callbacks
    # ------------------------------------------------------------------

    def on_workflow_start(self, state: WorkflowExecutionState) -> None:
        run_id = str(state.run_id)
        self._run_id = run_id

        def work() -> None:
            run = self.db.get(WorkflowRun, run_id)
            if run is None:
                run = WorkflowRun(
                    run_id=run_id,
                    project_id=self.project_id,
                    actor_user_id=self.actor_user_id,
                    workflow_id=state.workflow_id,
                    workflow_version=state.workflow_version,
                    status=state.status.value,
                    started_at=state.started_at or _now(),
                    correlation_id=self.correlation_id,
                )
                self.db.add(run)
            else:
                run.status = state.status.value
                if run.started_at is None:
                    run.started_at = state.started_at or _now()
            self._touch(run)

            if self.audit:
                AuditLogger.log_action(
                    self.db,
                    self.project_id,
                    AuditAction.WORKFLOW_STARTED,
                    "WorkflowRun",
                    run_id,
                    self.actor_user_id,
                    comment=f"workflow_id={state.workflow_id} v{state.workflow_version}",
                )

        self._transaction(work)
        logger.info(
            "Workflow run started run_id=%s workflow_id=%s",
            run_id,
            state.workflow_id,
        )

    def on_node_start(
        self, node_state: NodeExecutionState, ctx: ExecutionContext
    ) -> None:
        run_id = str(ctx.run_id)
        task_type, task_version = self._task_for(node_state.node_id)

        def work() -> None:
            row = self._repo.get_node(self.db, run_id, node_state.node_id)
            if row is None:
                row = WorkflowNodeRun(
                    workflow_run_id=run_id,
                    node_id=node_state.node_id,
                    task_type=task_type,
                    task_version=task_version,
                    task_run_id=str(ctx.task_run_id),
                    status=node_state.status.value,
                    started_at=node_state.started_at or _now(),
                )
                self.db.add(row)
            else:
                row.status = node_state.status.value
                row.task_run_id = str(ctx.task_run_id)
                if row.started_at is None:
                    row.started_at = node_state.started_at or _now()

            run = self.db.get(WorkflowRun, run_id)
            if run is not None:
                self._touch(run)

        self._transaction(work)
        logger.info(
            "Workflow node started run_id=%s node_id=%s",
            run_id,
            node_state.node_id,
        )

    def on_node_success(
        self,
        node_state: NodeExecutionState,
        output: BaseModel,
        ctx: ExecutionContext,
    ) -> None:
        run_id = str(ctx.run_id)
        task_type, task_version = self._task_for(node_state.node_id)
        output_json, truncated = self._serialize_output(output)

        def work() -> None:
            row = self._repo.get_node(self.db, run_id, node_state.node_id)
            if row is None:
                row = WorkflowNodeRun(
                    workflow_run_id=run_id,
                    node_id=node_state.node_id,
                    task_type=task_type,
                    task_version=task_version,
                    task_run_id=str(ctx.task_run_id),
                    status=node_state.status.value,
                    started_at=node_state.started_at,
                )
                self.db.add(row)
            row.status = node_state.status.value
            row.task_run_id = str(ctx.task_run_id)
            row.finished_at = node_state.finished_at or _now()
            row.output_json = output_json
            row.output_truncated = truncated

            run = self.db.get(WorkflowRun, run_id)
            if run is not None:
                self._touch(run)

        self._transaction(work)
        logger.info(
            "Workflow node succeeded run_id=%s node_id=%s",
            run_id,
            node_state.node_id,
        )

    def on_node_failure(
        self,
        node_state: NodeExecutionState,
        error: ExecutionErrorInfo,
        ctx: ExecutionContext | None,
        stage: str = "execution",
    ) -> None:
        # Resolution-stage failures carry no context and must not fabricate a
        # task_run_id; the node never transitioned to RUNNING. The run id is
        # taken from the workflow-start event in that case.
        run_id = str(ctx.run_id) if ctx is not None else self._run_id
        task_type, task_version = self._task_for(node_state.node_id)

        def work() -> None:
            if run_id is None:
                # No known run (workflow start not observed); nothing to update.
                return
            row = self._repo.get_node(self.db, run_id, node_state.node_id)
            if row is None:
                row = WorkflowNodeRun(
                    workflow_run_id=run_id,
                    node_id=node_state.node_id,
                    task_type=task_type,
                    task_version=task_version,
                    task_run_id=None,
                    status=NodeRunStatus.FAILED.value,
                )
                self.db.add(row)
            if row.task_type == "":
                row.task_type = task_type
                row.task_version = task_version
            row.status = NodeRunStatus.FAILED.value
            row.error_type = error.exception_type
            row.error_message = error.message
            row.finished_at = _now()
            if ctx is not None and ctx.task_run_id is not None:
                row.task_run_id = str(ctx.task_run_id)

            run = self.db.get(WorkflowRun, run_id)
            if run is not None:
                self._touch(run)

        self._transaction(work)
        logger.info(
            "Workflow node failed run_id=%s node_id=%s error_type=%s",
            run_id,
            node_state.node_id,
            error.exception_type,
        )

    def on_workflow_finish(self, result: ExecutionResult) -> None:
        run_id = str(result.state.run_id)
        self._run_id = run_id
        status = result.state.status
        error = result.error

        def work() -> None:
            run = self.db.get(WorkflowRun, run_id)
            if run is None:
                run = WorkflowRun(
                    run_id=run_id,
                    project_id=self.project_id,
                    actor_user_id=self.actor_user_id,
                    workflow_id=result.state.workflow_id,
                    workflow_version=result.state.workflow_version,
                    status=status.value,
                )
                self.db.add(run)
            run.status = status.value
            run.finished_at = result.state.finished_at or _now()
            run.duration_ms = WorkflowRunRepository.compute_duration_ms(
                run.started_at, run.finished_at
            )
            if error is not None:
                run.error_type = error.exception_type
                run.error_message = error.message

            if self.audit:
                action = (
                    AuditAction.WORKFLOW_COMPLETED
                    if status == WorkflowRunStatus.SUCCEEDED
                    else AuditAction.WORKFLOW_FAILED
                )
                AuditLogger.log_action(
                    self.db,
                    self.project_id,
                    action,
                    "WorkflowRun",
                    run_id,
                    self.actor_user_id,
                    comment=f"status={status.value}",
                )

        self._transaction(work)
        logger.info(
            "Workflow run finished run_id=%s status=%s",
            run_id,
            status.value,
        )
```

## `src/iso_assistant/llm/ollama_adapter.py`

```python
"""Ollama adapter implementing the provider-independent ``LLMClient`` contract.

This adapter extends the existing LLM abstraction (it does not create a second
provider registry). It wraps the Ollama HTTP chat API and normalises the result
into :class:`~iso_assistant.llm.contracts.LLMResponse`.

No secrets, full prompts, document content, or raw provider bodies are included
in exceptions or logs.
"""

from __future__ import annotations

import json
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import (
    LLMConfigurationError,
    LLMProviderError,
    LLMTimeoutError,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

_MAX_ERROR_DETAIL = 200


def _safe_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except (ValueError, httpx.DecodingError, json.JSONDecodeError):
        payload = None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, str) and error.strip():
            return error.strip().replace("\n", " ")[:_MAX_ERROR_DETAIL]
    return f"HTTP {response.status_code}"


def _is_model_not_found(response: httpx.Response) -> bool:
    try:
        payload = response.json()
    except (ValueError, httpx.DecodingError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    error = payload.get("error")
    if not isinstance(error, str):
        return False
    lowered = error.lower()
    return "model" in lowered and "not found" in lowered


class OllamaAdapter:
    """Ollama HTTP client satisfying the ``LLMClient`` Protocol.

    Structurally implements ``complete(request) -> LLMResponse`` without
    inheriting from the ``ai`` layer's ``AbstractLLMProvider``.
    """

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        connect_timeout: float = 10.0,
        read_timeout: float = 180.0,
    ) -> None:
        self.base_url = self._validate_base_url(base_url)
        self.model = self._validate_model(model)
        if connect_timeout <= 0 or read_timeout <= 0:
            raise LLMConfigurationError("Ollama timeouts must be greater than zero.")
        self._timeout = httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=read_timeout,
            pool=connect_timeout,
        )

    @staticmethod
    def _validate_base_url(base_url: str) -> str:
        if not isinstance(base_url, str) or not base_url.strip():
            raise LLMConfigurationError("base_url is required for OllamaAdapter.")
        candidate = base_url.strip().rstrip("/")
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise LLMConfigurationError(
                "base_url must be a valid http(s) URL including host and port."
            )
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise LLMConfigurationError(
                "base_url must point to the Ollama server root (no path/query/fragment)."
            )
        return candidate

    @staticmethod
    def _validate_model(model: str) -> str:
        if not isinstance(model, str) or not model.strip():
            raise LLMConfigurationError("model is required for OllamaAdapter.")
        return model.strip()

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url, timeout=self._timeout, trust_env=False
        )

    def is_available(self) -> bool:
        """Return True when the Ollama server responds to a lightweight request."""

        try:
            with self._client() as client:
                response = client.get("/api/tags")
            return response.status_code < 400
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama availability check timed out.") from exc
        except httpx.RequestError as exc:
            raise LLMProviderError("Ollama server is unavailable.") from exc

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a single synchronous completion request via Ollama."""

        if request.stream:
            raise LLMConfigurationError("stream=True is not supported by OllamaAdapter")

        payload: dict[str, Any] = {
            "model": request.model or self.model,
            "stream": False,
            "messages": [],
            "options": {"temperature": request.temperature},
        }
        if request.system is not None:
            payload["messages"].append({"role": "system", "content": request.system})
        payload["messages"].append({"role": "user", "content": request.prompt})
        if request.max_tokens is not None:
            payload["options"]["num_predict"] = request.max_tokens

        start = time.perf_counter()
        logger.info("LLM request started provider=ollama operation=complete")
        try:
            with self._client() as client:
                response = client.post("/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama request timed out.") from exc
        except httpx.RequestError as exc:
            raise LLMProviderError("Ollama server is unavailable.") from exc

        if response.status_code == 404 or _is_model_not_found(response):
            raise LLMProviderError(
                "Ollama endpoint or model was not found: "
                + _safe_error_detail(response)
            )
        if response.status_code >= 400:
            raise LLMProviderError(
                "Ollama returned an HTTP error: " + _safe_error_detail(response)
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMProviderError("Ollama returned a non-JSON response.") from exc

        text = self._extract_content(body)
        if not text or not text.strip():
            raise LLMProviderError("Ollama returned an empty response.")

        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "LLM request succeeded provider=ollama operation=complete duration_ms=%d",
            duration_ms,
        )
        return LLMResponse(
            text=text,
            model=str(body.get("model") or request.model or self.model),
            finish_reason="stop",
            request_id=None,
            provider="ollama",
        )

    @staticmethod
    def _extract_content(body: Any) -> str | None:
        if not isinstance(body, dict):
            raise LLMProviderError("Ollama response format is invalid.")
        message = body.get("message")
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                return content
            raise LLMProviderError("Ollama response content has an unsupported format.")
        response_text = body.get("response")
        if isinstance(response_text, str):
            return response_text
        raise LLMProviderError("Ollama response did not include generated content.")


__all__ = ["OllamaAdapter"]
```

## `tests/unit/test_correlation.py`

```python
"""Focused tests for the correlation context variable."""

from __future__ import annotations

import uuid

import pytest

from iso_assistant.utils import correlation as correlation_module
from iso_assistant.utils.correlation import (
    get_correlation_id,
    use_correlation_id,
)


@pytest.fixture()
def isolated_correlation():
    token = correlation_module._correlation_id.set(None)
    yield
    correlation_module._correlation_id.reset(token)


def test_context_can_be_set_and_read(isolated_correlation):
    correlation_id = str(uuid.uuid4())

    with use_correlation_id(correlation_id) as current:
        assert current == correlation_id
        assert get_correlation_id() == correlation_id

    assert get_correlation_id() is None


def test_previous_value_is_restored(isolated_correlation):
    outer = str(uuid.uuid4())
    inner = str(uuid.uuid4())

    with use_correlation_id(outer):
        with use_correlation_id(inner):
            assert get_correlation_id() == inner
        assert get_correlation_id() == outer

    assert get_correlation_id() is None


def test_sequential_operations_do_not_inherit_id(isolated_correlation):
    first = str(uuid.uuid4())
    second = str(uuid.uuid4())

    with use_correlation_id(first):
        assert get_correlation_id() == first

    with use_correlation_id(second):
        assert get_correlation_id() == second

    assert get_correlation_id() is None


def test_nested_context_restores_outer_value(isolated_correlation):
    outer = str(uuid.uuid4())
    inner = str(uuid.uuid4())

    with use_correlation_id(outer):
        with use_correlation_id(inner):
            assert get_correlation_id() == inner
        assert get_correlation_id() == outer


def test_empty_context_is_safe(isolated_correlation):
    with use_correlation_id(None) as current:
        assert current is None
        assert get_correlation_id() is None

    with use_correlation_id("   ") as current:
        assert current is None
        assert get_correlation_id() is None
```

## `tests/unit/test_logging.py`

```python
"""Focused tests for centralized operational logging configuration."""

from __future__ import annotations

import io
import json
import logging
import sys

import pytest

from iso_assistant.config import settings
from iso_assistant.utils import logger as logger_module
from iso_assistant.utils.correlation import use_correlation_id
from iso_assistant.utils.logger import configure_logging, get_logger


@pytest.fixture()
def isolated_logging(monkeypatch):
    root = logging.getLogger()
    saved_level = root.level
    saved_propagate = root.propagate
    saved_owned = [
        handler for handler in root.handlers if logger_module._is_owned(handler)
    ]
    for handler in saved_owned:
        root.removeHandler(handler)

    logger_module._LAST_SIGNATURE = None
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "log_level", "INFO")
    monkeypatch.setattr(settings, "log_format", "text")

    yield root

    for handler in [h for h in root.handlers if logger_module._is_owned(h)]:
        root.removeHandler(handler)
        handler.close()
    for handler in saved_owned:
        root.addHandler(handler)
    root.setLevel(saved_level)
    root.propagate = saved_propagate
    logger_module._LAST_SIGNATURE = None


def _owned_handlers(root: logging.Logger) -> list[logging.Handler]:
    return [handler for handler in root.handlers if logger_module._is_owned(handler)]


def test_get_logger_returns_named_logger_without_child_handler(isolated_logging):
    logger = get_logger("iso_assistant.test.logging.named")

    assert logger.name == "iso_assistant.test.logging.named"
    assert logger.handlers == []
    assert logger.propagate is True


def test_repeated_configuration_does_not_duplicate_handlers(isolated_logging):
    configure_logging(force=True)
    first = len(_owned_handlers(isolated_logging))

    configure_logging()
    configure_logging()
    configure_logging(force=True)

    assert len(_owned_handlers(isolated_logging)) == first == 1


def test_repeated_get_logger_does_not_increase_handlers(isolated_logging):
    first = get_logger("iso_assistant.test.logging.repeat")
    first_count = len(first.handlers)

    second = get_logger("iso_assistant.test.logging.repeat")

    assert first is second
    assert len(second.handlers) == first_count == 0
    assert len(_owned_handlers(isolated_logging)) == 1


def test_different_named_loggers_emit_one_record_once(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.one").warning("synthetic-once-message")

    assert stream.getvalue().count("synthetic-once-message") == 1


def test_default_output_is_stdout(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)

    configure_logging(force=True)

    handlers = _owned_handlers(isolated_logging)
    assert len(handlers) == 1
    assert handlers[0].stream is stream
    assert not any(isinstance(handler, logging.FileHandler) for handler in handlers)


@pytest.mark.parametrize(
    ("raw_level", "expected"),
    [
        ("DEBUG", logging.DEBUG),
        ("INFO", logging.INFO),
        ("WARNING", logging.WARNING),
        ("ERROR", logging.ERROR),
        ("CRITICAL", logging.CRITICAL),
        ("warning", logging.WARNING),
    ],
)
def test_supported_levels_are_parsed(
    isolated_logging, monkeypatch, raw_level, expected
):
    monkeypatch.setattr(settings, "log_level", raw_level)

    configure_logging(force=True)

    assert isolated_logging.level == expected


def test_debug_overrides_log_level(isolated_logging, monkeypatch):
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "log_level", "ERROR")

    configure_logging(force=True)

    assert isolated_logging.level == logging.DEBUG


def test_invalid_log_level_falls_back_to_info_with_warning(
    isolated_logging, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "log_level", "NOT_A_LEVEL")

    configure_logging(force=True)

    assert isolated_logging.level == logging.INFO
    assert "Invalid LOG_LEVEL" in caplog.text
    assert "NOT_A_LEVEL" in caplog.text


def test_text_format_contains_expected_diagnostic_fields(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.text").info("synthetic-text-message")

    line = stream.getvalue().strip()
    assert "INFO" in line
    assert "iso_assistant.test.logging.text" in line
    assert "test_text_format_contains_expected_diagnostic_fields" in line
    assert "synthetic-text-message" in line


def test_json_format_is_valid_json_with_expected_fields(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", "json")
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.json").warning("synthetic-json-message")

    line = stream.getvalue().strip()
    payload = json.loads(line)
    assert payload["level"] == "WARNING"
    assert payload["logger"] == "iso_assistant.test.logging.json"
    assert payload["module"] == "test_logging"
    assert payload["function"] == "test_json_format_is_valid_json_with_expected_fields"
    assert payload["message"] == "synthetic-json-message"
    assert payload["timestamp"]
    assert payload["line"] > 0


def test_invalid_log_format_falls_back_to_text_with_warning(
    isolated_logging, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "log_format", "yaml")

    configure_logging(force=True)

    assert "Invalid LOG_FORMAT" in caplog.text
    assert "yaml" in caplog.text
    assert len(_owned_handlers(isolated_logging)) == 1


def test_text_format_includes_correlation_id(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    with use_correlation_id("corr-text-123"):
        get_logger("iso_assistant.test.logging.corr").info("synthetic-corr-message")

    line = stream.getvalue().strip()
    assert "correlation_id=corr-text-123" in line
    assert "synthetic-corr-message" in line


def test_json_format_includes_correlation_id_field(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", "json")
    configure_logging(force=True)

    with use_correlation_id("corr-json-456"):
        get_logger("iso_assistant.test.logging.corr").warning("synthetic-json-corr")

    payload = json.loads(stream.getvalue().strip())
    assert payload["correlation_id"] == "corr-json-456"


def test_log_without_correlation_context_is_safe(isolated_logging, monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    configure_logging(force=True)

    get_logger("iso_assistant.test.logging.no-corr").info("synthetic-no-corr")

    line = stream.getvalue().strip()
    assert "correlation_id=-" in line
    assert "synthetic-no-corr" in line


@pytest.mark.parametrize("log_format", ["text", "json"])
def test_exception_does_not_emit_synthetic_secret(
    isolated_logging, monkeypatch, log_format
):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(settings, "log_format", log_format)
    configure_logging(force=True)
    canary = "SYNTHETIC_LOGGING_SECRET_DO_NOT_LOG"

    try:
        raise RuntimeError(canary)
    except RuntimeError:
        get_logger("iso_assistant.test.logging.exception").exception(
            "synthetic operation failed"
        )

    output = stream.getvalue()
    assert canary not in output
    assert "Traceback" not in output
    assert "synthetic operation failed" in output
```

## `tests/unit/test_workflow_correlation.py`

```python
"""End-to-end correlation tests for workflow execution and LLM calls."""

from __future__ import annotations

import json
import logging
import uuid

import httpx
import pytest
from pydantic import BaseModel

from iso_assistant.ai.ollama_provider import OllamaProvider
from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
from iso_assistant.automation.workflow.models import (
    LiteralInput,
    WorkflowDefinition,
    WorkflowNode,
)
from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.services.automation_service import AutomationService
from iso_assistant.utils.correlation import get_correlation_id, use_correlation_id


class EchoInput(BaseModel):
    value: str = ""


class EchoOutput(BaseModel):
    value: str


class SampleSchema(BaseModel):
    status: str


captured_context: list[tuple[object, str | None]] = []
handler_error: Exception | None = None


@pytest.fixture(autouse=True)
def _reset_handler_state():
    global handler_error
    handler_error = None
    _reset()
    yield
    handler_error = None
    _reset()


def _reset() -> None:
    captured_context.clear()


def _handler(context, input_model: EchoInput) -> EchoOutput:
    captured_context.append((context.correlation_id, get_correlation_id()))
    if handler_error is not None:
        raise handler_error
    return EchoOutput(value=input_model.value)


def _metadata() -> TaskMetadata:
    return TaskMetadata(
        task_type="test.correlation",
        version="1.0.0",
        name="test.correlation",
        description="correlation test task",
        input_schema=EchoInput,
        output_schema=EchoOutput,
        required_permissions=[],
        handler=_handler,
    )


def _runtime() -> ISO27001Runtime:
    registry = TaskRegistry()
    registry.register(_metadata())
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
    )


def _definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf-correlation",
        name="Correlation Workflow",
        version="1.0.0",
        description="correlation test",
        nodes=(
            WorkflowNode(
                node_id="echo",
                task_type="test.correlation",
                task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="hello")},
            ),
        ),
    )


def _project(db, project_id: str) -> None:
    db.add(
        Project(
            id=project_id,
            name="Correlation Project",
            organization_name="Org",
            scope_description="scope",
        )
    )
    db.flush()


def test_workflow_uses_one_correlation_id_and_restores_context(
    in_memory_db, _make_user_context, caplog
):
    caplog.set_level(logging.INFO)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    correlation_id = uuid.uuid4()

    result = AutomationService(runtime=_runtime()).execute_workflow(
        in_memory_db,
        _definition(),
        project_id,
        user_context,
        correlation_id=correlation_id,
    )

    assert result.is_success
    assert captured_context == [(correlation_id, str(correlation_id))]
    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert run.correlation_id == str(correlation_id)
    assert get_correlation_id() is None
    assert any(
        getattr(record, "correlation_id", None) == str(correlation_id)
        for record in caplog.records
    )
    assert "Workflow execution started" in caplog.text
    assert "Workflow node succeeded" in caplog.text
    assert "Workflow execution finished" in caplog.text


def test_workflow_generates_correlation_id_when_absent(
    in_memory_db, _make_user_context
):
    global handler_error
    handler_error = None
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    result = AutomationService(runtime=_runtime()).execute_workflow(
        in_memory_db,
        _definition(),
        project_id,
        user_context,
    )

    assert result.is_success
    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert run.correlation_id
    assert captured_context[0][0] == uuid.UUID(run.correlation_id)
    assert captured_context[0][1] == run.correlation_id
    assert get_correlation_id() is None


def test_failed_workflow_restores_context_and_does_not_log_secret(
    in_memory_db, _make_user_context, caplog
):
    global handler_error
    canary = "SYNTHETIC_WORKFLOW_SECRET_DO_NOT_LOG"
    handler_error = RuntimeError(canary)
    caplog.set_level(logging.INFO)
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    correlation_id = uuid.uuid4()

    result = AutomationService(runtime=_runtime()).execute_workflow(
        in_memory_db,
        _definition(),
        project_id,
        user_context,
        correlation_id=correlation_id,
    )

    assert not result.is_success
    assert captured_context == [(correlation_id, str(correlation_id))]
    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert run.correlation_id == str(correlation_id)
    assert get_correlation_id() is None
    assert canary not in caplog.text
    assert any(
        getattr(record, "correlation_id", None) == str(correlation_id)
        for record in caplog.records
    )


def test_ai_request_id_is_separate_from_correlation_id(monkeypatch, caplog):
    caplog.set_level(logging.INFO)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"status": "ok"}),
                }
            },
        )

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        OllamaProvider,
        "_client",
        lambda self: httpx.Client(
            base_url=self.base_url,
            timeout=self._timeout,
            transport=transport,
            trust_env=False,
        ),
    )
    provider = OllamaProvider(
        base_url="http://192.168.1.100:11434",
        model="qwen3",
        connect_timeout=10,
        read_timeout=180,
    )

    with use_correlation_id("corr-ai-123"):
        response = provider.generate_structured_result(
            prompt="Evaluate evidence",
            system_instruction="System instruction",
            response_model=SampleSchema,
            temperature=0.1,
        )

    assert response.request_id
    assert response.request_id != "corr-ai-123"
    assert get_correlation_id() is None
    assert any(
        getattr(record, "correlation_id", None) == "corr-ai-123"
        for record in caplog.records
    )
    assert response.request_id in caplog.text
```
