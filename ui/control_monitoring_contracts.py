"""Pure UI contract helpers for control monitoring (TASK 7.4.3)."""

from __future__ import annotations

from typing import Any

from iso_assistant.soa.implementation_service import ControlImplementationService


def fmt_dt(value) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError):
        return "Not available"


def implementation_rows(rows) -> list[dict[str, Any]]:
    return [
        {
            "Control": item.control_id,
            "Title": item.control_title or "—",
            "SoA theme": item.control_theme or "—",
            "Status": item.implementation_status,
            "Owner": item.owner_user_id or "unassigned",
            "Target": fmt_dt(item.target_date),
            "Next review": fmt_dt(item.next_review_at),
            "Effectiveness": item.latest_effectiveness_result,
            "Evidence": len(item.evidence_ids),
            "Stale evidence": len(item.stale_evidence_ids),
            "Overdue": "yes" if item.overdue else "no",
            "Problems": "yes" if ControlImplementationService._has_problems(item) else "no",
        }
        for item in rows
    ]


def effectiveness_rows(reviews) -> list[dict[str, Any]]:
    return [
        {
            "Review": item.review_id,
            "Period start": fmt_dt(item.review_period_start),
            "Period end": fmt_dt(item.review_period_end),
            "Reviewed": fmt_dt(item.reviewed_at),
            "Reviewer": item.reviewer_id,
            "Result": item.result,
            "Evidence": ", ".join(item.evidence_ids) or "—",
            "Follow-up": "yes" if item.follow_up_required else "no",
            "Next review": fmt_dt(item.next_review_at),
            "Rationale": item.rationale,
            "Deficiencies": item.deficiencies or "—",
        }
        for item in reviews
    ]