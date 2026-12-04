"""Renderers that turn a stored AssessmentReportSnapshot into export bytes.

Each renderer is a pure function of the snapshot: it performs no DB access, no
LLM call and no recomputation. The same snapshot always yields the same content
(binary metadata such as timestamps may differ between generators).
"""

from __future__ import annotations

import io
from pathlib import Path

from iso_assistant.reports.contracts import AssessmentReportSnapshot

# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

_PDF_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
)


def _register_unicode_fonts() -> tuple[str, str]:
    """Register a Unicode TTF font pair; fall back to built-in Helvetica."""

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    regular = next((p for p in _PDF_FONT_CANDIDATES if Path(p).is_file()), None)
    if regular is None:
        return "Helvetica", "Helvetica-Bold"
    bold = None
    if regular.lower().endswith("arial.ttf"):
        candidate = str(Path(regular).with_name("arialbd.ttf"))
        if Path(candidate).is_file():
            bold = candidate
    if bold is None:
        bold = regular
    pdfmetrics.registerFont(TTFont("ReportUnicode", regular))
    pdfmetrics.registerFont(TTFont("ReportUnicode-Bold", bold))
    return "ReportUnicode", "ReportUnicode-Bold"


def _pdf_styles(regular: str, bold: str):
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.styles import ParagraphStyle

    base = {"fontName": regular, "fontSize": 9, "leading": 12, "alignment": TA_LEFT}
    return {
        "body": ParagraphStyle("body", **base),
        "small": ParagraphStyle("small", fontSize=7.5, leading=9.5, fontName=regular),
        "h1": ParagraphStyle(
            "h1", fontName=bold, fontSize=16, leading=20, spaceAfter=8
        ),
        "h2": ParagraphStyle(
            "h2", fontName=bold, fontSize=12, leading=15, spaceBefore=10, spaceAfter=4
        ),
        "title": ParagraphStyle(
            "title", fontName=bold, fontSize=24, leading=30, spaceAfter=12
        ),
    }


def _p(text, style):
    from reportlab.platypus import Paragraph

    return Paragraph(str(text).replace("\n", "<br/>"), style)


def _table(header, rows, styles, repeat=1, total_width=523):
    from reportlab.lib import colors
    from reportlab.platypus import LongTable, TableStyle

    data = [[_p(h, styles["small"]) for h in header]]
    for row in rows:
        data.append([_p("" if v is None else v, styles["small"]) for v in row])
    col_width = total_width / max(len(header), 1)
    table = LongTable(data, repeatRows=repeat, colWidths=[col_width] * len(header))
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3864")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f2f2")]),
            ]
        )
    )
    return table


