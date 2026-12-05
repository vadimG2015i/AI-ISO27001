"""Assessment Reports UI (TASK 6.2.5).

Presentation layer only. All reads, integrity checks, RBAC and audit go through
the UI-independent :class:`~iso_assistant.services.assessment_report_service.AssessmentReportService`.
No direct SQL, no UserContext construction, no secrets exposure.

The UI intentionally renders the structured snapshot (Streamlit/HTML); PDF/DOCX
export is a separate task.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from iso_assistant.constants import Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.reports.export_contracts import ExportFormat
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import AssessmentReportService

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "Assessment reports could not be loaded."
GENERIC_SAVE_ERROR = "The report could not be generated. Please try again."

SECTION_OUTLINE = [
    "Executive Summary",
    "Assessment Scope",
    "Findings Overview",
    "Detailed Findings",
    "Evidence Register",
    "Control Assessments",
    "Limitations",
]


def _open_db():
    return SessionLocal()


def _fmt_dt(value) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def report_rows(summaries) -> list[dict[str, Any]]:
    """Build the report list table rows (pure)."""

    return [
        {
            "Report ID": s.report_id,
            "Title": s.title,
            "Version": s.version,
            "Latest": "yes" if s.is_latest else "no",
            "Analyses": s.analysis_count,
            "Documents": s.document_count,
            "Findings": s.finding_count,
            "Author": s.author_user_id,
            "Created": _fmt_dt(s.created_at),
        }
        for s in summaries
    ]


def scope_rows(snapshot) -> list[dict[str, Any]]:
    """Build the scope document rows (pure)."""

    return [
        {
            "Document": d.filename,
            "Type": d.file_type,
            "Extraction": d.extraction_status,
            "Available": "yes" if d.available else "no",
        }
        for d in snapshot.scope.documents
    ]


def analysis_rows(snapshot) -> list[dict[str, Any]]:
    return [
        {
            "Analysis": a.analysis_id,
            "Document": a.filename,
            "Profile": f"{a.profile_id} v{a.profile_version}",
            "Status": a.status,
            "Chunks": a.analyzed_chunk_count,
            "Findings": a.finding_count,
        }
        for a in snapshot.scope.analyses
    ]


def evidence_rows(snapshot) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for e in snapshot.evidence_register:
        coordinates: list[str] = []
        for loc in e.source_locations:
            if loc.page_number is not None:
                coordinates.append(f"page {loc.page_number}")
            if loc.sheet_name:
                coordinates.append(f"sheet {loc.sheet_name}")
            if loc.cell_address:
                coordinates.append(f"cell {loc.cell_address}")
            if loc.paragraph_index is not None:
                coordinates.append(f"paragraph {loc.paragraph_index}")
        rows.append(
            {
                "Evidence": e.evidence_id,
                "Finding": e.finding_id,
                "Document": e.document_filename or "—",
                "Quote": e.source_quote,
                "Offsets": f"{e.start_offset}–{e.end_offset}",
                "Coordinates": ", ".join(coordinates) or "fragment only",
                "Source": "available" if e.source_available else "unavailable",
            }
        )
    return rows


def provenance_rows(snapshot) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for control in snapshot.evidence_provenance:
        for ev in control.evidence:
            rows.append(
                {
                    "Control": control.control_id,
                    "Evidence": ev.evidence_id,
                    "Type": ev.evidence_type.value,
                    "Document": ev.document_filename or "—",
                    "Section": ev.section_key or "—",
                    "Passage": ev.passage_key or "—",
                    "Offsets": (
                        f"{ev.start_offset}–{ev.end_offset}"
                        if ev.start_offset is not None and ev.end_offset is not None
                        else "—"
                    ),
                    "Review": ev.evidence_status.value,
                    "Source": ev.source_integrity.value,
                    "Link": (
                        ev.link_review_status.value
                        if ev.link_review_status
                        else "—"
                    ),
                }
            )
    for ev in snapshot.excluded_provenance:
        rows.append(
            {
                "Control": ev.control_id,
                "Evidence": ev.evidence_id,
                "Type": ev.evidence_type.value,
                "Document": ev.document_filename or "—",
                "Section": ev.section_key or "—",
                "Passage": ev.passage_key or "—",
                "Offsets": (
                    f"{ev.start_offset}–{ev.end_offset}"
                    if ev.start_offset is not None and ev.end_offset is not None
                    else "—"
                ),
                "Review": ev.evidence_status.value,
                "Source": ev.source_integrity.value,
                "Link": "EXCLUDED",
            }
        )
    return rows


def assessment_rows(snapshot) -> list[dict[str, Any]]:
    return [
        {
            "Control": a.control_id,
            "Title": a.control_title or "—",
            "Status": a.status,
            "Preliminary": a.preliminary_status,
            "Completeness": a.completeness_status,
            "Source": a.source_verification_status,
            "Conflicts": len(a.conflicts),
            "Approval": a.approval_status,
            "Snapshot": a.snapshot_version,
            "Accepted": a.accepted_evidence_count,
            "Stale": a.stale_source_count,
            "Missing": a.missing_source_count,
            "Stale now": "yes" if a.is_stale else "no",
            "Fingerprint": a.evidence_fingerprint,
            "Criteria": "; ".join(
                f"{c.get('criterion_id')}:{c.get('status')}" for c in a.criteria
            ),
        }
        for a in snapshot.assessment_snapshots
    ]


def report_risk_rows(overview) -> list[dict[str, Any]]:
    """Build the report risk overview rows (pure)."""

    return [
        {
            "Risk": r.risk_id,
            "Title": r.title,
            "Category": r.risk_category,
            "Inherent level": r.inherent_risk_level or "not assessed",
            "Current level": r.current_risk_level or "not assessed",
            "Residual level": r.residual_risk_level or "not assessed",
            "Treatment progress": f"{r.treatment_progress}%",
            "Status": r.treatment_status,
            "Owner": r.risk_owner_id or "unassigned",
            "Next review": _fmt_dt(r.next_review_at),
            "Review required": "yes" if r.review_required else "no",
            "Overdue actions": r.overdue_actions,
            "Linked findings": r.source_finding_count,
        }
        for r in overview.risks
    ]


def export_rows(exports) -> list[dict[str, Any]]:
    """Build the export artifact table rows (pure)."""

    return [
        {
            "Export ID": e.export_id,
            "Format": e.format,
            "Report version": e.report_version,
            "Size (bytes)": e.size_bytes,
            "SHA-256": e.sha256,
            "Fingerprint": e.snapshot_fingerprint,
            "Created": _fmt_dt(e.created_at),
        }
        for e in exports
    ]


def _render_list(trusted, project) -> None:
    st.subheader("Assessment reports")
    db = _open_db()
    try:
        summaries = AssessmentReportService.list_reports(db, trusted.context, project.id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if not summaries:
        st.info(
            "No assessment reports have been generated for this project yet. "
            "Use the Generate view to create one from stored analyses."
        )
        return

    st.dataframe(report_rows(summaries), use_container_width=True, hide_index=True)
    ids = [s.report_id for s in summaries]
    selected = st.selectbox("Open report", ids, key="ar_open")
    st.session_state["assessment_selected_report_id"] = selected
    st.button(
        "View report",
        key="ar_view",
        on_click=lambda: st.session_state.update(assessment_view="Report detail"),
    )


def _render_generate(trusted, project) -> None:
    st.subheader("Generate assessment report")
    db = _open_db()
    try:
        options = AssessmentReportService.list_scope_options(db, trusted.context, project.id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if not options.analyses:
        st.info(
            "No semantic analyses are available for this project. Run the ISO "
            "document processing workflow before generating a report."
        )
        return

    title = st.text_input("Report title (optional)", key="ar_title")
    scope_mode = st.radio(
        "Scope",
        ["All analyses in project", "Selected documents"],
        key="ar_scope_mode",
        horizontal=True,
    )
    document_ids: list[str] = []
    if scope_mode == "Selected documents":
        labels = {o.label: o.option_id for o in options.documents}
        chosen = st.multiselect("Documents", list(labels.keys()), key="ar_documents")
        document_ids = [labels[c] for c in chosen]
        if not document_ids:
            st.warning("Select at least one document, or choose all analyses.")
            return

    with st.expander("Report structure preview"):
        st.write("The report will contain the following sections:")
        for name in SECTION_OUTLINE:
            st.write(f"- {name}")
        st.caption(
            "Counts are derived from stored findings and human review statuses. "
            "No compliance percentage or conformity verdict is generated."
        )

    if not st.button("Generate report", type="primary", key="ar_generate"):
        return

    db = _open_db()
    try:
        report = AssessmentReportService.generate_report(
            db,
            trusted.context,
            project.id,
            document_ids=document_ids or None,
            title=title.strip() or None,
        )
        db.commit()
    except UnauthorizedActionError:
        db.rollback()
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001 - never expose internals
        db.rollback()
        st.error(GENERIC_SAVE_ERROR)
        return
    finally:
        db.close()

    st.success(f"Report generated (version {report.version}).")
    st.session_state["assessment_selected_report_id"] = report.report_id
    st.session_state["assessment_view_requested"] = "Report detail"
    st.rerun()


def _render_detail(trusted, project) -> None:
    st.subheader("Assessment report")
    report_id = st.session_state.get("assessment_selected_report_id")
    if not report_id:
        st.info("Select a report from the list to inspect it.")
        return

    db = _open_db()
    try:
        report = AssessmentReportService.get_report(db, trusted.context, project.id, report_id)
        sources = AssessmentReportService.get_report_sources(
            db, trusted.context, project.id, report_id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001 - includes ReportNotFoundError
        st.error("The requested report could not be found in this project.")
        return
    finally:
        db.close()

    snapshot = report.snapshot
    st.write(f"**Title:** {report.title}")
    st.write(f"**Type:** {report.report_type}")
    st.write(f"**Status:** {report.status}")
    st.write(f"**Version:** {report.version}")
    st.write(f"**Supersedes:** {report.supersedes_report_id or '—'}")
    st.write(f"**Author:** {report.author_user_id}")
    st.write(f"**Created:** {_fmt_dt(report.created_at)}")
    st.write(f"**Standard:** {report.standard_edition}")
    st.write(f"**Profile:** {report.profile_id} v{report.profile_version}")
    st.caption(f"Snapshot fingerprint: `{snapshot.content_fingerprint}`")

    with st.expander("Sources and traceability"):
        st.write("**Analyses:** " + (", ".join(sources.analysis_ids) or "—"))
        st.write("**Documents:** " + (", ".join(sources.document_ids) or "—"))
        st.write("**Findings:** " + (", ".join(sources.finding_ids) or "—"))
        st.write("**Evidence:** " + (", ".join(sources.evidence_ids) or "—"))
        st.write(f"**Source locations:** {sources.source_location_count}")

    st.markdown("**A. Executive Summary**")
    es = snapshot.executive_summary
    st.write(f"**Project:** {es.project_name}")
    st.write(f"**Scope:** {es.scope_description or 'Not specified'}")
    st.write(
        f"**Documents analysed:** {es.analyzed_document_count} · "
        f"**Analyses:** {es.analysis_count} · **Findings:** {es.finding_count}"
    )
    st.write("**Findings by category:** " + _counts(es.category_counts))
    st.write("**Findings by human review status:** " + _counts(es.status_counts))
    st.caption("No compliance percentage is calculated without an approved method.")

    st.markdown("**B. Assessment Scope**")
    st.dataframe(scope_rows(snapshot), use_container_width=True, hide_index=True)
    st.dataframe(analysis_rows(snapshot), use_container_width=True, hide_index=True)

    st.markdown("**C. Findings Overview**")
    ov = snapshot.findings_overview
    st.write(f"**Total findings:** {ov.total}")
    st.write("**By category:** " + _counts(ov.category_counts))
    st.write("**By human review status:** " + _counts(ov.status_counts))

    if snapshot.risk_overview is not None:
        st.markdown("**C2. Risk Overview**")
        ro = snapshot.risk_overview
        st.write(f"**Total risks:** {ro.total}")
        st.write("**By inherent level:** " + _counts(ro.level_counts))
        st.write("**By treatment status:** " + _counts(ro.status_counts))
        if ro.risks:
            st.dataframe(report_risk_rows(ro), use_container_width=True, hide_index=True)
        else:
            st.caption("No risks are recorded for this project.")
        st.caption(
            "Risk levels come from the selected versioned methodology; the "
            "bundled 5x5 profile is an example, not an ISO-mandated matrix."
        )

    st.markdown("**D. Detailed Findings**")
    if not snapshot.detailed_findings:
        st.caption("No findings are included in this report.")
    for finding in snapshot.detailed_findings:
        with st.expander(f"{finding.finding_id} — {finding.title}"):
            st.write(f"**Category:** {finding.category}")
            st.write(f"**Human review status:** {finding.status}")
            st.write(f"**Human reviewed:** {'yes' if finding.human_reviewed else 'no'}")
            st.write(f"**Evidence attached:** {'yes' if finding.has_evidence else 'no'}")
            if finding.confidence is not None:
                st.write(f"**Confidence:** {finding.confidence:.2f}")
            st.write(f"**Document:** {finding.document_filename or 'Not available'}")
            st.write("**ISO requirements:** " + (", ".join(finding.requirement_refs) or "None"))
            st.write("**Description:** " + finding.description)
            st.write("**Justification:** " + finding.justification)
            if finding.review_history:
                st.write("**Review history**")
                for h in finding.review_history:
                    st.write(
                        f"- {_fmt_dt(h.timestamp)} · {h.actor_user_id} · "
                        f"{h.previous_status or '—'} → {h.new_status or '—'}"
                    )
            st.session_state["findings_selected_id"] = finding.finding_id
            st.button(
                "Open finding",
                key=f"ar_open_finding_{finding.finding_id}",
                on_click=lambda: st.session_state.update(
                    findings_view="Details",
                    automation_view="Findings Review",
                ),
            )

    st.markdown("**E. Evidence Register**")
    if not snapshot.evidence_register:
        st.caption("No evidence references are attached to this report.")
    else:
        st.dataframe(evidence_rows(snapshot), use_container_width=True, hide_index=True)

    st.markdown("**E2. Passage Evidence Provenance**")
    provenance = provenance_rows(snapshot)
    if not provenance:
        st.caption("No passage-level provenance is included in this snapshot.")
    else:
        st.dataframe(provenance, use_container_width=True, hide_index=True)
        st.caption(
            "PROPOSED is not accepted evidence; STALE and MISSING sources are "
            "not current confirmation; LEGACY_DOCUMENT is document-level only."
        )

    st.markdown("**E3. Control Assessments**")
    assessments = assessment_rows(snapshot)
    if not assessments:
        st.caption("No immutable control assessment snapshots are included.")
    else:
        st.dataframe(assessments, use_container_width=True, hide_index=True)
        st.caption(
            "Assessment snapshots are immutable. PROPOSED/REJECTED links and "
            "STALE/MISSING sources are not accepted current evidence."
        )

    st.markdown("**F. Limitations**")
    if not snapshot.limitations.items:
        st.caption("No limitations were recorded.")
    else:
        for item in snapshot.limitations.items:
            st.write(f"- {item}")

    _render_exports(trusted, project, report)


def _render_exports(trusted, project, report) -> None:
    st.markdown("**Export**")
    st.caption(
        f"Exporting version {report.version} of this report. "
        "The stored snapshot is the single source for every format."
    )

    columns = st.columns(3)
    buttons = [
        (columns[0], "Export PDF", ExportFormat.PDF),
        (columns[1], "Export DOCX", ExportFormat.DOCX),
        (columns[2], "Export XLSX", ExportFormat.XLSX),
    ]
    for column, label, fmt in buttons:
        with column:
            if not st.button(label, key=f"ar_export_{fmt.value}"):
                continue
            db = _open_db()
            try:
                artifact = AssessmentReportExportService.export_report(
                    db, trusted.context, project.id, report.report_id, fmt
                )
                db.commit()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001 - never expose internals
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()
            st.success(f"{fmt.value} export created ({artifact.size_bytes} bytes).")
            st.session_state["assessment_selected_export_id"] = artifact.export_id
            st.rerun()
            return

    db = _open_db()
    try:
        exports = AssessmentReportExportService.list_exports(
            db, trusted.context, project.id, report.report_id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if not exports:
        st.caption("No exports have been created for this report yet.")
        return

    st.dataframe(export_rows(exports), use_container_width=True, hide_index=True)
    for artifact in exports:
        db = _open_db()
        try:
            download = AssessmentReportExportService.get_export_download(
                db, trusted.context, project.id, artifact.export_id
            )
        except UnauthorizedActionError:
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            st.error(GENERIC_LOAD_ERROR)
            return
        finally:
            db.close()
        st.download_button(
            f"Download {artifact.format} v{artifact.report_version}",
            data=download.data,
            file_name=download.filename,
            mime=download.mime_type,
            key=f"ar_download_{artifact.export_id}",
        )


def _counts(counts: dict[str, int]) -> str:
    return ", ".join(f"{k}: {v}" for k, v in counts.items()) or "none"


def render_assessment_reports(trusted, project) -> None:
    """Render the Assessment Reports section for a trusted session and project."""

    if project is None:
        st.warning("Select an accessible project to continue.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    requested_view = st.session_state.pop("assessment_view_requested", None)
    if requested_view:
        st.session_state["assessment_view"] = requested_view
    view = st.radio(
        "Reports view",
        ["List", "Generate", "Report detail"],
        key="assessment_view",
        horizontal=True,
    )
    if requested_view:
        view = requested_view
    if view == "Generate":
        _render_generate(trusted, project)
    elif view == "Report detail":
        _render_detail(trusted, project)
    else:
        _render_list(trusted, project)


__all__ = [
    "analysis_rows",
    "evidence_rows",
    "export_rows",
    "provenance_rows",
    "render_assessment_reports",
    "report_risk_rows",
    "report_rows",
    "scope_rows",
]