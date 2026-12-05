from __future__ import annotations

import json
from datetime import datetime

import streamlit as st

from iso_assistant.constants import ComplianceStatus, Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.db.models import AssessmentCriterionEvidenceLink
from iso_assistant.db.repository import ControlRepository
from iso_assistant.services.compliance_assessment_service import (
    COMPLETENESS_STATUSES,
    COMPLETENESS_VERIFIED_COMPLETE,
    LINK_ACCEPTED,
    LINK_REJECTED,
    SOURCE_VERIFICATION_STATUSES,
    SOURCE_VERIFIED,
    ComplianceAssessmentService,
    CriterionInput,
)
from iso_assistant.services.document_intelligence_service import (
    DocumentIntelligenceService,
)
from iso_assistant.services.document_taxonomy import DOCUMENT_CATEGORIES
from iso_assistant.services.document_workspace_service import (
    DocumentWorkspaceNotFoundError,
    DocumentWorkspaceService,
)
from iso_assistant.services.passage_evidence_service import (
    STATUS_ACCEPTED,
    STATUS_PROPOSED,
    STATUS_REJECTED,
    PassageEvidenceService,
)

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "The document workspace could not be loaded."


def _open_db():
    return SessionLocal()


def _fmt_dt(value: datetime | None) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def _coordinates(location) -> list[str]:
    values: list[str] = []
    if location.page_number is not None:
        values.append(f"page {location.page_number}")
    if location.sheet_name:
        values.append(f"sheet {location.sheet_name}")
    if location.cell_address:
        values.append(f"cell {location.cell_address}")
    if location.table_index is not None and location.row_index is not None:
        values.append(f"table {location.table_index} r{location.row_index}")
    if location.paragraph_index is not None:
        values.append(f"paragraph {location.paragraph_index}")
    return values


def _analysis_rows(workspace) -> list[dict]:
    return [
        {
            "Analysis": item.analysis_id,
            "Workflow run": item.workflow_run_id or "Not available",
            "Profile": f"{item.profile_id} v{item.profile_version}",
            "Status": item.status,
            "Workflow status": item.workflow_status or "Not available",
            "Created": _fmt_dt(item.created_at),
            "Findings": item.finding_count,
        }
        for item in workspace.analyses
    ]


def _finding_rows(findings) -> list[dict]:
    return [
        {
            "Finding": item.finding_id,
            "Title": item.title,
            "Category": item.category,
            "Severity": item.severity or "Not assigned",
            "Status": item.status,
            "Analysis": item.analysis_id,
            "Workflow run": item.workflow_run_id or "Not available",
            "Evidence": item.evidence_count,
        }
        for item in findings
    ]


def _evidence_rows(workspace) -> list[dict]:
    rows: list[dict] = []
    for item in workspace.evidence:
        coordinates: list[str] = []
        for location in item.source_locations:
            coordinates.extend(_coordinates(location))
        rows.append(
            {
                "Evidence": item.evidence_id,
                "Finding": item.finding_id,
                "Quote": item.source_quote,
                "Offsets": f"{item.start_offset}–{item.end_offset}",
                "Coordinates": ", ".join(coordinates) or "fragment only",
            }
        )
    return rows


def _risk_rows(risks) -> list[dict]:
    return [
        {
            "Risk": item.risk_id,
            "Title": item.title,
            "Treatment": item.treatment_status,
            "Current": item.current_risk_level or "Not assessed",
            "Residual": item.residual_risk_level or "Not assessed",
            "Progress": f"{item.treatment_progress}%",
            "Review": "required" if item.review_required else "not required",
            "Overdue actions": item.overdue_actions,
        }
        for item in risks
    ]


def _report_rows(reports) -> list[dict]:
    return [
        {
            "Report": item.report_id,
            "Title": item.title,
            "Type": item.report_type,
            "Status": item.status,
            "Version": item.version,
            "Latest": "yes" if item.is_latest else "no",
            "Matched by": ", ".join(item.matched_by),
            "Created": _fmt_dt(item.created_at),
        }
        for item in reports
    ]


