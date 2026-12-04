"""Extraction provenance tests (TASK 6.2.4) using real generated documents."""

from __future__ import annotations

import io

from iso_assistant.extractors.docx_extractor import DocxExtractor
from iso_assistant.extractors.pdf_extractor import PdfExtractor
from iso_assistant.extractors.xlsx_extractor import XlsxExtractor


def _assert_segments_match_raw(doc) -> None:
    for seg in doc.segments:
        assert doc.raw_text[seg.raw_start : seg.raw_end] == seg.text, (
            f"segment {seg.segment_index} ({seg.element_type}) does not match raw_text"
        )


def _make_pdf_bytes() -> bytes:
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, "Page one content about access control")
    c.showPage()
    c.drawString(72, 720, "Page two content about risk assessment")
    c.save()
    return buf.getvalue()


def test_pdf_segments_have_pages():
    doc = PdfExtractor().extract(_make_pdf_bytes(), "doc.pdf")
    _assert_segments_match_raw(doc)
    pages = [s for s in doc.segments if s.element_type == "PAGE"]
    assert [s.page_number for s in pages] == [1, 2]
    assert all(s.page_number is not None for s in pages)


def _make_docx_bytes() -> bytes:
    import docx

    doc = docx.Document()
    doc.add_heading("Access Control Policy", level=1)
    doc.add_paragraph("All information assets must be protected.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Control"
    table.cell(0, 1).text = "Owner"
    table.cell(1, 0).text = "Access review"
    table.cell(1, 1).text = "CISO"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_docx_segments_have_paragraphs_headings_and_cells():
    doc = DocxExtractor().extract(_make_docx_bytes(), "doc.docx")
    _assert_segments_match_raw(doc)
    types = {s.element_type for s in doc.segments}
    assert "HEADING" in types
    assert "PARAGRAPH" in types
    assert "TABLE_CELL" in types
    cells = [s for s in doc.segments if s.element_type == "TABLE_CELL"]
    assert any(c.row_index == 0 and c.column_index == 0 and c.text == "Control" for c in cells)
    assert all(c.table_index is not None for c in cells)


def _make_xlsx_bytes() -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Assets"
    ws["A1"] = "Asset"
    ws["B1"] = "Owner"
    ws["A2"] = "Laptop"
    ws["B2"] = "Alice"
    ws2 = wb.create_sheet("Risks")
    ws2["A1"] = "Risk"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_xlsx_segments_have_sheets_and_cells():
    doc = XlsxExtractor().extract(_make_xlsx_bytes(), "doc.xlsx")
    _assert_segments_match_raw(doc)
    worksheets = [s for s in doc.segments if s.element_type == "WORKSHEET"]
    assert {s.sheet_name for s in worksheets} == {"Assets", "Risks"}
    cells = [s for s in doc.segments if s.element_type == "CELL"]
    assert any(c.sheet_name == "Assets" and c.cell_address == "A1" for c in cells)
    assert all(c.cell_address for c in cells)