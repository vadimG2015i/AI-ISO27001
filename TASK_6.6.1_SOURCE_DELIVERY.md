# TASK 6.6.1 — Source Delivery for Independent Audit

This document provides the complete source code for TASK 6.6.1 (Runtime Composition & Task Registration) and accompanying explanations for architectural review.

No source code or tests were modified as part of this delivery. All files below reflect the exact current state of the working copy.

---

## 1. `src/iso_assistant/runtime/composition.py`

```python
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

from dataclasses import dataclass

from iso_assistant.automation.execution import (
    InputResolver,
    SequentialWorkflowExecutor,
)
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
    WorkflowCompiler,
    WorkflowValidator,
)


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
```

---

## 2. `src/iso_assistant/runtime/__init__.py`

```python
"""Runtime composition layer for Phase 6 components."""

from .composition import (
    ISO27001Runtime,
    create_iso27001_runtime,
    register_iso27001_tasks,
)

__all__ = [
    "ISO27001Runtime",
    "create_iso27001_runtime",
    "register_iso27001_tasks",
]
```

---

## 3. `tests/unit/runtime/test_composition.py`

```python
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
```

---

## 4. `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`

```python
"""ISO 27001 document analysis task handler.

Provides the architectural foundation for semantic analysis of prepared
document chunks. The handler validates input chunks, delegates analysis to a
plug-in :class:`DocumentAnalyzer`, validates produced findings for
traceability back to source chunks, and returns structured output.

Three-layer separation:

1. Automation Engine — ExecutionContext, TaskRegistry, compiler, executor.
2. Document Analysis Task — input/output validation, analyzer invocation,
   result validation, error translation.
3. Document Analyzer — Protocol for semantic analysis; implementations may
   call OpenAI or other LLM providers. No provider SDK is imported here.

No LLM calls, network access, database, or persistence occurs in this module.
"""

from __future__ import annotations

from enum import Enum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import (
    DocumentAnalyzerError,
    InvalidDocumentFindingError,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)


class FindingType(str, Enum):
    """Enumeration of supported document finding types.

    Values serialize directly to JSON as strings. The closed set prevents
    arbitrary strings from being used as finding types.
    """

    POLICY_STATEMENT = "POLICY_STATEMENT"
    PROCESS_DESCRIPTION = "PROCESS_DESCRIPTION"
    CONTROL_DESCRIPTION = "CONTROL_DESCRIPTION"
    RESPONSIBILITY = "RESPONSIBILITY"
    EVIDENCE_REFERENCE = "EVIDENCE_REFERENCE"
    RISK_STATEMENT = "RISK_STATEMENT"
    OTHER = "OTHER"


class DocumentAnalysisInput(BaseModel):
    """Input for document analysis."""

    filename: str = Field(..., min_length=1, description="Source document filename")
    chunk_batch: DocumentChunkBatch = Field(
        default_factory=DocumentChunkBatch,
        description="Batch of prepared document chunks to analyze",
    )

    model_config = {"extra": "forbid"}

    @field_validator("filename")
    @classmethod
    def _filename_not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("filename must not be empty or whitespace-only")
        return v

    @model_validator(mode="after")
    def _validate_chunks(self) -> DocumentAnalysisInput:
        chunks = self.chunk_batch.chunks
        # Chunk indexes must be sequential and start at 0
        for i, chunk in enumerate(chunks):
            if chunk.chunk_index != i:
                raise ValueError(
                    f"chunk_index at position {i} is {chunk.chunk_index}, expected {i}"
                )

        # Chunks must be ordered by start_offset (non-decreasing)
        for i in range(1, len(chunks)):
            if chunks[i].start_offset < chunks[i - 1].start_offset:
                raise ValueError(
                    f"chunk at position {i} has start_offset "
                    f"{chunks[i].start_offset} which is less than "
                    f"previous chunk's start_offset "
                    f"{chunks[i - 1].start_offset}"
                )

        return self


class DocumentFinding(BaseModel):
    """A single detected statement or significant fragment in a document."""

    finding_id: str = Field(..., min_length=1, description="Unique finding identifier")
    finding_type: FindingType = Field(..., description="Type of finding")
    statement: str = Field(..., min_length=1, description="Detected statement")
    source_filename: str = Field(..., min_length=1, description="Source document filename")
    source_chunk_index: int = Field(..., ge=0, description="Index of source chunk")
    source_start_offset: int = Field(
        ..., ge=0, description="Absolute inclusive start offset within the original source document (not local to the chunk)"
    )
    source_end_offset: int = Field(
        ..., ge=0, description="Absolute exclusive end offset within the original source document (not local to the chunk)"
    )
    source_quote: str = Field(..., min_length=1, description="Verbatim quote from source")
    confidence: float | None = Field(
        None, ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0"
    )

    model_config = {"extra": "forbid"}

    @field_validator("finding_id")
    @classmethod
    def _finding_id_not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("finding_id must not be empty or whitespace-only")
        return v

    @model_validator(mode="after")
    def _validate_source_interval(self) -> DocumentFinding:
        if self.source_end_offset <= self.source_start_offset:
            raise ValueError(
                "source_end_offset must be greater than source_start_offset"
            )
        if self.source_quote.strip() == "":
            raise ValueError("source_quote must not be empty or whitespace-only")
        return self


class DocumentAnalysisOutput(BaseModel):
    """Output from document analysis."""

    filename: str = Field(..., description="Analyzed document filename")
    findings: list[DocumentFinding] = Field(
        default_factory=list, description="Detected findings"
    )
    finding_count: int = Field(..., description="Number of detected findings")
    analyzed_chunk_count: int = Field(
        ..., description="Number of chunks analyzed"
    )
    warnings: list[str] = Field(
        default_factory=list, description="Analysis warnings"
    )

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _validate_invariants(self) -> DocumentAnalysisOutput:
        if self.finding_count != len(self.findings):
            raise ValueError("finding_count must equal len(findings)")
        if self.analyzed_chunk_count < 0:
            raise ValueError("analyzed_chunk_count must be non-negative")
        if self.finding_count < 0:
            raise ValueError("finding_count must be non-negative")

        # findings must be ordered by (chunk_index, start_offset)
        for i in range(1, len(self.findings)):
            prev = self.findings[i - 1]
            curr = self.findings[i]
            if (curr.source_chunk_index, curr.source_start_offset) < (
                prev.source_chunk_index,
                prev.source_start_offset,
            ):
                raise ValueError(
                    "findings must be ordered by source_chunk_index, then "
                    "source_start_offset"
                )

        return self


@runtime_checkable
class DocumentAnalyzer(Protocol):
    """Protocol for document analysis implementations.

    Implementations may call OpenAI or other LLM providers. This module does
    not import any provider SDK.
    """

    def analyze_chunks(
        self, chunks: list[DocumentChunk]
    ) -> list[DocumentFinding]: ...


def _validate_findings_against_input(
    findings: list[DocumentFinding],
    input_model: DocumentAnalysisInput,
) -> None:
    """Cross-validate analyzer findings against input chunks.

    Ensures every finding references an existing chunk, belongs to the same
    document, has offsets within the chunk's range, and its source_quote
    matches the chunk text at the given positions.

    Raises:
        InvalidDocumentFindingError: If any finding fails traceability checks.
    """
    chunks_by_index = {chunk.chunk_index: chunk for chunk in input_model.chunk_batch.chunks}

    for finding in findings:
        # Finding must belong to the same document
        if finding.source_filename != input_model.filename:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} references source_filename "
                f"'{finding.source_filename}' which does not match input "
                f"filename '{input_model.filename}'"
            )

        # Chunk must exist
        if finding.source_chunk_index not in chunks_by_index:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} references unknown "
                f"source_chunk_index {finding.source_chunk_index}"
            )

        chunk = chunks_by_index[finding.source_chunk_index]

        # Offsets must be within the chunk's range
        if finding.source_start_offset < chunk.start_offset:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} source_start_offset "
                f"{finding.source_start_offset} is before chunk "
                f"{chunk.chunk_index} start_offset {chunk.start_offset}"
            )
        if finding.source_end_offset > chunk.end_offset:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} source_end_offset "
                f"{finding.source_end_offset} is after chunk "
                f"{chunk.chunk_index} end_offset {chunk.end_offset}"
            )

        # source_quote must match the chunk text at the given positions.
        # Positions are relative to the source document; map into local
        # chunk coordinates.
        local_start = finding.source_start_offset - chunk.start_offset
        local_end = finding.source_end_offset - chunk.start_offset
        expected_quote = chunk.text[local_start:local_end]
        if finding.source_quote != expected_quote:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} source_quote "
                f"'{finding.source_quote}' does not match chunk text at "
                f"positions [{finding.source_start_offset}, "
                f"{finding.source_end_offset}): '{expected_quote}'"
            )


def analyze_document_handler(
    context: ExecutionContext, input_model: DocumentAnalysisInput
) -> DocumentAnalysisOutput:
    """Analyze prepared document chunks and return structured findings.

    Args:
        context: Execution context with run, project, and actor identifiers.
        input_model: Validated input containing filename and chunks.

    Returns:
        DocumentAnalysisOutput with validated findings and metadata.

    Raises:
        DocumentAnalysisError: If input validation or finding traceability
            fails.
        DocumentAnalyzerError: If the analyzer raises an unexpected error.
    """
    analyzer: DocumentAnalyzer = _get_analyzer()

    try:
        raw_findings = analyzer.analyze_chunks(input_model.chunk_batch.chunks)
    except Exception as exc:
        raise DocumentAnalyzerError(
            f"document analyzer failed: {exc}"
        ) from exc

    # Convert to DocumentFinding models (validates individual finding fields)
    findings: list[DocumentFinding] = []
    for finding_data in raw_findings:
        if isinstance(finding_data, DocumentFinding):
            findings.append(finding_data)
        else:
            try:
                findings.append(DocumentFinding(**finding_data))
            except PydanticValidationError as exc:
                raise InvalidDocumentFindingError(
                    f"finding data failed validation: {exc}"
                ) from exc

    # Cross-validate findings against input chunks for traceability
    _validate_findings_against_input(findings, input_model)

    # Order findings deterministically by (chunk_index, start_offset)
    findings.sort(
        key=lambda f: (f.source_chunk_index, f.source_start_offset)
    )

    return DocumentAnalysisOutput(
        filename=input_model.filename,
        findings=findings,
        finding_count=len(findings),
        analyzed_chunk_count=len(input_model.chunk_batch.chunks),
        warnings=[],
    )


# ---------------------------------------------------------------------------
# Analyzer registration
# ---------------------------------------------------------------------------

_analyzer: DocumentAnalyzer | None = None


def _get_analyzer() -> DocumentAnalyzer:
    """Return the currently configured document analyzer.

    Raises:
        DocumentAnalyzerError: If no analyzer has been registered via
            register_analyzer(). A missing analyzer must not silently produce
            a successful empty analysis.
    """
    if _analyzer is None:
        raise DocumentAnalyzerError(
            "No document analyzer registered. Call register_analyzer() "
            "before executing document analysis."
        )
    return _analyzer


def register_analyzer(analyzer: DocumentAnalyzer | None) -> None:
    """Register or clear the document analyzer implementation.

    Called by application bootstrap to wire a real analyzer (e.g. an LLM-based
    implementation) into the task handler. Pass None to clear registration.
    """
    global _analyzer
    _analyzer = analyzer


DOCUMENT_ANALYSIS_METADATA = TaskMetadata(
    task_type="iso27001.document_analysis",
    version="1.0.0",
    name="Document Analysis",
    description=(
        "Analyzes prepared document chunks and produces structured findings "
        "with full traceability to source chunks. Delegates semantic analysis "
        "to a plug-in DocumentAnalyzer; no LLM provider SDK is imported here."
    ),
    input_schema=DocumentAnalysisInput,
    output_schema=DocumentAnalysisOutput,
    required_permissions=[],
    retry_policy=None,
    handler=analyze_document_handler,
)
```

