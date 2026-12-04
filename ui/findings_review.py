"""Findings Review UI (TASK 6.2.3).

Presentation layer only. All data access, filtering, RBAC and audit go through
the UI-independent :class:`~iso_assistant.services.findings_service.FindingsService`.
No direct SQL, no UserContext construction, no secrets exposure.

The module exposes small, pure helpers (``*_rows``) for the tabular views and a
single ``render_findings_review`` entry point used by the Automation Center.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from iso_assistant.analysis.contracts import FindingCategory
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.constants import Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services.findings_service import (
    FindingsService,
    FindingStatusChangeError,
)

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "Findings could not be loaded."
GENERIC_SAVE_ERROR = "The decision could not be saved. Please try again."

_STATUS_LABELS = {
    FindingStatus.NEW: "New",
    FindingStatus.UNDER_REVIEW: "Under review",
    FindingStatus.ACCEPTED: "Accepted",
    FindingStatus.REJECTED: "Rejected",
    FindingStatus.NEEDS_MORE_EVIDENCE: "Needs more evidence",
}


def _status_label(status: FindingStatus) -> str:
    return _STATUS_LABELS.get(status, status.value)


def _fmt_dt(value) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def finding_rows(views) -> list[dict[str, Any]]:
    """Build the Findings list table rows (pure)."""

    rows = []
    for v in views:
        rows.append(
            {
                "ID": v.finding_id,
                "Title": v.title,
                "Category": v.category.value,
                "Status": _status_label(v.status),
                "Document": v.document_id or "—",
                "Requirements": ", ".join(v.requirement_refs) or "—",
                "Confidence": (
                    f"{v.confidence:.2f}" if isinstance(v.confidence, (int, float)) else "—"
                ),
                "Created": _fmt_dt(v.created_at),
                "Updated": _fmt_dt(v.updated_at),
            }
        )
    return rows


def _location_coordinates(loc) -> list[str]:
    coordinates: list[str] = []
    if loc.page_number is not None:
        coordinates.append(f"page {loc.page_number}")
    if loc.sheet_name:
        coordinates.append(f"sheet {loc.sheet_name}")
    if loc.cell_address:
        coordinates.append(f"cell {loc.cell_address}")
    if loc.table_index is not None and loc.row_index is not None:
        coordinates.append(f"table {loc.table_index} r{loc.row_index}")
    if loc.paragraph_index is not None:
        coordinates.append(f"paragraph {loc.paragraph_index}")
    return coordinates


def evidence_rows(view, locations=None) -> list[dict[str, Any]]:
    """Build the Evidence table rows for a finding (pure).

    ``locations`` are the resolved :class:`EvidenceSourceLocationView` records
    (TASK 6.2.4); when present they provide the original source coordinates.
    """

    by_evidence: dict[str, list] = {}
    for loc in locations or []:
        by_evidence.setdefault(loc.evidence_id, []).append(loc)

    rows = []
    for e in view.evidence:
        coordinates: list[str] = []
        for loc in by_evidence.get(e.evidence_id, []):
            coordinates.extend(_location_coordinates(loc))
        if not coordinates:
            if e.page_number is not None:
                coordinates.append(f"page {e.page_number}")
            if e.section:
                coordinates.append(f"section {e.section}")
        rows.append(
            {
                "Document": view.document_filename or e.document_id or "Not available",
                "Chunk": e.chunk_id,
                "Quote": e.source_quote,
                "Offsets": f"{e.start_offset}–{e.end_offset}",
                "Coordinates": ", ".join(coordinates) or "fragment only",
            }
        )
    return rows


def history_rows(entries) -> list[dict[str, Any]]:
    """Build the review history table rows (pure)."""

    return [
        {
            "Time": _fmt_dt(e.timestamp),
            "Action": e.action,
            "Actor": e.actor_user_id,
            "From": e.previous_status or "—",
            "To": e.new_status or "—",
            "Comment": e.comment or "",
        }
        for e in entries
    ]


def _open_db():
    return SessionLocal()


def _distinct(values) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _render_list(trusted, project) -> None:
    st.subheader("Findings")
    db = _open_db()
    try:
        all_views = FindingsService.list_findings(db, trusted.context, project.id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001 - never expose internals
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if not all_views:
        st.info(
            "No findings have been recorded for this project yet. Run the ISO "
            "document processing workflow to generate findings."
        )
        return

    documents = _distinct(v.document_id for v in all_views)
    requirements = _distinct(r for v in all_views for r in v.requirement_refs)

    c1, c2, c3 = st.columns(3)
    with c1:
        status_choice = st.selectbox(
            "Status", ["All"] + [_status_label(s) for s in FindingStatus], key="fr_status"
        )
    with c2:
        category_choice = st.selectbox(
            "Category",
            ["All"] + [c.value for c in FindingCategory],
            key="fr_category",
        )
    with c3:
        document_choice = st.selectbox(
            "Document", ["All"] + documents, key="fr_document"
        )

    r1, r2 = st.columns(2)
    with r1:
        requirement_choice = st.selectbox(
            "ISO requirement", ["All"] + requirements, key="fr_requirement"
        )
    with r2:
        sort_choice = st.selectbox(
            "Sort",
            ["Newest first", "Oldest first", "Recently updated"],
            key="fr_sort",
        )

    page_size = st.number_input(
        "Page size", min_value=1, max_value=200, value=20, key="fr_page_size"
    )
    page = st.number_input("Page", min_value=1, value=1, step=1, key="fr_page")

    status_filter = None
    if status_choice != "All":
        status_filter = next(
            (s for s in FindingStatus if _status_label(s) == status_choice), None
        )
    category_filter = None
    if category_choice != "All":
        category_filter = FindingCategory(category_choice)
    document_filter = None if document_choice == "All" else document_choice
    requirement_filter = None if requirement_choice == "All" else requirement_choice

    sort_by, sort_desc = "created_at", False
    if sort_choice == "Oldest first":
        sort_by, sort_desc = "created_at", False
    elif sort_choice == "Recently updated":
        sort_by, sort_desc = "updated_at", True
    else:
        sort_by, sort_desc = "created_at", True

    offset = (int(page) - 1) * int(page_size)
    db = _open_db()
    try:
        views = FindingsService.list_findings(
            db,
            trusted.context,
            project.id,
            status=status_filter,
            category=category_filter,
            document_id=document_filter,
            requirement=requirement_filter,
            sort_by=sort_by,
            sort_desc=sort_desc,
            limit=int(page_size),
            offset=offset,
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if not views:
        st.info("No findings match the current filters.")
        return

    st.dataframe(finding_rows(views), use_container_width=True, hide_index=True)

    ids = [v.finding_id for v in views]
    selected = st.selectbox("Open finding", ids, key="fr_open")
    st.session_state["findings_selected_id"] = selected
    st.button(
        "View details",
        key="fr_view_details",
        on_click=lambda: st.session_state.update(findings_view="Details"),
    )


def _render_details(trusted, project) -> None:
    st.subheader("Finding details")
    finding_id = st.session_state.get("findings_selected_id")
    if not finding_id:
        st.info("Select a finding from the list to inspect its details.")
        return

    db = _open_db()
    try:
        view = FindingsService.get_finding(db, trusted.context, project.id, finding_id)
        allowed = FindingsService.allowed_transitions(
            db, trusted.context, project.id, finding_id
        )
        history = FindingsService.review_history(
            db, trusted.context, project.id, finding_id
        )
        try:
            locations = FindingsService.list_source_locations(
                db, trusted.context, project.id, finding_id
            )
        except Exception:  # noqa: BLE001 - provenance is best-effort
            locations = []
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001 - includes FindingNotFoundError
        st.error("The requested finding could not be found in this project.")
        return
    finally:
        db.close()

    st.write(f"**Title:** {view.title}")
    st.write(f"**Category:** {view.category.value}")
    st.write(f"**Status:** {_status_label(view.status)}")
    st.write(f"**Document:** {view.document_filename or view.document_id or 'Not available'}")
    st.write(f"**Analysis:** {view.analysis_id}")
    st.write(f"**Workflow run:** {view.workflow_run_id or 'Not available'}")
    st.write(f"**Standard:** {view.standard_edition}")
    st.write(f"**ISO requirements:** {', '.join(view.requirement_refs) or 'None'}")
    if isinstance(view.confidence, (int, float)):
        st.write(f"**Confidence:** {view.confidence:.2f}")
    st.write(f"**Created:** {_fmt_dt(view.created_at)}")
    st.write(f"**Updated:** {_fmt_dt(view.updated_at)}")

    with st.expander("Description and justification"):
        st.write(view.description)
        st.markdown("**Justification**")
        st.write(view.justification)

    st.markdown("**Evidence**")
    if not view.evidence:
        st.caption("No evidence references are attached to this finding.")
    else:
        st.dataframe(evidence_rows(view, locations), use_container_width=True, hide_index=True)
        st.caption(
            "Offsets are absolute document offsets. Page/section coordinates are "
            "shown only when they are genuinely available; otherwise only the "
            "source fragment is referenced."
        )

    with st.expander("Review history"):
        if not history:
            st.caption("No human review decisions have been recorded yet.")
        else:
            st.dataframe(history_rows(history), use_container_width=True, hide_index=True)

    _render_actions(trusted, project, finding_id, allowed)


def _render_actions(trusted, project, finding_id: str, allowed) -> None:
    st.markdown("**Review action**")
    if not allowed:
        st.info("You have no permitted actions for this finding.")
        return

    labels = {f"{_status_label(s)} ({s.value})": s for s in allowed}
    action_label = st.selectbox("Decision", list(labels.keys()), key="fr_action")
    comment = st.text_area("Reviewer comment (optional)", key="fr_comment")
    confirmed = st.checkbox("I confirm this decision", key="fr_confirm")

    if not st.button("Apply decision", key="fr_apply", disabled=not confirmed):
        return
    if not confirmed:
        st.warning("Please confirm the decision before applying it.")
        return

    new_status = labels[action_label]
    db = _open_db()
    try:
        updated = FindingsService.transition_status(
            db,
            trusted.context,
            project.id,
            finding_id,
            new_status,
            comment=comment.strip() or None,
        )
        db.commit()
    except UnauthorizedActionError:
        db.rollback()
        st.error(GENERIC_ACCESS_ERROR)
        return
    except FindingStatusChangeError as exc:
        db.rollback()
        st.error(f"Invalid decision: {exc}")
        return
    except Exception:  # noqa: BLE001 - never expose internals
        db.rollback()
        st.error(GENERIC_SAVE_ERROR)
        return
    finally:
        db.close()

    st.success(f"Finding moved to {_status_label(updated.status)}.")
    st.rerun()


def render_findings_review(trusted, project) -> None:
    """Render the Findings Review section for a trusted session and project."""

    if project is None:
        st.warning("Select an accessible project to continue.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    view = st.radio(
        "Findings view",
        ["List", "Details"],
        key="findings_view",
        horizontal=True,
    )
    if view == "Details":
        _render_details(trusted, project)
    else:
        _render_list(trusted, project)


__all__ = [
    "evidence_rows",
    "finding_rows",
    "history_rows",
    "render_findings_review",
]