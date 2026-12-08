"""Pure helpers for the Compliance Workspace Stepper (TASK 7.6.2.3).

No Streamlit import here so the action-availability logic is unit-testable without a UI
runtime. These helpers only *hint* what the backend may allow; the Journey Orchestrator
and domain services remain authoritative and re-check every operation.
"""

from __future__ import annotations

from iso_assistant.journey.contracts import (
    STAGE_ORDER,
    JourneyState,
    JourneyStatus,
    StageId,
    StageState,
    StageStatus,
)

# Terminal journey statuses that cannot be mutated.
_TERMINAL = (JourneyStatus.COMPLETED, JourneyStatus.CANCELLED)

# Human-gated stages the Stepper must never auto-complete.
_HUMAN_GATED = frozenset({StageId.J6_EVIDENCE_VERIFICATION, StageId.J8_HUMAN_REVIEW})

# Skip-only stages the Stepper must never auto-complete (only ``skip_stage`` may
# advance them). J9 has no auto-verifiable domain criterion and must be explicitly
# skipped with a reason rather than completed.
_SKIP_ONLY = frozenset({StageId.J9_RISK_TREATMENT})

# Stage -> existing page to open for the actual domain work.
STAGE_PAGE = {
    StageId.J2_UPLOAD: "Evidence",
    StageId.J3_INTELLIGENCE: "Document Workspace",
    StageId.J4_SCOPE: "Document Workspace",
    StageId.J5_EVIDENCE_DISCOVERY: "Document Workspace",
    StageId.J6_EVIDENCE_VERIFICATION: "Document Workspace",
    StageId.J7_ASSESSMENT: "Document Workspace",
    StageId.J8_HUMAN_REVIEW: "Document Workspace",
    StageId.J9_RISK_TREATMENT: "Risk Register",
    StageId.J10_REPORT: "Reports",
}

STAGE_DESCRIPTIONS = {
    StageId.J2_UPLOAD: "Upload and select the document to assess.",
    StageId.J3_INTELLIGENCE: "Classify and process the document.",
    StageId.J4_SCOPE: "Confirm applicable controls (criterion set).",
    StageId.J5_EVIDENCE_DISCOVERY: "Discover candidate evidence.",
    StageId.J6_EVIDENCE_VERIFICATION: "Human review of evidence (accept/reject).",
    StageId.J7_ASSESSMENT: "Assess control conformity.",
    StageId.J8_HUMAN_REVIEW: "Human approval of findings/snapshot.",
    StageId.J9_RISK_TREATMENT: "Optional: record risk work or explicitly skip.",
    StageId.J10_REPORT: "Generate the immutable assessment report.",
}


def _stage_map(state: JourneyState) -> dict[StageId, StageState]:
    return {s.stage: s for s in state.stage_statuses}


def is_terminal(state: JourneyState) -> bool:
    return state.status in _TERMINAL


def overall_progress(state: JourneyState) -> int:
    """Percent of stages COMPLETED or SKIPPED (0-100)."""

    total = len(STAGE_ORDER) or 1
    done = sum(
        1
        for s in state.stage_statuses
        if s.status in (StageStatus.COMPLETED, StageStatus.SKIPPED)
    )
    return round(100 * done / total)


def can_start(state: JourneyState | None) -> bool:
    return state is None


def can_pause(state: JourneyState) -> bool:
    return state.status == JourneyStatus.RUNNING


def can_resume(state: JourneyState) -> bool:
    return state.status == JourneyStatus.PAUSED


def can_cancel(state: JourneyState) -> bool:
    return state.status not in _TERMINAL


def can_recover(state: JourneyState) -> bool:
    return state.status == JourneyStatus.RECOVERY_REQUIRED


def can_begin(state: JourneyState, stage: StageId) -> bool:
    if is_terminal(state) or stage != state.current_stage:
        return False
    st = _stage_map(state).get(stage)
    return st is not None and st.status in (StageStatus.PENDING, StageStatus.FAILED)


def can_complete(state: JourneyState, stage: StageId) -> bool:
    if is_terminal(state) or stage != state.current_stage:
        return False
    if stage in _HUMAN_GATED or stage in _SKIP_ONLY:
        return False
    st = _stage_map(state).get(stage)
    return st is not None and st.status in (
        StageStatus.RUNNING,
        StageStatus.WAITING_FOR_USER,
    )


def can_confirm_human_gate(state: JourneyState, stage: StageId) -> bool:
    """Offer explicit verification after the human action on the linked page."""

    if is_terminal(state) or stage not in _HUMAN_GATED:
        return False
    if stage != state.current_stage:
        return False
    st = _stage_map(state).get(stage)
    return st is not None and st.status in (
        StageStatus.RUNNING,
        StageStatus.WAITING_FOR_USER,
    )


def can_skip(state: JourneyState, stage: StageId) -> bool:
    if is_terminal(state) or stage != state.current_stage or stage not in _SKIP_ONLY:
        return False
    st = _stage_map(state).get(stage)
    return st is not None and st.status in (StageStatus.PENDING, StageStatus.RUNNING)


def can_retry(state: JourneyState, stage: StageId) -> bool:
    if stage != state.current_stage:
        return False
    if state.status not in (JourneyStatus.FAILED, JourneyStatus.RECOVERY_REQUIRED):
        return False
    st = _stage_map(state).get(stage)
    return st is not None and st.status in (
        StageStatus.FAILED,
        StageStatus.RECOVERY_REQUIRED,
    )


def stage_rows(state: JourneyState) -> list[dict]:
    """Display rows for every stage, in order, with status and timestamps."""

    smap = _stage_map(state)
    rows: list[dict] = []
    for index, stage in enumerate(STAGE_ORDER, start=1):
        st = smap.get(stage)
        status = st.status.value if st else StageStatus.PENDING.value
        rows.append(
            {
                "index": index,
                "stage": stage,
                "status": status,
                "description": STAGE_DESCRIPTIONS.get(stage, ""),
                "started_at": st.started_at if st else None,
                "finished_at": st.finished_at if st else None,
                "waiting_reason": (st.waiting_reason if st else "") or "",
                "error": (st.sanitized_error if st else None),
                "result_refs": dict(st.result_refs) if st and st.result_refs else {},
                "page": STAGE_PAGE.get(stage),
                "is_current": stage == state.current_stage,
            }
        )
    return rows


def default_document_index(option_ids: list[str], incoming: str | None) -> int:
    """Index of the incoming document in the options list (0 when absent)."""

    if incoming is not None and incoming in option_ids:
        return option_ids.index(incoming)
    return 0


def nav_updates(page: str | None, document_id: str | None) -> dict:
    """Session-state updates to carry document context into a linked page.

    Only project-scoped document pages receive the document id; other pages get no
    document context. The target service re-validates project ownership.
    """

    if page == "Evidence" and document_id:
        return {
            "workspace_document_id": document_id,
            "evidence_selected_id": document_id,
        }
    if page == "Document Workspace" and document_id:
        return {"workspace_document_id": document_id}
    return {}


__all__ = [
    "STAGE_DESCRIPTIONS",
    "STAGE_PAGE",
    "can_begin",
    "can_cancel",
    "can_complete",
    "can_confirm_human_gate",
    "can_pause",
    "can_recover",
    "can_resume",
    "can_retry",
    "can_skip",
    "can_start",
    "default_document_index",
    "is_terminal",
    "nav_updates",
    "overall_progress",
    "stage_rows",
]