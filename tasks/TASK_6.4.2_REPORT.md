# TASK 6.4.2 Report — Document Extraction → Text Preparation (Two-Node Workflow)

Status: Complete. First full two-node ISO 27001 workflow chain implemented and verified.

---

## 1. Overview

Implemented the first two-node ISO 27001 workflow chain:

```
Document Extraction (iso27001.document_extraction)
    → raw_text (NodeOutputReference)
Document Text Preparation (iso27001.document_text_preparation)
```

The chain validates `DAG`, `NodeOutputReference`, `InputResolver`, `TaskRegistry`, and `SequentialExecutor` working together. No kernel architecture was modified.

---

## 2. Changed Files

| File | Change |
|------|--------|
| `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` | **New**: `DocumentTextPreparationInput`, `DocumentTextPreparationOutput`, `prepare_document_text`, `DOCUMENT_TEXT_PREPARATION_METADATA` |
| `src/iso_assistant/automation/tasks/iso27001/__init__.py` | Updated exports to include new task types and handler |
| `tests/unit/automation/tasks/test_document_text_preparation_handler.py` | **New**: 24 unit tests for the text preparation handler |
| `tests/integration/automation/tasks/test_document_text_preparation_workflow.py` | **New**: 8 integration tests for the two-node workflow |

No changes to `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, or `input_resolver.py`. No new registration mechanism, singleton, DB, queue, or async execution added.

---

## 3. Full Source Code — New Production Files

### `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` (133 lines)

```python
"""Document text preparation task handler.

Deterministically normalizes raw extracted document text:

1. Line endings normalized to ``\\n``.
2. Trailing spaces and tabs removed from each line.
3. Sequences of three or more consecutive empty lines collapsed to two.
4. Leading/trailing whitespace removed from the whole document.
5. Case, punctuation, and content are never altered.
6. Content-bearing lines are never removed.

No LLM, NLP library, external API, or semantic heuristic is used.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata


class DocumentTextPreparationInput(BaseModel):
    """Input for document text preparation."""

    filename: str = Field(
        ..., min_length=1, description="Original document filename"
    )
    raw_text: str = Field(..., description="Raw extracted text content")

    model_config = {"extra": "forbid"}


class DocumentTextPreparationOutput(BaseModel):
    """Output from document text preparation."""

    filename: str = Field(description="Original document filename")
    prepared_text: str = Field(description="Normalized text content")
    original_character_count: int = Field(
        description="Character count before normalization"
    )
    prepared_character_count: int = Field(
        description="Character count after normalization"
    )
    word_count: int = Field(description="Word count of prepared text")
    is_empty: bool = Field(description="True if prepared text is empty after normalization")
    warnings: list[str] = Field(
        default_factory=list, description="Preparation warnings"
    )

    model_config = {"extra": "forbid"}


def _normalize_text(raw_text: str) -> tuple[str, list[str]]:
    """Deterministically normalize raw text.

    Returns ``(prepared_text, warnings)``.
    """
    warnings: list[str] = []

    # 1. Normalize line endings to \n
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    # 2. Remove trailing spaces and tabs from each line
    lines = [line.rstrip(" \t") for line in text.split("\n")]

    # 3. Collapse 3+ consecutive empty lines to 2 empty lines
    result_lines: list[str] = []
    empty_count = 0
    for line in lines:
        if line == "":
            empty_count += 1
            if empty_count <= 2:
                result_lines.append(line)
        else:
            empty_count = 0
            result_lines.append(line)

    text = "\n".join(result_lines)

    # 4. Remove leading/trailing whitespace of the whole document
    text = text.strip()

    return text, warnings


def prepare_document_text(
    context: ExecutionContext, input_model: DocumentTextPreparationInput
) -> DocumentTextPreparationOutput:
    """Prepare and normalize extracted document text.

    Args:
        context: Execution context with run, project, and actor identifiers.
        input_model: Validated input containing filename and raw_text.

    Returns:
        DocumentTextPreparationOutput with normalized text and metadata.
    """
    prepared_text, warnings = _normalize_text(input_model.raw_text)

    original_character_count = len(input_model.raw_text)
    prepared_character_count = len(prepared_text)
    word_count = len(prepared_text.split())
    is_empty = prepared_text == ""

    if is_empty:
        warnings.append("Text is empty after normalization.")

    return DocumentTextPreparationOutput(
        filename=input_model.filename,
        prepared_text=prepared_text,
        original_character_count=original_character_count,
        prepared_character_count=prepared_character_count,
        word_count=word_count,
        is_empty=is_empty,
        warnings=warnings,
    )


DOCUMENT_TEXT_PREPARATION_METADATA = TaskMetadata(
    task_type="iso27001.document_text_preparation",
    version="1.0.0",
    name="Document Text Preparation",
    description=(
        "Normalizes raw extracted document text deterministically: line "
        "endings, trailing whitespace, empty-line collapsing, and document "
        "trimming. No semantic or AI processing is performed."
    ),
    input_schema=DocumentTextPreparationInput,
    output_schema=DocumentTextPreparationOutput,
    required_permissions=[],
    retry_policy=None,
    handler=prepare_document_text,
)
```

### `src/iso_assistant/automation/tasks/iso27001/__init__.py` (updated)

```python
"""ISO 27001 domain task handlers."""

from .document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
from .document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationInput,
    DocumentTextPreparationOutput,
    prepare_document_text,
)

__all__ = [
    "DOCUMENT_EXTRACTION_METADATA",
    "DOCUMENT_TEXT_PREPARATION_METADATA",
    "DocumentExtractionInput",
    "DocumentExtractionOutput",
    "DocumentTextPreparationInput",
    "DocumentTextPreparationOutput",
    "extract_document_handler",
    "prepare_document_text",
]
```

---

## 4. Full Source Code — New Test Files

### `tests/unit/automation/tasks/test_document_text_preparation_handler.py` (24 tests)

| # | Test | Verifies |
|---|------|----------|
| 1 | `test_input_model_valid` | Input model accepts valid filename + raw_text |
| 2 | `test_input_model_missing_filename` | Missing filename raises PydanticValidationError |
| 3 | `test_input_model_missing_raw_text` | Missing raw_text raises PydanticValidationError |
| 4 | `test_input_model_extra_field_rejected` | Extra fields rejected (extra="forbid") |
| 5 | `test_input_model_wrong_type_rejected` | Wrong type (int for filename) rejected by Pydantic |
| 6 | `test_output_model_valid` | Output model accepts all fields |
| 7 | `test_output_model_defaults` | warnings defaults to empty list |
| 8 | `test_task_metadata_fields` | TaskMetadata: type, version, name, schemas, permissions, retry_policy, handler |
| 9 | `test_handler_crlf_normalized` | `\r\n` → `\n` |
| 10 | `test_handler_cr_normalized` | `\r` → `\n` |
| 11 | `test_handler_trailing_spaces_removed_per_line` | Trailing spaces/tabs stripped per line |
| 12 | `test_handler_trailing_tabs_removed_per_line` | Trailing tabs stripped per line |
| 13 | `test_handler_empty_lines_collapsed` | 4+ consecutive empty lines → 2 |
| 14 | `test_handler_empty_lines_collapsed_exactly_three` | 3 consecutive empty lines → 2 |
| 15 | `test_handler_empty_lines_preserved_when_two` | 2 empty lines preserved |
| 16 | `test_handler_leading_trailing_whitespace_removed` | Document-level leading/trailing whitespace stripped |
| 17 | `test_handler_case_preserved` | Case unchanged |
| 18 | `test_handler_punctuation_preserved` | Punctuation unchanged |
| 19 | `test_handler_content_lines_preserved` | Content-bearing lines never removed |
| 20 | `test_handler_counters_correct` | original/prepared character counts and word_count correct |
| 21 | `test_handler_empty_source_text` | Empty input → is_empty=True, warning added |
| 22 | `test_handler_text_becomes_empty_after_normalization` | Whitespace-only input → is_empty=True |
| 23 | `test_handler_only_newlines_collapsed_and_stripped` | Newline-only input → empty |
| 24 | `test_handler_output_matches_declared_schema` | Output is instance of declared output_schema |

---

### `tests/integration/automation/tasks/test_document_text_preparation_workflow.py` (8 tests)

| # | Test | Verifies |
|---|------|----------|
| 1 | `test_two_node_workflow_succeeds` | Full two-node execution; both nodes SUCCEEDED; both outputs in `node_outputs` |
| 2 | `test_two_node_workflow_raw_text_via_node_output_reference` | `raw_text` comes from `NodeOutputReference` on `node_1.raw_text`, not a literal |
| 3 | `test_two_node_workflow_docx` | Two-node workflow works with DOCX input |
| 4 | `test_first_node_failure_marks_workflow_failed` | Corrupted PDF → node 1 FAILED → workflow FAILED; node 2 not executed |
| 5 | `test_second_node_failure_marks_workflow_failed_first_succeeded` | Failing node 2 handler → workflow FAILED; node 1 stays SUCCEEDED |
| 6 | `test_compiler_rejects_unknown_output_field` | Compiler rejects reference to non-existent output field |
| 7 | `test_compiler_rejects_non_ancestor_reference` | Compiler rejects reference to non-ancestor/unknown node |
| 8 | `test_unknown_task_type_rejected` | `UnknownTaskError` for unregistered type |

The `WorkflowDefinition` uses:
- **Node 1** (`extract`): `iso27001.document_extraction`, `filename` via `LiteralInput`, `content_b64` via `LiteralInput`
- **Node 2** (`prepare`): `iso27001.document_text_preparation`, `filename` via `LiteralInput`, `raw_text` via `NodeOutputReference(node_id="extract", output_field="raw_text")`
- **Edge**: `extract → prepare`

---

## 5. Normalization Logic — `_normalize_text`

| Step | Operation | Implementation |
|------|-----------|----------------|
| 1 | Line endings to `\n` | `raw_text.replace("\r\n", "\n").replace("\r", "\n")` |
| 2 | Trailing spaces/tabs per line | `line.rstrip(" \t")` for each line |
| 3 | 3+ empty lines → 2 | Counter tracks consecutive empty lines; only ≤2 are kept |
| 4 | Document-level trim | `text.strip()` on the whole result |
| 5–6 | Case/punctuation/content unchanged | No operations alter case, punctuation, or remove content lines |

Counters: `original_character_count = len(raw_text)`, `prepared_character_count = len(prepared_text)`, `word_count = len(prepared_text.split())`.

Empty handling: `is_empty = prepared_text == ""`; warning `"Text is empty after normalization."` added when true.

---

## 6. Test Results

### Unit tests — `tests/unit/automation/tasks/test_document_text_preparation_handler.py`

**24 passed.**

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_text_preparation_handler.py -q`

### All automation unit tests — `tests/unit/automation/`

**313 passed** (was 289 before TASK 6.4.2; +24 new unit tests). Zero regressions.

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/ -q`

### Integration tests — `tests/integration/automation/tasks/test_document_text_preparation_workflow.py`

**8 passed.**

Command: `.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_text_preparation_workflow.py -v`

### Combined document extraction + preparation integration tests

**16 passed** (8 extraction + 8 preparation).

### Ruff

**All checks passed.**

Command: `.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py src/iso_assistant/automation/tasks/iso27001/__init__.py tests/unit/automation/tasks/test_document_text_preparation_handler.py tests/integration/automation/tasks/test_document_text_preparation_workflow.py`

### Mypy

**0 errors in new files.**

Pre-existing errors (unrelated to TASK 6.4.2):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/automation/registry/task_registry.py` (2 × `name-defined`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

Total: 8 pre-existing errors in unrelated files.

Command: `.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py src/iso_assistant/automation/tasks/iso27001/__init__.py`

---

## 7. Architectural Constraints — Verified

| Constraint | Status |
|------------|--------|
| `contracts.py` unchanged | Confirmed |
| `task_registry.py` unchanged | Confirmed |
| `workflow/models.py` unchanged | Confirmed |
| `compiler.py` unchanged | Confirmed |
| `sequential_executor.py` unchanged | Confirmed |
| `state.py` unchanged | Confirmed |
| `input_resolver.py` unchanged | Confirmed |
| No new registration mechanism | Confirmed — handlers registered ad-hoc in tests via `TaskRegistry()` |
| No global singleton `TaskRegistry` | Confirmed |
| No DB, queues, Redis, Celery, Temporal, LangGraph | Confirmed |
| No async or parallel execution | Confirmed — sequential executor only |
| No LLM, NLP, external API | Confirmed — deterministic text normalization only |

---

## 8. Acceptance Criteria Checklist

| Criterion | Status |
|-----------|--------|
| Two-node workflow: Document Extraction → Document Text Preparation | Done |
| Node 1 uses existing `DocumentExtractionInput`/`Output`/`handler` | Done |
| Node 2 is a separate handler with new input/output models | Done |
| `raw_text` flows via `NodeOutputReference` from node 1 to node 2 | Done |
| Both models use `extra="forbid"` | Done |
| `DOCUMENT_TEXT_PREPARATION_METADATA` with correct task type, version, schemas, handler | Done |
| Deterministic normalization: CRLF/CR, trailing spaces, empty-line collapse, trim | Done |
| Case/punctuation/content preserved | Done |
| Counters correct | Done |
| Empty text → `is_empty=True` + warning | Done |
| Unit tests: 24 tests, all pass | Done |
| Integration tests: 8 tests, all pass | Done |
| Two-node workflow succeeds via real registry/compiler/executor | Done |
| Node 1 failure → workflow FAILED, node 2 not executed | Done |
| Node 2 failure → workflow FAILED, node 1 SUCCEEDED | Done |
| Compiler rejects unknown output field reference | Done |
| Compiler rejects non-ancestor reference | Done |
| No kernel architecture changes | Done |
| No regressions | Done — 329 total tests pass |
| Ruff clean | Confirmed |
| Mypy clean for new code | Confirmed |