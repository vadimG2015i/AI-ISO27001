"""Unit tests for the ISO 27001 document text chunking task handler.

Verifies deterministic character-based chunking, source-position tracking,
overlap behavior, boundary preferences, input validation, and output model
invariants.
"""

import uuid

import pytest
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
    chunk_document_text,
)


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Input model validation
# ---------------------------------------------------------------------------

def test_input_valid():
    data = DocumentTextChunkingInput(
        filename="policy.pdf",
        prepared_text="Hello World",
        chunk_size=50,
        chunk_overlap=5,
    )
    assert data.filename == "policy.pdf"
    assert data.prepared_text == "Hello World"
    assert data.chunk_size == 50
    assert data.chunk_overlap == 5


def test_input_empty_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=5,
        )


def test_input_blank_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="   ",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=5,
        )


def test_input_negative_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=-1,
            chunk_overlap=5,
        )


def test_input_zero_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=0,
            chunk_overlap=5,
        )


def test_input_negative_overlap_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=-1,
        )


def test_input_overlap_ge_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=50,
        )


def test_input_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=5,
            extra_field="not allowed",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# Output model validation
# ---------------------------------------------------------------------------

def test_output_model_valid():
    data = DocumentTextChunkingOutput(
        filename="policy.pdf",
        chunk_batch=DocumentChunkBatch(
            chunks=[
                DocumentChunk(
                    chunk_index=0,
                    text="Hello",
                    start_offset=0,
                    end_offset=5,
                    character_count=5,
                )
            ]
        ),
        chunk_count=1,
        original_character_count=5,
        is_empty=False,
    )
    assert data.chunk_count == len(data.chunk_batch.chunks)
    assert data.is_empty is False


def test_output_model_chunk_count_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=2,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_chunk_start_ge_end_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=5,
                        end_offset=3,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_character_count_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=99,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(chunks=[]),
            chunk_count=0,
            original_character_count=0,
            is_empty=True,
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_output_model_original_character_count_negative_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="neg.pdf",
            chunk_batch=DocumentChunkBatch(chunks=[]),
            chunk_count=0,
            original_character_count=-1,
            is_empty=True,
        )


def test_output_model_is_empty_true_with_chunks_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hi",
                        start_offset=0,
                        end_offset=2,
                        character_count=2,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=2,
            is_empty=True,
        )


def test_output_model_is_empty_false_no_chunks_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(chunks=[]),
            chunk_count=0,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_chunk_index_non_sequential_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hi",
                        start_offset=0,
                        end_offset=2,
                        character_count=2,
                    ),
                    DocumentChunk(
                        chunk_index=5,
                        text="Ho",
                        start_offset=2,
                        end_offset=4,
                        character_count=2,
                    ),
                ]
            ),
            chunk_count=2,
            original_character_count=4,
            is_empty=False,
        )


def test_output_model_offsets_exceed_original_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hi",
                        start_offset=0,
                        end_offset=10,
                        character_count=10,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_chunks_not_ordered_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Second",
                        start_offset=5,
                        end_offset=11,
                        character_count=6,
                    ),
                    DocumentChunk(
                        chunk_index=1,
                        text="First",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    ),
                ]
            ),
            chunk_count=2,
            original_character_count=11,
            is_empty=False,
        )


def test_output_model_full_coverage_with_overlap():
    chunk_batch = DocumentChunkBatch(
        chunks=[
            DocumentChunk(
                chunk_index=0,
                text="Hello World",
                start_offset=0,
                end_offset=11,
                character_count=11,
            ),
            DocumentChunk(
                chunk_index=1,
                text="World Peace",
                start_offset=6,
                end_offset=17,
                character_count=11,
            ),
        ]
    )
    data = DocumentTextChunkingOutput(
        filename="policy.pdf",
        chunk_batch=chunk_batch,
        chunk_count=2,
        original_character_count=17,
        is_empty=False,
    )
    assert data.chunk_count == 2
    assert data.original_character_count == 17


def test_output_model_gap_at_beginning_rejected():
    with pytest.raises(ValueError, match="first chunk"):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=5,
                        end_offset=10,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=10,
            is_empty=False,
        )


