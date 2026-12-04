"""Automation Center UI (TASK 6.1.12).

Presentation layer only. All discovery, validation, execution and history go
through the UI-independent :class:`AutomationCenterService` (which delegates to
AutomationService / WorkflowHistoryService). No direct SQL, no task-handler
invocation, no UserContext construction, no secrets/inputs exposure.

Execution is synchronous (matching the current application architecture); there
is no background job/scheduling infrastructure in this release.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time
from typing import Any

import streamlit as st

from iso_assistant.constants import Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services.automation_center_service import (
    AutomationCenterService,
    DocumentContextError,
    WorkflowNotRegisteredError,
)

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "Automation information could not be loaded."
GENERIC_RUN_ERROR = "The workflow could not be executed."

# Optional runtime override (e.g. for tests). The workflow catalogue is NOT
# defined here: it comes from the composition root so the UI has no independent
# source of truth about registered workflows.
_RUNTIME = None


def _open_db():
    return SessionLocal()


def _build_service() -> AutomationCenterService:
    from iso_assistant.runtime.composition import (
        build_workflow_catalogue,
        create_default_analyzer,
        create_iso27001_runtime,
    )

    runtime = _RUNTIME
    if runtime is None:
        # Wire a real, LLM-backed semantic analyzer when the provider is
        # configured. If it is not configured, fall back to the default runtime;
        # the analysis node then fails closed rather than fabricating results.
        try:
            runtime = create_iso27001_runtime(create_default_analyzer())
        except Exception:  # noqa: BLE001 - configuration may be absent in this env
            runtime = None

    return AutomationCenterService(
        runtime=runtime, catalogue=build_workflow_catalogue()
    )


def _fmt_dt(value: datetime | None) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def _fmt_duration(ms: int | None) -> str:
    if not isinstance(ms, int) or ms < 0:
        return "Not available"
    if ms < 1000:
        return f"{ms} ms"
    return f"{ms / 1000:.2f} s"


def _status_suffix(status: str) -> str:
    return {"succeeded": "OK", "failed": "FAILED", "running": "RUNNING"}.get(
        status, status.upper()
    )


def _render_external_inputs(center: AutomationCenterService, definition) -> tuple[dict[str, Any], bool]:
    """Render inputs for the selected workflow. Returns (values, configured)."""
    declaration = getattr(definition, "external_inputs", None)
    if declaration is None or not declaration.fields:
        return {}, False

    st.markdown("**External inputs**")
    values: dict[str, Any] = {}
    for field in declaration.fields:
        ft = field.field_type
        if ft is str:
            values[field.name] = st.text_input(field.name, key=f"ext_{field.name}")
        elif ft is int:
            values[field.name] = st.number_input(
                field.name, step=1, key=f"ext_{field.name}"
            )
        elif ft is float:
            values[field.name] = st.number_input(
                field.name, step=0.01, key=f"ext_{field.name}"
            )
        elif ft is bool:
            values[field.name] = st.checkbox(field.name, key=f"ext_{field.name}")
        else:
            raw = st.text_area(
                f"{field.name} (JSON)", key=f"ext_{field.name}", height=120
            )
            values[field.name] = raw
    return values, True


def _parse_json_values(values: dict[str, Any], definition) -> tuple[dict[str, Any] | None, str | None]:
    """Parse any JSON textareas into Python values; returns (parsed, error)."""
    declaration = getattr(definition, "external_inputs", None)
    if declaration is None:
        return values, None
    parsed = dict(values)
    for field in declaration.fields:
        if field.field_type in (str, int, float, bool):
            continue
        raw = parsed.get(field.name)
        if isinstance(raw, str):
            if raw.strip() == "":
                parsed[field.name] = None
                continue
            import json

            try:
                parsed[field.name] = json.loads(raw)
            except (ValueError, TypeError):
                return None, f"Input '{field.name}' is not valid JSON."
    return parsed, None


def _render_workflows_tab(trusted, project, center: AutomationCenterService) -> None:
    st.subheader("Workflow catalogue")
    try:
        entries = center.list_available_workflows(trusted.context)
    except Exception:  # noqa: BLE001 - never expose internals
        st.error(GENERIC_LOAD_ERROR)
        return

    if not entries:
        st.info(
            "No executable workflows are currently registered for your account. "
            "An administrator must register user-facing workflow definitions in "
            "the application composition root to populate this catalogue."
        )
        try:
            tasks = center.list_registered_tasks()
        except Exception:  # noqa: BLE001
            tasks = []
        if tasks:
            with st.expander("Registered task handlers (not directly executable)"):
                st.caption(
                    "These task types are registered in the runtime but are not "
                    "exposed as standalone workflows."
                )
                st.write(", ".join(tasks))
        return

    labels = {f"{e.name} v{e.version} ({e.workflow_id})": e for e in entries}
    selected_label = st.selectbox("Select a workflow", list(labels.keys()))
    entry = labels[selected_label]

    st.write(f"**Description:** {entry.description}")
    if entry.required_permissions:
        st.caption("Requires permissions: " + ", ".join(entry.required_permissions))

    definition = center.get_workflow_definition(entry.workflow_id)
    if definition is None:
        st.error(GENERIC_LOAD_ERROR)
        return

    selected_document = None
    selected_document_id = st.session_state.get("evidence_selected_id")
    if selected_document_id:
        db = _open_db()
        try:
            selected_document = center.get_document_context(
                db, trusted.context, project.id, selected_document_id
            )
        except UnauthorizedActionError:
            st.error(GENERIC_ACCESS_ERROR)
            return
        except DocumentContextError:
            st.session_state.pop("evidence_selected_id", None)
            st.warning("The selected document is no longer available.")
        except Exception:  # noqa: BLE001 - never expose internals
            st.session_state.pop("evidence_selected_id", None)
            st.warning("The selected document could not be loaded.")
        finally:
            db.close()

    if selected_document is not None:
        st.info(
            f"Processing persisted document **{selected_document.filename}** "
            f"in project **{project.name}**."
        )
        st.caption(
            "Document content is loaded by the service layer. External inputs "
            "below are ignored for this run."
        )

    values, _configured = _render_external_inputs(center, definition)
    correlation = st.text_input(
        "Correlation id (optional)", key="automation_correlation"
    ).strip()

    submitted = st.button("Run workflow", type="primary")
    if not submitted:
        return

    if selected_document is None:
        parsed, err = _parse_json_values(values, definition)
        if err:
            st.error(err)
            return
        ok, msg = center.validate_external_inputs(definition, parsed)
        if not ok:
            st.error(msg or "Invalid external inputs.")
            return
    else:
        parsed = None
    if correlation:
        try:
            uuid.UUID(correlation)
        except ValueError:
            st.error("Correlation id must be a valid UUID.")
            return

    with st.spinner("Running workflow (synchronous)…"):
        db = _open_db()
        try:
            result = center.execute_workflow(
                db,
                trusted.context,
                project.id,
                entry.workflow_id,
                external_inputs=parsed or None,
                correlation_id=correlation or None,
                document_id=(
                    selected_document.document_id
                    if selected_document is not None
                    else None
                ),
            )
        except UnauthorizedActionError:
            st.error(GENERIC_ACCESS_ERROR)
            return
        except DocumentContextError:
            st.error("The selected document cannot be used for this workflow.")
            return
        except WorkflowNotRegisteredError:
            st.error(GENERIC_LOAD_ERROR)
            return
        except Exception:  # noqa: BLE001 - never expose internals
            st.error(GENERIC_RUN_ERROR)
            return
        finally:
            db.close()

    if result.is_success:
        st.success("Workflow completed successfully.")
    else:
        err = result.error
        st.error(
            f"Workflow failed: {getattr(err, 'exception_type', 'Error')}: "
            f"{getattr(err, 'message', 'Unknown error')}"
        )

    if result.observer_errors:
        st.warning(
            "Persistence/observer warnings: "
            + "; ".join(f"{e.event_name} ({e.exception_type})" for e in result.observer_errors)
        )
    else:
        st.caption("Persistence completed without observer warnings.")

    if result.is_success and result.node_outputs:
        with st.expander("Node outputs"):
            for node_id, output in result.node_outputs.items():
                st.write(f"**{node_id}:** {output.__class__.__name__}")
                st.json(getattr(output, "model_dump", dict)())


def _render_history_tab(trusted, project, center: AutomationCenterService) -> None:
    st.subheader("Workflow history")
    col1, col2, col3 = st.columns(3)
    with col1:
        status_choice = st.selectbox(
            "Status", ["All", "succeeded", "failed", "running", "pending"]
        )
    with col2:
        correlation = st.text_input("Correlation id", key="hist_correlation").strip()
    with col3:
        page_size = st.number_input("Page size", min_value=1, max_value=200, value=20)

    dcol1, dcol2 = st.columns(2)
    with dcol1:
        date_from: date | None = st.date_input("From (optional)", value=None)
    with dcol2:
        date_to: date | None = st.date_input("To (optional)", value=None)

    recovery_choice = st.selectbox(
        "Recovery state",
        ["All", "active", "interrupted", "unknown", "none"],
        key="hist_recovery",
    )

    filters: dict[str, Any] = {"limit": int(page_size)}
    if status_choice != "All":
        filters["status"] = status_choice
    if correlation:
        filters["correlation_id"] = correlation
    if recovery_choice != "All":
        filters["recovery_state"] = recovery_choice
    if date_from is not None:
        filters["started_from"] = datetime.combine(date_from, time.min, tzinfo=UTC).replace(
            tzinfo=None
        )
    if date_to is not None:
        filters["started_to"] = datetime.combine(date_to, time.max, tzinfo=UTC).replace(
            tzinfo=None
        )

    db = _open_db()
    try:
        runs = center.list_runs(db, trusted.context, project.id, **filters)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        return
    finally:
        db.close()

    if not runs:
        st.info("No workflow runs match the current filters.")
        return

    rows = [
        {
            "Run ID": r.run_id,
            "Status": _status_suffix(r.status),
            "Recovery": "" if r.recovery_state == "none" else r.recovery_state,
            "Workflow": f"{r.workflow_id} v{r.workflow_version}",
            "Started": _fmt_dt(r.started_at),
            "Duration": _fmt_duration(r.duration_ms),
            "Correlation": r.correlation_id or "",
        }
        for r in runs
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)

    run_ids = [r.run_id for r in runs]
    selected = st.selectbox("Open run detail", run_ids)
    st.session_state["automation_selected_run_id"] = selected
    st.button(
        "View details",
        key="view_run",
        on_click=lambda: st.session_state.update(automation_view="Run detail"),
    )


def _render_detail_tab(trusted, project, center: AutomationCenterService) -> None:
    st.subheader("Execution details")
    run_id = st.session_state.get("automation_selected_run_id")
    if not run_id:
        st.info("Select a run from the History view to inspect its details.")
        return

    db = _open_db()
    try:
        detail = center.get_run(db, trusted.context, project.id, run_id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001 - includes WorkflowRunNotFoundError
        st.error("The requested workflow run could not be found in this project.")
        return
    finally:
        db.close()

    st.write(f"**Run ID:** {detail.run_id}")
    st.write(f"**Workflow:** {detail.workflow_id} v{detail.workflow_version}")
    st.write(f"**Project:** {detail.project_id}")
    st.write(f"**Actor:** {detail.actor_user_id}")
    if detail.document_id:
        st.write(
            f"**Source document:** {detail.document_filename or detail.document_id}"
        )
    else:
        st.caption("No persisted document is linked to this run.")
    st.write(f"**Status:** {_status_suffix(detail.status)}")
    st.write(f"**Started:** {_fmt_dt(detail.started_at)}")
    st.write(f"**Finished:** {_fmt_dt(detail.finished_at)}")
    st.write(f"**Duration:** {_fmt_duration(detail.duration_ms)}")
    if detail.correlation_id:
        st.write(f"**Correlation id:** {detail.correlation_id}")
    if detail.error_type:
        st.error(f"Error: {detail.error_type}: {detail.error_message}")

    st.markdown("**Node execution sequence**")
    if not detail.nodes:
        st.caption("No node records are available for this run.")
        return
    node_rows = [
        {
            "Node": n.node_id,
            "Task": f"{n.task_type} v{n.task_version}",
            "Status": _status_suffix(n.status),
            "Started": _fmt_dt(n.started_at),
            "Finished": _fmt_dt(n.finished_at),
            "Output": (
                "available"
                if n.output_available
                else ("truncated/not stored" if n.output_truncated else "none")
            ),
        }
        for n in detail.nodes
    ]
    st.dataframe(node_rows, use_container_width=True, hide_index=True)
    st.caption(
        "Raw node outputs are not exposed by the history API; only availability "
        "and truncation indicators are shown."
    )


def render_automation_center(trusted, project) -> None:
    """Render the Automation Center page for a trusted session and project."""
    st.header("Automation Center")
    st.caption(
        "Execute registered workflows and review execution history. "
        "Execution is synchronous; there are no background jobs or scheduling."
    )

    if project is None:
        st.warning("Select an accessible project to continue.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    center = _build_service()
    view = st.radio(
        "View",
        ["Workflows", "History", "Run detail", "Findings Review", "Assessment Reports", "Risk Register"],
        key="automation_view",
        horizontal=True,
    )

    if view == "Workflows":
        _render_workflows_tab(trusted, project, center)
    elif view == "History":
        _render_history_tab(trusted, project, center)
    elif view == "Findings Review":
        from ui.findings_review import render_findings_review

        render_findings_review(trusted, project)
    elif view == "Assessment Reports":
        from ui.assessment_reports import render_assessment_reports

        render_assessment_reports(trusted, project)
    elif view == "Risk Register":
        from ui.risk_register import render_risk_register

        render_risk_register(trusted, project)
    else:
        _render_detail_tab(trusted, project, center)