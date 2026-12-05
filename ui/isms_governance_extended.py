"""Operational UI for internal audit, corrective action, management review and improvement."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from iso_assistant.services.governance_facade import governance_services
from iso_assistant.db.connection import SessionLocal


def _run(operation, success: str) -> None:
    db = SessionLocal()
    try:
        operation(db)
        db.commit()
        st.success(success)
        st.rerun()
    except DomainValidationError as exc:
        db.rollback(); st.error(str(exc))
    except UnauthorizedActionError:
        db.rollback(); st.error("You do not have permission for this governance action.")
    except SQLAlchemyError:
        db.rollback(); st.error("The governance operation could not be saved. No changes were committed.")
    finally:
        db.close()


def render_governance_extension(trusted, project) -> None:
    """Render the integrated operational cycle on the ISMS Governance page."""
    st.subheader("Governance operating cycle")
    tabs = st.tabs(["Improvement dashboard", "Internal audit", "Nonconformity & CAPA", "Management review"])

    with tabs[0]:
        db = SessionLocal()
        try:
            view = governance_services.dashboard.build(db, trusted.context, project.id)
        except Exception:
            st.error("The continual-improvement dashboard could not be loaded.")
            return
        finally:
            db.close()
        audit_view, capa_view, review_view = view["internal_audit"], view["corrective_action"], view["management_review"]
        cols = st.columns(4)
        cols[0].metric("Audit completion", "â€”" if audit_view["audit_completion_rate"] is None else f"{audit_view['audit_completion_rate']:.0%}")
        cols[1].metric("Open nonconformities", capa_view["open_nonconformities"])
        cols[2].metric("Overdue corrective actions", capa_view["overdue_actions"])
        cols[3].metric("Open management decisions", review_view["open_decisions"])
        cols = st.columns(4)
        cols[0].metric("Audits completed", f"{audit_view['completed_engagement_count']} / {audit_view['audit_completion_denominator']}")
        cols[1].metric("Corrective-action effectiveness", "â€”" if capa_view["effectiveness_rate"] is None else f"{capa_view['effectiveness_rate']:.0%}")
        cols[2].metric("Open improvement opportunities", audit_view["open_improvement_opportunities"])
        cols[3].metric("Approved reviews", review_view["approved_reviews"])
        st.caption(f"As of {view['as_of']}. Undefined rates are shown as â€”, not zero. Source counts: {view['source_counts']}.")
        if view["data_quality"]["undefined_rates"]:
            st.info("No denominator is available for: " + ", ".join(view["data_quality"]["undefined_rates"]) + ".")
        st.dataframe([
            {"Area": "Objectives", "Records": view["source_counts"]["objectives"]},
            {"Area": "Audit programmes", "Records": view["source_counts"]["audit_programmes"]},
            {"Area": "Audit engagements", "Records": view["source_counts"]["audit_engagements"]},
            {"Area": "Audit findings", "Records": view["source_counts"]["audit_findings"]},
            {"Area": "Nonconformities", "Records": view["source_counts"]["nonconformities"]},
            {"Area": "Corrective actions", "Records": view["source_counts"]["corrective_actions"]},
            {"Area": "Management reviews", "Records": view["source_counts"]["management_reviews"]},
            {"Area": "Management decisions", "Records": view["source_counts"]["management_review_decisions"]},
        ], use_container_width=True, hide_index=True)

    with tabs[1]:
        db = SessionLocal()
        try:
            programs = governance_services.internal_audits.list_programs(db, trusted.context, project.id)
            engagements = governance_services.internal_audits.list_engagements(db, trusted.context, project.id)
            audit_findings = governance_services.internal_audits.list_findings(db, trusted.context, project.id)
        finally:
            db.close()
        st.markdown("#### Risk-based audit programme")
        with st.expander("Create programme"):
            with st.form("gov_create_audit_program"):
                code = st.text_input("Programme code")
                title = st.text_input("Programme title")
                start = st.date_input("Period start", value=date.today())
                end = st.date_input("Period end", value=date.today() + timedelta(days=365))
                owner = st.text_input("Programme owner user ID")
                frequency = st.selectbox("Frequency", ["ANNUAL", "SEMIANNUAL", "QUARTERLY", "RISK_TRIGGERED"])
                rationale = st.text_area("Risk-based rationale and prioritization")
                if st.form_submit_button("Create draft programme"):
                    _run(lambda db: governance_services.internal_audits.create_program(db, trusted.context, project.id,
                        program_code=code, title=title, period_start=start, period_end=end,
                        owner_user_id=owner, frequency=frequency, risk_based_rationale=rationale), "Draft audit programme created.")
        if programs:
            st.dataframe([{"Code": p.program_code, "Title": p.title, "Period": f"{p.period_start} â€“ {p.period_end}", "Owner": p.owner_user_id, "Status": p.status} for p in programs], use_container_width=True, hide_index=True)
            draft_programs = [p for p in programs if p.status == "DRAFT"]
            if draft_programs:
                chosen = st.selectbox("Programme to approve", draft_programs, format_func=lambda p: f"{p.program_code} â€” {p.title}", key="gov_approve_program")
                if st.button("Approve selected programme"):
                    _run(lambda db: governance_services.internal_audits.approve_program(db, trusted.context, project.id, chosen.id), "Audit programme approved.")
        st.markdown("#### Audit engagements")
        approved_programs = [p for p in programs if p.status == "APPROVED"]
        if approved_programs:
            with st.expander("Create engagement"):
                with st.form("gov_create_audit_engagement"):
                    program = st.selectbox("Approved programme", approved_programs, format_func=lambda p: f"{p.program_code} â€” {p.title}")
                    ecode = st.text_input("Engagement code")
                    etitle = st.text_input("Engagement title")
                    objective = st.text_area("Audit objective")
                    scope = st.text_area("Scope")
                    criteria = st.text_area("Audit criteria")
                    method = st.text_area("Audit method")
                    pstart = st.date_input("Planned start", value=max(date.today(), program.period_start))
                    pend = st.date_input("Planned end", value=min(date.today() + timedelta(days=7), program.period_end))
                    lead = st.text_input("Lead auditor user ID")
                    if st.form_submit_button("Create engagement"):
                        _run(lambda db: governance_services.internal_audits.create_engagement(db, trusted.context, project.id, program.id,
                            engagement_code=ecode, title=etitle, audit_objective=objective, scope=scope,
                            criteria=criteria, method=method, planned_start=pstart, planned_end=pend,
                            lead_auditor_user_id=lead), "Audit engagement created.")
        if engagements:
            st.dataframe([{"Code": e.engagement_code, "Title": e.title, "Planned": f"{e.planned_start} â€“ {e.planned_end}", "Lead": e.lead_auditor_user_id, "Status": e.status, "Report v": e.report_version} for e in engagements], use_container_width=True, hide_index=True)
            if audit_findings:
                st.markdown("#### Audit findings and improvement opportunities")
                st.dataframe([{"Code": f.finding_code, "Type": f.finding_type, "Severity": f.severity,
                               "Status": f.status, "Description": f.description} for f in audit_findings],
                             use_container_width=True, hide_index=True)
                dispositionable = [f for f in audit_findings if f.finding_type != "NONCONFORMITY" and f.status in {"OPEN", "DISPOSITIONED"}]
                if dispositionable:
                    with st.expander("Review finding disposition"):
                        with st.form("gov_audit_finding_disposition"):
                            finding_choice = st.selectbox("Finding", dispositionable,
                                format_func=lambda f: f"{f.finding_code} â€” {f.finding_type}")
                            disposition = st.text_area("Disposition rationale")
                            close_finding = st.checkbox("Close finding")
                            if st.form_submit_button("Record disposition"):
                                _run(lambda db: governance_services.internal_audits.disposition_finding(db, trusted.context, project.id,
                                    finding_choice.id, disposition=disposition, close=close_finding), "Finding disposition recorded.")
            selectable = [e for e in engagements if e.status in {"DRAFT", "APPROVED", "IN_PROGRESS"}]
            if selectable:
                selected = st.selectbox("Engagement", selectable, format_func=lambda e: f"{e.engagement_code} â€” {e.title}", key="gov_engagement_select")
                if selected.status in {"DRAFT", "APPROVED"}:
                    with st.expander("Assign an additional auditor"):
                        with st.form(f"gov_assign_auditor_{selected.id}"):
                            auditor_id = st.text_input("Auditor user ID")
                            assignment_role = st.selectbox("Assignment role", ["AUDITOR", "OBSERVER"])
                            if st.form_submit_button("Assign auditor"):
                                _run(lambda db: governance_services.internal_audits.assign_auditor(db, trusted.context, project.id, selected.id,
                                    auditor_user_id=auditor_id, role=assignment_role), "Auditor assigned and independence checked.")
                if selected.status == "DRAFT" and st.button("Approve engagement"):
                    _run(lambda db: governance_services.internal_audits.approve_engagement(db, trusted.context, project.id, selected.id), "Engagement approved.")
                if selected.status == "APPROVED" and st.button("Start fieldwork"):
                    _run(lambda db: governance_services.internal_audits.start_engagement(db, trusted.context, project.id, selected.id), "Fieldwork started.")
                if selected.status == "IN_PROGRESS":
                    with st.form("gov_audit_criterion"):
                        ccode = st.text_input("Criterion code")
                        ctitle = st.text_input("Criterion title")
                        result = st.selectbox("Result", ["PASS", "FAIL", "PARTIAL", "NOT_APPLICABLE"])
                        rationale = st.text_area("Auditor rationale / evidence summary")
                        if st.form_submit_button("Record criterion result"):
                            _run(lambda db: governance_services.internal_audits.record_criterion(db, trusted.context, project.id, selected.id,
                                criterion_code=ccode, criterion_title=ctitle, result=result, rationale=rationale), "Criterion result recorded.")
                    with st.form("gov_audit_finding"):
                        fcode = st.text_input("Finding code")
                        ftype = st.selectbox("Finding type", ["NONCONFORMITY", "OBSERVATION", "IMPROVEMENT_OPPORTUNITY"])
                        severity = st.selectbox("Severity", ["LOW", "MEDIUM", "HIGH", "CRITICAL"])
                        desc = st.text_area("Finding description")
                        evidence = st.text_area("Objective evidence")
                        requirement = st.text_input("Requirement / criterion reference")
                        if st.form_submit_button("Record finding"):
                            _run(lambda db: governance_services.internal_audits.create_finding(db, trusted.context, project.id, selected.id,
                                finding_code=fcode, finding_type=ftype, severity=severity, description=desc,
                                objective_evidence=evidence, requirement_reference=requirement), "Audit finding recorded.")
                    if st.button("Complete and freeze audit report"):
                        _run(lambda db: governance_services.internal_audits.complete_report(db, trusted.context, project.id, selected.id), "Audit report completed and versioned.")

    with tabs[2]:
        db = SessionLocal()
        try:
            ncs = governance_services.corrective_actions.list_nonconformities(db, trusted.context, project.id)
        finally:
            db.close()
        eligible_findings = [f for f in audit_findings if f.finding_type == "NONCONFORMITY" and not f.nonconformity_id]
        if eligible_findings:
            with st.expander("Create nonconformity from an audit finding"):
                with st.form("gov_create_nc_from_finding"):
                    source_finding = st.selectbox("Audit finding", eligible_findings,
                        format_func=lambda f: f"{f.finding_code} â€” {f.description[:70]}")
                    nc_code = st.text_input("Nonconformity code", value=source_finding.finding_code)
                    nc_owner = st.text_input("Accountable owner user ID")
                    nc_severity = st.selectbox("Severity", ["LOW", "MEDIUM", "HIGH", "CRITICAL"], index=2)
                    if st.form_submit_button("Create linked nonconformity"):
                        _run(lambda db: governance_services.corrective_actions.create_nonconformity(db, trusted.context, project.id,
                            nonconformity_code=nc_code, requirement_reference=source_finding.requirement_reference or source_finding.criterion_code,
                            description=source_finding.description, objective_evidence=source_finding.objective_evidence,
                            owner_user_id=nc_owner, severity=nc_severity, source_type="INTERNAL_AUDIT_FINDING", source_id=source_finding.id),
                            "Nonconformity created and linked to the audit finding.")
        with st.expander("Register manual nonconformity"):
            with st.form("gov_create_nc"):
                code = st.text_input("Nonconformity code")
                requirement = st.text_input("Requirement / criterion")
                description = st.text_area("Description")
                evidence = st.text_area("Objective evidence")
                owner = st.text_input("Accountable owner user ID")
                severity = st.selectbox("Severity", ["LOW", "MEDIUM", "HIGH", "CRITICAL"])
                if st.form_submit_button("Register nonconformity"):
                    _run(lambda db: governance_services.corrective_actions.create_nonconformity(db, trusted.context, project.id,
                        nonconformity_code=code, requirement_reference=requirement, description=description,
                        objective_evidence=evidence, owner_user_id=owner, severity=severity), "Nonconformity registered.")
        if ncs:
            st.dataframe([{"Code": n.nonconformity_code, "Severity": n.severity, "Owner": n.owner_user_id, "Status": n.status, "Source": n.source_type} for n in ncs], use_container_width=True, hide_index=True)
            active = [n for n in ncs if n.status not in {"CLOSED", "CANCELLED"}]
            if active:
                nc = st.selectbox("Nonconformity", active, format_func=lambda n: f"{n.nonconformity_code} â€” {n.description[:60]}", key="gov_nc_select")
                if nc.status in {"OPEN", "CONTAINED", "CAUSE_ANALYSIS", "ACTION_PLANNED", "IMPLEMENTING"}:
                    with st.form("gov_nc_correction"):
                        correction = st.text_area("Immediate correction")
                        containment = st.text_area("Containment")
                        if st.form_submit_button("Record correction and containment"):
                            _run(lambda db: governance_services.corrective_actions.record_correction_and_containment(db, trusted.context, project.id, nc.id, correction=correction, containment=containment), "Correction and containment recorded.")
                    with st.form("gov_nc_cause"):
                        cause = st.text_area("Cause analysis")
                        if st.form_submit_button("Record cause analysis"):
                            _run(lambda db: governance_services.corrective_actions.record_cause_analysis(db, trusted.context, project.id, nc.id, cause_analysis=cause), "Cause analysis recorded.")
                    with st.form("gov_nc_action"):
                        acode = st.text_input("Corrective action code")
                        adesc = st.text_area("Corrective action")
                        aowner = st.text_input("Action owner user ID")
                        due = st.date_input("Due date", value=date.today() + timedelta(days=30))
                        if st.form_submit_button("Create corrective action"):
                            _run(lambda db: governance_services.corrective_actions.create_action(db, trusted.context, project.id, nc.id, action_code=acode, description=adesc, owner_user_id=aowner, due_date=due), "Corrective action created.")
                db = SessionLocal()
                try:
                    actions = governance_services.corrective_actions.list_actions(db, trusted.context, project.id, nc.id)
                finally:
                    db.close()
                for action in actions:
                    with st.expander(f"{action.action_code} â€” {action.status} (due {action.due_date})"):
                        st.write(action.description)
                        if action.status == "OPEN" and st.button("Start action", key=f"gov_start_{action.id}"):
                            _run(lambda db, aid=action.id: governance_services.corrective_actions.start_action(db, trusted.context, project.id, aid), "Corrective action started.")
                        if action.status in {"OPEN", "IN_PROGRESS", "INEFFECTIVE"}:
                            with st.form(f"gov_implement_{action.id}"):
                                notes = st.text_area("Implementation notes", key=f"gov_impl_notes_{action.id}")
                                if st.form_submit_button("Mark implemented"):
                                    _run(lambda db, aid=action.id, n=notes: governance_services.corrective_actions.mark_implemented(db, trusted.context, project.id, aid, implementation_notes=n), "Action marked implemented; independent verification is still required.")
                        if action.status == "IMPLEMENTED":
                            with st.form(f"gov_verify_{action.id}"):
                                effective = st.checkbox("Effectiveness demonstrated")
                                notes = st.text_area("Verification evidence and rationale")
                                if st.form_submit_button("Verify effectiveness"):
                                    _run(lambda db, aid=action.id, e=effective, n=notes: governance_services.corrective_actions.verify_effectiveness(db, trusted.context, project.id, aid, effective=e, verification_notes=n), "Effectiveness review recorded.")

    with tabs[3]:
        db = SessionLocal()
        try:
            reviews = governance_services.management_reviews.list_reviews(db, trusted.context, project.id)
        finally:
            db.close()
        with st.expander("Create management review"):
            with st.form("gov_create_review"):
                code = st.text_input("Review code")
                start = st.date_input("Review period start", value=date.today() - timedelta(days=90))
                end = st.date_input("Review period end", value=date.today())
                scope = st.text_area("Review scope")
                chair = st.text_input("Management-review chair user ID")
                if st.form_submit_button("Create review"):
                    _run(lambda db: governance_services.management_reviews.create_review(db, trusted.context, project.id,
                        review_code=code, period_start=start, period_end=end, scope=scope, chair_user_id=chair), "Management review created.")
        if reviews:
            st.dataframe([{"Code": r.review_code, "Version": r.version_number, "Period": f"{r.period_start} â€“ {r.period_end}", "Chair": r.chair_user_id, "Status": r.status} for r in reviews], use_container_width=True, hide_index=True)
            active_reviews = [r for r in reviews if r.status not in {"APPROVED", "SUPERSEDED"}]
            if active_reviews:
                review = st.selectbox("Management review", active_reviews, format_func=lambda r: f"{r.review_code} v{r.version_number} â€” {r.status}", key="gov_review_select")
                if review.status in {"DRAFT", "PREPARED"} and st.button("Capture / refresh immutable input snapshot"):
                    _run(lambda db: governance_services.management_reviews.prepare_snapshot(db, trusted.context, project.id, review.id), "Management-review snapshot captured.")
                if review.status == "PREPARED":
                    with st.form("gov_hold_review"):
                        meeting_day = st.date_input("Meeting date", value=date.today())
                        attendees = st.text_input("Attendees (comma-separated)")
                        minutes = st.text_area("Minutes / retained record")
                        if st.form_submit_button("Mark meeting held"):
                            _run(lambda db: governance_services.management_reviews.hold_review(db, trusted.context, project.id, review.id,
                                meeting_date=datetime.combine(meeting_day, time(12)), attendees=[x.strip() for x in attendees.split(",") if x.strip()], minutes=minutes), "Management review marked held.")
                if review.status == "HELD":
                    with st.form("gov_review_decision"):
                        category = st.selectbox("Decision category", ["SUITABILITY", "ADEQUACY", "EFFECTIVENESS", "CHANGE", "RESOURCE", "IMPROVEMENT", "RISK", "OTHER"])
                        desc = st.text_area("Decision / required action")
                        rationale = st.text_area("Rationale")
                        owner = st.text_input("Action owner user ID")
                        due = st.date_input("Due date", value=date.today() + timedelta(days=30))
                        if st.form_submit_button("Record decision"):
                            _run(lambda db: governance_services.management_reviews.add_decision(db, trusted.context, project.id, review.id,
                                category=category, description=desc, rationale=rationale, owner_user_id=owner, due_date=due), "Management-review decision recorded.")
                    db = SessionLocal()
                    try:
                        decision_rows = governance_services.management_reviews.list_decisions(db, trusted.context, project.id, review.id)
                    finally:
                        db.close()
                    if decision_rows:
                        with st.expander("Link a decision to its source record"):
                            with st.form(f"gov_decision_link_{review.id}"):
                                selected_decision = st.selectbox("Decision", decision_rows, format_func=lambda d: f"{d.category}: {d.description[:70]}")
                                source_type = st.selectbox("Source record type", ["OBJECTIVE", "RISK", "AUDIT_ENGAGEMENT", "NONCONFORMITY", "CORRECTIVE_ACTION"])
                                source_id = st.text_input("Source record ID")
                                relationship = st.selectbox("Relationship", ["ADDRESSES", "TRACKS", "REQUIRES"])
                                link_rationale = st.text_input("Link rationale")
                                if st.form_submit_button("Link source record"):
                                    _run(lambda db: governance_services.management_reviews.link_decision(db, trusted.context, project.id, selected_decision.id,
                                        entity_type=source_type, entity_id=source_id, relationship=relationship, rationale=link_rationale), "Decision source linked.")
                    if decision_rows:
                        with st.expander("Track management-review actions"):
                            with st.form(f"gov_decision_status_{review.id}"):
                                decision_to_update = st.selectbox("Decision / action", decision_rows,
                                    format_func=lambda d: f"{d.category} â€” {d.status}: {d.description[:60]}")
                                new_status = st.selectbox("New status", ["OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED"])
                                if st.form_submit_button("Update decision status"):
                                    _run(lambda db: governance_services.management_reviews.update_decision_status(db, trusted.context, project.id,
                                        decision_to_update.id, status=new_status), "Management-review action status updated.")
                    acknowledge_partial = st.checkbox("I acknowledge any missing input limitations in the snapshot", key=f"gov_partial_ack_{review.id}")
                    if st.button("Approve management review"):
                        _run(lambda db: governance_services.management_reviews.approve_review(db, trusted.context, project.id, review.id, acknowledge_partial=acknowledge_partial), "Management review approved.")
