"""Application-facing orchestration for the Automation Center.

This module is the thin, UI-independent boundary between the Streamlit
Automation Center and the backend services. It:

* discovers workflows that are actually registered in the current runtime and
  exposes only those the user is authorized to execute;
* validates external inputs against the workflow's declared Pydantic contract;
* executes workflows through :class:`AutomationService` (never task handlers);
* retrieves execution history and details through :class:`WorkflowHistoryService`.

It contains no Streamlit imports and no direct SQL, so it is unit-testable
without a UI runtime. Authorization and trusted-context checks are delegated to
the existing services.
"""

from __future__ import annotations

import base64
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, TypeAdapter
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.orm import Session

from iso_assistant.automation.execution.state import ExecutionResult
from iso_assistant.automation.workflow.models import (
    ExternalInputReference,
    WorkflowDefinition,
)
from iso_assistant.constants import Permission
from iso_assistant.domain_config import UnauthorizedActionError, UserContext
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.services.automation_service import AutomationService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.workflow_history_service import (
    WorkflowHistoryService,
    WorkflowNodeRunSummary,
    WorkflowRunDetail,
    WorkflowRunSummary,
)
from iso_assistant.services.workflow_recovery_service import (
    WorkflowRecoveryService,
    WorkflowRunRecoveryDiagnostics,
)

__all__ = [
    "AutomationCenterError",
    "AutomationCenterService",
    "DocumentContext",
    "DocumentContextError",
    "WorkflowCatalogueEntry",
    "WorkflowNotRegisteredError",
]


class AutomationCenterError(RuntimeError):
    """Base class for Automation Center orchestration errors."""


class WorkflowNotRegisteredError(AutomationCenterError):
    """Raised when a requested workflow id is not present in the catalogue."""


class DocumentContextError(AutomationCenterError):
    """Raised when a persisted-document context cannot be used safely."""


@dataclass(frozen=True)
class DocumentContext:
    """Safe, UI-facing description of a validated persisted document."""

    document_id: str
    filename: str
    project_id: str


@dataclass(frozen=True)
class WorkflowCatalogueEntry:
    """A user-facing description of an executable workflow."""

    workflow_id: str
    name: str
    version: str
    description: str
    required_permissions: tuple[str, ...]


def _default_runtime() -> ISO27001Runtime:
    from iso_assistant.automation.bootstrap import create_default_registry
    from iso_assistant.automation.execution import (
        InputResolver,
        SequentialWorkflowExecutor,
    )
    from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator

    registry = create_default_registry()
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
    )


