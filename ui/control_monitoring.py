"""Operational control monitoring and management UI (TASK 7.4.3).

Presentation layer only. Reads, RBAC, lifecycle changes and audit are delegated
to :class:`ControlImplementationService` and the assessment service.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime, time
from typing import Any

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from iso_assistant.constants import Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.compliance_assessment_service import (
    ComplianceAssessmentService,
)
from iso_assistant.services.passage_evidence_service import PassageEvidenceService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.soa.implementation_service import ControlImplementationService
from iso_assistant.soa.models import EffectivenessResult, ImplementationStatus
from ui.control_monitoring_contracts import effectiveness_rows, implementation_rows

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "Control implementations could not be loaded."
GENERIC_SAVE_ERROR = "The control implementation could not be saved. Please try again."

_STATUS_LABELS = {status.value: status.value for status in ImplementationStatus}
_EFFECTIVENESS_LABELS = {item.value: item.value for item in EffectivenessResult}


def _open_db():
    return SessionLocal()


def _to_datetime(value: date | None) -> datetime | None:
    if value is None:
        return None
    return datetime.combine(value, time.min, tzinfo=UTC)


def _date_value(value: datetime | None) -> date | None:
    if value is None:
        return None
    try:
        return value.date()
    except (TypeError, ValueError):
        return None


def _parse_ids(raw: str) -> list[str]:
    return [item.strip() for item in str(raw).replace(",", " ").split() if item.strip()]


def _render_filters(rows) -> tuple[dict[str, Any], list]:
    statuses = ["All"] + sorted({row.implementation_status for row in rows})
    themes = ["All"] + sorted(
        {row.control_theme for row in rows if row.control_theme}
    )
    effectiveness = ["All"] + sorted(
        {row.latest_effectiveness_result for row in rows}
    )
    with st.sidebar:
        st.subheader("Filters")
        status = st.selectbox("Implementation status", statuses)
        owner = st.text_input("Owner user id (or 'unassigned')", value="")
        due_raw = st.date_input("Due before", value=None)
        result = st.selectbox("Effectiveness", effectiveness)
        theme = st.selectbox("SoA theme", themes)
        problems_only = st.checkbox("Only controls with problems", value=False)
    due_before = _to_datetime(due_raw)
    filtered = ControlImplementationService.filter_implementations(
        rows,
        status=None if status == "All" else status,
        owner_user_id=owner.strip() or None,
        due_before=due_before,
        effectiveness=None if result == "All" else result,
        problems_only=problems_only,
        soa_theme=None if theme == "All" else theme,
    )
    return {
        "status": status,
        "owner": owner.strip(),
        "due_before": due_before,
        "effectiveness": result,
        "theme": theme,
        "problems_only": problems_only,
    }, filtered


def _render_metrics(monitor, filtered) -> None:
    cols = st.columns(4)
    cols[0].metric("Controls", len(filtered))
    cols[1].metric("Ownerless", len(monitor.get("ownerless", [])))
    cols[2].metric("Overdue", len(monitor.get("overdue", [])))
    cols[3].metric("Blocked", len(monitor.get("blocked", [])))
    cols = st.columns(4)
    cols[0].metric("Stale evidence", len(monitor.get("stale_evidence", [])))
    cols[1].metric(
        "Missing effectiveness",
        len(monitor.get("missing_effectiveness", [])),
    )
    cols[2].metric("Ineffective", len(monitor.get("ineffective", [])))
    cols[3].metric(
        "Requires reassessment",
        len(monitor.get("requires_reassessment", [])),
    )
    cols = st.columns(4)
    cols[0].metric("Missing plan", len(monitor.get("missing_plan", [])))
    cols[1].metric(
        "Implemented without evidence",
        len(monitor.get("implemented_without_evidence", [])),
    )
    cols[2].metric(
        "Overdue effectiveness",
        len(monitor.get("overdue_effectiveness", [])),
    )
    cols[3].metric(
        "Requires review",
        len(monitor.get("requires_review", [])),
    )
    status_counts = Counter(row.implementation_status for row in filtered)
    st.dataframe(
        [
            {"Status": status, "Controls": count}
            for status, count in sorted(status_counts.items())
        ],
        use_container_width=True,
    )


def _render_effectiveness(db, trusted, project, control_id, implementation) -> None:
    st.subheader("Effectiveness review")
    latest = implementation.latest_effectiveness_result
    st.write(f"Latest result: {latest}")
    reviews = ControlImplementationService.list_effectiveness_reviews(
        db, project.id, control_id, trusted.context
    )
    if reviews:
        st.dataframe(effectiveness_rows(reviews), use_container_width=True)
    else:
        st.info("No effectiveness review has been recorded.")

    with st.form("effectiveness_review_form"):
        period_start = st.date_input("Review period start", value=None)
        period_end = st.date_input("Review period end", value=None)
        evidence_raw = st.text_area("Evidence ids (space or comma separated)")
        result = st.selectbox(
            "Result", list(_EFFECTIVENESS_LABELS), index=0
        )
        rationale = st.text_area("Rationale")
        deficiencies = st.text_area("Deficiencies")
        follow_up = st.checkbox("Follow-up required")
        next_review = st.date_input("Next review", value=None)
        submitted = st.form_submit_button("Record effectiveness review")
    if submitted:
        try:
            ControlImplementationService.record_effectiveness_review(
                db,
                project.id,
                control_id,
                review_period_start=_to_datetime(period_start),
                review_period_end=_to_datetime(period_end),
                evidence_ids=_parse_ids(evidence_raw),
                result=result,
                rationale=rationale,
                deficiencies=deficiencies,
                follow_up_required=follow_up,
                next_review_at=_to_datetime(next_review),
                user_context=trusted.context,
            )
            st.success("Effectiveness review recorded.")
            st.rerun()
        except (DomainValidationError, UnauthorizedActionError):
            st.error(GENERIC_SAVE_ERROR)
        except (TypeError, ValueError):
            st.error("Review period is invalid.")


def _render_detail(db, trusted, project, control_id) -> None:
    implementation = ControlImplementationService.get_implementation(
        db, project.id, control_id, trusted.context
    )
    if implementation is None:
        st.warning(
            "No operational implementation record exists for this control. "
            "Create one explicitly to begin tracking."
        )
        if st.button("Create implementation record"):
            try:
                ControlImplementationService.create_implementation(
                    db, project.id, control_id, trusted.context
                )
                st.success("Implementation record created.")
                st.rerun()
            except (DomainValidationError, UnauthorizedActionError):
                st.error(GENERIC_ACCESS_ERROR)
        return

    assessment = ComplianceAssessmentService.get_latest(
        db, project.id, control_id, trusted.context
    )
    stale = (
        ComplianceAssessmentService.is_stale(db, assessment)
        if assessment
        else None
    )
    cols = st.columns(4)
    cols[0].metric("Status", implementation.implementation_status)
    cols[1].metric("Owner", implementation.owner_user_id or "unassigned")
    cols[2].metric("Effectiveness", implementation.latest_effectiveness_result)
    cols[3].metric("Overdue", "yes" if implementation.overdue else "no")
    if assessment is None:
        st.info("No assessment snapshot exists for this control.")
    else:
        st.write(
            f"Assessment snapshot {assessment.snapshot_id} "
            f"(version {assessment.snapshot_version}); "
            f"stale: {'yes' if stale else 'no'}."
        )

    overview, evidence_tab, effectiveness_tab = st.tabs(
        ["Plan & status", "Evidence & links", "Effectiveness"]
    )
    with overview:
        with st.form("assign_owner_form"):
            owner = st.text_input(
                "Owner user id", value=implementation.owner_user_id or ""
            )
            rationale = st.text_area("Assignment rationale")
            if st.form_submit_button("Assign owner"):
                try:
                    ControlImplementationService.assign_owner(
                        db,
                        project.id,
                        control_id,
                        owner.strip(),
                        rationale,
                        trusted.context,
                    )
                    st.success("Owner assigned.")
                    st.rerun()
                except (DomainValidationError, UnauthorizedActionError):
                    st.error(GENERIC_SAVE_ERROR)

        with st.form("plan_form"):
            start = st.date_input(
                "Start date", value=_date_value(implementation.start_date)
            )
            target = st.date_input(
                "Target date", value=_date_value(implementation.target_date)
            )
            next_review = st.date_input(
                "Next review", value=_date_value(implementation.next_review_at)
            )
            if st.form_submit_button("Save plan"):
                try:
                    ControlImplementationService.update_plan(
                        db,
                        project.id,
                        control_id,
                        start_date=_to_datetime(start),
                        target_date=_to_datetime(target),
                        next_review_at=_to_datetime(next_review),
                        user_context=trusted.context,
                    )
                    st.success("Plan saved.")
                    st.rerun()
                except (DomainValidationError, UnauthorizedActionError):
                    st.error(GENERIC_SAVE_ERROR)

        with st.form("status_form"):
            status = st.selectbox(
                "New implementation status",
                list(_STATUS_LABELS),
                index=list(_STATUS_LABELS).index(
                    implementation.implementation_status
                )
                if implementation.implementation_status in _STATUS_LABELS
                else 0,
            )
            status_rationale = st.text_area(
                "Status rationale",
                value=implementation.implementation_rationale,
            )
            blocked_reason = st.text_input(
                "Blocked reason",
                value=implementation.blocked_reason or "",
            )
            if st.form_submit_button("Change status"):
                try:
                    ControlImplementationService.transition_status(
                        db,
                        project.id,
                        control_id,
                        status,
                        status_rationale,
                        blocked_reason.strip() or None,
                        trusted.context,
                    )
                    st.success("Status changed.")
                    st.rerun()
                except (DomainValidationError, UnauthorizedActionError):
                    st.error(GENERIC_SAVE_ERROR)

    with evidence_tab:
        links = PassageEvidenceService.list_for_control(
            db, project.id, control_id, trusted.context
        )
        if links:
            st.dataframe(
                [
                    {
                        "Evidence": item.evidence.evidence_id,
                        "Status": item.evidence.status,
                        "Source": item.evidence.source_status,
                        "Link review": item.link.review_status,
                        "Quote": item.evidence.source_quote,
                    }
                    for item in links
                ],
                use_container_width=True,
            )
        else:
            st.info("No passage evidence is linked to this control.")
        with st.form("link_evidence_form"):
            evidence_raw = st.text_area(
                "Evidence ids to link", value=", ".join(implementation.evidence_ids)
            )
            if st.form_submit_button("Update evidence links"):
                try:
                    ControlImplementationService.link_evidence(
                        db,
                        project.id,
                        control_id,
                        _parse_ids(evidence_raw),
                        trusted.context,
                    )
                    st.success("Evidence links updated.")
                    st.rerun()
                except (DomainValidationError, UnauthorizedActionError):
                    st.error(GENERIC_SAVE_ERROR)

        risks = RiskAssessmentService.list_risks(
            db, trusted.context, project.id
        )
        risk_titles = {risk.risk_id: risk.title for risk in risks}
        st.write("Linked risks:")
        st.write(
            [
                f"{risk_id}: {risk_titles.get(risk_id, 'unknown')}"
                for risk_id in implementation.linked_risk_ids
            ]
            or "No linked risks."
        )
        st.write("Linked Risk Treatment ids:")
        st.write(implementation.linked_treatment_ids or "No linked treatments.")

    with effectiveness_tab:
        _render_effectiveness(db, trusted, project, control_id, implementation)


def render_control_monitoring(trusted, project) -> None:
    st.header("Control implementation monitoring")
    if project is None:
        st.warning("Select an accessible project to continue.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    db = _open_db()
    try:
        rows = ControlImplementationService.list_implementations(
            db, project.id, trusted.context
        )
        monitor = ControlImplementationService.monitor(
            db, project.id, trusted.context
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except (DomainValidationError, SQLAlchemyError):
        st.error(GENERIC_LOAD_ERROR)
        return

    _filters, filtered = _render_filters(rows)
    _render_metrics(monitor, filtered)
    st.subheader("Controls")
    st.dataframe(implementation_rows(filtered), use_container_width=True)
    if not filtered:
        st.info("No controls match the current filters.")
        return
    control_id = st.selectbox(
        "Open control",
        [row.control_id for row in filtered],
    )
    if control_id:
        _render_detail(db, trusted, project, control_id)