def render_pdf(snapshot: AssessmentReportSnapshot, report_id: str | None = None) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import (
        KeepTogether,
        PageBreak,
        SimpleDocTemplate,
        Spacer,
    )

    regular, bold = _register_unicode_fonts()
    styles = _pdf_styles(regular, bold)
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=snapshot.report_title,
        author=snapshot.initiator_user_id,
        subject=f"{snapshot.standard_edition} assessment report",
        leftMargin=36,
        rightMargin=36,
        topMargin=40,
        bottomMargin=40,
    )

    def _footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont(regular, 7)
        canvas.drawString(36, 24, f"{snapshot.report_title} · v{snapshot.report_version}")
        canvas.drawRightString(A4[0] - 36, 24, f"Page {doc_.page}")
        canvas.restoreState()

    story = []
    # Title page
    story.append(Spacer(1, 120))
    story.append(_p(snapshot.report_title, styles["title"]))
    story.append(_p(f"Project: {snapshot.executive_summary.project_name}", styles["body"]))
    story.append(Spacer(1, 10))
    story.append(_p(f"Report ID: {report_id or 'Not available'}", styles["body"]))
    story.append(_p(f"Version: {snapshot.report_version}", styles["body"]))
    story.append(_p(f"Generated: {snapshot.generated_at.isoformat()}", styles["body"]))
    story.append(_p(f"Standard: {snapshot.standard_edition}", styles["body"]))
    story.append(
        _p(
            f"Profile: {snapshot.profile_id} v{snapshot.profile_version}",
            styles["body"],
        )
    )
    story.append(_p(f"Snapshot fingerprint: {snapshot.content_fingerprint}", styles["small"]))
    story.append(PageBreak())

    # Contents
    story.append(_p("Contents", styles["h1"]))
    for name in (
        "A. Executive Summary",
        "B. Assessment Scope",
        "C. Findings Overview",
        "D. Detailed Findings",
        "E. Evidence Register",
        "E2. Passage Evidence Provenance",
        "E3. Control Assessments",
        "F. Limitations",
    ):
        story.append(_p(name, styles["body"]))
    story.append(PageBreak())

    # A. Executive Summary
    es = snapshot.executive_summary
    story.append(_p("A. Executive Summary", styles["h1"]))
    story.append(_p(f"Project: {es.project_name}", styles["body"]))
    story.append(_p(f"Scope: {es.scope_description or 'Not specified'}", styles["body"]))
    story.append(
        _p(
            f"Documents analysed: {es.analyzed_document_count} · "
            f"Analyses: {es.analysis_count} · Findings: {es.finding_count}",
            styles["body"],
        )
    )
    story.append(_p("Findings by category", styles["h2"]))
    story.append(
        _table(["Category", "Count"], list(es.category_counts.items()), styles)
    )
    story.append(_p("Findings by human review status", styles["h2"]))
    story.append(_table(["Status", "Count"], list(es.status_counts.items()), styles))
    story.append(Spacer(1, 6))
    story.append(
        _p(
            "No compliance percentage is calculated without an approved method.",
            styles["small"],
        )
    )
    story.append(PageBreak())

    # B. Assessment Scope
    story.append(_p("B. Assessment Scope", styles["h1"]))
    story.append(_p("Included documents", styles["h2"]))
    story.append(
        _table(
            ["Document", "Type", "Extraction", "Available"],
            [
                [d.filename, d.file_type, d.extraction_status, "yes" if d.available else "no"]
                for d in snapshot.scope.documents
            ],
            styles,
        )
    )
    story.append(_p("Included analyses", styles["h2"]))
    story.append(
        _table(
            ["Analysis", "Document", "Profile", "Status", "Chunks", "Findings"],
            [
                [
                    a.analysis_id,
                    a.filename,
                    f"{a.profile_id} v{a.profile_version}",
                    a.status,
                    a.analyzed_chunk_count,
                    a.finding_count,
                ]
                for a in snapshot.scope.analyses
            ],
            styles,
        )
    )
    story.append(PageBreak())

    # C. Findings Overview
    ov = snapshot.findings_overview
    story.append(_p("C. Findings Overview", styles["h1"]))
    story.append(_p(f"Total findings: {ov.total}", styles["body"]))
    story.append(_p("By category", styles["h2"]))
    story.append(_table(["Category", "Count"], list(ov.category_counts.items()), styles))
    story.append(_p("By human review status", styles["h2"]))
    story.append(_table(["Status", "Count"], list(ov.status_counts.items()), styles))
    if snapshot.risk_overview:
        story.append(_p("Risk overview", styles["h2"]))
        story.append(
            _table(
                [
                    "Risk",
                    "Title",
                    "Inherent",
                    "Residual",
                    "Confidence",
                    "Treatment",
                    "Effectiveness",
                    "Acceptance",
                    "Last review",
                    "Next review",
                    "Reassessment",
                    "Methodology",
                    "Appetite",
                    "Criterion",
                    "Criterion result",
                    "Assets",
                ],
                [
                    [
                        risk.risk_id,
                        risk.title,
                        risk.inherent_risk_level or "—",
                        risk.residual_risk_level or "—",
                        risk.residual_confidence or "—",
                        risk.treatment_status,
                        risk.treatment_effectiveness_result or "NOT_REVIEWED",
                        risk.acceptance_status or "NOT_SUBMITTED",
                        risk.last_review_at.isoformat() if risk.last_review_at else "—",
                        risk.next_review_at.isoformat() if risk.next_review_at else "—",
                        "yes" if risk.reassessment_required else "no",
                        f"{risk.methodology_id or '—'} v{risk.methodology_version or '—'}",
                        f"{risk.appetite_profile_id or '—'} v{risk.appetite_profile_version or '—'}",
                        f"{risk.acceptance_criterion_id or '—'} v{risk.acceptance_criterion_version or '—'}",
                        risk.criterion_result,
                        ", ".join(a.asset_code for a in risk.assets),
                    ]
                    for risk in snapshot.risk_overview.risks
                ],
                styles,
            )
        )
        if any(risk.assets for risk in snapshot.risk_overview.risks):
            story.append(_p("Asset context", styles["h2"]))
            asset_rows: list[list[str]] = []
            for risk in snapshot.risk_overview.risks:
                for asset in risk.assets:
                    asset_rows.append(
                        [
                            risk.risk_id,
                            asset.asset_code,
                            asset.name,
                            asset.category,
                            asset.business_criticality or "—",
                            asset.information_classification or "—",
                            asset.confidentiality or "—",
                            asset.integrity or "—",
                            asset.availability or "—",
                            asset.asset_fingerprint[:12],
                        ]
                    )
            story.append(
                _table(
                    [
                        "Risk",
                        "Asset code",
                        "Asset name",
                        "Category",
                        "Criticality",
                        "Classification",
                        "C",
                        "I",
                        "A",
                        "Fingerprint",
                    ],
                    asset_rows,
                    styles,
                )
            )
    story.append(PageBreak())

    # D. Detailed Findings
    story.append(_p("D. Detailed Findings", styles["h1"]))
    if not snapshot.detailed_findings:
        story.append(_p("No findings are included in this report.", styles["body"]))
    for finding in snapshot.detailed_findings:
        block = [
            _p(f"{finding.finding_id} — {finding.title}", styles["h2"]),
            _p(f"Category: {finding.category}", styles["body"]),
            _p(f"Human review status: {finding.status}", styles["body"]),
            _p(
                "Human reviewed: " + ("yes" if finding.human_reviewed else "no"),
                styles["body"],
            ),
            _p(
                "Evidence attached: " + ("yes" if finding.has_evidence else "no"),
                styles["body"],
            ),
        ]
        if finding.confidence is not None:
            block.append(_p(f"Confidence: {finding.confidence:.2f}", styles["body"]))
        block.append(
            _p(f"Document: {finding.document_filename or 'Not available'}", styles["body"])
        )
        block.append(
            _p(
                "ISO requirements: "
                + (", ".join(finding.requirement_refs) or "None"),
                styles["body"],
            )
        )
        block.append(_p(f"Description: {finding.description}", styles["body"]))
        block.append(_p(f"Justification: {finding.justification}", styles["body"]))
        for ev in finding.evidence:
            coords = []
            for loc in ev.source_locations:
                if loc.page_number is not None:
                    coords.append(f"page {loc.page_number}")
                if loc.paragraph_index is not None:
                    coords.append(f"paragraph {loc.paragraph_index}")
                if loc.sheet_name:
                    coords.append(f"sheet {loc.sheet_name}")
                if loc.cell_address:
                    coords.append(f"cell {loc.cell_address}")
            block.append(
                _p(
                    f"Evidence {ev.evidence_id} ({ev.chunk_id}, offsets "
                    f"{ev.start_offset}–{ev.end_offset}): {ev.source_quote}",
                    styles["body"],
                )
            )
            block.append(
                _p(
                    "Source: "
                    + (", ".join(coords) if coords else "fragment only")
                    + ("" if ev.source_available else " (unavailable)"),
                    styles["small"],
                )
            )
        if finding.review_history:
            block.append(_p("Review history", styles["h2"]))
            for h in finding.review_history:
                block.append(
                    _p(
                        f"{h.timestamp.isoformat()} · {h.actor_user_id} · "
                        f"{h.previous_status or '—'} → {h.new_status or '—'}",
                        styles["small"],
                    )
                )
        story.append(KeepTogether(block))
    story.append(PageBreak())

    # E. Evidence Register
    story.append(_p("E. Evidence Register", styles["h1"]))
    if not snapshot.evidence_register:
        story.append(_p("No evidence references are attached to this report.", styles["body"]))
    else:
        rows = []
        for ev in snapshot.evidence_register:
            coords = []
            for loc in ev.source_locations:
                if loc.page_number is not None:
                    coords.append(f"page {loc.page_number}")
                if loc.paragraph_index is not None:
                    coords.append(f"paragraph {loc.paragraph_index}")
                if loc.sheet_name:
                    coords.append(f"sheet {loc.sheet_name}")
                if loc.cell_address:
                    coords.append(f"cell {loc.cell_address}")
            rows.append(
                [
                    ev.evidence_id,
                    ev.finding_id,
                    ev.document_filename or "—",
                    ev.source_quote,
                    ev.chunk_id,
                    f"{ev.start_offset}–{ev.end_offset}",
                    ", ".join(coords) or "fragment only",
                    "available" if ev.source_available else "unavailable",
                ]
            )
        story.append(
            _table(
                [
                    "Evidence",
                    "Finding",
                    "Document",
                    "Quote",
                    "Chunk",
                    "Offsets",
                    "Coordinates",
                    "Source",
                ],
                rows,
                styles,
            )
        )
    story.append(PageBreak())

    # E2. Passage Evidence Provenance
    story.append(_p("E2. Passage Evidence Provenance", styles["h1"]))
    provenance_rows = []
    for control in snapshot.evidence_provenance:
        for ev in control.evidence:
            provenance_rows.append(
                [
                    control.control_id,
                    ev.evidence_id,
                    ev.evidence_type.value,
                    ev.document_filename or "—",
                    ev.section_key or "—",
                    ev.passage_key or "—",
                    f"{ev.start_offset}–{ev.end_offset}"
                    if ev.start_offset is not None and ev.end_offset is not None
                    else "—",
                    ev.content_hash or "—",
                    ev.evidence_status.value,
                    ev.source_integrity.value,
                    ev.link_review_status.value if ev.link_review_status else "—",
                ]
            )
    for ev in snapshot.excluded_provenance:
        provenance_rows.append(
            [
                ev.control_id,
                ev.evidence_id,
                ev.evidence_type.value,
                ev.document_filename or "—",
                ev.section_key or "—",
                ev.passage_key or "—",
                f"{ev.start_offset}–{ev.end_offset}"
                if ev.start_offset is not None and ev.end_offset is not None
                else "—",
                ev.content_hash or "—",
                ev.evidence_status.value,
                ev.source_integrity.value,
                "EXCLUDED",
            ]
        )
    if provenance_rows:
        story.append(
            _table(
                [
                    "Control",
                    "Evidence",
                    "Type",
                    "Document",
                    "Section",
                    "Passage",
                    "Offsets",
                    "Hash",
                    "Review",
                    "Source",
                    "Link",
                ],
                provenance_rows,
                styles,
            )
        )
    else:
        story.append(
            _p(
                "No passage-level provenance is included in this snapshot.",
                styles["body"],
            )
        )
    story.append(PageBreak())

    # E3. Control Assessments
    story.append(_p("E3. Control Assessments", styles["h1"]))
    assessment_rows = [
        [
            a.control_id,
            a.control_title or "—",
            a.status,
            a.preliminary_status,
            a.completeness_status,
            a.source_verification_status,
            len(a.conflicts),
            a.approval_status,
            a.implementation_status or "—",
            a.control_owner_id or "—",
            a.effectiveness_result or "Not Reviewed",
            a.snapshot_version,
            a.accepted_evidence_count,
            a.stale_source_count,
            a.missing_source_count,
            "yes" if a.is_stale else "no",
            a.evidence_fingerprint,
            a.implementation_fingerprint or "—",
        ]
        for a in snapshot.assessment_snapshots
    ]
    if assessment_rows:
        story.append(
            _table(
                [
                    "Control",
                    "Title",
                    "Status",
                    "Preliminary",
                    "Completeness",
                    "Source",
                    "Conflicts",
                    "Approval",
                    "Implementation",
                    "Owner",
                    "Effectiveness",
                    "Version",
                    "Accepted",
                    "Stale",
                    "Missing",
                    "Stale now",
                    "Fingerprint",
                    "Impl fingerprint",
                ],
                assessment_rows,
                styles,
            )
        )
    else:
        story.append(
            _p("No immutable control assessment snapshots are included.", styles["body"])
        )
    for assessment in snapshot.assessment_snapshots:
        if assessment.criteria:
            story.append(
                _p(
                    f"{assessment.control_id} criteria: "
                    + "; ".join(
                        f"{item.get('criterion_id')}={item.get('status')}"
                        for item in assessment.criteria
                    ),
                    styles["body"],
                )
            )
    story.append(PageBreak())

    # F. Limitations
    story.append(_p("F. Limitations", styles["h1"]))
    if not snapshot.limitations.items:
        story.append(_p("No limitations were recorded.", styles["body"]))
    else:
        for item in snapshot.limitations.items:
            story.append(_p(f"• {item}", styles["body"]))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------


