"""Microsoft Word (.docx) document extraction implementation using python-docx."""

import io
from typing import Any

import docx
from docx.opc.exceptions import PackageNotFoundError

from iso_assistant.extractors.base import (
    AbstractBaseExtractor,
    DocumentExtractionError,
    ExtractedDocument,
    TextSegment,
)


class DocxExtractor(AbstractBaseExtractor):
    """Extractor for Microsoft Word (.docx) OpenXML documents."""

    def extract(self, content: bytes, filename: str) -> ExtractedDocument:
        """Extracts text, headings, and tables from Word OpenXML binary content.

        Preserves reading order across headings, body paragraphs, bullet lists, and tables.
        """
        if not content:
            raise DocumentExtractionError("DOCX content is empty (0 bytes).")

        try:
            doc = docx.Document(io.BytesIO(content))
        except (PackageNotFoundError, Exception) as docx_err:
            raise DocumentExtractionError(
                f"Failed to open Word document '{filename}': {docx_err}"
            ) from docx_err

        blocks: list[str] = []
        segments: list[TextSegment] = []
        extracted_tables: list[list[list[str]]] = []
        warnings: list[str] = []
        offset = 0

        def _add_block(text: str, **spec) -> None:
            nonlocal offset
            start = offset
            blocks.append(text)
            segments.append(
                TextSegment(
                    segment_index=len(segments),
                    raw_start=start,
                    raw_end=start + len(text),
                    text=text,
                    **spec,
                )
            )
            offset = start + len(text) + 2  # account for the "\n\n" join

        # 1. Extract metadata from core properties
        metadata: dict[str, Any] = {}
        try:
            core_props = doc.core_properties
            for prop in ("author", "title", "subject", "comments", "created", "modified"):
                val = getattr(core_props, prop, None)
                if val is not None:
                    metadata[prop] = str(val)
        except (AttributeError, ValueError):
            metadata = {}

        # 2. Extract paragraphs and preserve heading context
        for para_idx, para in enumerate(doc.paragraphs):
            text = para.text.strip()
            if not text:
                continue
            style_name = para.style.name if para.style else ""
            if "Heading 1" in style_name:
                _add_block(f"# {text}", element_type="HEADING", paragraph_index=para_idx)
            elif "Heading 2" in style_name:
                _add_block(f"## {text}", element_type="HEADING", paragraph_index=para_idx)
            elif "Heading 3" in style_name:
                _add_block(f"### {text}", element_type="HEADING", paragraph_index=para_idx)
            elif "List" in style_name or "Bullet" in style_name:
                _add_block(f"- {text}", element_type="PARAGRAPH", paragraph_index=para_idx)
            else:
                _add_block(text, element_type="PARAGRAPH", paragraph_index=para_idx)

        # 3. Extract tables (with per-cell provenance)
        for tbl_idx, table in enumerate(doc.tables, start=1):
            table_rows: list[list[str]] = []
            formatted_table_lines: list[str] = [f"[Table {tbl_idx}]"]
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells]
                cleaned_cells: list[str] = list(row_cells)
                table_rows.append(cleaned_cells)
                formatted_table_lines.append(" | ".join(cleaned_cells))

            if not table_rows:
                continue
            extracted_tables.append(table_rows)

            block = "\n".join(formatted_table_lines)
            block_start = offset
            _add_block(block, element_type="TABLE", table_index=tbl_idx)

            # Per-cell segments within the block (skip the "[Table N]" header line).
            line_offset = len(formatted_table_lines[0]) + 1
            for row_idx, cells in enumerate(table_rows):
                col_offset = line_offset
                for col_idx, cell_text in enumerate(cells):
                    if cell_text:
                        segments.append(
                            TextSegment(
                                segment_index=len(segments),
                                element_type="TABLE_CELL",
                                raw_start=block_start + col_offset,
                                raw_end=block_start + col_offset + len(cell_text),
                                text=cell_text,
                                table_index=tbl_idx,
                                row_index=row_idx,
                                column_index=col_idx,
                            )
                        )
                    col_offset += len(cell_text) + 3  # len(" | ")
                line_offset += len(" | ".join(cells)) + 1

        full_text = "\n\n".join(blocks).strip()
        status = "SUCCESS" if full_text else "EMPTY"
        if status == "EMPTY":
            warnings.append("Document processed successfully but contains no textual content.")

        return ExtractedDocument(
            filename=filename,
            raw_text=full_text,
            file_type="DOCX",
            page_count=max(1, len(doc.paragraphs) // 30),  # Heuristic estimation
            tables=extracted_tables,
            metadata=metadata,
            warnings=warnings,
            extraction_status=status,
            segments=segments,
        )