def _open_evidence() -> None:
    st.session_state["nav_requested"] = "Evidence"


def _open_automation() -> None:
    st.session_state["automation_view"] = "Workflows"
    st.session_state["nav_requested"] = "Automation Center"


def _open_run(run_id: str) -> None:
    st.session_state["automation_selected_run_id"] = run_id
    st.session_state["automation_view"] = "Run detail"
    st.session_state["nav_requested"] = "Automation Center"


def _open_finding(finding_id: str) -> None:
    st.session_state["findings_selected_id"] = finding_id
    st.session_state["findings_view"] = "Details"
    st.session_state["automation_view"] = "Findings Review"
    st.session_state["nav_requested"] = "Automation Center"


def _open_risk(risk_id: str) -> None:
    st.session_state["risk_selected_id"] = risk_id
    st.session_state["risk_view_requested"] = "Detail"
    st.session_state["automation_view"] = "Risk Register"
    st.session_state["nav_requested"] = "Automation Center"


def _open_report(report_id: str) -> None:
    st.session_state["assessment_selected_report_id"] = report_id
    st.session_state["assessment_view_requested"] = "Report detail"
    st.session_state["automation_view"] = "Assessment Reports"
    st.session_state["nav_requested"] = "Automation Center"


def _stage_rows(workspace, trusted) -> list[dict]:
    rows: list[dict] = []
    for stage in workspace.workflow.stages:
        action = stage.action_label or "Not available"
        if (
            stage.action_label
            and stage.action_target
            and not _action_allowed(trusted, stage.action_target, stage.action_label)
        ):
            action = "Unavailable for your role"
        rows.append(
            {
                "Stage": stage.stage,
                "Status": stage.status,
                "Detail": stage.detail,
                "Available action": action,
            }
        )
    return rows


def _action_allowed(trusted, target: str, label: str) -> bool:
    context = trusted.context
    if target == "Evidence":
        return context.has_permission(Permission.VIEW_PROJECT)
    if target == "Automation Center":
        if label == "Run analysis":
            return context.has_permission(Permission.RUN_ANALYSIS)
        return context.has_permission(Permission.VIEW_PROJECT)
    if target == "Findings Review":
        if label == "Review findings":
            return context.has_permission(
                Permission.REVIEW_GAP_ASSESSMENT
            ) or context.has_permission(Permission.APPROVE_GAP_ASSESSMENT)
        return context.has_permission(Permission.VIEW_PROJECT)
    if target == "Risk Register":
        if label == "Create risk":
            return context.has_permission(Permission.CREATE_RISK)
        if label == "Open risk register":
            return context.has_permission(Permission.UPDATE_RISK)
        return context.has_permission(Permission.VIEW_PROJECT)
    if target == "Assessment Reports":
        if label in {"Generate report", "Export report"}:
            return context.has_permission(Permission.RUN_ANALYSIS)
        return context.has_permission(Permission.VIEW_PROJECT)
    return False


def _navigate(target: str, label: str, action_id: str | None) -> None:
    if target == "Evidence":
        st.session_state["nav_requested"] = "Evidence"
        return
    if target == "Automation Center":
        if action_id:
            st.session_state["automation_selected_run_id"] = action_id
            st.session_state["automation_view"] = "Run detail"
        else:
            st.session_state["automation_view"] = "Workflows"
        st.session_state["nav_requested"] = "Automation Center"
        return
    if target == "Findings Review":
        if action_id:
            st.session_state["findings_selected_id"] = action_id
            st.session_state["findings_view"] = "Details"
        else:
            st.session_state["findings_view"] = "List"
        st.session_state["automation_view"] = "Findings Review"
        st.session_state["nav_requested"] = "Automation Center"
        return
    if target == "Risk Register":
        if action_id:
            st.session_state["risk_selected_id"] = action_id
            st.session_state["risk_view_requested"] = "Detail"
        else:
            st.session_state["risk_view_requested"] = "List"
        st.session_state["automation_view"] = "Risk Register"
        st.session_state["nav_requested"] = "Automation Center"
        return
    if target == "Assessment Reports":
        if action_id:
            st.session_state["assessment_selected_report_id"] = action_id
            st.session_state["assessment_view_requested"] = "Report detail"
        elif label == "Generate report":
            st.session_state["assessment_view_requested"] = "Generate"
        else:
            st.session_state["assessment_view_requested"] = "List"
        st.session_state["automation_view"] = "Assessment Reports"
        st.session_state["nav_requested"] = "Automation Center"