class AutomationCenterService:
    """Orchestrates workflow discovery, execution and history for the UI."""

    def __init__(
        self,
        runtime: ISO27001Runtime | None = None,
        catalogue: Mapping[str, WorkflowDefinition] | None = None,
    ) -> None:
        self._runtime = runtime or _default_runtime()
        self._automation = AutomationService(runtime=self._runtime)
        # workflow_id -> WorkflowDefinition. Empty by default: the application
        # must register real, user-facing workflow definitions here. The service
        # never fabricates definitions.
        self._catalogue: dict[str, WorkflowDefinition] = dict(catalogue or {})

    # ------------------------------------------------------------------
    # Catalogue / discovery
    # ------------------------------------------------------------------

    def register_workflow(self, definition: WorkflowDefinition) -> None:
        """Register a real workflow definition in the catalogue."""
        self._catalogue[definition.workflow_id] = definition

    def _required_permissions(
        self, definition: WorkflowDefinition
    ) -> tuple[Permission, ...] | None:
        """Return the union of node task permissions, or ``None`` if unmappable."""
        required: set[Permission] = set()
        for node in definition.nodes:
            try:
                metadata = self._runtime.registry.get(node.task_type, node.task_version)
            except Exception:  # noqa: BLE001 - unknown task -> not executable
                return None
            for raw in metadata.required_permissions:
                try:
                    required.add(Permission(raw))
                except ValueError:
                    return None
        return tuple(sorted(required, key=lambda p: p.value))

    def list_available_workflows(
        self, user_context: UserContext
    ) -> list[WorkflowCatalogueEntry]:
        """List catalogue workflows the user is authorized to execute.

        A workflow is visible only when every required task permission is granted
        to ``user_context`` and all task references resolve. Unmappable
        permissions fail closed (workflow hidden).
        """
        entries: list[WorkflowCatalogueEntry] = []
        for workflow_id, definition in self._catalogue.items():
            perms = self._required_permissions(definition)
            if perms is None:
                continue
            if all(user_context.has_permission(p) for p in perms):
                entries.append(
                    WorkflowCatalogueEntry(
                        workflow_id=workflow_id,
                        name=definition.name,
                        version=definition.version,
                        description=definition.description,
                        required_permissions=tuple(p.value for p in perms),
                    )
                )
        entries.sort(key=lambda e: (e.name, e.workflow_id))
        return entries

    def get_workflow_definition(self, workflow_id: str) -> WorkflowDefinition | None:
        return self._catalogue.get(workflow_id)

    def list_registered_tasks(self) -> list[str]:
        """Return the sorted task types registered in the current runtime.

        These are executable *steps*, not user-facing workflows. Surfaced only
        for transparency in the empty state; the UI never executes them directly.
        """
        return sorted({task_type for (task_type, _version) in self._runtime.registry.list_metadata()})

    # ------------------------------------------------------------------
    # External input validation
    # ------------------------------------------------------------------

    @staticmethod
    def validate_external_inputs(
        definition: WorkflowDefinition,
        external_inputs: Mapping[str, Any] | None,
    ) -> tuple[bool, str | None]:
        """Validate ``external_inputs`` against the declared external contract.

        Returns ``(ok, message)``. Uses the workflow's declared
        :class:`ExternalInputDeclaration` and Pydantic type validation. Missing
        or mistyped fields produce a user-facing message and ``ok=False``.
        """
        values = dict(external_inputs or {})
        declaration = definition.external_inputs
        if declaration is None:
            if values:
                return False, "This workflow does not accept external inputs."
            return True, None

        for field in declaration.fields:
            if field.name not in values:
                return False, f"Missing required input '{field.name}'."
            try:
                TypeAdapter(field.field_type).validate_python(values[field.name], strict=True)
            except (PydanticValidationError, TypeError, ValueError):
                return False, f"Input '{field.name}' has an invalid value or type."
        return True, None

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    @staticmethod
    def _adapt_external_inputs(
        definition: WorkflowDefinition,
        external_inputs: Mapping[str, Any] | None,
    ) -> Mapping[str, Any] | None:
        """Adapt simple scalar UI inputs to the runtime's external-input shape.

        The Automation Core :class:`InputResolver` expects each external input
        value to be a mapping (or model) exposing the referenced ``input_field``.
        The UI collects plain scalars, so wrap each scalar under the ``input_field``
        used by the workflow's nodes (defaulting to the field name). Values that
        are already mappings/models are passed through unchanged.
        """
        if not external_inputs:
            return external_inputs
        declaration = definition.external_inputs
        if declaration is None:
            return external_inputs

        input_field_by_key: dict[str, str] = {}
        for node in definition.nodes:
            for entry in node.input_mapping.values():
                if isinstance(entry, ExternalInputReference):
                    input_field_by_key.setdefault(entry.input_key, entry.input_field)

        adapted: dict[str, Any] = {}
        for key, value in external_inputs.items():
            if isinstance(value, (Mapping, BaseModel)):
                adapted[key] = value
            else:
                field = input_field_by_key.get(key, key)
                adapted[key] = {field: value}
        return adapted

    @staticmethod
    def _workflow_supports_persisted_document(definition: WorkflowDefinition) -> bool:
        """Return whether the workflow declares the ISO document input contract."""

        declaration = definition.external_inputs
        if declaration is None:
            return False
        names = {field.name for field in declaration.fields}
        return {"filename", "content_b64"}.issubset(names)

    def get_document_context(
        self,
        db: Session,
        user_context: UserContext,
        project_id: str,
        document_id: str,
    ) -> DocumentContext:
        """Validate and describe a persisted document for the current project.

        Authorization is delegated to :class:`DocumentService`; this method only
        adds the project-scope check and a safe DTO. Missing or inaccessible
        documents produce the same generic error without leaking existence.
        """

        if not isinstance(document_id, str) or not document_id.strip():
            raise DocumentContextError("A valid document reference is required.")

        try:
            doc = DocumentService.get_document(
                db, document_id, user_context=user_context
            )
        except UnauthorizedActionError as exc:
            raise DocumentContextError(
                "The selected document is not available."
            ) from exc
        if doc is None or doc.project_id != project_id:
            raise DocumentContextError("The selected document is not available.")
        return DocumentContext(
            document_id=doc.id,
            filename=doc.filename,
            project_id=doc.project_id,
        )

    def _runtime_inputs_for_document(
        self,
        db: Session,
        user_context: UserContext,
        project_id: str,
        definition: WorkflowDefinition,
        document_id: str,
    ) -> dict[str, Any]:
        """Build workflow external inputs from a validated persisted document."""

        context = self.get_document_context(
            db, user_context, project_id, document_id
        )
        if not self._workflow_supports_persisted_document(definition):
            raise DocumentContextError(
                "The selected workflow does not support persisted documents."
            )
        try:
            content = DocumentService.read_document_bytes(
                db, context.document_id, user_context=user_context
            )
        except Exception as exc:
            raise DocumentContextError(
                "The selected document content is not available."
            ) from exc
        return {
            "filename": context.filename,
            "content_b64": base64.b64encode(content).decode("ascii"),
        }

    def execute_workflow(
        self,
        db: Session,
        user_context: UserContext,
        project_id: str,
        workflow_id: str,
        external_inputs: Mapping[str, Any] | None = None,
        correlation_id: str | None = None,
        document_id: str | None = None,
    ) -> ExecutionResult:
        """Execute a catalogue workflow via :class:`AutomationService`.

        ``document_id`` is an optional, additive traceability hint. When given,
        the document is validated against the trusted context and project, its
        persisted source bytes are loaded by this service, and the identifier is
        published for the execution so the semantic analyzer can link findings
        to the persisted source document. Caller-supplied external inputs cannot
        override the validated document context.
        """
        definition = self._catalogue.get(workflow_id)
        if definition is None:
            raise WorkflowNotRegisteredError(
                f"Workflow '{workflow_id}' is not registered in the catalogue."
            )
        if document_id is not None:
            document_inputs = self._runtime_inputs_for_document(
                db,
                user_context,
                project_id,
                definition,
                document_id,
            )
            runtime_inputs = self._adapt_external_inputs(
                definition, document_inputs
            )
        else:
            runtime_inputs = self._adapt_external_inputs(definition, external_inputs)
        from iso_assistant.analysis.context import use_document_id

        with use_document_id(document_id):
            return self._automation.execute_workflow(
                db,
                definition,
                project_id,
                user_context,
                external_inputs=runtime_inputs,
                correlation_id=correlation_id,
            )

    # ------------------------------------------------------------------
    # History (delegated to WorkflowHistoryService)
    # ------------------------------------------------------------------

    def list_runs(
        self,
        db: Session,
        user_context: UserContext,
        project_id: str,
        **filters: Any,
    ) -> list[WorkflowRunSummary]:
        return WorkflowHistoryService.list_workflow_runs(
            db, user_context, project_id, **filters
        )

    def get_run(
        self, db: Session, user_context: UserContext, project_id: str, run_id: str
    ) -> WorkflowRunDetail:
        return WorkflowHistoryService.get_workflow_run(
            db, user_context, project_id, run_id
        )

    def get_node_runs(
        self, db: Session, user_context: UserContext, project_id: str, run_id: str
    ) -> list[WorkflowNodeRunSummary]:
        return WorkflowHistoryService.get_workflow_node_runs(
            db, user_context, project_id, run_id
        )

    # ------------------------------------------------------------------
    # Recovery diagnostics / reconciliation (WorkflowRecoveryService)
    # ------------------------------------------------------------------

    def find_unfinished_runs(
        self, db: Session, user_context: UserContext, project_id: str
    ) -> list[WorkflowRunRecoveryDiagnostics]:
        return WorkflowRecoveryService.find_unfinished_runs(
            db, user_context, project_id
        )

    def get_run_diagnostics(
        self, db: Session, user_context: UserContext, project_id: str, run_id: str
    ) -> WorkflowRunRecoveryDiagnostics:
        return WorkflowRecoveryService.get_run_diagnostics(
            db, user_context, project_id, run_id
        )

    def check_run_active(
        self, db: Session, user_context: UserContext, project_id: str, run_id: str
    ) -> bool:
        return WorkflowRecoveryService.check_active(
            db, user_context, project_id, run_id
        )

    def reconcile_run(
        self, db: Session, user_context: UserContext, project_id: str, run_id: str
    ) -> WorkflowRunRecoveryDiagnostics:
        return WorkflowRecoveryService.reconcile_run(
            db, user_context, project_id, run_id
        )

    def reconcile_all(
        self, db: Session, user_context: UserContext, project_id: str
    ) -> list[WorkflowRunRecoveryDiagnostics]:
        return WorkflowRecoveryService.reconcile_all(
            db, user_context, project_id
        )