def _docx_add_table(document, header, rows):
    table = document.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    for i, title in enumerate(header):
        cell = table.rows[0].cells[i]
        cell.text = str(title)
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = "" if value is None else str(value)
    return table


def _docx_add_page_number(paragraph):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)


def render_docx(snapshot: AssessmentReportSnapshot, report_id: str | None = None) -> bytes:
    from docx import Document

    document = Document()
    props = document.core_properties
    props.title = snapshot.report_title
    props.author = snapshot.initiator_user_id
    props.subject = f"{snapshot.standard_edition} assessment report"
    props.comments = f"fingerprint={snapshot.content_fingerprint}"

    # Title page
    document.add_heading(snapshot.report_title, level=0)
    document.add_paragraph(f"Project: {snapshot.executive_summary.project_name}")
    document.add_paragraph(f"Report ID: {report_id or 'Not available'}")
    document.add_paragraph(f"Version: {snapshot.report_version}")
    document.add_paragraph(f"Generated: {snapshot.generated_at.isoformat()}")
    document.add_paragraph(f"Standard: {snapshot.standard_edition}")
    document.add_paragraph(
        f"Profile: {snapshot.profile_id} v{snapshot.profile_version}"
    )
    document.add_paragraph(f"Snapshot fingerprint: {snapshot.content_fingerprint}")
    document.add_page_break()

    # TOC field
    document.add_heading("Contents", level=1)
    paragraph = document.add_paragraph()
    run = paragraph.add_run()
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)
    document.add_page_break()

    # A
    es = snapshot.executive_summary
    document.add_heading("A. Executive Summary", level=1)
    document.add_paragraph(f"Project: {es.project_name}")
    document.add_paragraph(f"Scope: {es.scope_description or 'Not specified'}")
    document.add_paragraph(
        f"Documents analysed: {es.analyzed_document_count} · "
        f"Analyses: {es.analysis_count} · Findings: {es.finding_count}"
    )
    document.add_heading("Findings by category", level=2)
    _docx_add_table(document, ["Category", "Count"], list(es.category_counts.items()))
    document.add_heading("Findings by human review status", level=2)
    _docx_add_table(document, ["Status", "Count"], list(es.status_counts.items()))
    document.add_paragraph(
        "No compliance percentage is calculated without an approved method."
    )
    document.add_page_break()

    # B
    document.add_heading("B. Assessment Scope", level=1)
    document.add_heading("Included documents", level=2)
    _docx_add_table(
        document,
        ["Document", "Type", "Extraction", "Available"],
        [
            [d.filename, d.file_type, d.extraction_status, "yes" if d.available else "no"]
            for d in snapshot.scope.documents
        ],
    )
    document.add_heading("Included analyses", level=2)
    _docx_add_table(
        document,
        ["Analysis", "Document", "Profile", "Status", "Chunks", "Findings"],
        [
            [
                a.analysis_id,
                a.filename,
                f"{a.profile_id} v{a.profile_version}",
                a.status,
                a.analyzed_chunk_count,
                a.finding_count,
            ]
            for a in snapshot.scope.analyses
        ],
    )
    document.add_page_break()

    # C
    ov = snapshot.findings_overview
    document.add_heading("C. Findings Overview", level=1)
    document.add_paragraph(f"Total findings: {ov.total}")
    document.add_heading("By category", level=2)
    _docx_add_table(document, ["Category", "Count"], list(ov.category_counts.items()))
    document.add_heading("By human review status", level=2)
    _docx_add_table(document, ["Status", "Count"], list(ov.status_counts.items()))
    if snapshot.risk_overview:
        document.add_heading("Risk overview", level=2)
        _docx_add_table(
            document,
            [
                "Risk",
                "Title",
                "Inherent",
                "Residual",
                "Confidence",
                "Treatment",
                "Effectiveness",
                "Acceptance",
                "Last review",
                "Next review",
                "Reassessment",
                "Methodology",
                "Appetite",
                "Criterion",
                "Criterion result",
                "Assets",
            ],
            [
                [
                    risk.risk_id,
                    risk.title,
                    risk.inherent_risk_level or "—",
                    risk.residual_risk_level or "—",
                    risk.residual_confidence or "—",
                    risk.treatment_status,
                    risk.treatment_effectiveness_result or "NOT_REVIEWED",
                    risk.acceptance_status or "NOT_SUBMITTED",
                    risk.last_review_at.isoformat() if risk.last_review_at else "—",
                    risk.next_review_at.isoformat() if risk.next_review_at else "—",
                    "yes" if risk.reassessment_required else "no",
                    f"{risk.methodology_id or '—'} v{risk.methodology_version or '—'}",
                    f"{risk.appetite_profile_id or '—'} v{risk.appetite_profile_version or '—'}",
                    f"{risk.acceptance_criterion_id or '—'} v{risk.acceptance_criterion_version or '—'}",
                    risk.criterion_result,
                    ", ".join(a.asset_code for a in risk.assets),
                ]
                for risk in snapshot.risk_overview.risks
            ],
        )
        if any(risk.assets for risk in snapshot.risk_overview.risks):
            document.add_heading("Asset context", level=2)
            asset_rows: list[list[str]] = []
            for risk in snapshot.risk_overview.risks:
                for asset in risk.assets:
                    asset_rows.append(
                        [
                            risk.risk_id,
                            asset.asset_code,
                            asset.name,
                            asset.category,
                            asset.business_criticality or "—",
                            asset.information_classification or "—",
                            asset.confidentiality or "—",
                            asset.integrity or "—",
                            asset.availability or "—",
                            asset.asset_fingerprint[:12],
                        ]
                    )
            _docx_add_table(
                document,
                [
                    "Risk",
                    "Asset code",
                    "Asset name",
                    "Category",
                    "Criticality",
                    "Classification",
                    "C",
                    "I",
                    "A",
                    "Fingerprint",
                ],
                asset_rows,
            )
    document.add_page_break()

    # D
    document.add_heading("D. Detailed Findings", level=1)
    if not snapshot.detailed_findings:
        document.add_paragraph("No findings are included in this report.")
    for finding in snapshot.detailed_findings:
        document.add_heading(f"{finding.finding_id} — {finding.title}", level=2)
        document.add_paragraph(f"Category: {finding.category}")
        document.add_paragraph(f"Human review status: {finding.status}")
        document.add_paragraph(
            "Human reviewed: " + ("yes" if finding.human_reviewed else "no")
        )
        document.add_paragraph(
            "Evidence attached: " + ("yes" if finding.has_evidence else "no")
        )
        if finding.confidence is not None:
            document.add_paragraph(f"Confidence: {finding.confidence:.2f}")
        document.add_paragraph(
            f"Document: {finding.document_filename or 'Not available'}"
        )
        document.add_paragraph(
            "ISO requirements: " + (", ".join(finding.requirement_refs) or "None")
        )
        document.add_paragraph(f"Description: {finding.description}")
        document.add_paragraph(f"Justification: {finding.justification}")
        for ev in finding.evidence:
            coords = []
            for loc in ev.source_locations:
                if loc.page_number is not None:
                    coords.append(f"page {loc.page_number}")
                if loc.paragraph_index is not None:
                    coords.append(f"paragraph {loc.paragraph_index}")
                if loc.sheet_name:
                    coords.append(f"sheet {loc.sheet_name}")
                if loc.cell_address:
                    coords.append(f"cell {loc.cell_address}")
            document.add_paragraph(
                f"Evidence {ev.evidence_id} ({ev.chunk_id}, offsets "
                f"{ev.start_offset}–{ev.end_offset}): {ev.source_quote}"
            )
            document.add_paragraph(
                "Source: "
                + (", ".join(coords) if coords else "fragment only")
                + ("" if ev.source_available else " (unavailable)")
            )
        for h in finding.review_history:
            document.add_paragraph(
                f"Review: {h.timestamp.isoformat()} · {h.actor_user_id} · "
                f"{h.previous_status or '—'} → {h.new_status or '—'}"
            )
    document.add_page_break()

    # E
    document.add_heading("E. Evidence Register", level=1)
    if not snapshot.evidence_register:
        document.add_paragraph("No evidence references are attached to this report.")
    else:
        rows = []
        for ev in snapshot.evidence_register:
            coords = []
            for loc in ev.source_locations:
                if loc.page_number is not None:
                    coords.append(f"page {loc.page_number}")
                if loc.paragraph_index is not None:
                    coords.append(f"paragraph {loc.paragraph_index}")
                if loc.sheet_name:
                    coords.append(f"sheet {loc.sheet_name}")
                if loc.cell_address:
                    coords.append(f"cell {loc.cell_address}")
            rows.append(
                [
                    ev.evidence_id,
                    ev.finding_id,
                    ev.document_filename or "—",
                    ev.source_quote,
                    ev.chunk_id,
                    f"{ev.start_offset}–{ev.end_offset}",
                    ", ".join(coords) or "fragment only",
                    "available" if ev.source_available else "unavailable",
                ]
            )
        _docx_add_table(
            document,
            ["Evidence", "Finding", "Document", "Quote", "Chunk", "Offsets", "Coordinates", "Source"],
            rows,
        )
    document.add_page_break()

    # E2
    document.add_heading("E2. Passage Evidence Provenance", level=1)
    provenance_rows = []
    for control in snapshot.evidence_provenance:
        for ev in control.evidence:
            provenance_rows.append(
                [
                    control.control_id,
                    ev.evidence_id,
                    ev.evidence_type.value,
                    ev.document_filename or "—",
                    ev.section_key or "—",
                    ev.passage_key or "—",
                    f"{ev.start_offset}–{ev.end_offset}"
                    if ev.start_offset is not None and ev.end_offset is not None
                    else "—",
                    ev.content_hash or "—",
                    ev.evidence_status.value,
                    ev.source_integrity.value,
                    ev.link_review_status.value if ev.link_review_status else "—",
                ]
            )
    for ev in snapshot.excluded_provenance:
        provenance_rows.append(
            [
                ev.control_id,
                ev.evidence_id,
                ev.evidence_type.value,
                ev.document_filename or "—",
                ev.section_key or "—",
                ev.passage_key or "—",
                f"{ev.start_offset}–{ev.end_offset}"
                if ev.start_offset is not None and ev.end_offset is not None
                else "—",
                ev.content_hash or "—",
                ev.evidence_status.value,
                ev.source_integrity.value,
                "EXCLUDED",
            ]
        )
    if provenance_rows:
        _docx_add_table(
            document,
            [
                "Control",
                "Evidence",
                "Type",
                "Document",
                "Section",
                "Passage",
                "Offsets",
                "Hash",
                "Review",
                "Source",
                "Link",
            ],
            provenance_rows,
        )
    else:
        document.add_paragraph(
            "No passage-level provenance is included in this snapshot."
        )
    document.add_page_break()

    # E3
    document.add_heading("E3. Control Assessments", level=1)
    assessment_rows = [
        [
            a.control_id,
            a.control_title or "—",
            a.status,
            a.preliminary_status,
            a.completeness_status,
            a.source_verification_status,
            len(a.conflicts),
            a.approval_status,
            a.implementation_status or "—",
            a.control_owner_id or "—",
            a.effectiveness_result or "Not Reviewed",
            a.snapshot_version,
            a.accepted_evidence_count,
            a.stale_source_count,
            a.missing_source_count,
            "yes" if a.is_stale else "no",
            a.evidence_fingerprint,
            a.implementation_fingerprint or "—",
        ]
        for a in snapshot.assessment_snapshots
    ]
    if assessment_rows:
        _docx_add_table(
            document,
            [
                "Control",
                "Title",
                "Status",
                "Preliminary",
                "Completeness",
                "Source",
                "Conflicts",
                "Approval",
                "Implementation",
                "Owner",
                "Effectiveness",
                "Version",
                "Accepted",
                "Stale",
                "Missing",
                "Stale now",
                "Fingerprint",
                "Impl fingerprint",
            ],
            assessment_rows,
        )
    else:
        document.add_paragraph(
            "No immutable control assessment snapshots are included."
        )
    for assessment in snapshot.assessment_snapshots:
        if assessment.criteria:
            document.add_paragraph(
                f"{assessment.control_id} criteria: "
                + "; ".join(
                    f"{item.get('criterion_id')}={item.get('status')}"
                    for item in assessment.criteria
                )
            )
    document.add_page_break()

    # F
    document.add_heading("F. Limitations", level=1)
    if not snapshot.limitations.items:
        document.add_paragraph("No limitations were recorded.")
    else:
        for item in snapshot.limitations.items:
            document.add_paragraph(item, style="List Bullet")

    # Footer with page number
    section = document.sections[0]
    footer = section.footer
    footer.paragraphs[0].text = f"{snapshot.report_title} · v{snapshot.report_version} · "
    _docx_add_page_number(footer.paragraphs[0])

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# XLSX
# ---------------------------------------------------------------------------

