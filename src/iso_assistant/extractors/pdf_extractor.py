"""PDF document extraction implementation using pdfplumber and pypdf."""

import io
from typing import Any

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from iso_assistant.extractors.base import (
    AbstractBaseExtractor,
    DocumentExtractionError,
    ExtractedDocument,
    TextSegment,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)


def _build_page_segments(page_texts: list[tuple[int, str]]) -> tuple[str, list[TextSegment]]:
    """Join page texts into raw_text and build PAGE provenance segments."""

    blocks = [f"--- Page {page_idx} ---\n{text}" for page_idx, text in page_texts]
    joined = "\n\n".join(blocks)
    leading = len(joined) - len(joined.lstrip())
    full_text = joined.strip()

    segments: list[TextSegment] = []
    offset = -leading  # account for stripped leading characters
    for page_idx, text in page_texts:
        marker = f"--- Page {page_idx} ---\n"
        block_start = offset
        text_start = block_start + len(marker)
        segments.append(
            TextSegment(
                segment_index=len(segments),
                element_type="PAGE",
                raw_start=text_start,
                raw_end=text_start + len(text),
                text=text,
                page_number=page_idx,
            )
        )
        offset = block_start + len(marker) + len(text) + 2  # +2 for "\n\n"
    return full_text, segments


class PdfExtractor(AbstractBaseExtractor):
    """Extractor for Adobe Portable Document Format (.pdf) files."""

    def extract(self, content: bytes, filename: str) -> ExtractedDocument:
        """Extracts text, structural tables, and metadata from PDF binary content.

        Attempts high-fidelity extraction via pdfplumber, falling back to pypdf if needed.
        Handles empty or encrypted PDFs gracefully. OCR is intentionally not implemented.
        """
        if not content:
            raise DocumentExtractionError("PDF content is empty (0 bytes).")

        page_texts: list[tuple[int, str]] = []
        extracted_tables: list[list[list[str]]] = []
        metadata: dict[str, Any] = {}
        warnings: list[str] = []
        page_count = 0

        # Primary extraction using pdfplumber
        try:
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                page_count = len(pdf.pages)
                if pdf.metadata:
                    metadata = {
                        k: str(v)
                        for k, v in pdf.metadata.items()
                        if v is not None
                    }

                for page_idx, page in enumerate(pdf.pages, start=1):
                    page_text = page.extract_text() or ""
                    if page_text.strip():
                        page_texts.append((page_idx, page_text.strip()))

                    # Extract tabular structures if present
                    try:
                        tables = page.extract_tables()
                        for table in tables:
                            if table:
                                # Clean cells
                                cleaned_table = [
                                    [str(cell).strip() if cell is not None else "" for cell in row]
                                    for row in table
                                ]
                                extracted_tables.append(cleaned_table)
                    except (ValueError, AttributeError) as tbl_err:
                        logger.warning(
                            "PDF table extraction failed on page %d (error_type=%s).",
                            page_idx,
                            type(tbl_err).__name__,
                        )
                        warnings.append(f"Table extraction skipped on page {page_idx}.")

        except (OSError, ValueError, PdfminerException) as plumber_err:
            logger.warning(
                "Primary PDF extraction failed (error_type=%s); trying fallback.",
                type(plumber_err).__name__,
            )
            # Fallback extraction using pypdf
            try:
                reader = PdfReader(io.BytesIO(content))
                page_count = len(reader.pages)
                if reader.metadata:
                    metadata = {k: str(v) for k, v in reader.metadata.items() if v is not None}

                for page_idx, page in enumerate(reader.pages, start=1):
                    page_text = page.extract_text() or ""
                    if page_text.strip():
                        page_texts.append((page_idx, page_text.strip()))
            except (PdfReadError, ValueError, OSError) as pypdf_err:
                raise DocumentExtractionError(
                    f"Failed to parse PDF document '{filename}': {pypdf_err}"
                ) from pypdf_err

        full_text, segments = _build_page_segments(page_texts)
        status = "SUCCESS" if full_text else "EMPTY"
        if status == "EMPTY":
            warnings.append("Document processed successfully but contains no extractable text (scanned image or empty pages).")

        return ExtractedDocument(
            filename=filename,
            raw_text=full_text,
            file_type="PDF",
            page_count=page_count,
            tables=extracted_tables,
            metadata=metadata,
            warnings=warnings,
            extraction_status=status,
            segments=segments,
        )
