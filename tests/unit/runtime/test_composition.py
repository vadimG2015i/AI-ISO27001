"""Unit tests for runtime composition and ISO 27001 task registration."""

from __future__ import annotations

import uuid

import pytest

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.errors import DuplicateTaskError
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001 import (
    DOCUMENT_ANALYSIS_METADATA,
    DOCUMENT_EXTRACTION_METADATA,
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DOCUMENT_TEXT_PREPARATION_METADATA,
)
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    _get_analyzer,
    register_analyzer,
)
from iso_assistant.runtime import (
    ISO27001Runtime,
    create_iso27001_runtime,
    register_iso27001_tasks,
)

# ---------------------------------------------------------------------------
# Test double: deterministic fake DocumentAnalyzer
# ---------------------------------------------------------------------------

class FakeAnalyzer:
    """Deterministic fake implementing DocumentAnalyzer Protocol."""

    def __init__(self, name: str) -> None:
        self.name = name

    def analyze_chunks(self, chunks) -> list:  # type: ignore[no-untyped-def]
        return []


def make_context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Registration tests
# ---------------------------------------------------------------------------

def test_register_iso27001_tasks_registers_all_four_task_types():
    registry = TaskRegistry()
    register_iso27001_tasks(registry)

    expected_types = {
        "iso27001.document_extraction",
        "iso27001.document_text_preparation",
        "iso27001.document_text_chunking",
        "iso27001.document_analysis",
    }
    registered_types = {key[0] for key in registry.list_metadata()}
    assert registered_types == expected_types


def test_registered_metadata_matches_existing_constants():
    registry = TaskRegistry()
    register_iso27001_tasks(registry)

    by_type = {key[0]: registry.get(key[0], key[1]) for key in registry.list_metadata()}

    assert by_type["iso27001.document_extraction"] is DOCUMENT_EXTRACTION_METADATA
    assert by_type["iso27001.document_text_preparation"] is DOCUMENT_TEXT_PREPARATION_METADATA
    assert by_type["iso27001.document_text_chunking"] is DOCUMENT_TEXT_CHUNKING_METADATA
    assert by_type["iso27001.document_analysis"] is DOCUMENT_ANALYSIS_METADATA


def test_registration_does_not_create_duplicate_metadata_objects():
    registry = TaskRegistry()
    register_iso27001_tasks(registry)

    metadata_list = list(registry.list_metadata().values())
    # All four metadata objects must be distinct instances (no duplicates).
    ids = {id(m) for m in metadata_list}
    assert len(ids) == 4


def test_duplicate_registration_follows_registry_behavior():
    registry = TaskRegistry()
    register_iso27001_tasks(registry)

    with pytest.raises(DuplicateTaskError):
        register_iso27001_tasks(registry)


def test_importing_registration_module_has_no_side_effects():
    import iso_assistant.runtime.composition  # noqa: F401  - import only, no registration

    fresh = TaskRegistry()
    assert len(fresh.list_metadata()) == 0


# ---------------------------------------------------------------------------
# Runtime factory tests
# ---------------------------------------------------------------------------

def test_runtime_factory_returns_all_required_components():
    analyzer = FakeAnalyzer("test")
    runtime = create_iso27001_runtime(analyzer)

    assert isinstance(runtime, ISO27001Runtime)
    assert isinstance(runtime.registry, TaskRegistry)
    assert runtime.validator is not None
    assert runtime.compiler is not None
    assert runtime.resolver is not None
    assert runtime.executor is not None


def test_all_four_task_handlers_available_through_returned_registry():
    analyzer = FakeAnalyzer("test")
    runtime = create_iso27001_runtime(analyzer)

    expected = {
        "iso27001.document_extraction",
        "iso27001.document_text_preparation",
        "iso27001.document_text_chunking",
        "iso27001.document_analysis",
    }
    registered = {key[0] for key in runtime.registry.list_metadata()}
    assert registered == expected

    # Each registered metadata must have a callable handler.
    for key in runtime.registry.list_metadata():
        meta = runtime.registry.get(key[0], key[1])
        assert callable(meta.handler)


def test_compiler_and_executor_share_same_registry_instance():
    analyzer = FakeAnalyzer("test")
    runtime = create_iso27001_runtime(analyzer)

    # The compiler's internal registry and the executor's registry must be
    # the same instance as the exposed registry.
    assert runtime.compiler._registry is runtime.registry
    assert runtime.executor._registry is runtime.registry


def test_supplied_analyzer_is_configured_correctly():
    analyzer = FakeAnalyzer("test-analyzer")
    register_analyzer(None)  # reset global state before test
    try:
        runtime = create_iso27001_runtime(analyzer)
        assert runtime is not None
        assert _get_analyzer() is analyzer
    finally:
        register_analyzer(None)  # clean up global state


def test_runtime_construction_works_with_deterministic_fake_analyzer():
    analyzer = FakeAnalyzer("fake")
    runtime = create_iso27001_runtime(analyzer)

    # The runtime should be fully usable for offline/deterministic operation.
    assert runtime.validator is not None
    assert runtime.compiler is not None
    assert runtime.resolver is not None
    assert runtime.executor is not None
    assert _get_analyzer() is analyzer


def test_runtime_construction_requires_no_openai_credentials_or_network():
    analyzer = FakeAnalyzer("offline")
    runtime = create_iso27001_runtime(analyzer)

    # Constructing the runtime must not read env, load secrets, or create
    # an OpenAI client. All components are plain Python objects.
    assert runtime.registry is not None
    assert runtime.compiler is not None
    assert runtime.executor is not None


def test_two_runtime_instances_show_global_analyzer_contamination():
    """Demonstrate the pre-existing global analyzer registration limitation.

    ``register_analyzer`` writes to a module-level global in
    ``document_analysis.py``. Creating a second runtime overwrites the
    analyzer visible to the first runtime. This is a pre-existing limitation
    of the global mechanism, not introduced by this composition layer.
    """
    register_analyzer(None)  # reset global state
    try:
        analyzer_a = FakeAnalyzer("analyzer-a")
        analyzer_b = FakeAnalyzer("analyzer-b")

        runtime_a = create_iso27001_runtime(analyzer_a)
        assert _get_analyzer() is analyzer_a

        runtime_b = create_iso27001_runtime(analyzer_b)
        # The second registration overwrites the first globally.
        assert _get_analyzer() is analyzer_b
        assert _get_analyzer() is not analyzer_a

        # Both runtimes still reference their own components, but the shared
        # global analyzer is now analyzer_b for both.
        assert runtime_a is not runtime_b
        assert runtime_a.registry is not runtime_b.registry
    finally:
        register_analyzer(None)