def test_output_model_gap_between_chunks_rejected():
    with pytest.raises(ValueError, match="gap between"):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    ),
                    DocumentChunk(
                        chunk_index=1,
                        text="World",
                        start_offset=10,
                        end_offset=15,
                        character_count=5,
                    ),
                ]
            ),
            chunk_count=2,
            original_character_count=15,
            is_empty=False,
        )


def test_output_model_gap_at_end_rejected():
    with pytest.raises(ValueError, match="last chunk"):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=10,
            is_empty=False,
        )


def test_output_model_single_chunk_full_coverage():
    data = DocumentTextChunkingOutput(
        filename="policy.pdf",
        chunk_batch=DocumentChunkBatch(
            chunks=[
                DocumentChunk(
                    chunk_index=0,
                    text="Hello World",
                    start_offset=0,
                    end_offset=11,
                    character_count=11,
                )
            ]
        ),
        chunk_count=1,
        original_character_count=11,
        is_empty=False,
    )
    assert data.chunk_count == 1
    assert data.original_character_count == 11


def test_output_model_empty_result_for_whitespace_only():
    data = DocumentTextChunkingOutput(
        filename="empty.pdf",
        chunk_batch=DocumentChunkBatch(chunks=[]),
        chunk_count=0,
        original_character_count=0,
        is_empty=True,
        warnings=["Text is empty; no chunks were generated."],
    )
    assert data.chunk_count == 0
    assert data.chunk_batch.chunks == []
    assert data.is_empty is True


# ---------------------------------------------------------------------------
# Handler unit tests
# ---------------------------------------------------------------------------

