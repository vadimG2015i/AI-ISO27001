"""Microsoft Excel (.xlsx) workbook extraction implementation using openpyxl."""

import io
from typing import Any

import openpyxl
from openpyxl.utils import get_column_letter

from iso_assistant.extractors.base import (
    AbstractBaseExtractor,
    DocumentExtractionError,
    ExtractedDocument,
    TextSegment,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)


class XlsxExtractor(AbstractBaseExtractor):
    """Extractor for Microsoft Excel (.xlsx) OpenXML spreadsheet workbooks."""

    def extract(self, content: bytes, filename: str) -> ExtractedDocument:
        """Extracts tabular worksheets, cell values, and sheet names from Excel OpenXML binary content.

        Preserves worksheet boundaries and tabular relationships for compliance policy and asset analysis.
        """
        if not content:
            raise DocumentExtractionError("XLSX content is empty (0 bytes).")

        try:
            # data_only=True extracts computed formula values rather than raw formula strings
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
        except Exception as xlsx_err:
            raise DocumentExtractionError(
                f"Failed to open Excel workbook '{filename}': {xlsx_err}"
            ) from xlsx_err

        sheet_text_blocks: list[str] = []
        extracted_tables: list[list[list[str]]] = []
        warnings: list[str] = []
        segments: list[TextSegment] = []
        sheet_count = len(wb.sheetnames)
        offset = 0

        metadata: dict[str, Any] = {
            "sheet_names": wb.sheetnames,
            "total_sheets": sheet_count,
        }

        try:
            if wb.properties:
                for prop in ("creator", "title", "subject", "created", "modified"):
                    val = getattr(wb.properties, prop, None)
                    if val is not None:
                        metadata[prop] = str(val)
        except (AttributeError, ValueError):
            logger.debug("Could not read workbook properties metadata.")

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            sheet_rows: list[list[str]] = []
            formatted_lines: list[str] = [f"--- Worksheet: {sheet_name} ---"]
            cell_segments: list[TextSegment] = []

            for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                # Filter out completely empty rows
                if not any(cell is not None and str(cell).strip() != "" for cell in row):
                    continue

                cleaned_row = [str(cell).strip() if cell is not None else "" for cell in row]
                sheet_rows.append(cleaned_row)
                formatted_lines.append(" | ".join(cleaned_row))

                # Record per-cell provenance within the not-yet-joined block.
                line_text = " | ".join(cleaned_row)
                col_offset = 0
                for col_idx, cell_text in enumerate(cleaned_row, start=1):
                    if cell_text:
                        cell_segments.append(
                            TextSegment(
                                segment_index=-1,  # assigned after block offset is known
                                element_type="CELL",
                                raw_start=col_offset,
                                raw_end=col_offset + len(cell_text),
                                text=cell_text,
                                sheet_name=sheet_name,
                                cell_address=f"{get_column_letter(col_idx)}{row_idx}",
                                row_index=row_idx,
                                column_index=col_idx,
                            )
                        )
                    col_offset += len(cell_text) + 3  # len(" | ")
                # Store the line length so the next line offset can be derived.
                cell_segments.append(
                    TextSegment(
                        segment_index=-1,
                        element_type="CELL_LINE",
                        raw_start=len(line_text),
                        raw_end=len(line_text),
                        text="",
                        sheet_name=sheet_name,
                    )
                )

            if sheet_rows:
                extracted_tables.append(sheet_rows)
                block = "\n".join(formatted_lines)
                block_start = offset
                sheet_text_blocks.append(block)
                segments.append(
                    TextSegment(
                        segment_index=len(segments),
                        element_type="WORKSHEET",
                        raw_start=block_start,
                        raw_end=block_start + len(block),
                        text=block,
                        sheet_name=sheet_name,
                    )
                )
                # Materialise cell segments with absolute offsets.
                line_start = len(formatted_lines[0]) + 1
                for seg in cell_segments:
                    if seg.element_type == "CELL_LINE":
                        line_start += seg.raw_start + 1
                        continue
                    segments.append(
                        TextSegment(
                            segment_index=len(segments),
                            element_type="CELL",
                            raw_start=block_start + line_start + seg.raw_start,
                            raw_end=block_start + line_start + seg.raw_end,
                            text=seg.text,
                            sheet_name=seg.sheet_name,
                            cell_address=seg.cell_address,
                            row_index=seg.row_index,
                            column_index=seg.column_index,
                        )
                    )
                offset = block_start + len(block) + 2

        wb.close()

        full_text = "\n\n".join(sheet_text_blocks).strip()
        status = "SUCCESS" if full_text else "EMPTY"
        if status == "EMPTY":
            warnings.append("Workbook contains no readable tabular data or all sheets are blank.")

        return ExtractedDocument(
            filename=filename,
            raw_text=full_text,
            file_type="XLSX",
            page_count=max(1, sheet_count),
            sheet_count=sheet_count,
            tables=extracted_tables,
            metadata=metadata,
            warnings=warnings,
            extraction_status=status,
            segments=segments,
        )
