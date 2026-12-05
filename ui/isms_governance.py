"""ISMS Objectives & Performance UI.

This page is intentionally thin: authorization, project isolation, validation,
state transitions and audit logging are enforced by the governance domain services.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from iso_assistant.constants import Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.governance.errors import ISMSGovernanceError
from iso_assistant.services.governance_facade import governance_services
from ui.isms_governance_extended import render_governance_extension


_ACCESS_ERROR = "You do not have access to the requested project or action."
_LOAD_ERROR = "ISMS governance information could not be loaded."
_SAVE_ERROR = "The governance change could not be saved. Please review the input and try again."


def _can(context, permission: Permission) -> bool:
    return context.has_permission(permission)


def render_isms_governance(trusted, project) -> None:
    st.title("ISMS Governance")
    st.caption("Objectives, measurable indicators, verified performance and traceable evidence")
    if project is None:
        st.info("Select a project to manage its ISMS objectives.")
        return

    render_governance_extension(trusted, project)

    db = SessionLocal()
    try:
        dashboard = governance_services.objectives.dashboard(db, trusted.context, project.id)
        objectives = governance_services.objectives.list_objectives(db, trusted.context, project.id)
    except UnauthorizedActionError:
        st.error(_ACCESS_ERROR)
        return
    except (SQLAlchemyError, ISMSGovernanceError):
        st.error(_LOAD_ERROR)
        return
    finally:
        db.close()

    columns = st.columns(5)
    for col, label, value in zip(
        columns,
        ("Objectives", "Active", "Overdue", "Metrics on target", "Awaiting verified data"),
        (dashboard.total_objectives, dashboard.active_objectives, dashboard.overdue_objectives,
         dashboard.metrics_on_target, dashboard.metrics_without_verified_data),
        strict=True,
    ):
        col.metric(label, value)

    if dashboard.metrics_off_target:
        st.warning(f"{dashboard.metrics_off_target} active metric(s) are currently below or outside their target.")
    if dashboard.metrics_without_verified_data:
        st.info("Unverified measurements are not used to report objective performance.")

    can_manage = _can(trusted.context, Permission.MANAGE_ISMS_GOVERNANCE)
    can_review = _can(trusted.context, Permission.REVIEW_ISMS_GOVERNANCE)
    tabs = st.tabs(["Objectives", "Create objective", "Objective workspace"])

    with tabs[0]:
        if not objectives:
            st.info("No objectives have been registered for this project yet.")
        else:
            st.dataframe(
                [
                    {"Code": o.objective_code, "Objective": o.title, "Owner": o.owner_user_id or "â€”",
                     "Priority": o.priority, "Status": o.status,
                     "Due": o.due_date.isoformat() if o.due_date else "â€”"}
                    for o in objectives
                ],
                use_container_width=True,
                hide_index=True,
            )
        if not can_manage:
            st.caption("You have read-only access to ISMS objectives.")

    with tabs[1]:
        if not can_manage:
            st.info("Your role does not permit creating objectives.")
        else:
            with st.form("isms_create_objective", clear_on_submit=True):
                code = st.text_input("Objective code", placeholder="ISMS-OBJ-001")
                title = st.text_input("Title")
                description = st.text_area("Description")
                outcome = st.text_area("Intended outcome")
                scope = st.text_input("Scope / organizational area")
                owner = st.text_input("Owner user ID", help="Must be an active member of this project")
                priority = st.selectbox("Priority", ["LOW", "MEDIUM", "HIGH", "CRITICAL"], index=1)
                start = st.date_input("Start date", value=date.today())
                due = st.date_input("Target due date", value=date.today() + timedelta(days=90))
                submitted = st.form_submit_button("Create draft objective", use_container_width=True)
            if submitted:
                db = SessionLocal()
                try:
                    governance_services.objectives.create_objective(
                        db, trusted.context, project.id, objective_code=code, title=title,
                        description=description, intended_outcome=outcome, scope=scope,
                        owner_user_id=owner.strip() or None, priority=priority,
                        start_date=start, due_date=due,
                    )
                    db.commit()
                    st.success("Draft objective created.")
                    st.rerun()
                except (DomainValidationError, UnauthorizedActionError) as exc:
                    db.rollback()
                    st.error(str(exc) if isinstance(exc, DomainValidationError) else _ACCESS_ERROR)
                except (SQLAlchemyError, ISMSGovernanceError):
                    db.rollback()
                    st.error(_SAVE_ERROR)
                finally:
                    db.close()

    with tabs[2]:
        if not objectives:
            st.info("Create an objective before opening its workspace.")
            return
        labels = {f"{o.objective_code} â€” {o.title}": o.id for o in objectives}
        selected_label = st.selectbox("Objective", list(labels), key="isms_objective_selector")
        objective_id = labels[selected_label]
        st.session_state["isms_objective_selected_id"] = objective_id

        db = SessionLocal()
        try:
            selected = next(o for o in objectives if o.id == objective_id)
            metrics = governance_services.objectives.list_metrics(db, trusted.context, project.id, objective_id)
            measurements = governance_services.objectives.list_measurements(db, trusted.context, project.id, objective_id)
            revisions = governance_services.objectives.list_revisions(db, trusted.context, project.id, objective_id)
            performance = [
                governance_services.objectives.performance_for_metric(db, trusted.context, project.id, objective_id, m.id)
                for m in metrics if m.is_active
            ]
        except UnauthorizedActionError:
            st.error(_ACCESS_ERROR)
            return
        except (SQLAlchemyError, ISMSGovernanceError):
            st.error(_LOAD_ERROR)
            return
        finally:
            db.close()

        st.subheader(selected.title)
        st.write(selected.description or "No description provided.")
        st.caption(f"Status: {selected.status} Â· Priority: {selected.priority} Â· Owner: {selected.owner_user_id or 'Unassigned'}")
        if can_review and selected.status == "DRAFT":
            if st.button("Approve and activate objective", key="isms_approve_objective"):
                db = SessionLocal()
                try:
                    governance_services.objectives.approve_objective(db, trusted.context, project.id, objective_id)
                    db.commit()
                    st.success("Objective approved and activated.")
                    st.rerun()
                except (DomainValidationError, UnauthorizedActionError, ISMSGovernanceError) as exc:
                    db.rollback()
                    st.error(str(exc) if isinstance(exc, DomainValidationError) else _ACCESS_ERROR)
                finally:
                    db.close()

        st.markdown("#### Performance indicators")
        if performance:
            st.dataframe(
                [{"Code": p.metric.metric_code, "Metric": p.metric.name,
                  "Evaluated value": p.evaluated_value if p.evaluated_value is not None else "â€”",
                  "Unit": p.metric.unit, "Target": f"{p.metric.target_operator} {p.metric.target_value:g}",
                  "Performance": p.performance_status}
                 for p in performance],
                use_container_width=True, hide_index=True,
            )
        else:
            st.info("No performance metrics have been defined yet.")

        if can_manage and selected.status in {"DRAFT", "ACTIVE"}:
            with st.expander("Add performance metric"):
                with st.form("isms_add_metric", clear_on_submit=True):
                    m_code = st.text_input("Metric code", key="isms_metric_code")
                    m_name = st.text_input("Metric name", key="isms_metric_name")
                    m_desc = st.text_area("Metric description", key="isms_metric_desc")
                    m_unit = st.text_input("Unit", value="%", key="isms_metric_unit")
                    baseline_known = st.checkbox("Baseline is known", value=False, key="isms_baseline_known")
                    m_baseline = st.number_input("Baseline", value=0.0, disabled=not baseline_known, key="isms_metric_baseline")
                    m_target = st.number_input("Target", value=95.0, key="isms_metric_target")
                    m_operator = st.selectbox("Target rule", ["AT_LEAST", "AT_MOST", "EQUALS"], key="isms_metric_operator")
                    m_frequency = st.selectbox("Measurement frequency", ["WEEKLY", "MONTHLY", "QUARTERLY", "ANNUALLY", "AD_HOC"], index=1, key="isms_metric_frequency")
                    m_aggregation = st.selectbox("Aggregation", ["LATEST", "AVERAGE", "SUM", "MIN", "MAX"], key="isms_metric_aggregation")
                    metric_submit = st.form_submit_button("Add metric")
                if metric_submit:
                    db = SessionLocal()
                    try:
                        governance_services.objectives.create_metric(
                            db, trusted.context, project.id, objective_id,
                            metric_code=m_code, name=m_name, unit=m_unit,
                            target_value=m_target, baseline_value=m_baseline if baseline_known else None,
                            description=m_desc, target_operator=m_operator,
                            frequency=m_frequency, aggregation=m_aggregation,
                        )
                        db.commit()
                        st.success("Performance metric added.")
                        st.rerun()
                    except (DomainValidationError, UnauthorizedActionError, ISMSGovernanceError) as exc:
                        db.rollback()
                        st.error(str(exc) if isinstance(exc, DomainValidationError) else _ACCESS_ERROR)
                    except SQLAlchemyError:
                        db.rollback()
                        st.error(_SAVE_ERROR)
                    finally:
                        db.close()

            active_metrics = [m for m in metrics if m.is_active]
            if selected.status == "ACTIVE" and active_metrics:
                st.markdown("#### Record measurement")
                with st.form("isms_record_measurement", clear_on_submit=True):
                    metric_labels = {f"{m.metric_code} â€” {m.name} ({m.unit})": m.id for m in active_metrics}
                    chosen_metric = st.selectbox("Metric", list(metric_labels))
                    measured_value = st.number_input("Measured value", value=0.0)
                    period_start = st.date_input("Period start", value=date.today().replace(day=1))
                    period_end = st.date_input("Period end", value=date.today())
                    measured_day = st.date_input("Measurement date", value=date.today())
                    source = st.selectbox("Source", ["MANUAL", "SYSTEM", "IMPORT", "AUDIT"])
                    evidence_ids = st.text_input("Evidence document IDs (comma-separated)")
                    notes = st.text_area("Notes")
                    record_submit = st.form_submit_button("Record measurement")
                if record_submit:
                    db = SessionLocal()
                    try:
                        ids = [part.strip() for part in evidence_ids.split(",") if part.strip()]
                        governance_services.objectives.record_measurement(
                            db, trusted.context, project.id, objective_id, metric_labels[chosen_metric],
                            measured_value=measured_value, period_start=period_start,
                            period_end=period_end,
                            measured_at=datetime.combine(measured_day, time(12), tzinfo=UTC),
                            source=source, notes=notes, evidence_document_ids=ids,
                        )
                        db.commit()
                        st.success("Measurement recorded; it will not affect reported performance until independently verified.")
                        st.rerun()
                    except (DomainValidationError, UnauthorizedActionError, ISMSGovernanceError) as exc:
                        db.rollback()
                        st.error(str(exc) if isinstance(exc, DomainValidationError) else _ACCESS_ERROR)
                    except SQLAlchemyError:
                        db.rollback()
                        st.error(_SAVE_ERROR)
                    finally:
                        db.close()

        with st.expander(f"Objective revision history ({len(revisions)} revision(s))"):
            st.dataframe(
                [{"Revision": r.revision_number, "Changed": r.created_at.strftime("%Y-%m-%d %H:%M"),
                  "Changed by": r.changed_by, "Reason": r.change_reason,
                  "Title": r.snapshot.get("title", "â€”"), "Priority": r.snapshot.get("priority", "â€”")}
                 for r in revisions],
                use_container_width=True, hide_index=True,
            )

        if can_manage and selected.status in {"DRAFT", "ACTIVE", "ON_HOLD"}:
            with st.expander("Link an existing ISMS record"):
                with st.form("isms_objective_link", clear_on_submit=True):
                    link_type = st.selectbox("Record type", ["ASSET", "RISK", "CONTROL", "GAP_ASSESSMENT", "SOA_ITEM", "DOCUMENT"])
                    link_id = st.text_input("Record ID")
                    link_relation = st.selectbox("Relationship", ["SUPPORTS", "MEASURES", "MITIGATES", "DEPENDS_ON", "EVIDENCES"])
                    link_rationale = st.text_area("Rationale")
                    link_submit = st.form_submit_button("Link record")
                if link_submit:
                    db = SessionLocal()
                    try:
                        governance_services.objectives.link_entity(
                            db, trusted.context, project.id, objective_id,
                            entity_type=link_type, entity_id=link_id,
                            relationship=link_relation, rationale=link_rationale,
                        )
                        db.commit()
                        st.success("ISMS record linked to objective.")
                        st.rerun()
                    except (DomainValidationError, UnauthorizedActionError, ISMSGovernanceError) as exc:
                        db.rollback()
                        st.error(str(exc) if isinstance(exc, DomainValidationError) else _ACCESS_ERROR)
                    except SQLAlchemyError:
                        db.rollback()
                        st.error(_SAVE_ERROR)
                    finally:
                        db.close()

        if measurements:
            st.markdown("#### Measurement history")
            st.dataframe(
                [{"Measured": m.measured_at.strftime("%Y-%m-%d"), "Value": m.measured_value,
                  "Period": f"{m.period_start} â€“ {m.period_end}", "Recorded by": m.recorded_by,
                  "Verified by": m.verified_by or "Pending", "Evidence count": len(m.evidence_document_ids),
                  "Notes": m.notes}
                 for m in measurements],
                use_container_width=True, hide_index=True,
            )
            pending = [m for m in measurements if m.verified_at is None]
            if can_review and pending:
                st.markdown("#### Independent measurement verification")
                for measurement in pending:
                    with st.container(border=True):
                        st.write(f"{measurement.measured_value:g} Â· period {measurement.period_start} â€“ {measurement.period_end} Â· recorded by {measurement.recorded_by}")
                        if st.button("Verify measurement", key=f"verify_{measurement.id}"):
                            db = SessionLocal()
                            try:
                                governance_services.objectives.verify_measurement(
                                    db, trusted.context, project.id, measurement.id,
                                    comment="Verified through ISMS Governance workspace.",
                                )
                                db.commit()
                                st.success("Measurement verified.")
                                st.rerun()
                            except (DomainValidationError, UnauthorizedActionError, ISMSGovernanceError) as exc:
                                db.rollback()
                                st.error(str(exc) if isinstance(exc, DomainValidationError) else _ACCESS_ERROR)
                            except SQLAlchemyError:
                                db.rollback()
                                st.error(_SAVE_ERROR)
                            finally:
                                db.close()