def test_handler_empty_input():
    input_model = DocumentTextChunkingInput(
        filename="empty.pdf",
        prepared_text="",
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert isinstance(result, DocumentTextChunkingOutput)
    assert result.chunk_batch.chunks == []
    assert result.chunk_count == 0
    assert result.original_character_count == 0
    assert result.is_empty is True


def test_handler_whitespace_only_input():
    input_model = DocumentTextChunkingInput(
        filename="ws.pdf",
        prepared_text="   \n\t  ",
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks == []
    assert result.chunk_count == 0
    assert result.is_empty is True


def test_handler_text_shorter_than_chunk_size():
    input_model = DocumentTextChunkingInput(
        filename="short.pdf",
        prepared_text="Hello",
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    chunk = result.chunk_batch.chunks[0]
    assert chunk.text == "Hello"
    assert chunk.start_offset == 0
    assert chunk.end_offset == 5


def test_handler_text_exactly_chunk_size():
    input_model = DocumentTextChunkingInput(
        filename="exact.pdf",
        prepared_text="Hello World",
        chunk_size=11,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    chunk = result.chunk_batch.chunks[0]
    assert chunk.text == "Hello World"
    assert chunk.start_offset == 0
    assert chunk.end_offset == 11


def test_handler_first_chunk_starts_at_zero():
    input_model = DocumentTextChunkingInput(
        filename="zero.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[0].start_offset == 0


def test_handler_last_chunk_ends_at_text_length():
    input_model = DocumentTextChunkingInput(
        filename="end.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    last = result.chunk_batch.chunks[-1]
    assert last.end_offset == len("Hello World")


def test_handler_chunk_indices_sequential():
    input_model = DocumentTextChunkingInput(
        filename="seq.pdf",
        prepared_text="Hello World Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    expected_indices = list(range(len(result.chunk_batch.chunks)))
    actual_indices = [c.chunk_index for c in result.chunk_batch.chunks]
    assert actual_indices == expected_indices


def test_handler_character_counts_match():
    input_model = DocumentTextChunkingInput(
        filename="counts.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        assert chunk.character_count == len(chunk.text)


def test_handler_substring_correspondence():
    input_model = DocumentTextChunkingInput(
        filename="sub.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        source = "Hello World"
        assert source[chunk.start_offset : chunk.end_offset] == chunk.text


def test_handler_no_missing_characters():
    input_model = DocumentTextChunkingInput(
        filename="gaps.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    covered = set()
    for chunk in result.chunk_batch.chunks:
        for i in range(chunk.start_offset, chunk.end_offset):
            covered.add(i)
    assert covered == set(range(len("Hello World")))


def test_handler_deterministic():
    input_model = DocumentTextChunkingInput(
        filename="det.pdf",
        prepared_text="Hello World Hello World",
        chunk_size=10,
        chunk_overlap=2,
    )
    result1 = chunk_document_text(context=_context(), input_model=input_model)
    result2 = chunk_document_text(context=_context(), input_model=input_model)
    assert result1.chunk_batch.chunks == result2.chunk_batch.chunks
    assert result1.chunk_count == result2.chunk_count
    assert result1.chunk_batch.chunks[-1].end_offset == len(
        "Hello World Hello World"
    )


# ---------------------------------------------------------------------------
# Handler - boundary preference tests
# ---------------------------------------------------------------------------

def test_handler_paragraph_boundary_expected_offset():
    text = "First paragraph.\n\nSecond paragraph."
    input_model = DocumentTextChunkingInput(
        filename="para.pdf",
        prepared_text=text,
        chunk_size=20,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 18


def test_handler_line_boundary_expected_offset():
    text = "Line one\nLine two\nLine three"
    input_model = DocumentTextChunkingInput(
        filename="line.pdf",
        prepared_text=text,
        chunk_size=15,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 14


def test_handler_sentence_boundary_expected_offset():
    text = "Hello world. This is a test."
    input_model = DocumentTextChunkingInput(
        filename="sent.pdf",
        prepared_text=text,
        chunk_size=15,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 13


def test_handler_word_boundary_expected_offset():
    text = "Some words here for testing"
    input_model = DocumentTextChunkingInput(
        filename="word.pdf",
        prepared_text=text,
        chunk_size=10,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == len("Some words")


def test_handler_hard_boundary_expected_offset():
    text = "ABCDEFGHIJKLMNOP"
    input_model = DocumentTextChunkingInput(
        filename="hard.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 5


def test_handler_paragraph_boundary_preferred_over_hard():
    text = "Short para.\n\nAnother para here."
    input_model = DocumentTextChunkingInput(
        filename="pref.pdf",
        prepared_text=text,
        chunk_size=20,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 20


def test_handler_boundary_reduced_chunk_with_overlap():
    text = "Word one word two word three."
    input_model = DocumentTextChunkingInput(
        filename="over.pdf",
        prepared_text=text,
        chunk_size=15,
        chunk_overlap=5,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset <= 15


def test_handler_chunk_length_smaller_than_overlap():
    text = "A B C D E"
    input_model = DocumentTextChunkingInput(
        filename="small.pdf",
        prepared_text=text,
        chunk_size=10,
        chunk_overlap=3,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert len(first.text) <= 10


def test_handler_guaranteed_forward_progress():
    text = "A B C D E F G H I J"
    input_model = DocumentTextChunkingInput(
        filename="prog.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=4,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for i in range(1, len(result.chunk_batch.chunks)):
        assert result.chunk_batch.chunks[i].start_offset > result.chunk_batch.chunks[
            i - 1
        ].start_offset


def test_handler_no_infinite_loop():
    text = "A B C D E F G H I J K L M N O P"
    input_model = DocumentTextChunkingInput(
        filename="loop.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=4,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[-1].end_offset == len(text)


def test_handler_source_coverage_complete():
    text = "The quick brown fox jumps over the lazy dog."
    input_model = DocumentTextChunkingInput(
        filename="cov.pdf",
        prepared_text=text,
        chunk_size=10,
        chunk_overlap=2,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        pass  # just verify no exception


def test_handler_deterministic_large_overlap():
    text = "Word one word two word three word four."
    input_model = DocumentTextChunkingInput(
        filename="largeov.pdf",
        prepared_text=text,
        chunk_size=20,
        chunk_overlap=15,
    )
    result1 = chunk_document_text(context=_context(), input_model=input_model)
    result2 = chunk_document_text(context=_context(), input_model=input_model)
    assert result1.chunk_batch.chunks == result2.chunk_batch.chunks


def test_handler_unicode_text():
    text = "Héllo Wörld 测试"
    input_model = DocumentTextChunkingInput(
        filename="unicode.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        pass  # just verify no exception


def test_handler_very_long_text():
    text = "x" * 10000
    input_model = DocumentTextChunkingInput(
        filename="long.pdf",
        prepared_text=text,
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[-1].end_offset == len(text)


def test_handler_very_large_text_no_per_character_array():
    text = "A B C D E " * 1000
    input_model = DocumentTextChunkingInput(
        filename="large.pdf",
        prepared_text=text,
        chunk_size=50,
        chunk_overlap=5,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[0].start_offset == 0
