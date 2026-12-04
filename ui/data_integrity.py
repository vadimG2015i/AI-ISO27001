"""Administrative Data Integrity dashboard (Milestone 6.4.4).

Presentation only. Every operation is delegated to
``data_integrity_app_service`` (fail-closed RBAC) and the underlying
``DataIntegrityService`` / ``DataLifecycleService``. The UI never opens SQLite
for integrity work, never touches the file system, never computes hashes and
never stores a typed confirmation across reruns.
"""

from __future__ import annotations

import streamlit as st

from iso_assistant.services import data_integrity_app_service as app
from ui.auth import TrustedSession, _open_db

_GENERIC_ERROR = "The operation could not be completed. See the service log for details."


def _render_inventory(context, project) -> None:
    st.subheader("Read-only inventory")
    st.caption(
        "Scans database/file-system links and verifies existence, size, SHA-256 "
        "and path safety. The inventory never changes or deletes data."
    )
    project_id = project.id if project is not None else None
    if st.button("Run integrity inventory"):
        db = _open_db()
        try:
            result = app.inventory(context, db, project_id)
        except Exception:  # noqa: BLE001 - safe UI error
            st.error(_GENERIC_ERROR)
            return
        finally:
            db.close()
        st.success(f"Inventory {result.run_id} completed at {result.checked_at}")
        st.write(f"Files scanned: {result.files_scanned}")
        st.write(f"References checked: {result.references_checked}")
        if not result.issues:
            st.success("No integrity issues detected.")
            return
        for code, count in sorted(result.counts.items()):
            st.write(f"{code}: {count}")
        for issue in result.issues[:100]:
            location = issue.path or "-"
            st.write(
                f"[{issue.code.value}] {issue.entity_type} {issue.entity_id} "
                f"({location}) - {issue.detail}"
            )


def _render_lifecycle(context, project) -> None:
    st.subheader("Lifecycle map")
    st.caption(
        "Declared persistent entities, their file references and dependents. "
        "Read-only."
    )
    db = _open_db()
    try:
        entities = app.get_lifecycle_map(context, db)
    except Exception:  # noqa: BLE001
        st.error(_GENERIC_ERROR)
        return
    finally:
        db.close()
    for item in entities:
        dependents = ", ".join(
            f"{edge.entity_type}.{edge.field} ({edge.on_delete})"
            for edge in item.dependents
        )
        st.write(
            f"{item.entity_type} -> table {item.table}, file={item.file_field or '-'}, "
            f"dependents=[{dependents or 'none'}]"
        )

    st.divider()
    st.subheader("Dependency check")
    entity_type = st.selectbox(
        "Entity type", ["document", "assessment_report_export"], key="dep_entity_type"
    )
    entity_id = st.text_input("Entity ID", key="dep_entity_id")
    if st.button("Check dependencies"):
        if not entity_id:
            st.warning("Enter an entity ID.")
            return
        db = _open_db()
        try:
            report = app.dependency_report(context, db, entity_type, entity_id)
        except Exception:  # noqa: BLE001
            st.error(_GENERIC_ERROR)
            return
        finally:
            db.close()
        st.write(f"Exists: {report.exists}")
        st.write(f"Blocking dependents: {report.blocking_count}")
        for dep in report.dependencies:
            st.write(f"{dep.entity_type}.{dep.field}: {dep.count} (blocking={dep.blocking})")


def _render_deletion(context, project) -> None:
    st.subheader("Controlled deletion")
    st.warning(
        "Deletion requires an exact typed confirmation and a fresh dependency "
        "check. Data is never deleted automatically."
    )
    entity_type = st.selectbox(
        "Entity type", ["document", "assessment_report_export"], key="del_entity_type"
    )
    entity_id = st.text_input("Entity ID", key="del_entity_id")
    if st.button("Build deletion plan"):
        if not entity_id:
            st.warning("Enter an entity ID.")
            return
        db = _open_db()
        try:
            plan = app.plan_deletion(context, db, entity_type, entity_id)
        except Exception:  # noqa: BLE001
            st.error(_GENERIC_ERROR)
            return
        finally:
            db.close()
        st.session_state["data_integrity_plan"] = plan
        st.write(f"Plan {plan.plan_id} | safe={plan.safe}")
        for action in plan.actions:
            st.write(f"{action.action}: {action.entity_type} {action.entity_id} {action.path or ''}")
        for warning in plan.warnings:
            st.warning(warning)

    plan = st.session_state.get("data_integrity_plan")
    if plan is None:
        return
    phrase = app.deletion_confirmation_phrase(plan.entity_type, plan.entity_id)
    confirmation = st.text_input(f"Type exactly: {phrase}", key="del_confirmation")
    if st.button("Execute deletion"):
        db = _open_db()
        try:
            result = app.execute_deletion(context, db, plan, confirmation)
        except Exception:  # noqa: BLE001
            st.error(_GENERIC_ERROR)
            return
        finally:
            db.close()
        st.session_state.pop("data_integrity_plan", None)
        st.success(f"Deletion {result.status}: {', '.join(result.actions_taken)}")


def _render_reconciliation(context, project) -> None:
    st.subheader("Safe reconciliation")
    st.caption(
        "Only orphan files can be quarantined (moved, never deleted) and only "
        "after a fresh re-verification. All other issues are report-only."
    )
    project_id = project.id if project is not None else None
    if st.button("Build reconciliation plan"):
        db = _open_db()
        try:
            plan = app.plan_reconciliation(context, db, project_id)
        except Exception:  # noqa: BLE001
            st.error(_GENERIC_ERROR)
            return
        finally:
            db.close()
        st.session_state["data_integrity_recon_plan"] = plan
        quarantined = [a for a in plan.actions if a.action == "QUARANTINE_ORPHAN_FILE"]
        st.write(f"Plan {plan.plan_id} | quarantine candidates: {len(quarantined)}")
        for action in plan.actions[:100]:
            st.write(f"[{action.code}] {action.action} {action.path or '-'}")

    plan = st.session_state.get("data_integrity_recon_plan")
    if plan is None:
        return
    phrase = app.reconciliation_confirmation_phrase(plan.run_id)
    confirmation = st.text_input(f"Type exactly: {phrase}", key="recon_confirmation")
    if st.button("Execute reconciliation"):
        db = _open_db()
        try:
            result = app.execute_reconciliation(
                context, db, plan, confirmation, project_id
            )
        except Exception:  # noqa: BLE001
            st.error(_GENERIC_ERROR)
            return
        finally:
            db.close()
        st.session_state.pop("data_integrity_recon_plan", None)
        st.success(
            f"Reconciliation {result.status}: quarantined={len(result.quarantined)} "
            f"skipped={len(result.skipped)}"
        )


def render_data_integrity(trusted: TrustedSession, project) -> None:
    """Entry point for the Administration -> Data Integrity page."""

    context = trusted.context
    if context.role.value != "ADMINISTRATOR":
        st.error("Administrator role is required.")
        return
    st.title("Data Integrity")
    inventory_tab, lifecycle_tab, deletion_tab, reconciliation_tab = st.tabs(
        [
            "Inventory",
            "Lifecycle & Dependencies",
            "Controlled Deletion",
            "Reconciliation",
        ]
    )
    with inventory_tab:
        _render_inventory(context, project)
    with lifecycle_tab:
        _render_lifecycle(context, project)
    with deletion_tab:
        _render_deletion(context, project)
    with reconciliation_tab:
        _render_reconciliation(context, project)