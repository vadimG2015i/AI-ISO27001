"""Bootstrap utilities for the Automation Core.

Provides a convenient way to create a default :class:`TaskRegistry` populated with all
ISO 27001 task metadata, and a simple ``run_workflow`` helper that validates,
compiles and executes a :class:`WorkflowDefinition`.

The implementation deliberately avoids any side‑effects such as database access,
network calls or LLM client injection – those responsibilities remain within the
individual task handlers.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution import InputResolver
from iso_assistant.automation.execution.sequential_executor import SequentialWorkflowExecutor
from iso_assistant.automation.registry import TaskRegistry

# Import all ISO 27001 task metadata constants.  The LLM‑based analyzer is *not*
# imported because it requires an external ``LLMClient`` which is outside the
# scope of the bootstrap.
from iso_assistant.automation.tasks.iso27001 import (
    BACKUP_TASK_METADATA,
    DOCUMENT_ANALYSIS_METADATA,
    DOCUMENT_EXTRACTION_METADATA,
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DOCUMENT_TEXT_PREPARATION_METADATA,
)
from iso_assistant.automation.workflow.compiler import WorkflowCompiler
from iso_assistant.automation.workflow.validation import WorkflowValidator

__all__ = [
    "create_default_registry",
    "create_runtime",
    "run_workflow",
]


def create_default_registry() -> TaskRegistry:
    """Instantiate a fresh :class:`TaskRegistry` and register all built‑in ISO 27001 tasks.

    The function registers the four production task metadata objects that have
    no external dependencies.  It returns the populated registry instance.
    """
    registry = TaskRegistry()
    # Register each metadata constant.  Duplicate registration would raise
    # ``DuplicateTaskError`` – the function is intended to be called on a brand‑
    # new registry, so this should never happen.
    for meta in (
        BACKUP_TASK_METADATA,
        DOCUMENT_ANALYSIS_METADATA,
        DOCUMENT_EXTRACTION_METADATA,
        DOCUMENT_TEXT_CHUNKING_METADATA,
        DOCUMENT_TEXT_PREPARATION_METADATA,
    ):
        registry.register(meta)
    return registry


def create_runtime() -> tuple[WorkflowValidator, WorkflowCompiler, SequentialWorkflowExecutor]:
    """Create a validator, compiler and executor that share a common registry.

    Returns a three‑tuple ``(validator, compiler, executor)``.  The executor is
    instantiated with the default :class:`InputResolver`.
    """
    registry = create_default_registry()
    validator = WorkflowValidator(registry)
    compiler = WorkflowCompiler(registry)
    executor = SequentialWorkflowExecutor(registry, input_resolver=InputResolver())
    return validator, compiler, executor


def run_workflow(
    definition: Any,
    context: ExecutionContext,
    external_inputs: Mapping[str, Any] | None = None,
) -> Any:
    """Validate, compile and execute a workflow definition.

    Parameters
    ----------
    definition:
        An instance of :class:`iso_assistant.automation.workflow.models.WorkflowDefinition`.
    context:
        The :class:`ExecutionContext` for the run – contains run identifiers.
    external_inputs:
        Optional mapping of external input keys to runtime values.  Forwarded to
        the executor unchanged.

    Returns
    -------
    ExecutionResult
        The result produced by :class:`SequentialWorkflowExecutor.execute`.
    """
    # Validation – ``WorkflowValidator.validate`` returns a ``ValidationResult``
    # that includes a deterministic execution order.
    validator = WorkflowValidator(create_default_registry())
    validator.validate(definition)  # will raise if invalid

    # Compilation – may raise ``WorkflowCompilationError`` on validation failure.
    compiler = WorkflowCompiler(create_default_registry())
    compiled_plan = compiler.compile(definition)

    # Execution – using a fresh executor tied to the same registry.
    executor = SequentialWorkflowExecutor(create_default_registry())
    return executor.execute(compiled_plan, context, external_inputs)
