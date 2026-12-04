"""Administrative Backup & Restore web workspace (Stage 5.2).

Presentation only. Every operation is delegated to
``backup_restore_app_service`` (fail-closed RBAC) and the existing Backup Set,
Restore Staging, and Restore Activation services. The UI never opens SQLite,
copies files, computes hashes, or interprets the recovery journal itself.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from iso_assistant.config import settings
from iso_assistant.services import backup_restore_app_service as app
from iso_assistant.services.restore_activation_service import RestoreActivationRequest
from iso_assistant.services.restore_staging_service import RestoreRequest
from ui.auth import TrustedSession

_MAINTENANCE_WARNING = (
    "Подтверждение является заявлением оператора. Приложение не обнаруживает "
    "автоматически все процессы, которые могут изменять базу данных или файлы. "
    "Технический write gate отсутствует."
)
_ATOMICITY_WARNING = (
    "Активация восстановления изменяет рабочую базу данных и файловые ресурсы. "
    "Операция не является глобально атомарной между SQLite и файловой системой. "
    "В случае сбоя может потребоваться ручное восстановление по журналу."
)
_AMBIGUOUS_WARNING = (
    "Автоматическое продолжение запрещено. Не выполняйте destructive операции "
    "до ручного анализа состояния файловой системы и журнала."
)


def _engine():
    from iso_assistant.db.connection import engine

    return engine


def _render_backup_management(context) -> None:
    st.subheader("Backup Management")
    st.warning(_MAINTENANCE_WARNING)
    with st.form("backup_create_form"):
        destination = st.text_input(
            "Backup Set destination", value=str(settings.backup_root)
        )
        offline = st.checkbox("I confirm the application is offline/quiescent")
        submitted = st.form_submit_button("Create Backup Set", type="primary")
    if submitted:
        if not offline:
            st.error("Offline/maintenance confirmation is required.")
        else:
            try:
                result = app.create_backup(
                    context,
                    _engine(),
                    Path(destination),
                    offline_confirmed=True,
                    upload_dir=settings.upload_dir,
                    export_dir=settings.export_dir,
                )
            except Exception:  # noqa: BLE001 - safe UI error
                st.error("Backup creation failed. See the service log for details.")
            else:
                st.success(f"Backup Set created: {result.backup_set_id}")
                st.write(f"Status: {result.status}")
                st.write(
                    f"Files: {result.file_count} ({result.total_size_bytes} bytes)"
                )

    st.divider()
    st.subheader("Available Backup Sets")
    try:
        summaries = app.list_backups(context, settings.backup_root)
    except Exception:  # noqa: BLE001
        summaries = []
    if not summaries:
        st.info("No Backup Sets found under the configured backup root.")
        return
    options = [s.backup_set_id for s in summaries]
    selected = st.selectbox("Select a Backup Set", options)
    summary = next(s for s in summaries if s.backup_set_id == selected)
    st.write(
        f"Created: {summary.created_at} | Status: {summary.status} | "
        f"Files: {summary.file_count} ({summary.total_size_bytes} bytes)"
    )
    if st.button("Verify selected Backup Set"):
        try:
            result = app.verify_backup(context, Path(summary.path))
        except Exception:  # noqa: BLE001
            st.error("Verification failed. See the service log for details.")
        else:
            st.write(f"Verification status: {result.status}")
            for check in result.checks:
                st.write(f"[{check.status}] {check.name}: {check.summary}")
            for warning in result.warnings:
                st.warning(warning)


def _render_restore_workspace(context) -> None:
    st.subheader("Restore Workspace")
    try:
        summaries = app.list_backups(context, settings.backup_root)
    except Exception:  # noqa: BLE001
        summaries = []
    if not summaries:
        st.info("No Backup Sets available to restore.")
        return
    options = [s.backup_set_id for s in summaries]
    selected = st.selectbox("Backup Set to restore", options, key="restore_backup")
    summary = next(s for s in summaries if s.backup_set_id == selected)

    with st.form("restore_stage_form"):
        database_target = st.text_input("Target database", value="")
        upload_target = st.text_input("Target uploads", value=str(settings.upload_dir))
        export_target = st.text_input("Target exports", value=str(settings.export_dir))
        operator_confirmed = st.checkbox("I have reviewed the restore intent")
        stage_submitted = st.form_submit_button("Preflight and stage")
    if stage_submitted:
        if not operator_confirmed:
            st.error("Operator confirmation is required.")
        else:
            try:
                result = app.stage_restore(
                    context,
                    RestoreRequest(
                        source_backup_set=Path(summary.path),
                        database_target=Path(database_target),
                        upload_target=Path(upload_target),
                        export_target=Path(export_target),
                        staging_parent=settings.restore_staging_parent,
                        operator_confirmed=True,
                    ),
                )
            except Exception:  # noqa: BLE001
                st.error("Restore staging failed. See the service log for details.")
            else:
                st.session_state["restore_stage_result"] = result
                st.write(f"Staging status: {result.status}")
                st.write(f"Operation ID: {result.operation_id}")
                for check in result.checks:
                    st.write(f"[{check.status}] {check.name}: {check.summary}")

    result = st.session_state.get("restore_stage_result")
    if result is None or result.status != "restore_staged_verified":
        return

    st.divider()
    st.subheader("Restore Preview")
    st.warning(_ATOMICITY_WARNING)
    st.write(f"Backup Set ID: {result.backup_set_id}")
    st.write(f"Staging operation ID: {result.operation_id}")
    st.write(f"Staging path: {result.staging_path}")
    st.write(f"Target database: {database_target}")
    st.write(f"Target uploads: {upload_target}")
    st.write(f"Target exports: {export_target}")

    with st.form("restore_activate_form"):
        maintenance = st.checkbox("I confirm maintenance/offline state")
        confirmation = st.text_input(
            "Type confirmation", value="", key="restore_confirmation"
        )
        activate = st.form_submit_button("Activate restore", type="primary")
    if activate:
        phrase = app.confirmation_phrase(result.backup_set_id or "")
        if not maintenance:
            st.error("Maintenance/offline confirmation is required.")
        elif not app.is_valid_confirmation(result.backup_set_id or "", confirmation):
            st.error(f"Confirmation must be exactly: {phrase}")
        else:
            try:
                activation = app.activate_restore(
                    context,
                    RestoreActivationRequest(
                        source_backup_set=Path(summary.path),
                        staged_restore_path=Path(result.staging_path),
                        database_target=Path(database_target),
                        upload_target=Path(upload_target),
                        export_target=Path(export_target),
                        staging_parent=settings.restore_staging_parent,
                        safety_backup_parent=settings.restore_safety_backup_parent,
                        journal_path=settings.restore_recovery_journal,
                        user_context=context,
                        maintenance_confirmed=True,
                        confirmation_text=confirmation,
                        backup_set_id=result.backup_set_id or "",
                    ),
                    _engine(),
                )
            except Exception:  # noqa: BLE001
                st.error("Activation could not be started. See the service log.")
            else:
                st.session_state["restore_activation_result"] = activation
                st.write(f"Activation status: {activation.status}")
                st.write(f"Rollback status: {activation.rollback_status}")
                st.write(f"Journal status: {activation.journal_status}")
                if activation.next_safe_step:
                    st.warning(activation.next_safe_step)


def _render_recovery_status(context) -> None:
    st.subheader("Recovery Status")
    st.caption("Read-only analysis. Inspection never performs recovery.")
    operation_id = st.text_input("Operation ID", value="", key="inspect_operation")
    if not operation_id:
        return
    if st.button("Inspect recovery journal"):
        rollback_dir = settings.restore_staging_parent / f"rollback-{operation_id}"
        safety = (
            settings.restore_safety_backup_parent
            / f"safety-backup-{st.session_state.get('inspect_backup_set_id', '')}-{operation_id}"
        )
        try:
            inspection = app.inspect_recovery_state(
                context,
                settings.restore_recovery_journal,
                operation_id,
                rollback_dir,
                safety,
            )
        except Exception:  # noqa: BLE001
            st.error("Recovery inspection failed.")
        else:
            st.write(f"State: {inspection.state}")
            st.write(f"Journal status: {inspection.journal_status}")
            for item in inspection.unresolved_renames:
                st.warning(f"Unresolved rename: {item}")
            if inspection.state in ("incomplete_activation", "incomplete_rollback"):
                st.warning(_AMBIGUOUS_WARNING)
            if inspection.next_safe_step:
                st.info(inspection.next_safe_step)


def _render_scheduling(context) -> None:
    st.subheader("Scheduling")
    st.caption(
        "Automatic Backup is disabled until an administrator enables it. "
        "Enabling the schedule is an operator assertion, not a technical "
        "write/quiescence gate."
    )
    try:
        snapshot = app.operational_snapshot(context)
    except Exception:  # noqa: BLE001
        st.error("Scheduler status is unavailable.")
        return
    st.write(f"Scheduler enabled: {snapshot.scheduler_enabled}")
    st.write(f"Administrator enabled: {snapshot.scheduler_admin_enabled}")
    st.write(f"Last status: {snapshot.scheduler_status}")
    st.write(f"Last run: {snapshot.last_run_at}")
    st.write(f"Next run: {snapshot.next_run_at}")
    st.write(
        f"Successes: {snapshot.success_count} | Failures: {snapshot.failure_count}"
    )
    if st.button("Run scheduler tick now"):
        try:
            result = app.scheduler_tick(context)
        except Exception:  # noqa: BLE001
            st.error("Scheduler tick failed. See the service log.")
        else:
            st.write(f"Tick result: {result.reason} (status={result.status})")


def _render_retention(context) -> None:
    st.subheader("Retention")
    try:
        plan = app.retention_preview(context)
    except Exception:  # noqa: BLE001
        st.error("Retention preview is unavailable.")
        return
    st.write(f"Retention enabled: {plan.enabled}")
    if not plan.enabled:
        st.warning(
            "Retention is not configured. Automatic deletion is forbidden until "
            "an administrator enables a retention policy."
        )
        return
    st.write(f"Candidates: {plan.count} | Freed bytes: {plan.freed_bytes}")
    st.write(f"Retained: {', '.join(plan.retained) or '(none)'}")
    for candidate in plan.candidates:
        st.write(
            f"[delete] {candidate.backup_set_id} ({candidate.reason}, "
            f"{candidate.size_bytes} bytes)"
        )
    for warning in plan.warnings:
        st.warning(warning)
    if plan.count == 0:
        return
    phrase = app.retention_confirmation_phrase(plan.count)
    with st.form("retention_execute_form"):
        confirmation = st.text_input(
            "Type confirmation", value="", key="retention_confirmation"
        )
        approved = st.checkbox("I have reviewed the retention plan")
        submitted = st.form_submit_button("Delete approved Backup Sets", type="primary")
    if submitted:
        if not approved:
            st.error("Review confirmation is required.")
        elif not app.is_valid_retention_confirmation(plan.count, confirmation):
            st.error(f"Confirmation must be exactly: {phrase}")
        else:
            try:
                result = app.retention_execute(context, plan, confirmation)
            except Exception:  # noqa: BLE001
                st.error("Retention deletion failed. See the service log.")
            else:
                st.success(
                    f"Deleted {len(result['deleted'])} Backup Sets "
                    f"({result['freed_bytes']} bytes freed)."
                )


def _render_monitoring(context) -> None:
    st.subheader("Monitoring")
    try:
        snapshot = app.operational_snapshot(context)
    except Exception:  # noqa: BLE001
        st.error("Monitoring is unavailable.")
        return
    c1, c2, c3 = st.columns(3)
    c1.metric("Backup Sets", snapshot.total_backups)
    c2.metric("Verified", snapshot.verified_backups)
    c3.metric("Total size (bytes)", snapshot.total_size_bytes)
    st.write(f"Last backup: {snapshot.last_backup_at}")
    st.write(f"Last verified Backup Set: {snapshot.last_verified_backup_id}")
    st.write(f"Last Restore Drill: {snapshot.last_drill_status} ({snapshot.last_drill_at})")
    st.write(f"Free storage (bytes): {snapshot.free_bytes}")
    st.write(f"Retention candidates: {snapshot.retention_candidate_count}")
    for warning in snapshot.warnings:
        st.warning(warning)


def _render_drills(context) -> None:
    st.subheader("Restore Drills")
    st.caption(
        "A Restore Drill performs a real isolated restore into temporary targets. "
        "Live data is never used as a drill target."
    )
    try:
        snapshot = app.operational_snapshot(context)
    except Exception:  # noqa: BLE001
        snapshot = None
    if snapshot is not None:
        st.write(f"Last drill: {snapshot.last_drill_status} ({snapshot.last_drill_at})")
    if st.button("Run isolated Restore Drill"):
        try:
            result = app.run_restore_drill(context)
        except Exception:  # noqa: BLE001
            st.error("Restore Drill could not be started. See the service log.")
        else:
            st.write(f"Drill status: {result.status}")
            st.write(f"Operation ID: {result.operation_id}")
            for check in result.checks:
                st.write(f"[{check}]")
            if result.artifact_path:
                st.warning(f"Artifacts retained for investigation: {result.artifact_path}")


def _render_notifications(context) -> None:
    st.subheader("Notifications")
    st.caption("Internal administrator notifications. No external channels are configured.")
    try:
        records = app.list_notifications(context)
    except Exception:  # noqa: BLE001
        st.error("Notifications are unavailable.")
        return
    if not records:
        st.info("No operational notifications recorded.")
        return
    for record in records[-20:]:
        st.write(
            f"{record.get('timestamp')} | {record.get('event_type')} | "
            f"{record.get('status')} | {record.get('message')}"
        )


def render_backup_restore(trusted: TrustedSession, project) -> None:
    """Entry point for the Administration → Backup & Restore page."""

    context = trusted.context
    if context.role.value != "ADMINISTRATOR":
        st.error("Administrator role is required.")
        return
    st.title("Backup & Restore")
    backup_tab, restore_tab, recovery_tab = st.tabs(
        ["Backup Management", "Restore Workspace", "Recovery Status"]
    )
    with backup_tab:
        _render_backup_management(context)
    with restore_tab:
        _render_restore_workspace(context)
    with recovery_tab:
        _render_recovery_status(context)

    schedule_tab, retention_tab, monitor_tab, drill_tab, notify_tab = st.tabs(
        [
            "Scheduling",
            "Retention",
            "Monitoring",
            "Restore Drills",
            "Notifications",
        ]
    )
    with schedule_tab:
        _render_scheduling(context)
    with retention_tab:
        _render_retention(context)
    with monitor_tab:
        _render_monitoring(context)
    with drill_tab:
        _render_drills(context)
    with notify_tab:
        _render_notifications(context)
