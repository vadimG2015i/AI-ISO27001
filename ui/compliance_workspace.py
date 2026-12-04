"""Compliance Workspace Stepper UI (TASK 7.6.2.3).

Presentation layer only. Every read, transition and audit goes through
:class:`~iso_assistant.services.journey_orchestrator_service.JourneyOrchestratorService`
and the existing domain services. No direct SQL, no ORM writes, no UserContext
construction, no business logic duplication. The caller owns the transaction: this
module opens a session, calls a service, then commits (or rolls back).
"""

from __future__ import annotations

import streamlit as st

from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.journey.contracts import JourneyStatus, StageId, StageStatus
from iso_assistant.journey.errors import (
    JourneyConflictError,
    JourneyError,
    JourneyNotFoundError,
    JourneyRecoveryRequiredError,
    JourneyStageError,
    JourneyTransitionError,
)
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from ui import compliance_workspace_helpers as H

GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_LOAD_ERROR = "The compliance workspace could not be loaded."
GENERIC_SAVE_ERROR = "The action could not be completed. Please try again."
GENERIC_CONFLICT = "The journey changed in another session. Reloading the latest state."

_STATUS_LABEL = {
    StageStatus.COMPLETED.value: "COMPLETED",
    StageStatus.RUNNING.value: "RUNNING",
    StageStatus.WAITING_FOR_USER.value: "WAITING FOR USER",
    StageStatus.PENDING.value: "PENDING",
    StageStatus.FAILED.value: "FAILED",
    StageStatus.SKIPPED.value: "SKIPPED",
    StageStatus.RECOVERY_REQUIRED.value: "RECOVERY REQUIRED",
}

_JOURNEY_STATUS_LABEL = {
    JourneyStatus.DRAFT.value: "Draft",
    JourneyStatus.READY.value: "Ready",
    JourneyStatus.RUNNING.value: "Running",
    JourneyStatus.WAITING_FOR_USER.value: "Waiting for user",
    JourneyStatus.PAUSED.value: "Paused",
    JourneyStatus.FAILED.value: "Failed",
    JourneyStatus.COMPLETED.value: "Completed",
    JourneyStatus.CANCELLED.value: "Cancelled",
    JourneyStatus.RECOVERY_REQUIRED.value: "Recovery required",
}


def _open_db():
    from iso_assistant.db.connection import SessionLocal

    return SessionLocal()


def _fmt_dt(value) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def _run(trusted, project, fn, success_msg: str) -> None:
    """Execute a mutating service call in the caller-owned transaction."""

    db = _open_db()
    try:
        fn(db)
        db.commit()
    except JourneyConflictError:
        db.rollback()
        db.close()
        st.warning(GENERIC_CONFLICT)
        st.rerun()
        return
    except (JourneyNotFoundError, UnauthorizedActionError):
        db.rollback()
        db.close()
        st.error(GENERIC_ACCESS_ERROR)
        return
    except (
        JourneyTransitionError,
        JourneyStageError,
        JourneyRecoveryRequiredError,
    ) as exc:
        db.rollback()
        db.close()
        st.error(str(exc))
        return
    except JourneyError:
        db.rollback()
        db.close()
        st.error(GENERIC_SAVE_ERROR)
        return
    except Exception:  # noqa: BLE001 - never leak internals to the UI
        db.rollback()
        db.close()
        st.error(GENERIC_SAVE_ERROR)
        return
    db.close()
    st.success(success_msg)
    st.rerun()


def _load_state(db, trusted, project, journey_id):
    return Svc.get_journey(db, trusted.context, project.id, journey_id)


def _render_start_form(trusted, project) -> None:
    st.subheader("Start a compliance journey")
    db = _open_db()
    try:
        documents = DocumentService.list_documents(db, project.id, trusted.context)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        db.close()
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        db.close()
        return
    db.close()

    if not documents:
        st.info(
            "No documents are available. Open Document Workspace to upload a "
            "document first."
        )
        if st.button("Open Document Workspace"):
            st.session_state["nav_requested"] = "Document Workspace"
            st.rerun()
        return

    options = {f"{d.filename}": d.id for d in documents}
    incoming = st.session_state.get("workspace_document_id")
    option_ids = list(options.values())
    label = st.selectbox(
        "Document",
        list(options.keys()),
        index=H.default_document_index(option_ids, incoming),
    )
    document_id = options[label]
    if st.button("Start Journey", type="primary"):
        _run(
            trusted,
            project,
            lambda db: Svc.start_journey(
                db, trusted.context, project.id, document_id=document_id
            ),
            "Journey started.",
        )


