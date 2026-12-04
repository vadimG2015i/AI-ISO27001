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
