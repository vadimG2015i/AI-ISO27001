"""Risk Register UI (TASK 6.3.1).

Presentation layer only. All reads, RBAC, lifecycle transitions and audit go
through :class:`~iso_assistant.services.risk_assessment_service.RiskAssessmentService`.
No direct SQL, no UserContext construction, no LLM involvement.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import streamlit as st

from iso_assistant.constants import Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.risk.contracts import (
    ActionPriority,
    CriterionRuleType,
    GovernanceStatus,
    ImplementationStatus,
    ReviewFrequency,
    ReviewTaskStatus,
    ReviewType,
    RiskLevel,
    RiskLifecycleStatus,
    RiskAcceptanceDecisionStatus,
    TreatmentActionStatus,
    TreatmentEffectivenessResult,
    TreatmentOption,
)
from iso_assistant.risk.profiles import list_profiles
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.services.risk_governance_service import RiskGovernanceService

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "Risks could not be loaded."
GENERIC_SAVE_ERROR = "The risk could not be saved. Please try again."

_TREATMENT_LABELS = {option.value: option.value for option in TreatmentOption}
_STATUS_LABELS = {status.value: status.value for status in RiskLifecycleStatus}
_LEVEL_LABELS = {level.value: level.value for level in RiskLevel}
_ACTION_STATUS_LABELS = {s.value: s.value for s in TreatmentActionStatus}
_ACTION_PRIORITY_LABELS = {p.value: p.value for p in ActionPriority}
_REVIEW_FREQUENCY_LABELS = {f.value: f.value for f in ReviewFrequency}
_REVIEW_TYPE_LABELS = {t.value: t.value for t in ReviewType}
_EFFECTIVENESS_LABELS = {r.value: r.value for r in TreatmentEffectivenessResult}
_ACCEPTANCE_DECISION_LABELS = {
    s.value: s.value for s in RiskAcceptanceDecisionStatus
}


def _open_db():
    return SessionLocal()


def _fmt_dt(value) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def _parse_int(raw: str) -> int | None:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def _parse_date(raw: str):
    try:
        return datetime.fromisoformat(str(raw).strip())
    except (TypeError, ValueError):
        return None


def risk_rows(summaries) -> list[dict[str, Any]]:
    """Build the risk register table rows (pure)."""

    return [
        {
            "Risk ID": s.risk_id,
            "Title": s.title,
            "Category": s.risk_category,
            "Initial risk": s.inherent_risk_level or "not assessed",
            "Current risk": s.current_risk_level or "not assessed",
            "Residual risk": s.residual_risk_level or "not assessed",
            "Residual confidence": s.residual_confidence,
            "Effectiveness": s.treatment_effectiveness_result,
            "Acceptance": s.acceptance_status,
            "Acceptance review": "yes" if s.acceptance_review_required else "no",
            "Treatment progress": f"{s.treatment_progress}%",
            "Treatment status": s.treatment_status,
            "Treatment owner": s.treatment_owner_id or "unassigned",
            "Next review": _fmt_dt(s.next_review_at),
            "Review status": "overdue" if s.review_overdue else ("due" if s.review_required else "scheduled"),
            "Overdue indicator": "yes" if s.overdue_actions else "no",
            "Linked findings": s.source_finding_count,
        }
        for s in summaries
    ]


def action_rows(actions) -> list[dict[str, Any]]:
    return [
        {
            "Action ID": a.action_id,
            "Name": a.name,
            "Type": a.action_type,
            "Owner": a.responsible_user_id or "unassigned",
            "Due": _fmt_dt(a.due_date),
            "Status": a.status,
            "Progress": f"{a.progress_percent}%",
            "Overdue": "yes" if a.overdue else "no",
            "Blocked reason": a.blocked_reason or "—",
        }
        for a in actions
    ]


def review_record_rows(records) -> list[dict[str, Any]]:
    return [
        {
            "Review ID": r.review_record_id,
            "Date": _fmt_dt(r.review_date),
            "Type": r.review_type,
            "Reviewer": r.reviewer_id,
            "Previous level": r.previous_risk_level or "—",
            "New level": r.new_risk_level or "—",
            "Decision": r.decision,
            "Comment": r.comment,
        }
        for r in records
    ]


def notification_rows(notifications) -> list[dict[str, Any]]:
    return [
        {
            "Notification ID": n.notification_id,
            "Type": n.notification_type,
            "Title": n.title,
            "Recipient": n.recipient_id,
            "Status": n.status,
            "Created": _fmt_dt(n.created_at),
        }
        for n in notifications
    ]


def escalation_rows(escalations) -> list[dict[str, Any]]:
    return [
        {
            "Escalation ID": e.escalation_id,
            "Reason": e.reason,
            "Recipient": e.recipient_id,
            "Status": e.status,
            "Created": _fmt_dt(e.created_at),
        }
        for e in escalations
    ]


def comparison_rows(comparison) -> list[dict[str, Any]]:
    return [
        {
            "Assessment": label,
            "Likelihood": values.get("likelihood"),
            "Impact": values.get("impact"),
            "Level": values.get("level") or "not assessed",
        }
        for label, values in (
            ("Initial", comparison["initial"]),
            ("Current", comparison["current"]),
            ("Residual", comparison["residual"]),
        )
    ]


def treatment_rows(view) -> list[dict[str, Any]]:
    return [
        {
            "Treatment ID": t.treatment_id,
            "Option": t.treatment_option,
            "Plan": t.treatment_plan,
            "Responsible": t.responsible_user_id or "unassigned",
            "Due": _fmt_dt(t.due_date),
            "Implementation": t.implementation_status,
            "Residual level": t.residual_risk_level or "not estimated",
        }
        for t in view.treatments
    ]


def review_rows(view) -> list[dict[str, Any]]:
    return [
        {
            "Review ID": r.review_id,
            "Reviewer": r.reviewer_id,
            "From": r.previous_state,
            "To": r.new_state,
            "Decision": r.decision,
            "Comment": r.comment,
            "Reviewed": _fmt_dt(r.reviewed_at),
        }
        for r in view.reviews
    ]


def history_rows(entries) -> list[dict[str, Any]]:
    return [
        {
            "Type": e.entry_type,
            "Timestamp": _fmt_dt(e.timestamp),
            "Actor": e.actor_user_id,
            "Action": e.action,
            "Detail": e.detail,
        }
        for e in entries
    ]


def _render_list(trusted, project) -> None:
    st.subheader("Risk register")
    db = _open_db()
    try:
        summaries = RiskAssessmentService.list_risks(db, trusted.context, project.id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if not summaries:
        st.info("No risks have been created for this project yet.")
        return

    st.dataframe(risk_rows(summaries), use_container_width=True, hide_index=True)
    ids = [s.risk_id for s in summaries]
    selected = st.selectbox("Open risk", ids, key="risk_open")
    st.session_state["risk_selected_id"] = selected
    st.button(
        "View risk",
        key="risk_view",
        on_click=lambda: st.session_state.update(risk_view="Detail"),
    )


def _render_create(trusted, project) -> None:
    st.subheader("Create risk")
    title = st.text_input("Title", key="risk_title").strip()
    category = st.text_input("Category", key="risk_category").strip()
    description = st.text_input("Description", key="risk_description")
    owner = st.text_input("Risk owner id (optional)", key="risk_owner").strip() or None
    finding_ids_raw = st.text_input(
        "Source finding ids (comma-separated, optional)", key="risk_findings"
    )
    profiles = list_profiles()
    labels = {f"{p.profile_id} v{p.version}": p for p in profiles}
    selected_profile = st.selectbox("Methodology", list(labels.keys()), key="risk_profile")
    st.caption(
        "The bundled 5x5 profile is an example for demonstration, not an "
        "ISO-mandated matrix."
    )

    if not st.button("Create risk", type="primary", key="risk_create"):
        return
    if not title:
        st.error("A title is required.")
        return

    profile = labels[selected_profile]
    finding_ids = [part.strip() for part in finding_ids_raw.split(",") if part.strip()]
    db = _open_db()
    try:
        view = RiskAssessmentService.create_risk(
            db,
            trusted.context,
            project.id,
            title=title,
            description=description,
            risk_category=category,
            source_finding_ids=finding_ids,
            risk_owner_id=owner,
            methodology_id=profile.profile_id,
            methodology_version=profile.version,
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

    st.success(f"Risk created ({view.risk_id}).")
    st.session_state["risk_selected_id"] = view.risk_id
    st.session_state["risk_view_requested"] = "Detail"
    st.rerun()


def _selected_risk(db, user_context, project) -> Any | None:
    summaries = RiskAssessmentService.list_risks(db, user_context, project.id)
    if not summaries:
        st.info("Create a risk first.")
        return None
    ids = [s.risk_id for s in summaries]
    selected = st.selectbox("Risk", ids, key="risk_action_select")
    return RiskAssessmentService.get_risk(db, user_context, project.id, selected)


def _render_actions(trusted, project) -> None:
    st.subheader("Assess and treat")
    db = _open_db()
    try:
        view = _selected_risk(db, trusted.context, project)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if view is None:
        return

    st.write(f"**Status:** {view.treatment_status}")
    st.write(
        "**Assessment:** "
        + (
            f"L={view.likelihood} I={view.impact} level={view.inherent_risk_level}"
            if view.likelihood is not None
            else "not assessed"
        )
    )

    likelihood = _parse_int(st.text_input("Likelihood (1-5)", key="risk_likelihood"))
    impact = _parse_int(st.text_input("Impact (1-5)", key="risk_impact"))
    if st.button("Assess risk", key="risk_assess") and likelihood is not None and impact is not None:
        db = _open_db()
        try:
            RiskAssessmentService.assess_risk(
                db,
                trusted.context,
                project.id,
                view.risk_id,
                likelihood=likelihood,
                impact=impact,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Risk assessed.")
        st.rerun()
        return

    st.markdown("**Treatment**")
    option_label = st.selectbox(
        "Option", list(_TREATMENT_LABELS.keys()), key="risk_option"
    )
    plan = st.text_input("Treatment plan", key="risk_plan")
    residual_l = _parse_int(
        st.text_input("Expected residual likelihood (optional)", key="risk_res_l")
    )
    residual_i = _parse_int(
        st.text_input("Expected residual impact (optional)", key="risk_res_i")
    )
    if st.button("Save treatment plan", key="risk_plan_save") and plan:
        db = _open_db()
        try:
            RiskAssessmentService.create_treatment_plan(
                db,
                trusted.context,
                project.id,
                view.risk_id,
                treatment_option=TreatmentOption(option_label),
                treatment_plan=plan,
                expected_residual_likelihood=residual_l,
                expected_residual_impact=residual_i,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Treatment plan saved.")
        st.rerun()
        return

    if view.treatments:
        treatment_ids = [t.treatment_id for t in view.treatments]
        selected_treatment = st.selectbox("Treatment", treatment_ids, key="risk_treatment")
        if st.button("Start treatment", key="risk_start"):
            db = _open_db()
            try:
                RiskAssessmentService.update_treatment_progress(
                    db,
                    trusted.context,
                    project.id,
                    view.risk_id,
                    selected_treatment,
                    implementation_status=ImplementationStatus.IN_PROGRESS,
                )
                db.commit()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()
            st.success("Treatment started.")
            st.rerun()
            return

    if view.treatment_status == RiskLifecycleStatus.IN_PROGRESS.value and st.button(
        "Submit for review", key="risk_submit"
    ):
        db = _open_db()
        try:
            RiskAssessmentService.submit_for_review(
                db, trusted.context, project.id, view.risk_id
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Submitted for review.")
        st.rerun()
        return

    if view.treatment_status == RiskLifecycleStatus.PENDING_REVIEW.value:
        decision = st.selectbox(
            "Review decision", ["TREATED", "REWORK"], key="risk_decision"
        )
        comment = st.text_input("Review comment", key="risk_review_comment")
        if st.button("Record review", key="risk_review"):
            db = _open_db()
            try:
                RiskAssessmentService.review_treatment(
                    db,
                    trusted.context,
                    project.id,
                    view.risk_id,
                    decision=decision,
                    comment=comment,
                )
                db.commit()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()
            st.success("Review recorded.")
            st.rerun()
            return

    acceptance_comment = st.text_input("Acceptance justification", key="risk_accept_comment")
    if st.button("Accept risk", key="risk_accept") and acceptance_comment.strip():
        db = _open_db()
        try:
            RiskAssessmentService.accept_risk(
                db,
                trusted.context,
                project.id,
                view.risk_id,
                comment=acceptance_comment,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Risk accepted.")
        st.rerun()
        return

    close_comment = st.text_input("Closure comment", key="risk_close_comment")
    if st.button("Close risk", key="risk_close") and close_comment.strip():
        db = _open_db()
        try:
            RiskAssessmentService.close_risk(
                db,
                trusted.context,
                project.id,
                view.risk_id,
                comment=close_comment,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Risk closed.")
        st.rerun()


def _load_detail(db, trusted, project, risk_id):
    view = RiskAssessmentService.get_risk(db, trusted.context, project.id, risk_id)
    history = RiskAssessmentService.get_risk_history(
        db, trusted.context, project.id, risk_id
    )
    actions = RiskAssessmentService.list_treatment_actions(
        db, trusted.context, project.id, risk_id
    )
    progress = RiskAssessmentService.get_treatment_progress(
        db, trusted.context, project.id, risk_id
    )
    review_records = RiskAssessmentService.list_risk_reviews(
        db, trusted.context, project.id, risk_id
    )
    residual_history = RiskAssessmentService.get_residual_risk_history(
        db, trusted.context, project.id, risk_id
    )
    comparison = RiskAssessmentService.compare_initial_and_residual_risk(
        db, trusted.context, project.id, risk_id
    )
    notifications = RiskAssessmentService.list_notifications(
        db, trusted.context, project.id
    )
    escalations = RiskAssessmentService.list_escalations(
        db, trusted.context, project.id, risk_id
    )
    return view, history, actions, progress, review_records, residual_history, comparison, notifications, escalations


def _render_detail(trusted, project) -> None:
    st.subheader("Risk detail")
    risk_id = st.session_state.get("risk_selected_id")
    if not risk_id:
        st.info("Select a risk from the register to inspect it.")
        return

    db = _open_db()
    try:
        (
            view,
            history,
            actions,
            progress,
            review_records,
            residual_history,
            comparison,
            notifications,
            escalations,
        ) = _load_detail(db, trusted, project, risk_id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error("The requested risk could not be found in this project.")
        return
    finally:
        db.close()

    st.write(f"**Title:** {view.title}")
    st.write(f"**Category:** {view.risk_category or '—'}")
    st.write(f"**Status:** {view.treatment_status}")
    st.write(f"**Owner:** {view.risk_owner_id or 'unassigned'}")
    st.write(f"**Methodology:** {view.assessment_methodology_id} v{view.assessment_methodology_version}")
    st.write(
        "**Initial risk:** "
        + (
            f"{view.inherent_risk_level} (L={view.likelihood}, I={view.impact})"
            if view.inherent_risk_level
            else "not assessed"
        )
    )
    st.write(
        "**Current risk:** "
        + (
            f"{view.current_risk_level} (L={view.current_likelihood}, I={view.current_impact})"
            if view.current_risk_level
            else "not assessed"
        )
    )
    st.write(
        "**Residual risk:** "
        + (
            f"{view.residual_risk_level} (L={view.residual_likelihood}, I={view.residual_impact})"
            if view.residual_risk_level
            else "not assessed"
        )
    )
    st.write(f"**Treatment progress:** {progress.progress_percent}%")
    st.write(f"**Next review:** {_fmt_dt(view.next_review_at)}")
    st.write("**Source findings:** " + (", ".join(view.source_finding_ids) or "none"))

    st.markdown("**Treatment actions**")
    if actions:
        st.dataframe(action_rows(actions), use_container_width=True, hide_index=True)
    else:
        st.caption("No treatment actions have been created.")
    action_name = st.text_input("New action name", key="action_name")
    action_type = st.selectbox(
        "Action type", list(_TREATMENT_LABELS.keys()), key="action_type"
    )
    action_owner = st.text_input("Action owner id", key="action_owner").strip() or None
    action_due = st.text_input("Action due (YYYY-MM-DD)", key="action_due")
    if st.button("Create action", key="action_create") and action_name:
        db = _open_db()
        try:
            RiskAssessmentService.create_treatment_action(
                db,
                trusted.context,
                project.id,
                risk_id,
                name=action_name,
                action_type=TreatmentOption(action_type),
                responsible_user_id=action_owner,
                due_date=_parse_date(action_due),
                priority=ActionPriority.MEDIUM,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Treatment action created.")
        st.rerun()
        return

    if actions:
        selected_action = st.selectbox(
            "Action", [a.action_id for a in actions], key="selected_action"
        )
        new_status = st.selectbox(
            "Action status",
            list(_ACTION_STATUS_LABELS.keys()),
            key="action_status",
        )
        action_comment = st.text_input("Action comment", key="action_comment")
        blocked_reason = st.text_input("Blocked reason", key="action_blocked_reason")
        if st.button("Update action status", key="action_status_save"):
            db = _open_db()
            try:
                RiskAssessmentService.transition_treatment_action(
                    db,
                    trusted.context,
                    project.id,
                    risk_id,
                    selected_action,
                    new_status=TreatmentActionStatus(new_status),
                    comment=action_comment,
                    blocked_reason=blocked_reason,
                )
                db.commit()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()
            st.success("Treatment action updated.")
            st.rerun()
            return

    st.markdown("**Reviews**")
    if review_records:
        st.dataframe(
            review_record_rows(review_records),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No review records have been created.")
    frequency = st.selectbox(
        "Review frequency",
        list(_REVIEW_FREQUENCY_LABELS.keys()),
        key="review_frequency",
    )
    review_owner = st.text_input("Review owner id", key="review_owner").strip() or None
    if st.button("Schedule review", key="review_schedule"):
        db = _open_db()
        try:
            RiskAssessmentService.schedule_risk_review(
                db,
                trusted.context,
                project.id,
                risk_id,
                frequency=ReviewFrequency(frequency),
                review_owner_id=review_owner,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Review scheduled.")
        st.rerun()
        return

    review_type = st.selectbox(
        "Review type", list(_REVIEW_TYPE_LABELS.keys()), key="review_type"
    )
    review_comment = st.text_input("Review comment", key="review_comment")
    review_decision = st.text_input("Review decision", key="review_decision")
    if st.button("Perform review", key="review_perform"):
        db = _open_db()
        try:
            RiskAssessmentService.perform_risk_review(
                db,
                trusted.context,
                project.id,
                risk_id,
                review_type=ReviewType(review_type),
                comment=review_comment,
                decision=review_decision,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Review recorded.")
        st.rerun()
        return

    st.markdown("**Residual risk**")
    st.dataframe(comparison_rows(comparison), use_container_width=True, hide_index=True)
    if residual_history:
        st.dataframe(
            review_record_rows(residual_history),
            use_container_width=True,
            hide_index=True,
        )
    residual_l = _parse_int(st.text_input("Residual likelihood", key="res_l"))
    residual_i = _parse_int(st.text_input("Residual impact", key="res_i"))
    residual_justification = st.text_input(
        "Residual justification", key="res_justification"
    )
    if (
        st.button("Assess residual risk", key="res_assess")
        and residual_l is not None
        and residual_i is not None
    ):
        db = _open_db()
        try:
            RiskAssessmentService.assess_residual_risk(
                db,
                trusted.context,
                project.id,
                risk_id,
                likelihood=residual_l,
                impact=residual_i,
                justification=residual_justification,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Residual risk assessed.")
        st.rerun()
        return

    st.markdown("**Notifications & escalations**")
    if notifications:
        st.dataframe(
            notification_rows(notifications),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No notifications have been generated.")
    if escalations:
        st.dataframe(
            escalation_rows(escalations),
            use_container_width=True,
            hide_index=True,
        )
    escalation_reason = st.text_input("Escalation reason", key="escalation_reason")
    escalation_recipient = st.text_input(
        "Escalation recipient id", key="escalation_recipient"
    )
    if st.button("Escalate", key="escalation_create") and escalation_reason:
        db = _open_db()
        try:
            RiskAssessmentService.create_escalation(
                db,
                trusted.context,
                project.id,
                risk_id,
                reason=escalation_reason,
                recipient_id=escalation_recipient or view.risk_owner_id or view.created_by,
            )
            db.commit()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
        st.success("Escalation recorded.")
        st.rerun()
        return

    st.markdown("**History**")
    if history:
        st.dataframe(history_rows(history), use_container_width=True, hide_index=True)
    else:
        st.caption("No history is available.")


def _render_review_queue(trusted, project) -> None:
    db = _open_db()
    try:
        queue = RiskAssessmentService.review_queue(
            db, trusted.context, project.id
        )
        tasks = RiskAssessmentService.list_review_tasks(
            db, trusted.context, project.id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    cols = st.columns(4)
    cols[0].metric("Overdue reviews", len(queue["overdue_review"]))
    cols[1].metric("Reassessment", len(queue["reassessment_required"]))
    cols[2].metric("Open triggers", len(queue["open_triggers"]))
    cols[3].metric("Open review tasks", len(queue["open_reviews"]))
    for key, title in (
        ("overdue_review", "Overdue reviews"),
        ("reassessment_required", "Reassessment required"),
        ("acceptance_review_required", "Acceptance review"),
        ("ineffective_treatment", "Ineffective treatment"),
        ("residual_above_acceptance", "Residual above acceptance"),
        ("missing_evidence", "Missing evidence"),
        ("overdue_treatment", "Overdue treatment"),
        ("ownerless_risk", "Ownerless risk"),
        ("pending_approval", "Pending approval"),
        ("open_triggers", "Open reassessment triggers"),
        ("open_reviews", "Open review tasks"),
    ):
        with st.expander(f"{title} ({len(queue[key])})"):
            if queue[key]:
                st.dataframe(queue[key], use_container_width=True, hide_index=True)
            else:
                st.caption("None.")
    st.dataframe(
        [
            {
                "Review": task.review_id,
                "Risk": task.risk_id,
                "Type": task.review_type,
                "Status": task.status,
                "Owner": task.owner_id or "unassigned",
                "Due": _fmt_dt(task.due_at),
                "Decision": task.decision,
            }
            for task in tasks
        ],
        use_container_width=True,
        hide_index=True,
    )
    with st.form("schedule_review_form"):
        risk_id = st.text_input("Risk id", key="schedule_risk")
        owner_id = st.text_input("Review owner", key="schedule_owner")
        review_type = st.selectbox(
            "Review type",
            [item.value for item in ReviewType],
            key="schedule_type",
        )
        due_raw = st.text_input(
            "Due (YYYY-MM-DD HH:MM:SS)", key="schedule_due"
        )
        reason = st.text_area("Reason", key="schedule_reason")
        if st.form_submit_button("Schedule review"):
            db = _open_db()
            try:
                RiskAssessmentService.schedule_review(
                    db,
                    trusted.context,
                    project.id,
                    risk_id,
                    review_type=ReviewType(review_type),
                    owner_id=owner_id,
                    due_at=_parse_date(due_raw),
                    reason=reason,
                )
                db.commit()
                st.success("Review scheduled.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    open_tasks = [
        task
        for task in tasks
        if task.status
        in {
            ReviewTaskStatus.PLANNED.value,
            ReviewTaskStatus.IN_PROGRESS.value,
            ReviewTaskStatus.RETURNED.value,
        }
    ]
    if not open_tasks:
        return
    task_id = st.selectbox(
        "Open review task",
        [task.review_id for task in open_tasks],
        key="open_review_task",
    )
    action = st.selectbox(
        "Review action",
        ["Start", "Complete", "Return", "Reschedule"],
        key="review_action",
    )
    with st.form("review_task_action_form"):
        decision = st.text_input("Decision", key="review_decision")
        comment = st.text_area("Comment", key="review_comment")
        next_raw = st.text_input(
            "Next review (YYYY-MM-DD HH:MM:SS)", key="review_next"
        )
        due_raw = st.text_input(
            "New due (YYYY-MM-DD HH:MM:SS)", key="review_new_due"
        )
        if st.form_submit_button("Apply review action"):
            db = _open_db()
            try:
                selected = next(
                    task for task in open_tasks if task.review_id == task_id
                )
                if action == "Start":
                    RiskAssessmentService.start_review(
                        db,
                        trusted.context,
                        project.id,
                        selected.risk_id,
                        task_id,
                    )
                elif action == "Complete":
                    RiskAssessmentService.complete_review(
                        db,
                        trusted.context,
                        project.id,
                        selected.risk_id,
                        task_id,
                        decision=decision,
                        comment=comment,
                        next_review_at=_parse_date(next_raw),
                    )
                elif action == "Return":
                    RiskAssessmentService.return_review(
                        db,
                        trusted.context,
                        project.id,
                        selected.risk_id,
                        task_id,
                        reason=comment,
                    )
                else:
                    RiskAssessmentService.reschedule_review(
                        db,
                        trusted.context,
                        project.id,
                        selected.risk_id,
                        task_id,
                        due_at=_parse_date(due_raw),
                        reason=comment,
                    )
                db.commit()
                st.success("Review updated.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()


def _render_reassessment_triggers(trusted, project) -> None:
    db = _open_db()
    try:
        triggers = RiskAssessmentService.list_reassessment_triggers(
            db, trusted.context, project.id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()
    st.dataframe(
        [
            {
                "Trigger": item.trigger_id,
                "Risk": item.risk_id,
                "Event": item.event_type,
                "Source": f"{item.source_type}:{item.source_id}",
                "Status": item.status,
                "Reason": item.reason,
                "Created": _fmt_dt(item.created_at),
            }
            for item in triggers
        ],
        use_container_width=True,
        hide_index=True,
    )
    open_triggers = [
        item
        for item in triggers
        if item.status in {"OPEN", "ACKNOWLEDGED"}
    ]
    if not open_triggers:
        return
    trigger_id = st.selectbox(
        "Trigger",
        [item.trigger_id for item in open_triggers],
        key="trigger_select",
    )
    comment = st.text_input("Resolution", key="trigger_resolution")
    if st.button("Acknowledge trigger", key="trigger_ack"):
        db = _open_db()
        try:
            RiskAssessmentService.acknowledge_trigger(
                db,
                trusted.context,
                project.id,
                trigger_id,
                comment=comment,
            )
            db.commit()
            st.success("Trigger acknowledged.")
            st.rerun()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()
    if st.button("Resolve trigger", key="trigger_resolve"):
        db = _open_db()
        try:
            RiskAssessmentService.resolve_trigger(
                db,
                trusted.context,
                project.id,
                trigger_id,
                resolution=comment,
            )
            db.commit()
            st.success("Trigger resolved.")
            st.rerun()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
            return
        except Exception:  # noqa: BLE001
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
            return
        finally:
            db.close()


def _render_escalations(trusted, project) -> None:
    db = _open_db()
    try:
        escalations = RiskAssessmentService.escalation_queue(
            db, trusted.context, project.id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()
    st.dataframe(escalations, use_container_width=True, hide_index=True)


def _render_version_diff(history, key: str) -> None:
    if len(history) < 2:
        return
    labels = [f"{item.version} ({item.status})" for item in history]
    left = st.selectbox("Compare from", labels, key=f"{key}_diff_from")
    right = st.selectbox("Compare to", labels, index=1, key=f"{key}_diff_to")
    if left == right:
        return
    left_index = labels.index(left)
    right_index = labels.index(right)
    left_data = history[left_index].model_dump(mode="json")
    right_data = history[right_index].model_dump(mode="json")
    changed = {
        field: {"from": left_data.get(field), "to": right_data.get(field)}
        for field in sorted(set(left_data) | set(right_data))
        if left_data.get(field) != right_data.get(field)
    }
    st.write(changed or "No differences.")


def _render_governance_history(trusted, project, profiles, criteria, methodologies) -> None:
    if profiles:
        profile_key = st.selectbox(
            "Profile history key",
            sorted({item.profile_key for item in profiles}),
            key="gov_profile_history_key",
        )
        db = _open_db()
        try:
            history = RiskGovernanceService.profile_history(
                db, trusted.context, project.id, profile_key
            )
            linked = RiskGovernanceService.profile_linked_risks(
                db, trusted.context, project.id, history[-1].profile_id
            )
        finally:
            db.close()
        st.dataframe(
            [
                {
                    "Version": item.version,
                    "Status": item.status,
                    "Author": item.author_id,
                    "Approver": item.approver_id or "—",
                    "Effective": _fmt_dt(item.effective_from),
                }
                for item in history
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.write(f"Linked risks: {linked['linked_risk_count']}; previous decisions: {linked['previous_decision_count']}; awaiting reassessment: {len(linked['awaiting_reassessment'])}")
        _render_version_diff(history, "gov_profile_diff")

    if criteria:
        criterion_key = st.selectbox(
            "Criterion history key",
            sorted({item.criterion_key for item in criteria}),
            key="gov_criterion_history_key",
        )
        db = _open_db()
        try:
            history = RiskGovernanceService.criterion_history(
                db, trusted.context, project.id, criterion_key
            )
            linked = RiskGovernanceService.criterion_linked_risks(
                db, trusted.context, project.id, history[-1].criterion_id
            )
        finally:
            db.close()
        st.dataframe(
            [
                {
                    "Version": item.version,
                    "Status": item.status,
                    "Rule": item.rule_type,
                    "Value": item.rule_value,
                    "Approver": item.approver_id or "—",
                }
                for item in history
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.write(f"Linked risks: {linked['linked_risk_count']}; previous decisions: {linked['previous_decision_count']}; awaiting reassessment: {len(linked['awaiting_reassessment'])}")
        _render_version_diff(history, "gov_criterion_diff")

    if methodologies:
        methodology_id = st.selectbox(
            "Methodology history id",
            sorted({item.methodology_id for item in methodologies}),
            key="gov_method_history_id",
        )
        db = _open_db()
        try:
            history = RiskGovernanceService.methodology_history(
                db, trusted.context, project.id, methodology_id
            )
            linked = RiskGovernanceService.methodology_linked_risks(
                db, trusted.context, project.id, methodology_id
            )
        finally:
            db.close()
        st.dataframe(
            [
                {
                    "Version": item.version,
                    "Status": item.status,
                    "Active": "yes" if item.is_active else "no",
                    "Algorithm": item.algorithm_version,
                    "Approver": item.approver_id or "—",
                }
                for item in history
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.write(f"Linked risks: {linked['linked_risk_count']}; previous decisions: {linked['previous_decision_count']}; awaiting reassessment: {len(linked['awaiting_reassessment'])}")
        _render_version_diff(history, "gov_method_diff")


def _render_governance(trusted, project) -> None:
    db = _open_db()
    try:
        profiles = RiskGovernanceService.list_profiles(db, trusted.context, project.id)
        criteria = RiskGovernanceService.list_criteria(db, trusted.context, project.id)
        methodologies = RiskGovernanceService.list_methodologies(
            db, trusted.context, project.id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    st.dataframe(
        [
            {
                "Profile": item.profile_id,
                "Key": item.profile_key,
                "Version": item.version,
                "Name": item.name,
                "Status": item.status,
                "Approver": item.approver_id or "—",
            }
            for item in profiles
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.dataframe(
        [
            {
                "Criterion": item.criterion_id,
                "Key": item.criterion_key,
                "Version": item.version,
                "Rule": item.rule_type,
                "Value": item.rule_value,
                "Status": item.status,
            }
            for item in criteria
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.dataframe(
        [
            {
                "Methodology": item.methodology_version_id,
                "Id": item.methodology_id,
                "Version": item.version,
                "Active": "yes" if item.is_active else "no",
                "Status": item.status,
            }
            for item in methodologies
        ],
        use_container_width=True,
        hide_index=True,
    )

    _render_governance_history(trusted, project, profiles, criteria, methodologies)

    with st.form("create_profile_form"):
        profile_key = st.text_input("Profile key", key="gov_profile_key")
        version = st.text_input("Profile version", value="1.0", key="gov_profile_version")
        name = st.text_input("Profile name", key="gov_profile_name")
        scope = st.text_area("Scope", key="gov_profile_scope")
        description = st.text_area("Description", key="gov_profile_description")
        if st.form_submit_button("Create profile draft"):
            db = _open_db()
            try:
                RiskGovernanceService.create_profile(
                    db,
                    trusted.context,
                    project.id,
                    profile_key=profile_key,
                    version=version,
                    name=name,
                    scope=scope,
                    description=description,
                )
                db.commit()
                st.success("Profile draft created.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    if profiles:
        profile_id = st.selectbox(
            "Profile action target",
            [item.profile_id for item in profiles],
            key="gov_profile_target",
        )
        profile_action = st.selectbox(
            "Profile action",
            ["Submit", "Approve", "Reject", "Retire"],
            key="gov_profile_action",
        )
        profile_comment = st.text_input("Profile decision comment", key="gov_profile_comment")
        if st.button("Apply profile action", key="gov_profile_apply"):
            db = _open_db()
            try:
                if profile_action == "Submit":
                    RiskGovernanceService.submit_profile(
                        db, trusted.context, project.id, profile_id
                    )
                elif profile_action == "Approve":
                    RiskGovernanceService.approve_profile(
                        db,
                        trusted.context,
                        project.id,
                        profile_id,
                        comment=profile_comment,
                    )
                elif profile_action == "Reject":
                    RiskGovernanceService.reject_profile(
                        db,
                        trusted.context,
                        project.id,
                        profile_id,
                        reason=profile_comment,
                    )
                else:
                    RiskGovernanceService.retire_profile(
                        db,
                        trusted.context,
                        project.id,
                        profile_id,
                        reason=profile_comment,
                    )
                db.commit()
                st.success("Profile updated.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    with st.form("create_criterion_form"):
        criterion_profile = st.selectbox(
            "Criterion profile",
            [item.profile_id for item in profiles],
            key="gov_criterion_profile",
        ) if profiles else st.text_input("Criterion profile id", key="gov_criterion_profile")
        criterion_key = st.text_input("Criterion key", key="gov_criterion_key")
        criterion_version = st.text_input(
            "Criterion version", value="1.0", key="gov_criterion_version"
        )
        meaning = st.text_area("Criterion meaning", key="gov_criterion_meaning")
        applicability = st.text_area("Applicability", key="gov_criterion_applicability")
        rule_type = st.selectbox(
            "Rule type",
            [item.value for item in CriterionRuleType],
            key="gov_criterion_rule_type",
        )
        rule_value = st.text_input("Rule value", key="gov_criterion_rule_value")
        basis = st.text_area("Basis", key="gov_criterion_basis")
        source = st.text_input("Source", key="gov_criterion_source")
        if st.form_submit_button("Create criterion draft"):
            db = _open_db()
            try:
                RiskGovernanceService.create_criterion(
                    db,
                    trusted.context,
                    project.id,
                    appetite_profile_id=criterion_profile,
                    criterion_key=criterion_key,
                    version=criterion_version,
                    meaning=meaning,
                    applicability=applicability,
                    rule_type=rule_type,
                    rule_value=rule_value,
                    basis=basis,
                    source=source,
                )
                db.commit()
                st.success("Criterion draft created.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    if criteria:
        criterion_id = st.selectbox(
            "Criterion action target",
            [item.criterion_id for item in criteria],
            key="gov_criterion_target",
        )
        criterion_action = st.selectbox(
            "Criterion action",
            ["Submit", "Approve", "Reject"],
            key="gov_criterion_action",
        )
        criterion_comment = st.text_input(
            "Criterion decision comment", key="gov_criterion_comment"
        )
        if st.button("Apply criterion action", key="gov_criterion_apply"):
            db = _open_db()
            try:
                if criterion_action == "Submit":
                    RiskGovernanceService.submit_criterion(
                        db, trusted.context, project.id, criterion_id
                    )
                elif criterion_action == "Approve":
                    RiskGovernanceService.approve_criterion(
                        db,
                        trusted.context,
                        project.id,
                        criterion_id,
                        comment=criterion_comment,
                    )
                else:
                    RiskGovernanceService.reject_criterion(
                        db,
                        trusted.context,
                        project.id,
                        criterion_id,
                        reason=criterion_comment,
                    )
                db.commit()
                st.success("Criterion updated.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    with st.form("create_methodology_form"):
        methodology_id = st.text_input("Methodology id", key="gov_method_id")
        methodology_version = st.text_input(
            "Methodology version", value="1.0", key="gov_method_version"
        )
        title = st.text_input("Methodology title", key="gov_method_title")
        likelihood_scale = st.text_area(
            "Likelihood scale JSON", value="{1: Rare, 2: Unlikely, 3: Possible, 4: Likely, 5: Almost certain}", key="gov_method_likelihood"
        )
        impact_scale = st.text_area(
            "Impact scale JSON", value="{1: Insignificant, 2: Minor, 3: Moderate, 4: Major, 5: Catastrophic}", key="gov_method_impact"
        )
        thresholds = st.text_area(
            "Thresholds JSON",
            value="[[4, LOW], [9, MEDIUM], [16, HIGH], [25, CRITICAL]]",
            key="gov_method_thresholds",
        )
        algorithm_version = st.text_input(
            "Algorithm version", value="1.0", key="gov_method_algorithm"
        )
        if st.form_submit_button("Create methodology draft"):
            db = _open_db()
            try:
                RiskGovernanceService.create_methodology(
                    db,
                    trusted.context,
                    project.id,
                    methodology_id=methodology_id,
                    version=methodology_version,
                    title=title,
                    likelihood_scale=json.loads(likelihood_scale),
                    impact_scale=json.loads(impact_scale),
                    thresholds=[
                        (int(item[0]), str(item[1]))
                        for item in json.loads(thresholds)
                    ],
                    algorithm_version=algorithm_version,
                )
                db.commit()
                st.success("Methodology draft created.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    if methodologies:
        methodology_id = st.selectbox(
            "Methodology action target",
            [item.methodology_version_id for item in methodologies],
            key="gov_method_target",
        )
        methodology_action = st.selectbox(
            "Methodology action",
            ["Submit", "Approve", "Reject"],
            key="gov_method_action",
        )
        methodology_comment = st.text_input(
            "Methodology decision comment", key="gov_method_comment"
        )
        if st.button("Apply methodology action", key="gov_method_apply"):
            db = _open_db()
            try:
                if methodology_action == "Submit":
                    RiskGovernanceService.submit_methodology(
                        db, trusted.context, project.id, methodology_id
                    )
                elif methodology_action == "Approve":
                    RiskGovernanceService.approve_methodology(
                        db,
                        trusted.context,
                        project.id,
                        methodology_id,
                        comment=methodology_comment,
                    )
                else:
                    RiskGovernanceService.reject_methodology(
                        db,
                        trusted.context,
                        project.id,
                        methodology_id,
                        reason=methodology_comment,
                    )
                db.commit()
                st.success("Methodology updated.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()


def _render_monitor(trusted, project) -> None:
    st.subheader("Risk monitoring")
    db = _open_db()
    try:
        summaries = RiskAssessmentService.list_risks(
            db, trusted.context, project.id
        )
        groups = RiskAssessmentService.monitor_risks(
            db, trusted.context, project.id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    cols = st.columns(4)
    cols[0].metric("Risks", len(summaries))
    cols[1].metric("Overdue actions", len(groups["overdue_actions"]))
    cols[2].metric("Blocked treatments", len(groups["blocked_treatments"]))
    cols[3].metric("Pending acceptance", len(groups["pending_acceptance"]))
    cols = st.columns(4)
    cols[0].metric("Ineffective", len(groups["ineffective_treatments"]))
    cols[1].metric(
        "Insufficient evidence", len(groups["insufficient_evidence"])
    )
    cols[2].metric(
        "Residual above acceptable",
        len(groups["residual_above_acceptable"]),
    )
    cols[3].metric(
        "Acceptance review", len(groups["acceptance_review_required"])
    )

    status = st.selectbox(
        "Treatment status filter",
        ["All"] + sorted({s.treatment_status for s in summaries}),
        key="risk_monitor_status",
    )
    owner = st.text_input("Owner filter", key="risk_monitor_owner").strip()
    filtered = [
        s
        for s in summaries
        if (status == "All" or s.treatment_status == status)
        and (not owner or (s.treatment_owner_id or "") == owner)
    ]
    st.dataframe(risk_rows(filtered), use_container_width=True, hide_index=True)
    for key, title in (
        ("overdue_actions", "Overdue actions"),
        ("blocked_treatments", "Blocked treatments"),
        ("missing_owner", "Treatments without owner"),
        ("ineffective_treatments", "Ineffective treatments"),
        ("insufficient_evidence", "Insufficient evidence"),
        ("residual_above_acceptable", "Residual above acceptable"),
        ("pending_acceptance", "Pending acceptance"),
        ("acceptance_review_required", "Acceptance requiring review"),
        ("overdue_effectiveness", "Overdue effectiveness reviews"),
    ):
        with st.expander(f"{title} ({len(groups[key])})"):
            if groups[key]:
                st.dataframe(groups[key], use_container_width=True, hide_index=True)
            else:
                st.caption("None.")

    review_tab, trigger_tab, escalation_tab, governance_tab = st.tabs(
        ["Review queue", "Reassessment triggers", "Escalations", "Appetite & criteria"]
    )
    with review_tab:
        _render_review_queue(trusted, project)
    with trigger_tab:
        _render_reassessment_triggers(trusted, project)
    with escalation_tab:
        _render_escalations(trusted, project)
    with governance_tab:
        _render_governance(trusted, project)


def _render_effectiveness_acceptance(trusted, project) -> None:
    st.subheader("Treatment effectiveness, residual risk and acceptance")
    db = _open_db()
    try:
        view = _selected_risk(db, trusted.context, project)
        if view is None:
            return
        effectiveness = RiskAssessmentService.list_treatment_effectiveness(
            db, trusted.context, project.id, view.risk_id
        )
        residual = RiskAssessmentService.list_residual_assessments(
            db, trusted.context, project.id, view.risk_id
        )
        decisions = RiskAssessmentService.list_acceptance_decisions(
            db, trusted.context, project.id, view.risk_id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    st.write(f"**Status:** {view.treatment_status}")
    st.write(f"**Residual:** {view.residual_risk_level or 'not assessed'}")
    st.write(f"**Residual confidence:** {view.residual_confidence}")
    st.write(f"**Acceptance:** {view.acceptance_status}")
    if view.treatments:
        treatment_id = st.selectbox(
            "Treatment",
            [t.treatment_id for t in view.treatments],
            key="eff_treatment",
        )
        with st.form("effectiveness_form"):
            result = st.selectbox(
                "Effectiveness result",
                list(_EFFECTIVENESS_LABELS),
                key="eff_result",
            )
            rationale = st.text_area("Effectiveness rationale", key="eff_rationale")
            evidence_raw = st.text_input(
                "Evidence ids (comma separated)", key="eff_evidence"
            )
            next_review = st.text_input(
                "Next review (YYYY-MM-DD HH:MM:SS)", key="eff_next"
            )
            follow_up = st.checkbox("Follow-up required", key="eff_followup")
            if st.form_submit_button("Record effectiveness"):
                try:
                    RiskAssessmentService.record_treatment_effectiveness(
                        db,
                        trusted.context,
                        project.id,
                        view.risk_id,
                        treatment_id,
                        result=TreatmentEffectivenessResult(result),
                        rationale=rationale,
                        evidence_ids=[
                            part.strip()
                            for part in evidence_raw.split(",")
                            if part.strip()
                        ],
                        next_review_at=_parse_date(next_review),
                        follow_up_required=follow_up,
                    )
                    db.commit()
                    st.success("Effectiveness recorded.")
                    st.rerun()
                except UnauthorizedActionError:
                    db.rollback()
                    st.error(GENERIC_ACCESS_ERROR)
                    return
                except Exception:  # noqa: BLE001
                    db.rollback()
                    st.error(GENERIC_SAVE_ERROR)
                    return
                finally:
                    db.close()

    with st.form("residual_form"):
        residual_l = _parse_int(st.text_input("Residual likelihood", key="res_l2"))
        residual_i = _parse_int(st.text_input("Residual impact", key="res_i2"))
        justification = st.text_area("Residual justification", key="res_just2")
        evidence_raw = st.text_input(
            "Residual evidence ids", key="res_evidence"
        )
        review_ids_raw = st.text_input(
            "Effectiveness review ids", key="res_reviews"
        )
        if st.form_submit_button("Assess residual risk"):
            try:
                RiskAssessmentService.assess_residual_risk(
                    db,
                    trusted.context,
                    project.id,
                    view.risk_id,
                    likelihood=residual_l,
                    impact=residual_i,
                    justification=justification,
                    evidence_ids=[
                        part.strip() for part in evidence_raw.split(",") if part.strip()
                    ],
                    effectiveness_review_ids=[
                        part.strip()
                        for part in review_ids_raw.split(",")
                        if part.strip()
                    ],
                )
                db.commit()
                st.success("Residual risk assessed.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    with st.form("acceptance_form"):
        criterion = st.text_input("Acceptance criterion", key="acc_criterion")
        acceptance_rationale = st.text_area(
            "Acceptance rationale", key="acc_rationale"
        )
        acceptable = st.checkbox(
            "Residual is acceptable under the criterion", key="acc_acceptable"
        )
        valid_until = st.text_input(
            "Valid until (YYYY-MM-DD HH:MM:SS)", key="acc_valid"
        )
        if st.form_submit_button("Submit for acceptance"):
            try:
                RiskAssessmentService.submit_risk_acceptance(
                    db,
                    trusted.context,
                    project.id,
                    view.risk_id,
                    acceptance_criterion=criterion,
                    rationale=acceptance_rationale,
                    residual_acceptable=acceptable,
                    valid_until=_parse_date(valid_until),
                )
                db.commit()
                st.success("Acceptance requested.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    if decisions and decisions[-1].status == (
        RiskAcceptanceDecisionStatus.PENDING.value
    ):
        pending = decisions[-1]
        decision = st.selectbox(
            "Acceptance decision",
            [
                RiskAcceptanceDecisionStatus.APPROVED.value,
                RiskAcceptanceDecisionStatus.REJECTED.value,
                RiskAcceptanceDecisionStatus.RETURNED.value,
            ],
            key="acc_decision",
        )
        comment = st.text_input("Decision comment", key="acc_comment")
        if st.button("Record acceptance decision", key="acc_decide"):
            db = _open_db()
            try:
                RiskAssessmentService.decide_risk_acceptance(
                    db,
                    trusted.context,
                    project.id,
                    view.risk_id,
                    pending.decision_id,
                    decision=RiskAcceptanceDecisionStatus(decision),
                    comment=comment,
                )
                db.commit()
                st.success("Acceptance decision recorded.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
                return
            except Exception:  # noqa: BLE001
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
                return
            finally:
                db.close()

    st.markdown("**Effectiveness history**")
    st.dataframe(
        [
            {
                "Review": item.review_id,
                "Treatment": item.treatment_id,
                "Result": item.result,
                "Reviewed": _fmt_dt(item.reviewed_at),
                "Reviewer": item.reviewer_id,
                "Evidence": ", ".join(item.evidence_ids) or "—",
                "Rationale": item.rationale,
            }
            for item in effectiveness
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.markdown("**Residual history**")
    st.dataframe(
        [
            {
                "Assessment": item.assessment_id,
                "Residual": item.residual_risk_level,
                "Confidence": item.confidence,
                "Assessed": _fmt_dt(item.assessed_at),
                "By": item.assessed_by,
                "Rationale": item.rationale,
            }
            for item in residual
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.markdown("**Acceptance history**")
    st.dataframe(
        [
            {
                "Decision": item.decision_id,
                "Status": item.status,
                "Residual": item.residual_risk_level or "—",
                "Acceptable": "yes" if item.residual_acceptable else "no",
                "Submitted": _fmt_dt(item.submitted_at),
                "Decided": _fmt_dt(item.decided_at),
                "Review required": "yes" if item.review_required else "no",
            }
            for item in decisions
        ],
        use_container_width=True,
        hide_index=True,
    )


def render_risk_register(trusted, project) -> None:
    """Render the Risk Register section for a trusted session and project."""

    if project is None:
        st.warning("Select an accessible project to continue.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    requested_view = st.session_state.pop("risk_view_requested", None)
    view = st.radio(
        "Risk view",
        ["List", "Create", "Assess & treat", "Effectiveness & acceptance", "Monitor", "Detail"],
        key="risk_view",
        horizontal=True,
    )
    if requested_view:
        view = requested_view
    if view == "Create":
        _render_create(trusted, project)
    elif view == "Assess & treat":
        _render_actions(trusted, project)
    elif view == "Effectiveness & acceptance":
        _render_effectiveness_acceptance(trusted, project)
    elif view == "Monitor":
        _render_monitor(trusted, project)
    elif view == "Detail":
        _render_detail(trusted, project)
    else:
        _render_list(trusted, project)


__all__ = [
    "action_rows",
    "comparison_rows",
    "escalation_rows",
    "history_rows",
    "notification_rows",
    "render_risk_register",
    "review_record_rows",
    "review_rows",
    "risk_rows",
    "treatment_rows",
]