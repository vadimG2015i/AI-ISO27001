"""Adapter bridging the semantic analysis engine to the ``DocumentAnalyzer`` protocol.

The Automation Core's document-analysis task invokes a ``DocumentAnalyzer`` with
only the prepared chunk list. This adapter:

1. reads the current document filename from the per-execution context (published
   by the analysis task handler),
2. builds a :class:`SemanticAnalysisInput` from the chunks and the engine's
   profile,
3. runs the real :class:`SemanticAnalysisEngine` (which calls the LLM provider),
4. maps each traceable :class:`SemanticFinding` onto a ``DocumentFinding`` so the
   existing workflow contract stays unchanged.

The adapter contains no provider SDK, no network code, and no persistence.
"""

from __future__ import annotations

from iso_assistant.analysis.collector import get_current_collector, get_current_segments
from iso_assistant.analysis.context import get_current_document_id, get_current_filename
from iso_assistant.analysis.contracts import (
    FindingCategory,
    SemanticAnalysisInput,
)
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentFinding,
    FindingType,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)

_CATEGORY_TO_FINDING_TYPE: dict[FindingCategory, FindingType] = {
    FindingCategory.POTENTIAL_CONFORMITY: FindingType.CONTROL_DESCRIPTION,
    FindingCategory.POTENTIAL_GAP: FindingType.CONTROL_DESCRIPTION,
    FindingCategory.CONFIRMED_INFORMATION: FindingType.OTHER,
    FindingCategory.INSUFFICIENT_INFORMATION: FindingType.OTHER,
    FindingCategory.CONTRADICTION: FindingType.OTHER,
}


class SemanticDocumentAnalyzer:
    """``DocumentAnalyzer`` implementation backed by the semantic analysis engine.

    Implements the ``analyze_chunks`` Protocol method. The document filename is
    taken from the per-execution context when available, otherwise from the
    configured fallback filename.
    """

    def __init__(
        self,
        engine: SemanticAnalysisEngine,
        *,
        filename: str = "document",
    ) -> None:
        if engine is None:
            raise ValueError("engine must not be None")
        self._engine = engine
        self._filename = filename

    def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentFinding]:
        """Analyse ``chunks`` and return traceable ``DocumentFinding`` objects."""

        filename = get_current_filename() or self._filename
        profile = self._engine.profile
        input_model = SemanticAnalysisInput(
            document_id=get_current_document_id(),
            filename=filename,
            chunk_batch=DocumentChunkBatch(chunks=list(chunks)),
            document_context=None,
            profile_id=profile.profile_id,
            profile_version=profile.version,
        )

        result = self._engine.analyze(input_model)

        # Publish the full result (and source chunks) for Service-Layer
        # persistence when a collector is active for this execution.
        collector = get_current_collector()
        if collector is not None:
            collector.record(result, list(chunks), get_current_segments())

        findings: list[DocumentFinding] = []
        for semantic in result.findings:
            ref = semantic.source_refs[0]
            findings.append(
                DocumentFinding(
                    finding_id=semantic.finding_id,
                    finding_type=_CATEGORY_TO_FINDING_TYPE[semantic.category],
                    statement=semantic.statement,
                    source_filename=filename,
                    source_chunk_index=ref.chunk_index,
                    source_start_offset=ref.start_offset,
                    source_end_offset=ref.end_offset,
                    source_quote=ref.quote,
                    confidence=semantic.confidence,
                )
            )
        return findings


__all__ = ["SemanticDocumentAnalyzer"]