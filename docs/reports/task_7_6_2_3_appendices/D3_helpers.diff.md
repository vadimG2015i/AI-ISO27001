# D3 — New helper module (pure, Streamlit-free)

File: `ui/compliance_workspace_helpers.py` (created)

New file. Key additions (full file is new; this shows the substantive logic):

```python
_TERMINAL = (JourneyStatus.COMPLETED, JourneyStatus.CANCELLED)
_HUMAN_GATED = frozenset({StageId.J6_EVIDENCE_VERIFICATION, StageId.J8_HUMAN_REVIEW})
_SKIP_ONLY = StageId.J9_RISK_TREATMENT

def can_complete(state, stage):
    if is_terminal(state) or stage != state.current_stage:
        return False
    if stage in _HUMAN_GATED or stage == _SKIP_ONLY:
        return False
    st = _stage_map(state).get(stage)
    return st is not None and st.status in (StageStatus.RUNNING, StageStatus.WAITING_FOR_USER)

def can_skip(state, stage):
    if is_terminal(state) or stage != state.current_stage or stage != _SKIP_ONLY:
        return False
    st = _stage_map(state).get(stage)
    return st is not None and st.status in (StageStatus.PENDING, StageStatus.RUNNING)
```

Purpose: encode action-availability hints (current-stage only; J6/J8 never auto-complete;
J9 skip-only) without importing Streamlit, so the logic is unit-testable.
Verification: `tests/unit/ui/test_compliance_workspace_helpers.py` (7 passed).