def _render_passage_evidence(trusted, project, document_id: str, db) -> None:
    st.markdown("**Passage evidence and control traceability**")
    passages = DocumentIntelligenceService.list_passages(
        db, document_id, trusted.context, limit=50
    )
    evidence_rows = PassageEvidenceService.list_for_document(
        db, project.id, document_id, trusted.context
    )

    if evidence_rows:
        st.dataframe(
            [
                {
                    "Evidence": row.evidence_id[:8],
                    "Passage": row.passage_key,
                    "Origin": row.origin,
                    "Status": row.status,
                    "Source": row.source_status,
                    "Controls": ", ".join(
                        link.control_id for link in row.control_links
                    ),
                }
                for row in evidence_rows
            ],
            width="stretch",
            hide_index=True,
        )
    else:
        st.caption("No passage-backed evidence has been created yet.")

    if trusted.context.has_permission(Permission.RUN_ANALYSIS) and passages:
        labels = {
            f"[{p.order_index}] {p.text[:100]}": p.passage_key for p in passages
        }
        selected_label = st.selectbox(
            "Create evidence from passage",
            list(labels.keys()),
            key="ws_evidence_passage",
        )
        selected_key = labels[selected_label]
        controls = ControlRepository.get_all_controls(db)
        control_options = {"None": None}
        control_options.update(
            {f"{c.id} — {str(c.title)[:60]}": c.id for c in controls}
        )
        control_label = st.selectbox(
            "Associate with control (optional)",
            list(control_options.keys()),
            key="ws_evidence_control",
        )
        if st.button("Create passage evidence", key="ws_evidence_create"):
            try:
                PassageEvidenceService.create_from_passage_key(
                    db,
                    project.id,
                    document_id,
                    selected_key,
                    trusted.context,
                    control_ids=(
                        [control_options[control_label]]
                        if control_options[control_label]
                        else None
                    ),
                )
                st.success("Passage evidence created.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error(GENERIC_LOAD_ERROR)

    if trusted.context.has_permission(Permission.RUN_ANALYSIS):
        controls = ControlRepository.get_all_controls(db)
        if controls:
            suggest_options = {
                f"{c.id} — {str(c.title)[:60]}": c.id for c in controls
            }
            suggest_label = st.selectbox(
                "Suggest passages for control",
                list(suggest_options.keys()),
                key="ws_evidence_suggest_control",
            )
            if st.button("Suggest passage evidence", key="ws_evidence_suggest"):
                try:
                    created = PassageEvidenceService.suggest_for_control(
                        db,
                        project.id,
                        suggest_options[suggest_label],
                        trusted.context,
                        limit=5,
                    )
                    st.success(f"Created {len(created)} proposed evidence record(s).")
                    st.rerun()
                except Exception:  # noqa: BLE001
                    st.error(GENERIC_LOAD_ERROR)

    proposed = [row for row in evidence_rows if row.status == STATUS_PROPOSED]
    if trusted.context.has_permission(Permission.REVIEW_GAP_ASSESSMENT) and proposed:
        review_options = {
            f"{row.evidence_id[:8]} — {row.passage_key}": row.evidence_id
            for row in proposed
        }
        review_label = st.selectbox(
            "Review proposed evidence",
            list(review_options.keys()),
            key="ws_evidence_review",
        )
        c1, c2 = st.columns(2)
        if c1.button("Accept evidence", key="ws_evidence_accept"):
            PassageEvidenceService.review_evidence(
                db,
                review_options[review_label],
                STATUS_ACCEPTED,
                trusted.context,
            )
            st.rerun()
        if c2.button("Reject evidence", key="ws_evidence_reject"):
            PassageEvidenceService.review_evidence(
                db,
                review_options[review_label],
                STATUS_REJECTED,
                trusted.context,
            )
            st.rerun()

    st.caption(
        "Passage evidence is distinct from legacy document-level control links. "
        "Source status is CURRENT, STALE, or MISSING; a changed passage is never "
        "silently substituted."
    )


def _render_control_assessment(trusted, project, db) -> None:
    st.markdown("**Evidence-based control assessment**")
    controls = ControlRepository.get_all_controls(db)
    if not controls:
        st.caption("No ISO controls are available for assessment.")
        return
    options = {f"{c.id} — {str(c.title)[:60]}": c.id for c in controls}
    label = st.selectbox("Assess control", list(options), key="ws_assessment_control")
    control_id = options[label]
    latest = ComplianceAssessmentService.get_latest(
        db, project.id, control_id, trusted.context
    )
    if latest is None:
        st.caption("No immutable assessment snapshot exists for this control.")
    else:
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Status", latest.status)
        c2.metric("Preliminary", latest.preliminary_status)
        c3.metric("Accepted evidence", latest.accepted_evidence_count)
        c4.metric("Stale / missing", f"{latest.stale_source_count} / {latest.missing_source_count}")
        c5.metric("Criteria", len(latest.criteria))
        c5.metric("Approval", latest.approval_status)
        st.write(f"**Rationale:** {latest.rationale}")
        st.caption(
            f"Criterion set `{latest.criterion_set_version or 'none'}` · "
            f"completeness `{latest.completeness_status}` · "
            f"source `{latest.source_verification_status}` · "
            f"conflicts {len(latest.conflicts)}"
        )
        if latest.criteria:
            with st.expander("Criterion decisions"):
                st.dataframe(
                    [
                        {
                            "Criterion": item.get("criterion_id"),
                            "Status": item.get("status"),
                            "Normative": item.get("normative"),
                            "Supporting": len(item.get("supporting_evidence_ids", [])),
                            "Contradicting": len(
                                item.get("contradicting_evidence_ids", [])
                            ),
                        }
                        for item in latest.criteria
                    ],
                    width="stretch",
                    hide_index=True,
                )
        st.caption(
            f"Snapshot v{latest.snapshot_version} · "
            f"fingerprint `{latest.evidence_fingerprint}` · "
            f"human review {'required' if latest.approval_status == 'PENDING_HUMAN' else 'recorded'}"
        )
        if latest.is_stale:
            st.warning("Current evidence fingerprint differs from this snapshot; reassessment is required.")
        history = ComplianceAssessmentService.list_history(
            db, project.id, control_id, trusted.context
        )
        with st.expander(f"Assessment history ({len(history)})"):
            st.dataframe(
                [
                    {
                        "Version": item.snapshot_version,
                        "Status": item.status,
                        "Approval": item.approval_status,
                        "Accepted": item.accepted_evidence_count,
                        "Stale": item.is_stale,
                        "Created": _fmt_dt(item.created_at),
                    }
                    for item in history
                ],
                width="stretch",
                hide_index=True,
            )

    criterion_sets = ComplianceAssessmentService.list_criterion_sets(
        db, project.id, control_id, trusted.context
    )
    latest_set = criterion_sets[-1] if criterion_sets else None
    with st.expander("Criterion provenance and completeness"):
        st.caption(
            "Caller-supplied criteria are unverified until a reviewer verifies the "
            "source and completeness."
        )
        c1, c2, c3 = st.columns(3)
        set_version = c1.text_input("Set version", value="1", key="ws_set_version")
        source_type = c2.text_input("Source type", value="INTERNAL_REVIEW", key="ws_source_type")
        source_title = c3.text_input("Source title", key="ws_source_title")
        c4, c5, c6 = st.columns(3)
        source_document_id = c4.text_input("Source document ID", key="ws_source_doc")
        source_document_version = c5.text_input(
            "Source document version", key="ws_source_doc_version"
        )
        source_location = c6.text_input("Source location", key="ws_source_location")
        criteria_text = st.text_area(
            "Criteria JSON",
            key="ws_assessment_criteria",
            height=180,
        )
        if st.button("Create unverified criterion set", key="ws_create_set"):
            try:
                parsed = json.loads(criteria_text)
                if not isinstance(parsed, list):
                    raise ValueError("Criteria must be a JSON list.")
                ComplianceAssessmentService.create_criterion_set(
                    db,
                    project.id,
                    control_id,
                    "CONTROL",
                    set_version,
                    source_type,
                    source_title or "Caller-supplied criteria",
                    source_document_id or None,
                    source_document_version or None,
                    source_location or None,
                    [CriterionInput(**item) for item in parsed],
                    trusted.context,
                )
                st.success("Unverified criterion set created.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error(GENERIC_LOAD_ERROR)

        if latest_set is not None:
            st.write(
                f"**Set:** {latest_set.set_version} · "
                f"completeness `{latest_set.completeness_status}` · "
                f"source `{latest_set.source_verification_status}`"
            )
            if trusted.context.has_permission(Permission.APPROVE_GAP_ASSESSMENT):
                completeness = st.selectbox(
                    "Completeness review",
                    list(COMPLETENESS_STATUSES),
                    index=list(COMPLETENESS_STATUSES).index(
                        latest_set.completeness_status
                    ),
                    key="ws_set_completeness",
                )
                source_status = st.selectbox(
                    "Source verification",
                    list(SOURCE_VERIFICATION_STATUSES),
                    index=list(SOURCE_VERIFICATION_STATUSES).index(
                        latest_set.source_verification_status
                    ),
                    key="ws_set_source_status",
                )
                basis = st.text_area(
                    "Normative basis",
                    value=latest_set.normative_basis or "",
                    key="ws_set_basis",
                )
                if st.button("Verify criterion set", key="ws_verify_set"):
                    try:
                        ComplianceAssessmentService.verify_criterion_set(
                            db,
                            latest_set.criterion_set_id,
                            completeness,
                            source_status,
                            basis,
                            trusted.context,
                        )
                        st.success("Criterion set review recorded.")
                        st.rerun()
                    except Exception:  # noqa: BLE001
                        st.error("The criterion set could not be verified.")
            if trusted.context.has_permission(Permission.REVIEW_GAP_ASSESSMENT):
                links = (
                    db.query(AssessmentCriterionEvidenceLink)
                    .filter(
                        AssessmentCriterionEvidenceLink.criterion_set_id
                        == latest_set.criterion_set_id,
                        AssessmentCriterionEvidenceLink.review_status == "PROPOSED",
                    )
                    .all()
                )
                for link in links:
                    lc1, lc2 = st.columns(2)
                    lc1.write(
                        f"{link.criterion_id} {link.relation} "
                        f"evidence {link.passage_evidence_id}"
                    )
                    if lc1.button(
                        "Accept link", key=f"ws_accept_link_{link.id}"
                    ):
                        try:
                            ComplianceAssessmentService.review_criterion_evidence_link(
                                db,
                                link.id,
                                LINK_ACCEPTED,
                                "Accepted in workspace.",
                                trusted.context,
                            )
                            st.rerun()
                        except Exception:  # noqa: BLE001
                            st.error("The evidence link could not be accepted.")
                    if lc2.button(
                        "Reject link", key=f"ws_reject_link_{link.id}"
                    ):
                        try:
                            ComplianceAssessmentService.review_criterion_evidence_link(
                                db,
                                link.id,
                                LINK_REJECTED,
                                "Rejected in workspace.",
                                trusted.context,
                            )
                            st.rerun()
                        except Exception:  # noqa: BLE001
                            st.error("The evidence link could not be rejected.")

    if trusted.context.has_permission(Permission.RUN_ANALYSIS):
        if st.button("Run evidence assessment", key="ws_assessment_run"):
            try:
                ComplianceAssessmentService.assess_control(
                    db,
                    project.id,
                    control_id,
                    trusted.context,
                )
                st.success("Assessment snapshot created for human review.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error(GENERIC_LOAD_ERROR)

    if latest is not None and trusted.context.has_permission(Permission.APPROVE_GAP_ASSESSMENT):
        status_labels = [s.value for s in ComplianceStatus]
        selected_status = st.selectbox(
            "Human decision status",
            status_labels,
            index=status_labels.index(latest.status),
            key="ws_assessment_approve_status",
        )
        rationale = st.text_area("Human rationale", key="ws_assessment_rationale")
        c1, c2 = st.columns(2)
        if c1.button("Approve assessment", key="ws_assessment_approve"):
            try:
                ComplianceAssessmentService.approve_snapshot(
                    db,
                    latest.snapshot_id,
                    ComplianceStatus(selected_status),
                    rationale,
                    trusted.context,
                )
                st.success("Human approval recorded as a new snapshot.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error("The assessment could not be approved with the supplied evidence.")
        if c2.button("Reject assessment", key="ws_assessment_reject"):
            try:
                ComplianceAssessmentService.reject_snapshot(
                    db, latest.snapshot_id, rationale, trusted.context
                )
                st.success("Human rejection recorded as a new snapshot.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error(GENERIC_LOAD_ERROR)


def _render_document_intelligence(trusted, project, document_id: str) -> None:
    st.divider()
    st.subheader("Classification and retrieval")
    db = _open_db()
    try:
        classification = DocumentIntelligenceService.get_classification(
            db, document_id, trusted.context
        )
        if classification is None:
            st.info("This document has not been classified yet.")
            if trusted.context.has_permission(Permission.RUN_ANALYSIS) and st.button(
                "Classify and index document"
            ):
                DocumentIntelligenceService.process_document(
                    db, document_id, trusted.context
                )
                st.success("Document classified and indexed.")
                st.rerun()
        else:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Category", classification.category_label)
            c2.metric("Method", classification.method)
            c3.metric(
                "Confidence",
                "n/a"
                if classification.confidence is None
                else f"{classification.confidence:.2f}",
            )
            c4.metric("Review", classification.review_status)
            st.caption(classification.explanation or "No explanation recorded.")

            sections = DocumentIntelligenceService.list_sections(
                db, document_id, trusted.context
            )
            with st.expander(f"Sections ({len(sections)})"):
                if sections:
                    st.dataframe(
                        [
                            {
                                "Order": section.order_index,
                                "Title": section.title or "",
                                "Level": section.level,
                                "Start": section.start_offset,
                                "End": section.end_offset,
                            }
                            for section in sections
                        ],
                        width="stretch",
                        hide_index=True,
                    )
                else:
                    st.caption("No sections were detected.")

            passages = DocumentIntelligenceService.list_passages(
                db, document_id, trusted.context, limit=20
            )
            with st.expander(f"Passages (showing {len(passages)})"):
                for passage in passages:
                    st.caption(
                        f"[{passage.order_index}] {passage.text[:300]}"
                    )

        _render_passage_evidence(trusted, project, document_id, db)
        _render_control_assessment(trusted, project, db)

        query = st.text_input("Search passages", key="ws_passage_query")
        category_codes = ["ALL"] + [
            category.code for category in DOCUMENT_CATEGORIES
        ]
        selected_category = st.selectbox(
            "Filter by category", category_codes, key="ws_passage_category"
        )
        if st.button("Retrieve passages", key="ws_passage_search"):
            results = DocumentIntelligenceService.retrieve(
                db,
                project.id,
                query,
                trusted.context,
                category=(
                    None if selected_category == "ALL" else selected_category
                ),
                limit=10,
            )
            if not results:
                st.info("No passages matched the query.")
            for result in results:
                st.markdown(
                    f"**{result.document_id}** "
                    f"(score {result.relevance_score:.2f}, "
                    f"offset {result.start_offset}-{result.end_offset})"
                )
                st.write(result.excerpt)
                st.caption(result.explanation)

        if trusted.context.has_permission(Permission.REVIEW_GAP_ASSESSMENT):
            with st.expander("Correct classification"):
                labels = [category.code for category in DOCUMENT_CATEGORIES]
                current = classification.category if classification else labels[0]
                selected = st.selectbox(
                    "Corrected category",
                    labels,
                    index=labels.index(current) if current in labels else 0,
                    key="ws_classification_correction",
                )
                if st.button("Save correction", key="ws_classification_save"):
                    DocumentIntelligenceService.correct_classification(
                        db, document_id, selected, trusted.context
                    )
                    st.success("Classification corrected.")
                    st.rerun()
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
    finally:
        db.close()


def render_document_workspace(trusted, project) -> None:
    st.header("Document workspace")
    st.caption(
        "A document-centric view of processing history, findings, evidence, "
        "related risks, and assessment reports."
    )

    if project is None:
        st.warning("Select an accessible project to continue.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    document_id = st.session_state.get("workspace_document_id")
    if not document_id:
        st.info("Select a document from Evidence to open its workspace.")
        st.button("Open Evidence", on_click=_open_evidence)
        return

    db = _open_db()
    try:
        workspace = DocumentWorkspaceService.get_workspace(
            db, trusted.context, project.id, document_id
        )
    except DocumentWorkspaceNotFoundError:
        st.warning("The selected document is not available.")
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    overview = workspace.overview
    st.write(f"**Document:** {overview.filename}")
    st.write(f"**Project:** {overview.project_name}")
    st.write(f"**Type:** {overview.document_type}")
    st.write(f"**Uploaded:** {_fmt_dt(overview.uploaded_at)}")
    st.write(f"**Processing status:** {overview.extraction_status}")
    st.write(f"**Size:** {overview.file_size_bytes} bytes")
    st.write(
        "**Content availability:** "
        + ("available" if overview.content_available else "unavailable")
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Analyses", workspace.analysis_count)
    c2.metric("Findings", workspace.finding_count)
    c3.metric("Evidence", workspace.evidence_count)
    c4.metric("Related risks", workspace.risk_count)
    c5.metric("Related reports", workspace.report_count)

    _render_document_intelligence(trusted, project, document_id)

    st.divider()
    st.subheader("Workflow progress")
    progress = workspace.workflow
    current = next(
        (stage for stage in progress.stages if stage.status == "CURRENT"),
        None,
    )
    if progress.current_stage == "Complete":
        st.success("All nine workflow stages are complete.")
    elif current is not None:
        st.info(f"**Current stage:** {current.stage}. {current.detail}")
    else:
        st.caption("Workflow progress is available.")

    st.dataframe(_stage_rows(workspace, trusted), width="stretch", hide_index=True)
    st.caption(
        "Statuses are derived from persisted records. A later stage remains pending "
        "until its prerequisites exist; a successful run alone does not complete the workflow."
    )

    if progress.next_action_target:
        st.write(f"**Next action:** {progress.next_action_label}")
        if progress.next_action_target not in {
            "Evidence",
            "Automation Center",
            "Findings Review",
            "Risk Register",
            "Assessment Reports",
        }:
            st.caption("No supported navigation target is available for this action.")
        elif _action_allowed(
            trusted, progress.next_action_target, progress.next_action_label
        ):
            st.button(
                progress.next_action_label,
                type="primary",
                on_click=_navigate,
                args=(
                    progress.next_action_target,
                    progress.next_action_label,
                    progress.next_action_id,
                ),
            )
        else:
            st.warning("This action is not available for your role.")
    else:
        st.caption("No further action is required by the current workflow state.")

    st.divider()
    st.subheader("Processing history")
    if not workspace.analyses:
        st.caption("No semantic analysis executions are linked to this document.")
    else:
        st.dataframe(_analysis_rows(workspace), width="stretch", hide_index=True)
        run_ids = [
            item.workflow_run_id for item in workspace.analyses if item.workflow_run_id
        ]
        selected_run = st.selectbox("Open workflow run", ["None"] + run_ids)
        st.button(
            "Open run details",
            key="ws_open_run",
            disabled=selected_run == "None",
            on_click=_open_run,
            args=(selected_run,),
        )

    st.divider()
    st.subheader("Findings")
    if not workspace.findings:
        st.caption("No findings are linked to this document.")
    else:
        search = st.text_input("Search findings", key="ws_finding_search")
        needle = (search or "").strip().lower()
        filtered = [
            item
            for item in workspace.findings
            if not needle
            or needle in item.title.lower()
            or needle in item.finding_id.lower()
            or needle in item.category.lower()
        ]
        if not filtered:
            st.info("No findings match the current search.")
        else:
            st.dataframe(_finding_rows(filtered), width="stretch", hide_index=True)
            finding_ids = [item.finding_id for item in filtered]
            selected_finding = st.selectbox("Open finding", ["None"] + finding_ids)
            st.button(
                "Open finding details",
                key="ws_open_finding",
                disabled=selected_finding == "None",
                on_click=_open_finding,
                args=(selected_finding,),
            )

    st.divider()
    st.subheader("Evidence")
    if not workspace.evidence:
        st.caption("No evidence references are linked to this document.")
    else:
        st.dataframe(_evidence_rows(workspace), width="stretch", hide_index=True)
        st.caption(
            "Coordinates are shown only when the extractor determined them; "
            "otherwise the evidence is referenced as a source fragment."
        )

    st.divider()
    st.subheader("Related risks")
    if not workspace.risks:
        st.caption("No risks are linked to findings for this document.")
    else:
        st.dataframe(_risk_rows(workspace.risks), width="stretch", hide_index=True)
        risk_ids = [item.risk_id for item in workspace.risks]
        selected_risk = st.selectbox("Open risk", ["None"] + risk_ids)
        st.button(
            "Open risk detail",
            key="ws_open_risk",
            disabled=selected_risk == "None",
            on_click=_open_risk,
            args=(selected_risk,),
        )

    st.divider()
    st.subheader("Assessment reports")
    if not workspace.reports:
        st.caption(
            "No stored assessment report snapshot includes this document or its findings."
        )
    else:
        st.dataframe(_report_rows(workspace.reports), width="stretch", hide_index=True)
        report_ids = [item.report_id for item in workspace.reports]
        selected_report = st.selectbox("Open report", ["None"] + report_ids)
        st.button(
            "Open report detail",
            key="ws_open_report",
            disabled=selected_report == "None",
            on_click=_open_report,
            args=(selected_report,),
        )
        st.caption(
            "Reports are opened from their stored snapshots and are not regenerated."
        )

    st.divider()
    st.button("Run another analysis", type="primary", on_click=_open_automation)
    st.button("Back to Evidence", on_click=_open_evidence)

    if workspace.finding_status_counts:
        st.caption(
            "Finding status counts: "
            + ", ".join(
                f"{status}: {count}"
                for status, count in sorted(workspace.finding_status_counts.items())
            )
        )