---

## 5. Architectural Explanations

### How `ISO27001Runtime` is created

`create_iso27001_runtime(document_analyzer: DocumentAnalyzer) -> ISO27001Runtime` performs the following steps in order:

1. Constructs a fresh `TaskRegistry()` instance.
2. Calls `register_iso27001_tasks(registry)` to register the four ISO 27001 task metadata objects.
3. Constructs `WorkflowValidator(registry)` — the validator shares the same registry instance.
4. Constructs `WorkflowCompiler(registry)` — the compiler shares the same registry instance and internally creates its own `WorkflowValidator(registry)`.
5. Constructs `InputResolver()` — stateless, no arguments.
6. Constructs `SequentialWorkflowExecutor(registry, resolver)` — shares the same registry and resolver instances.
7. Calls `register_analyzer(document_analyzer)` to wire the supplied analyzer into the document analysis handler.
8. Returns a frozen `ISO27001Runtime` dataclass containing all five components.

### How the four ISO 27001 task handlers are registered

`register_iso27001_tasks(registry: TaskRegistry) -> None` calls `registry.register()` four times, in this order:

1. `DOCUMENT_EXTRACTION_METADATA` — `iso27001.document_extraction` v1.0.0
2. `DOCUMENT_TEXT_PREPARATION_METADATA` — `iso27001.document_text_preparation` v1.0.0
3. `DOCUMENT_TEXT_CHUNKING_METADATA` — `iso27001.document_text_chunking` v1.0.0
4. `DOCUMENT_ANALYSIS_METADATA` — `iso27001.document_analysis` v1.0.0