_DANGEROUS_PREFIXES = ("=", "+", "-", "@")


def _xlsx_set(ws, row: int, col: int, value):
    """Write a value, forcing text for formula-injection prefixes."""

    cell = ws.cell(row=row, column=col)
    if isinstance(value, str) and value.startswith(_DANGEROUS_PREFIXES):
        cell.value = value
        cell.data_type = "s"
    else:
        cell.value = value
    return cell


def _xlsx_sheet(workbook, title, header, rows, widths):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    ws = workbook.create_sheet(title)
    ws.append(header)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")
        cell.alignment = Alignment(vertical="top", wrap_text=True)
    for row in rows:
        ws.append([None] * len(header))
        for i, value in enumerate(row):
            _xlsx_set(ws, ws.max_row, i + 1, value)
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def render_xlsx(snapshot: AssessmentReportSnapshot, report_id: str | None = None) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.remove(workbook.active)

    es = snapshot.executive_summary
    summary_rows = [
        ("Project", es.project_name),
        ("Report title", snapshot.report_title),
        ("Report version", snapshot.report_version),
        ("Generated at", snapshot.generated_at.isoformat()),
        ("Standard", snapshot.standard_edition),
        ("Profile", f"{snapshot.profile_id} v{snapshot.profile_version}"),
        ("Documents", es.analyzed_document_count),
        ("Analyses", es.analysis_count),
        ("Findings", es.finding_count),
        ("Fingerprint", snapshot.content_fingerprint),
    ]
    summary_rows.extend([("Category: " + k, v) for k, v in es.category_counts.items()])
    summary_rows.extend([("Status: " + k, v) for k, v in es.status_counts.items()])
    _xlsx_sheet(workbook, "Summary", ["Field", "Value"], summary_rows, [34, 60])

    if snapshot.risk_overview:
        _xlsx_sheet(
            workbook,
            "Risk Overview",
            [
                "Risk",
                "Title",
                "Inherent",
                "Current",
                "Residual",
                "Residual Likelihood",
                "Residual Impact",
                "Confidence",
                "Treatment Status",
                "Effectiveness",
                "Acceptance",
                "Last Review",
                "Next Review",
                "Reassessment Required",
                "Methodology",
                "Appetite",
                "Criterion",
                "Criterion Result",
                "Residual Assessed",
                "Evidence",
                "Assets",
            ],
            [
                [
                    risk.risk_id,
                    risk.title,
                    risk.inherent_risk_level or "",
                    risk.current_risk_level or "",
                    risk.residual_risk_level or "",
                    risk.residual_likelihood if risk.residual_likelihood is not None else "",
                    risk.residual_impact if risk.residual_impact is not None else "",
                    risk.residual_confidence or "",
                    risk.treatment_status,
                    risk.treatment_effectiveness_result or "NOT_REVIEWED",
                    risk.acceptance_status or "NOT_SUBMITTED",
                    risk.last_review_at.isoformat() if risk.last_review_at else "",
                    risk.next_review_at.isoformat() if risk.next_review_at else "",
                    "yes" if risk.reassessment_required else "no",
                    f"{risk.methodology_id or ''} v{risk.methodology_version or ''}",
                    f"{risk.appetite_profile_id or ''} v{risk.appetite_profile_version or ''}",
                    f"{risk.acceptance_criterion_id or ''} v{risk.acceptance_criterion_version or ''}",
                    risk.criterion_result,
                    risk.residual_assessed_at.isoformat() if risk.residual_assessed_at else "",
                    ", ".join(risk.evidence_ids),
                    ", ".join(a.asset_code for a in risk.assets),
                ]
                for risk in snapshot.risk_overview.risks
            ],
            [14, 28, 12, 12, 12, 14, 12, 18, 18, 20, 18, 20, 20, 20, 18, 24, 24, 24, 18, 40, 30],
        )
        if any(risk.assets for risk in snapshot.risk_overview.risks):
            asset_rows = [
                [
                    risk.risk_id,
                    asset.asset_code,
                    asset.name,
                    asset.category,
                    asset.business_criticality or "",
                    asset.information_classification or "",
                    asset.confidentiality or "",
                    asset.integrity or "",
                    asset.availability or "",
                    asset.asset_fingerprint,
                ]
                for risk in snapshot.risk_overview.risks
                for asset in risk.assets
            ]
            _xlsx_sheet(
                workbook,
                "Asset Context",
                [
                    "Risk",
                    "Asset Code",
                    "Asset Name",
                    "Category",
                    "Criticality",
                    "Classification",
                    "C",
                    "I",
                    "A",
                    "Fingerprint",
                ],
                asset_rows,
                [14, 16, 28, 22, 16, 18, 10, 10, 10, 40],
            )

    assessment_rows = [
        [
            a.control_id,
            a.control_title or "",
            a.status,
            a.preliminary_status,
            a.completeness_status,
            a.source_verification_status,
            len(a.conflicts),
            a.approval_status,
            a.implementation_status or "",
            a.control_owner_id or "",
            a.effectiveness_result or "Not Reviewed",
            a.snapshot_version,
            a.accepted_evidence_count,
            a.stale_source_count,
            a.missing_source_count,
            "yes" if a.is_stale else "no",
            a.evidence_fingerprint,
            a.rationale,
            "; ".join(
                f"{c.get('criterion_id')}:{c.get('status')}" for c in a.criteria
            ),
            a.implementation_fingerprint or "",
        ]
        for a in snapshot.assessment_snapshots
    ]
    _xlsx_sheet(
        workbook,
        "Control Assessments",
        [
            "Control",
            "Title",
            "Status",
            "Preliminary",
            "Completeness",
            "Source",
            "Conflicts",
            "Approval",
            "Implementation",
            "Owner",
            "Effectiveness",
            "Snapshot Version",
            "Accepted Evidence",
            "Stale Sources",
            "Missing Sources",
            "Stale Now",
            "Fingerprint",
            "Rationale",
            "Criteria",
            "Implementation Fingerprint",
        ],
        assessment_rows,
        [14, 28, 20, 20, 22, 18, 12, 18, 20, 18, 20, 12, 14, 12, 12, 10, 24, 60, 50, 24],
    )

    findings_rows = [
        [
            f.finding_id,
            f.document_filename or "",
            f.category,
            f.status,
            f.title,
            f.description,
            f.justification,
            f.confidence,
            ", ".join(f.requirement_refs),
            len(f.evidence),
        ]
        for f in snapshot.detailed_findings
    ]
    _xlsx_sheet(
        workbook,
        "Findings",
        [
            "Finding ID",
            "Document",
            "Category",
            "Review Status",
            "Title",
            "Description",
            "Justification",
            "Confidence",
            "Requirement References",
            "Evidence Count",
        ],
        findings_rows,
        [14, 18, 22, 18, 30, 50, 50, 12, 24, 14],
    )

    evidence_rows = []
    for ev in snapshot.evidence_register:
        page = next((l.page_number for l in ev.source_locations if l.page_number is not None), None)
        section = ev.section or next(
            (l.paragraph_index for l in ev.source_locations if l.paragraph_index is not None),
            None,
        )
        sheet = next((l.sheet_name for l in ev.source_locations if l.sheet_name), None)
        cell = next((l.cell_address for l in ev.source_locations if l.cell_address), None)
        evidence_rows.append(
            [
                ev.evidence_id,
                ev.finding_id,
                ev.document_filename or "",
                ev.source_quote,
                ev.chunk_id,
                ev.start_offset,
                ev.end_offset,
                page,
                section,
                sheet,
                cell,
                "yes" if ev.source_available else "no",
            ]
        )
    _xlsx_sheet(
        workbook,
        "Evidence",
        [
            "Evidence ID",
            "Finding ID",
            "Document",
            "Quote",
            "Chunk ID",
            "Start Offset",
            "End Offset",
            "Page",
            "Section",
            "Sheet",
            "Cell",
            "Source Available",
        ],
        evidence_rows,
        [14, 14, 18, 60, 12, 12, 12, 8, 16, 12, 10, 16],
    )

    provenance_rows = []
    for control in snapshot.evidence_provenance:
        for ev in control.evidence:
            provenance_rows.append(
                [
                    control.control_id,
                    ev.evidence_id,
                    ev.evidence_type.value,
                    ev.document_id or "",
                    ev.document_filename or "",
                    ev.section_id or "",
                    ev.section_key or "",
                    ev.passage_id or "",
                    ev.passage_key or "",
                    ev.start_offset,
                    ev.end_offset,
                    ev.content_hash or "",
                    ev.excerpt or "",
                    ev.origin or "",
                    ev.evidence_status.value,
                    ev.source_integrity.value,
                    ev.link_review_status.value if ev.link_review_status else "",
                    ev.reviewed_by or "",
                    ev.reviewed_at.isoformat() if ev.reviewed_at else "",
                ]
            )
    for ev in snapshot.excluded_provenance:
        provenance_rows.append(
            [
                ev.control_id,
                ev.evidence_id,
                ev.evidence_type.value,
                ev.document_id or "",
                ev.document_filename or "",
                ev.section_id or "",
                ev.section_key or "",
                ev.passage_id or "",
                ev.passage_key or "",
                ev.start_offset,
                ev.end_offset,
                ev.content_hash or "",
                ev.excerpt or "",
                ev.origin or "",
                ev.evidence_status.value,
                ev.source_integrity.value,
                "EXCLUDED",
                ev.reviewed_by or "",
                ev.reviewed_at.isoformat() if ev.reviewed_at else "",
            ]
        )
    _xlsx_sheet(
        workbook,
        "Passage Provenance",
        [
            "Control",
            "Evidence",
            "Type",
            "Document ID",
            "Document",
            "Section ID",
            "Section Key",
            "Passage ID",
            "Passage Key",
            "Start",
            "End",
            "Hash",
            "Excerpt",
            "Origin",
            "Review",
            "Source",
            "Link Review",
            "Reviewed By",
            "Reviewed At",
        ],
        provenance_rows,
        [14, 14, 18, 18, 18, 18, 16, 18, 18, 10, 10, 20, 60, 12, 14, 12, 14, 16, 20],
    )

    requirement_rows = []
    for f in snapshot.detailed_findings:
        for ref in f.requirement_refs:
            requirement_rows.append([f.finding_id, ref, f.document_filename or ""])
    _xlsx_sheet(
        workbook,
        "Requirements",
        ["Finding ID", "ISO Requirement", "Document"],
        requirement_rows,
        [14, 20, 18],
    )

    _xlsx_sheet(
        workbook,
        "Limitations",
        ["#", "Limitation"],
        [[i + 1, item] for i, item in enumerate(snapshot.limitations.items)],
        [6, 100],
    )

    metadata_rows = [
        ("Report ID", report_id or "Not available"),
        ("Report version", snapshot.report_version),
        ("Snapshot version", snapshot.snapshot_version),
        ("Fingerprint", snapshot.content_fingerprint),
        ("Initiator", snapshot.initiator_user_id),
        ("Generated at", snapshot.generated_at.isoformat()),
        ("Standard", snapshot.standard_edition),
        ("Profile", f"{snapshot.profile_id} v{snapshot.profile_version}"),
    ]
    _xlsx_sheet(workbook, "Report Metadata", ["Field", "Value"], metadata_rows, [24, 60])

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


__all__ = ["render_docx", "render_pdf", "render_xlsx"]