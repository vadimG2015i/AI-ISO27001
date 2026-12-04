"""Unit tests for the ISO 27001 document text preparation task handler.

Verifies deterministic text normalization: line endings, trailing whitespace,
empty-line collapsing, document trimming, counters, and edge cases.
"""

import pytest
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationInput,
    DocumentTextPreparationOutput,
    prepare_document_text,
)


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=__import__("uuid").uuid4(),
        task_run_id=__import__("uuid").uuid4(),
        project_id=__import__("uuid").uuid4(),
        actor_user_id=__import__("uuid").uuid4(),
    )


# ---------------------------------------------------------------------------
# Input model tests
# ---------------------------------------------------------------------------

def test_input_model_valid():
    data = DocumentTextPreparationInput(filename="policy.pdf", raw_text="Hello World")
    assert data.filename == "policy.pdf"
    assert data.raw_text == "Hello World"


def test_input_model_missing_filename():
    with pytest.raises(PydanticValidationError):
        DocumentTextPreparationInput(raw_text="Hello World")  # type: ignore[call-arg]


def test_input_model_missing_raw_text():
    with pytest.raises(PydanticValidationError):
        DocumentTextPreparationInput(filename="policy.pdf")  # type: ignore[call-arg]


def test_input_model_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello World",
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_input_model_wrong_type_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextPreparationInput(
            filename=123,  # type: ignore[call-arg]
            raw_text="Hello World",
        )


# ---------------------------------------------------------------------------
# Output model tests
# ---------------------------------------------------------------------------

def test_output_model_valid():
    data = DocumentTextPreparationOutput(
        filename="policy.pdf",
        prepared_text="Hello World",
        original_character_count=11,
        prepared_character_count=11,
        word_count=2,
        is_empty=False,
        warnings=[],
    )
    assert data.filename == "policy.pdf"
    assert data.prepared_text == "Hello World"
    assert data.original_character_count == 11
    assert data.prepared_character_count == 11
    assert data.word_count == 2
    assert data.is_empty is False
    assert data.warnings == []


def test_output_model_defaults():
    data = DocumentTextPreparationOutput(
        filename="policy.pdf",
        prepared_text="text",
        original_character_count=4,
        prepared_character_count=4,
        word_count=1,
        is_empty=False,
    )
    assert data.warnings == []


# ---------------------------------------------------------------------------
# TaskMetadata tests
# ---------------------------------------------------------------------------

def test_task_metadata_fields():
    meta = DOCUMENT_TEXT_PREPARATION_METADATA
    assert meta.task_type == "iso27001.document_text_preparation"
    assert meta.version == "1.0.0"
    assert meta.name == "Document Text Preparation"
    assert meta.input_schema is DocumentTextPreparationInput
    assert meta.output_schema is DocumentTextPreparationOutput
    assert meta.required_permissions == []
    assert meta.retry_policy is None
    assert callable(meta.handler)


# ---------------------------------------------------------------------------
# Handler tests - normalization
# ---------------------------------------------------------------------------

def test_handler_crlf_normalized():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Line1\r\nLine2\r\nLine3",
        ),
    )
    assert result.prepared_text == "Line1\nLine2\nLine3"
    assert "\r" not in result.prepared_text


def test_handler_cr_normalized():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Line1\rLine2\rLine3",
        ),
    )
    assert result.prepared_text == "Line1\nLine2\nLine3"
    assert "\r" not in result.prepared_text


def test_handler_trailing_spaces_removed_per_line():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello   \t\nWorld  \n",
        ),
    )
    assert result.prepared_text == "Hello\nWorld"


def test_handler_trailing_tabs_removed_per_line():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello\t\t\nWorld\t\n",
        ),
    )
    assert result.prepared_text == "Hello\nWorld"


def test_handler_empty_lines_collapsed():
    # 4 consecutive empty lines between content lines -> 2 empty lines
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello\n\n\n\nWorld",
        ),
    )
    assert result.prepared_text == "Hello\n\n\nWorld"


def test_handler_empty_lines_collapsed_exactly_three():
    # 3 consecutive empty lines -> 2 empty lines
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello\n\n\nWorld",
        ),
    )
    assert result.prepared_text == "Hello\n\n\nWorld"


def test_handler_empty_lines_preserved_when_two():
    # 2 consecutive empty lines stay as 2
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello\n\nWorld",
        ),
    )
    assert result.prepared_text == "Hello\n\nWorld"


def test_handler_leading_trailing_whitespace_removed():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="  \n  Hello World  \n  ",
        ),
    )
    assert result.prepared_text == "Hello World"


def test_handler_case_preserved():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="ACCESS CONTROL Policy\nUPPER and lower",
        ),
    )
    assert result.prepared_text == "ACCESS CONTROL Policy\nUPPER and lower"


def test_handler_punctuation_preserved():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Section A.1: Access control; (items) - yes/no.",
        ),
    )
    assert result.prepared_text == "Section A.1: Access control; (items) - yes/no."


def test_handler_content_lines_preserved():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Line one\nLine two\nLine three",
        ),
    )
    assert result.prepared_text == "Line one\nLine two\nLine three"


def test_handler_counters_correct():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello World\nFoo Bar Baz",
        ),
    )
    assert result.original_character_count == len("Hello World\nFoo Bar Baz")
    assert result.prepared_character_count == len("Hello World\nFoo Bar Baz")
    assert result.word_count == 5


def test_handler_empty_source_text():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="empty.pdf",
            raw_text="",
        ),
    )
    assert result.prepared_text == ""
    assert result.is_empty is True
    assert result.prepared_character_count == 0
    assert result.word_count == 0
    assert len(result.warnings) >= 1
    assert "empty" in result.warnings[0].lower()


def test_handler_text_becomes_empty_after_normalization():
    # Only whitespace and newlines -> becomes empty
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="blank.pdf",
            raw_text="   \n   \n   ",
        ),
    )
    assert result.prepared_text == ""
    assert result.is_empty is True
    assert result.prepared_character_count == 0
    assert result.word_count == 0
    assert len(result.warnings) >= 1
    assert "empty" in result.warnings[0].lower()


def test_handler_only_newlines_collapsed_and_stripped():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="newlines.pdf",
            raw_text="\n\n\n\n\n",
        ),
    )
    assert result.prepared_text == ""
    assert result.is_empty is True


# ---------------------------------------------------------------------------
# Handler tests - output schema
# ---------------------------------------------------------------------------

def test_handler_output_matches_declared_schema():
    result = prepare_document_text(
        context=_context(),
        input_model=DocumentTextPreparationInput(
            filename="policy.pdf",
            raw_text="Hello World",
        ),
    )
    meta = DOCUMENT_TEXT_PREPARATION_METADATA
    assert isinstance(result, meta.output_schema)