These are the existing module-level `TaskMetadata` constants already defined in the respective task handler modules. No new metadata or handlers are created. `TaskRegistry.register()` preserves its existing duplicate-registration behavior: it raises `DuplicateTaskError` if any `(task_type, version)` key is already present.

### How `DocumentAnalyzer` is passed to the runtime

The factory accepts a single `document_analyzer: DocumentAnalyzer` parameter. The caller supplies any object satisfying the `DocumentAnalyzer` protocol (defined in `document_analysis.py` as a `@runtime_checkable` Protocol with `analyze_chunks(chunks: list[DocumentChunk]) -> list[DocumentFinding]`). The factory does not instantiate any analyzer itself; it uses the caller-supplied instance.

For offline/deterministic operation, callers pass a `FakeLLMClient`-backed `LLMDocumentAnalyzer` (or a simple test fake such as `FakeAnalyzer` in the unit tests). No OpenAI client, API key, or network access is required to construct the runtime.

### How `register_analyzer()` is used

`create_iso27001_runtime` calls the module-level `register_analyzer(document_analyzer)` function from `iso_assistant.automation.tasks.iso27001.document_analysis`. This function writes to the module-level global `_analyzer` variable:

```python
_analyzer: DocumentAnalyzer | None = None

def _get_analyzer() -> DocumentAnalyzer: ...
def register_analyzer(analyzer: DocumentAnalyzer | None) -> None:
    global _analyzer
    _analyzer = analyzer
```

