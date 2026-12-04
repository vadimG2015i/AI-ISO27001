"""Asset Inventory UI (TASK 7.6.1).

Presentation layer only. All reads, RBAC, lifecycle transitions and audit go
through :class:`~iso_assistant.services.asset_inventory_service.AssetInventoryService`.
No direct SQL, no UserContext construction, no ORM writes, no LLM involvement.
"""

from __future__ import annotations

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from iso_assistant.asset.contracts import (
    AssetIntegrityError,
    AssetNotFoundError,
    AssetTransitionError,
)
from iso_assistant.constants import (
    AssetCategory,
    AssetCriticality,
    AssetLifecycleStatus,
    AssetRelationshipType,
    AssetRiskRelationType,
    InformationClassification,
)
from iso_assistant.db.connection import SessionLocal
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services.asset_inventory_service import AssetInventoryService

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "Assets could not be loaded."
GENERIC_SAVE_ERROR = "The asset could not be saved. Please try again."

_CATEGORY_LABELS = {c.value: c.value for c in AssetCategory}
_STATUS_LABELS = {s.value: s.value for s in AssetLifecycleStatus}
_REL_LABELS = {r.value: r.value for r in AssetRelationshipType}
_RISK_REL_LABELS = {r.value: r.value for r in AssetRiskRelationType}
_CLASS_LABELS = {c.value: c.value for c in InformationClassification}
_CRIT_LABELS = {c.value: c.value for c in AssetCriticality}


def _open_db():
    return SessionLocal()