def _render_stepper(trusted, project, state) -> None:
    rows = H.stage_rows(state)
    for row in rows:
        with st.container(border=True):
            head = st.columns([1, 3, 2])
            head[0].markdown(f"**Stage {row['index']}**")
            head[1].markdown(f"**{row['stage'].value}** — {row['description']}")
            head[2].markdown(f"**Status:** {_STATUS_LABEL.get(row['status'], row['status'])}")
            st.caption(
                f"Started: {_fmt_dt(row['started_at'])} | "
                f"Finished: {_fmt_dt(row['finished_at'])}"
            )
            if row["waiting_reason"]:
                st.info(f"Waiting: {row['waiting_reason']}")
            if row["error"]:
                st.error(row["error"])
            if row["result_refs"]:
                st.caption(f"Result: {row['result_refs']}")
            if row["is_current"]:
                _render_stage_actions(trusted, project, state, row)


def _render_stage_actions(trusted, project, state, row) -> None:
    stage: StageId = row["stage"]
    jid = state.journey_id
    rev = state.revision

    if H.can_begin(state, stage) and st.button("Begin stage", key=f"begin-{stage.value}"):
        _run(
            trusted, project,
            lambda db: Svc.begin_stage(
                db, trusted.context, project.id, jid, stage, expected_revision=rev
            ),
            "Stage started.",
        )
    if H.can_complete(state, stage) and st.button(
        "Mark stage complete", key=f"complete-{stage.value}"
    ):
        _run(
            trusted, project,
            lambda db: Svc.complete_stage(
                db, trusted.context, project.id, jid, stage, expected_revision=rev
            ),
            "Stage completed.",
        )
    if H.can_retry(state, stage) and st.button("Retry stage", key=f"retry-{stage.value}"):
        _run(
            trusted, project,
            lambda db: Svc.retry_stage(
                db, trusted.context, project.id, jid, stage, expected_revision=rev
            ),
            "Stage retry started.",
        )
    if H.can_skip(state, stage):
        reason = st.text_input(
            "Reason for skipping (required)", key=f"skip-reason-{stage.value}"
        )
        if st.button("Skip J9", key=f"skip-{stage.value}"):
            if not reason.strip():
                st.error("A reason is required to skip J9.")
            else:
                _run(
                    trusted, project,
                    lambda db: Svc.skip_stage(
                        db, trusted.context, project.id, jid, stage,
                        reason=reason, expected_revision=rev,
                    ),
                    "Stage skipped.",
                )
    if stage in (StageId.J6_EVIDENCE_VERIFICATION, StageId.J8_HUMAN_REVIEW):
        st.warning(
            "This is a human decision gate. Record the decision on the linked page, "
            "then refresh. The workspace will not complete this stage automatically."
        )
    if row["page"] and st.button(f"Open {row['page']}", key=f"open-{stage.value}"):
        st.session_state.update(H.nav_updates(row["page"], state.document_id))
        st.session_state["nav_requested"] = row["page"]
        st.rerun()


def _render_journey_controls(trusted, project, state) -> None:
    jid = state.journey_id
    rev = state.revision
    cols = st.columns(4)
    if H.can_pause(state) and cols[0].button("Pause", key="pause"):
        _run(trusted, project, lambda db: Svc.pause_journey(
            db, trusted.context, project.id, jid, expected_revision=rev), "Journey paused.")
    if H.can_resume(state) and cols[1].button("Resume", key="resume"):
        _run(trusted, project, lambda db: Svc.resume_journey(
            db, trusted.context, project.id, jid, expected_revision=rev), "Journey resumed.")
    if H.can_recover(state) and cols[2].button("Recover", key="recover"):
        _run(trusted, project, lambda db: Svc.recover_journey(
            db, trusted.context, project.id, jid, expected_revision=rev), "Journey recovered.")
    if H.can_cancel(state) and cols[3].button("Cancel", key="cancel"):
        _run(trusted, project, lambda db: Svc.cancel_journey(
            db, trusted.context, project.id, jid, expected_revision=rev), "Journey cancelled.")


def render_compliance_workspace(trusted, project) -> None:
    st.title("Compliance Workspace")
    if project is None:
        st.info("Select a project to run the compliance workspace.")
        return

    db = _open_db()
    try:
        rows = Svc.list_journeys(db, trusted.context, project.id, limit=1)
        state = None
        if rows:
            state = Svc.get_journey(db, trusted.context, project.id, rows[0].journey_id)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        db.close()
        return
    except Exception:  # noqa: BLE001
        st.error(GENERIC_LOAD_ERROR)
        db.close()
        return
    db.close()

    if state is None:
        _render_start_form(trusted, project)
        return

    st.caption(f"Project: {project.name}")
    meta = st.columns(4)
    meta[0].metric("Journey status", _JOURNEY_STATUS_LABEL.get(state.status.value, state.status.value))
    meta[1].metric("Current stage", state.current_stage.value)
    meta[2].metric("Progress", f"{H.overall_progress(state)}%")
    meta[3].caption(f"Last updated: {_fmt_dt(state.updated_at)}")
    if state.last_error:
        st.error(state.last_error)

    _render_journey_controls(trusted, project, state)
    st.divider()
    _render_stepper(trusted, project, state)

    if H.is_terminal(state) and st.button("Start a new journey"):
        _render_start_form(trusted, project)