"""Statement of Applicability lifecycle page."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st

from iso_assistant.constants import Permission, SoAWorkflowStatus
from iso_assistant.db.connection import SessionLocal
from iso_assistant.soa.service import StatementOfApplicabilityService
from ui.auth import (
    get_valid_selected_project,
    render_sidebar,
    require_trusted_session,
)

trusted = require_trusted_session()
project = get_valid_selected_project(trusted)
render_sidebar(trusted, project)

st.title("Statement of Applicability")
if project is None:
    st.info("Select a project to manage its Statement of Applicability.")
    st.stop()

with SessionLocal() as db:
    versions = StatementOfApplicabilityService.list_versions(
        db, project.id, trusted.context
    )

    if trusted.context.has_permission(Permission.UPDATE_SOA):
        if st.button("Create draft SoA", key="soa_create_draft"):
            try:
                StatementOfApplicabilityService.create_draft(
                    db, project.id, None, trusted.context
                )
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error("A draft could not be created. An existing draft may already exist.")
        if versions and any(
            v.workflow_status == SoAWorkflowStatus.APPROVED.value for v in versions
        ):
            if st.button("Create revision from approved SoA", key="soa_create_revision"):
                try:
                    StatementOfApplicabilityService.create_revision(
                        db, project.id, trusted.context
                    )
                    st.rerun()
                except Exception:  # noqa: BLE001
                    st.error("A revision could not be created.")

    if not versions:
        st.info("No SoA versions yet.")
        st.stop()

    labels = {
        f"v{v.version_number} · {v.workflow_status} · {v.fingerprint[:12]}": v
        for v in versions
    }
    selected_label = st.selectbox("SoA version", list(labels), key="soa_version")
    version = labels[selected_label]
    st.caption(
        f"Catalog `{version.catalog_version}` · created by `{version.created_by}` · "
        f"approved by `{version.approved_by or '—'}`"
    )

    items = {item.control_id: item for item in version.items}
    control_id = st.selectbox(
        "Control", sorted(items), key="soa_control"
    )
    item = items[control_id]
    st.write(f"**{item.control_title or control_id}**")
    st.write(item.control_description or "")

    if version.workflow_status == SoAWorkflowStatus.DRAFT.value and trusted.context.has_permission(
        Permission.UPDATE_SOA
    ):
        is_applicable = st.checkbox("Applicable", value=item.is_applicable, key="soa_applicable")
        justification = st.text_area(
            "Justification (required for exclusion)",
            value=item.justification,
            key="soa_justification",
        )
        implementation_status = st.text_input(
            "Implementation status",
            value=item.implementation_status,
            key="soa_impl",
        )
        responsible_role = st.text_input(
            "Responsible role", value=item.responsible_role or "", key="soa_role"
        )
        target_date = st.text_input(
            "Target date", value=item.target_date or "", key="soa_target"
        )
        risk_ids = st.text_area("Risk IDs JSON", value=json.dumps(item.risk_ids), key="soa_risks")
        treatment_ids = st.text_area(
            "Treatment IDs JSON", value=json.dumps(item.treatment_ids), key="soa_treatments"
        )
        evidence_ids = st.text_area(
            "Evidence IDs JSON", value=json.dumps(item.evidence_ids), key="soa_evidence"
        )
        assessment_snapshot_id = st.text_input(
            "Assessment snapshot ID",
            value=item.assessment_snapshot_id or "",
            key="soa_snapshot",
        )
        if st.button("Save control decision", key="soa_save_item"):
            try:
                StatementOfApplicabilityService.update_item(
                    db,
                    version.soa_version_id,
                    control_id,
                    is_applicable=is_applicable,
                    justification=justification,
                    implementation_status=implementation_status,
                    responsible_role=responsible_role or None,
                    target_date=target_date or None,
                    risk_ids=json.loads(risk_ids or "[]"),
                    treatment_ids=json.loads(treatment_ids or "[]"),
                    evidence_ids=json.loads(evidence_ids or "[]"),
                    assessment_snapshot_id=assessment_snapshot_id or None,
                    user_context=trusted.context,
                )
                st.success("Control decision saved.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error("The control decision could not be saved.")

    if item.conflicts:
        st.warning("Conflicts require review before approval.")
        st.json(item.conflicts)

    if version.workflow_status == SoAWorkflowStatus.DRAFT.value and trusted.context.has_permission(
        Permission.UPDATE_SOA
    ):
        if st.button("Submit for review", key="soa_submit"):
            try:
                StatementOfApplicabilityService.submit_for_review(
                    db, version.soa_version_id, trusted.context
                )
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error("The SoA is incomplete or has unresolved conflicts.")
    if version.workflow_status == SoAWorkflowStatus.UNDER_REVIEW.value and trusted.context.has_permission(
        Permission.VERIFY_SOA
    ):
        rationale = st.text_area("Approval rationale", key="soa_approval_rationale")
        if st.button("Approve SoA", key="soa_approve"):
            try:
                StatementOfApplicabilityService.approve(
                    db, version.soa_version_id, rationale, trusted.context
                )
                st.success("SoA approved as a new immutable version.")
                st.rerun()
            except Exception:  # noqa: BLE001
                st.error("The SoA could not be approved.")

    st.subheader("History")
    st.dataframe(
        [
            {
                "Version": v.version_number,
                "Status": v.workflow_status,
                "Catalog": v.catalog_version,
                "Approved by": v.approved_by or "—",
                "Fingerprint": v.fingerprint,
            }
            for v in versions
        ],
        width="stretch",
        hide_index=True,
    )
    approved = [v for v in versions if v.workflow_status == SoAWorkflowStatus.APPROVED.value]
    if len(approved) >= 2 and trusted.context.has_permission(Permission.VIEW_PROJECT):
        older, newer = approved[-2], approved[-1]
        changes = StatementOfApplicabilityService.diff_versions(
            db, older.soa_version_id, newer.soa_version_id, trusted.context
        )
        st.write(f"Changes v{older.version_number} → v{newer.version_number}:")
        st.json(changes)