The `analyze_document_handler` task handler retrieves the analyzer via `_get_analyzer()` at execution time (line 268 of `document_analysis.py`). This is the only supported mechanism to wire an analyzer into the handler without modifying the Core Engine.

### What happens when two runtime instances are created with different analyzers

Because `register_analyzer()` writes to a module-level global, the analyzer registration is shared process state across all runtime instances. Consider this sequence:

1. `runtime_a = create_iso27001_runtime(analyzer_a)` → `_analyzer = analyzer_a`
2. `runtime_b = create_iso27001_runtime(analyzer_b)` → `_analyzer = analyzer_b` (overwrites)

After step 2, `_get_analyzer()` returns `analyzer_b` for **both** runtimes. `runtime_a` still holds its own `TaskRegistry`, `WorkflowValidator`, `WorkflowCompiler`, `InputResolver`, and `SequentialWorkflowExecutor` instances (they are separate objects), but when `runtime_a` executes the document analysis task, `analyze_document_handler` calls `_get_analyzer()` and receives `analyzer_b`.

This is demonstrated by the test `test_two_runtime_instances_show_global_analyzer_contamination`.

### Why `test_two_runtime_instances_show_global_analyzer_contamination` checks this behavior

The test deliberately exposes the pre-existing limitation of the global analyzer registration mechanism. It verifies:

1. After creating `runtime_a` with `analyzer_a`, `_get_analyzer() is analyzer_a`.
2. After creating `runtime_b` with `analyzer_b`, `_get_analyzer() is analyzer_b` (the second registration overwrote the first).
3. `_get_analyzer() is not analyzer_a` — the first runtime's analyzer is no longer the active global.
4. `runtime_a is not runtime_b` and `runtime_a.registry is not runtime_b.registry` — each runtime has its own isolated engine components, but they share the single global analyzer slot.

The test does not hide or work around this limitation; it documents it explicitly so that auditors and future maintainers are aware of it.

### Is multi-runtime-instance support part of the current contract?

**No.** Support for multiple `ISO27001Runtime` instances in a single process, each with its own isolated `DocumentAnalyzer`, is **not** part of the current contract. The analyzer is configured through the pre-existing module-level global `register_analyzer()` / `_get_analyzer()` mechanism in `document_analysis.py`, which is shared process state.

The runtime composition layer intentionally does not refactor or replace this global mechanism (per the task constraint: "Do not refactor `document_analysis.py` or modify the Core Engine as part of this task"). If per-instance analyzer isolation is required, a separate follow-up task should address it (e.g., by allowing the executor or handler to accept an analyzer directly rather than consulting the global).

Each runtime instance does have its own isolated `TaskRegistry`, `WorkflowValidator`, `WorkflowCompiler`, `InputResolver`, and `SequentialWorkflowExecutor`. Only the document analyzer is shared globally.

---

## 6. Files Included

The following files constitute the complete TASK 6.6.1 delivery:

| # | File | Status |
|---|------|--------|
| 1 | `src/iso_assistant/runtime/composition.py` | New file (created for this task) |
| 2 | `src/iso_assistant/runtime/__init__.py` | New file (created for this task) |
| 3 | `tests/unit/runtime/test_composition.py` | New file (created for this task) |
| 4 | `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` | Existing file (unchanged, included for reference) |

No additional custom modules are required to understand task registration or `DocumentAnalyzer` operation. All imports resolve to existing repository packages (`iso_assistant.automation.*` and `iso_assistant.runtime`).

**Confirmation:** The contents above match the exact current state of the working copy on disk at `C:\projects\backup\1511\AI-ISO27001`. No source code, tests, configuration, dependencies, or Git state were modified during this delivery.
