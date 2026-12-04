"""Runtime composition for Phase 6 ISO 27001 components.

Constructs and wires the Universal Automation Engine components with the
existing ISO 27001 task handlers and document analyzer.

Global analyzer registration limitation
---------------------------------------
The existing ``analyze_document_handler`` obtains its analyzer through the
module-level global ``register_analyzer()`` / ``_get_analyzer()`` mechanism
in ``iso_assistant.automation.tasks.iso27001.document_analysis``. This
factory uses that mechanism because it is the only supported way to wire an
analyzer into the handler without modifying the Core Engine.

Consequence: the analyzer registration is global process state shared across
all runtime instances. Creating two runtimes with different analyzers causes
the second registration to overwrite the first, so a previously created
runtime will execute document analysis with the newly registered analyzer.
This is a pre-existing limitation of the global mechanism, not introduced by
this composition layer. A follow-up task should address per-instance analyzer
injection if runtime isolation is required.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution import (
    InputResolver,
    SequentialWorkflowExecutor,
)
from iso_assistant.automation.execution.state import ExecutionResult
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001 import (
    DOCUMENT_ANALYSIS_METADATA,
    DOCUMENT_EXTRACTION_METADATA,
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentAnalyzer,
    register_analyzer,
)
from iso_assistant.automation.workflow import (
    CompiledPlan,
    WorkflowCompiler,
    WorkflowValidator,
)
from iso_assistant.automation.workflow.models import WorkflowDefinition


@dataclass(frozen=True)
class ISO27001Runtime:
    """Typed container for the configured Phase 6 runtime components.

    All components share a single :class:`TaskRegistry` instance, so the
    validator, compiler, and executor operate on the same registered task
    metadata. The container is immutable to prevent accidental reconfiguration
    after creation.
    """

    registry: TaskRegistry
    validator: WorkflowValidator
    compiler: WorkflowCompiler
    resolver: InputResolver
    executor: SequentialWorkflowExecutor

    def execute_with_external_inputs(
        self,
        plan: CompiledPlan,
        context: ExecutionContext,
        external_inputs: Mapping[str, Any] | None = None,
    ) -> ExecutionResult:
        """Execute ``plan`` with externally supplied input values.

        Delegates to :meth:`SequentialWorkflowExecutor.execute` with the
        supplied ``external_inputs`` mapping. External data is passed
        separately from the compiled plan and is never copied into compiled
        structures.

        Args:
            plan: The compiled workflow plan to execute.
            context: The execution context providing run and actor identifiers.
            external_inputs: Optional mapping of external input keys to their
                supplied runtime values.

        Returns:
            An :class:`ExecutionResult` wrapping the final workflow state,
            completed node outputs, and optional failure information.
        """
        return self.executor.execute(
            plan, context, external_inputs=external_inputs
        )


def register_iso27001_tasks(registry: TaskRegistry) -> None:
    """Register the four existing ISO 27001 task metadata objects.

    Uses :meth:`TaskRegistry.register`, preserving its existing
    duplicate-registration behavior (raises :class:`~iso_assistant.automation.errors.DuplicateTaskError`
    if any task type/version is already present). Registration is explicit and
    deterministic; no automatic module-import side effects occur.

    Args:
        registry: The registry to populate.

    Raises:
        DuplicateTaskError: If any task type/version is already registered.
    """
    registry.register(DOCUMENT_EXTRACTION_METADATA)
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)


def create_iso27001_runtime(
    document_analyzer: DocumentAnalyzer,
) -> ISO27001Runtime:
    """Create and configure a Phase 6 runtime for ISO 27001 task execution.

    The factory:

    1. Constructs a fresh :class:`TaskRegistry`.
    2. Registers the four ISO 27001 task metadata objects.
    3. Constructs the validator, compiler, resolver, and sequential executor,
       all sharing the same registry instance.
    4. Configures the supplied document analyzer via the existing
       :func:`register_analyzer` mechanism.

    No environment variables are read, no secrets are loaded, no OpenAI
    client is created, no database is connected, and no workflow is executed.

    Args:
        document_analyzer: A :class:`DocumentAnalyzer` implementation. Use
            :class:`FakeLLMClient`-backed
            :class:`~iso_assistant.automation.tasks.iso27001.llm_document_analyzer.LLMDocumentAnalyzer`
            for offline/deterministic operation.

    Returns:
        A frozen :class:`ISO27001Runtime` container with typed access to all
        components.

    Note:
        The analyzer is registered through the module-level global
        :func:`register_analyzer` in ``document_analysis.py``. This global
        state is shared across all runtime instances, so creating multiple
        runtimes with different analyzers will cause cross-instance
        contamination. See the module-level limitation note above.
    """
    registry = TaskRegistry()
    register_iso27001_tasks(registry)

    validator = WorkflowValidator(registry)
    compiler = WorkflowCompiler(registry)
    resolver = InputResolver()
    executor = SequentialWorkflowExecutor(registry, resolver)

    register_analyzer(document_analyzer)

    return ISO27001Runtime(
        registry=registry,
        validator=validator,
        compiler=compiler,
        resolver=resolver,
        executor=executor,
    )


def build_workflow_catalogue() -> dict[str, WorkflowDefinition]:
    """Return the registered user-facing workflow catalogue.

    This is the composition root's single source of truth for executable
    workflows. The UI receives this catalogue through
    :class:`~iso_assistant.services.automation_center_service.AutomationCenterService`
    and never constructs workflows itself.
    """
    from iso_assistant.automation.workflows import default_workflow_catalogue

    return default_workflow_catalogue()


def create_default_analyzer() -> DocumentAnalyzer:
    """Build a real, LLM-backed document analyzer from application settings.

    This is the production composition-root factory for the semantic analysis
    engine (TASK 6.2.1). It wires the existing provider abstraction:

    * ``ollama`` -> :class:`~iso_assistant.llm.ollama_adapter.OllamaAdapter`
      (provider-independent ``LLMClient``) driving the
      :class:`~iso_assistant.analysis.engine.SemanticAnalysisEngine`.
    * ``mock`` / unsupported providers -> fail closed. The mock provider is an
      explicit test/local mode and must never be passed off as real AI analysis.

    No secrets are logged. Configuration errors raise
    :class:`~iso_assistant.analysis.errors.SemanticAnalysisConfigurationError`.
    """

    from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
    from iso_assistant.analysis.engine import SemanticAnalysisEngine
    from iso_assistant.analysis.errors import SemanticAnalysisConfigurationError
    from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
    from iso_assistant.config import settings
    from iso_assistant.llm.ollama_adapter import OllamaAdapter

    provider = (settings.llm_provider or "").strip().lower()

    if provider == "ollama":
        if not settings.ollama_base_url:
            raise SemanticAnalysisConfigurationError(
                "OLLAMA_BASE_URL is required when llm_provider is 'ollama'."
            )
        if not settings.llm_model or not settings.llm_model.strip():
            raise SemanticAnalysisConfigurationError(
                "OLLAMA_MODEL is required when llm_provider is 'ollama'."
            )
        adapter = OllamaAdapter(
            base_url=settings.ollama_base_url,
            model=settings.llm_model,
            connect_timeout=settings.ollama_connect_timeout,
            read_timeout=settings.ollama_read_timeout,
        )
        engine = SemanticAnalysisEngine(
            adapter,
            DEFAULT_ISO27001_PROFILE,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
        )
        return SemanticDocumentAnalyzer(engine)

    if provider == "mock":
        raise SemanticAnalysisConfigurationError(
            "Semantic analysis requires a real LLM provider (e.g. 'ollama'); "
            "the 'mock' provider must not be used as real AI analysis."
        )

    raise SemanticAnalysisConfigurationError(
        f"Unsupported llm_provider '{provider}' for semantic analysis. "
        "Supported: 'ollama'."
    )