def _fmt_dt(value) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def render_asset_inventory(trusted, project) -> None:
    st.title("Asset Inventory")
    if project is None:
        st.info("Select a project to manage its asset inventory.")
        return
    db = _open_db()
    try:
        assets = AssetInventoryService.list_assets(db, trusted.context, project.id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        db.close()
        return
    except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
        st.error(GENERIC_LOAD_ERROR)
        db.close()
        return
    db.close()

    st.caption(
        f"{len(assets)} asset(s) registered. Assets are managed through the "
        "service layer with RBAC and audit."
    )
    can_manage = trusted.context.has_permission(
        __import__("iso_assistant.constants", fromlist=["Permission"]).Permission.MANAGE_ASSETS
    )

    _render_filters_and_table(assets)

    if can_manage:
        _render_create_form(trusted, project)
        _render_detail_panel(trusted, project, assets)
    else:
        st.info("You have read-only access to the asset inventory.")


def _render_filters_and_table(assets) -> None:
    categories = sorted({a.category for a in assets})
    statuses = sorted({a.status for a in assets})
    owners = sorted({a.owner_user_id for a in assets if a.owner_user_id})
    criticalities = sorted({a.business_criticality for a in assets if a.business_criticality})

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        f_category = st.selectbox("Category", ["(all)"] + categories, key="asset_f_cat")
    with col2:
        f_status = st.selectbox("Status", ["(all)"] + statuses, key="asset_f_status")
    with col3:
        f_owner = st.selectbox("Owner", ["(all)"] + owners, key="asset_f_owner")
    with col4:
        f_crit = st.selectbox(
            "Criticality", ["(all)"] + criticalities, key="asset_f_crit"
        )

    filtered = assets
    if f_category != "(all)":
        filtered = [a for a in filtered if a.category == f_category]
    if f_status != "(all)":
        filtered = [a for a in filtered if a.status == f_status]
    if f_owner != "(all)":
        filtered = [a for a in filtered if a.owner_user_id == f_owner]
    if f_crit != "(all)":
        filtered = [a for a in filtered if a.business_criticality == f_crit]

    if not filtered:
        st.info("No assets match the current filters.")
        return

    rows = [
        {
            "Code": a.asset_code,
            "Name": a.name,
            "Category": a.category,
            "Type": a.asset_type,
            "Status": a.status,
            "Owner": a.owner_user_id or "—",
            "Criticality": a.business_criticality or "—",
            "Classification": a.information_classification or "—",
            "Updated": _fmt_dt(a.updated_at),
        }
        for a in filtered
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)
    st.session_state["asset_codes"] = [a.asset_code for a in filtered]


def _render_create_form(trusted, project) -> None:
    with st.expander("Create new asset", expanded=False):
        with st.form("asset_create_form"):
            asset_code = st.text_input("Asset code *", key="asset_new_code")
            name = st.text_input("Name *", key="asset_new_name")
            description = st.text_area("Description", key="asset_new_desc")
            category = st.selectbox(
                "Category",
                list(_CATEGORY_LABELS.values()),
                key="asset_new_cat",
            )
            asset_type = st.text_input("Asset type", key="asset_new_type")
            owner_user_id = st.text_input("Owner user ID", key="asset_new_owner")
            custodian_user_id = st.text_input(
                "Custodian user ID", key="asset_new_custodian"
            )
            organizational_area = st.text_input(
                "Organizational area", key="asset_new_area"
            )
            confidentiality = st.text_input("Confidentiality (C)", key="asset_new_c")
            integrity = st.text_input("Integrity (I)", key="asset_new_i")
            availability = st.text_input("Availability (A)", key="asset_new_a")
            business_criticality = st.selectbox(
                "Business criticality",
                [""] + list(_CRIT_LABELS.values()),
                key="asset_new_crit",
            )
            information_classification = st.selectbox(
                "Information classification",
                [""] + list(_CLASS_LABELS.values()),
                key="asset_new_class",
            )
            regulatory_relevance = st.text_area(
                "Regulatory / compliance relevance", key="asset_new_reg"
            )
            submitted = st.form_submit_button("Create asset")
        if submitted:
            db = _open_db()
            try:
                AssetInventoryService.create_asset(
                    db,
                    trusted.context,
                    project.id,
                    asset_code=asset_code,
                    name=name,
                    description=description,
                    category=category,
                    asset_type=asset_type,
                    owner_user_id=owner_user_id or None,
                    custodian_user_id=custodian_user_id or None,
                    organizational_area=organizational_area,
                    confidentiality=confidentiality,
                    integrity=integrity,
                    availability=availability,
                    business_criticality=business_criticality,
                    information_classification=information_classification,
                    regulatory_relevance=regulatory_relevance,
                )
                db.commit()
                st.success("Asset created.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
            except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
            finally:
                db.close()


def _render_detail_panel(trusted, project, assets) -> None:
    codes = st.session_state.get("asset_codes", [])
    if not codes:
        return
    selected_code = st.selectbox("Asset to manage", codes, key="asset_detail_code")
    asset = next((a for a in assets if a.asset_code == selected_code), None)
    if asset is None:
        return

    st.subheader(f"Asset {asset.asset_code} — {asset.name}")
    db = _open_db()
    try:
        context = AssetInventoryService.get_asset_risk_context(
            db, trusted.context, project.id, asset.asset_id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        db.close()
        return
    except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
        st.error(GENERIC_LOAD_ERROR)
        db.close()
        return

    st.markdown("**Classification**")
    st.write(
        f"C: {context.asset.confidentiality or '—'} | "
        f"I: {context.asset.integrity or '—'} | "
        f"A: {context.asset.availability or '—'} | "
        f"Criticality: {context.asset.business_criticality or '—'} | "
        f"Class: {context.asset.information_classification or '—'}"
    )
    st.markdown("**Owner / Custodian**")
    st.write(
        f"Owner: {context.asset.owner_user_id or '—'} | "
        f"Custodian: {context.asset.custodian_user_id or '—'}"
    )

    st.markdown("**Linked risks**")
    if context.risks:
        st.dataframe(
            [
                {
                    "Risk": r.risk_title,
                    "Status": r.risk_status,
                    "Inherent": r.inherent_risk_level or "—",
                    "Residual": r.residual_risk_level or "—",
                    "Treatment": r.treatment_status,
                    "Relation": r.relation_type,
                }
                for r in context.risks
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No linked risks.")

    st.markdown("**Dependencies / relationships**")
    if context.relationships:
        st.dataframe(
            [
                {
                    "Related": f"{r.related_asset_code} — {r.related_asset_name}",
                    "Type": r.relationship_type,
                    "Rationale": r.rationale,
                }
                for r in context.relationships
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No asset relationships.")

    st.markdown("**Linked controls (catalog association — not proof of implementation)**")
    if context.controls:
        st.dataframe(
            [
                {
                    "Control": c.control_id,
                    "Title": c.control_title or "—",
                    "Purpose": c.purpose,
                    "Provenance": c.provenance,
                    "Implementation": c.implementation_status or "Not implemented",
                }
                for c in context.controls
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No linked controls.")

    st.markdown("**Linked evidence**")
    if context.evidence:
        st.dataframe(
            [
                {
                    "Evidence": e.passage_evidence_id,
                    "Purpose": e.purpose,
                    "Provenance": e.provenance,
                }
                for e in context.evidence
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No linked evidence.")

    _render_status_actions(trusted, project, asset)
    _render_ownership_form(trusted, project, asset)
    _render_link_risk(trusted, project, asset, db)
    db.close()


def _render_status_actions(trusted, project, asset) -> None:
    from iso_assistant.constants import ASSET_STATUS_TRANSITIONS

    allowed = sorted(ASSET_STATUS_TRANSITIONS.get(asset.status, set()))
    with st.form("asset_status_form"):
        st.write(f"Current status: **{asset.status}**")
        new_status = st.selectbox(
            "New status", allowed if allowed else ["(no transitions)"],
            key="asset_status_new",
        )
        reason = st.text_input("Reason", key="asset_status_reason")
        submitted = st.form_submit_button("Change status")
    if submitted and new_status != "(no transitions)":
        db = _open_db()
        try:
            AssetInventoryService.change_status(
                db,
                trusted.context,
                project.id,
                asset.asset_id,
                new_status,
                reason=reason,
            )
            db.commit()
            st.success("Status changed.")
            st.rerun()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
        except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
        finally:
            db.close()

    if st.button("Archive asset", key="asset_archive_btn"):
        db = _open_db()
        try:
            AssetInventoryService.archive_asset(
                db, trusted.context, project.id, asset.asset_id
            )
            db.commit()
            st.success("Asset archived.")
            st.rerun()
        except UnauthorizedActionError:
            db.rollback()
            st.error(GENERIC_ACCESS_ERROR)
        except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
            db.rollback()
            st.error(GENERIC_SAVE_ERROR)
        finally:
            db.close()


def _render_ownership_form(trusted, project, asset) -> None:
    with st.expander("Edit ownership", expanded=False):
        with st.form("asset_ownership_form"):
            owner_user_id = st.text_input(
                "Owner user ID (blank = unchanged)", key="asset_own_id"
            )
            clear_owner = st.checkbox("Clear owner", key="asset_own_clear")
            custodian_user_id = st.text_input(
                "Custodian user ID (blank = unchanged)", key="asset_cus_id"
            )
            clear_custodian = st.checkbox("Clear custodian", key="asset_cus_clear")
            submitted = st.form_submit_button("Update ownership")
        if submitted:
            db = _open_db()
            try:
                AssetInventoryService.update_asset(
                    db,
                    trusted.context,
                    project.id,
                    asset.asset_id,
                    owner_user_id=owner_user_id or None,
                    clear_owner=clear_owner,
                    custodian_user_id=custodian_user_id or None,
                    clear_custodian=clear_custodian,
                )
                db.commit()
                st.success("Ownership updated.")
                st.rerun()
            except UnauthorizedActionError:
                db.rollback()
                st.error(GENERIC_ACCESS_ERROR)
            except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
                db.rollback()
                st.error(GENERIC_SAVE_ERROR)
            finally:
                db.close()


def _render_link_risk(trusted, project, asset, db) -> None:
    try:
        risks = AssetInventoryService.list_linkable_risks(
            db, trusted.context, project.id
        )
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
        st.error(GENERIC_LOAD_ERROR)
        return
    if not risks:
        return
    with st.expander("Link a risk to this asset", expanded=False):
        options = {f"{r.title} ({r.risk_id[:8]})": r.risk_id for r in risks}
        with st.form("asset_link_risk_form"):
            choice = st.selectbox("Risk", list(options.keys()), key="asset_link_risk")
            relation_type = st.selectbox(
                "Relation type",
                list(_RISK_REL_LABELS.values()),
                key="asset_link_risk_rel",
            )
            rationale = st.text_input("Rationale", key="asset_link_risk_why")
            submitted = st.form_submit_button("Link risk")
        if submitted:
            ldb = _open_db()
            try:
                AssetInventoryService.link_risk(
                    ldb,
                    trusted.context,
                    project.id,
                    asset.asset_id,
                    options[choice],
                    relation_type=relation_type,
                    rationale=rationale,
                )
                ldb.commit()
                st.success("Risk linked.")
                st.rerun()
            except UnauthorizedActionError:
                ldb.rollback()
                st.error(GENERIC_ACCESS_ERROR)
            except (AssetIntegrityError, AssetNotFoundError, AssetTransitionError, SQLAlchemyError):
                ldb.rollback()
                st.error(GENERIC_SAVE_ERROR)
            finally:
                ldb.close()