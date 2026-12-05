# D2 — J9 Risk Treatment gate (Option B)

File: `src/iso_assistant/services/journey_orchestrator_service.py`
Method: `validate_stage_completion()` (J9 branch)

Decision: **Option B** — the existing risk model has no unambiguous "risk treatment
complete" criterion tied to a journey (Risk.treatment_status has many lifecycle values
and no single completion flag). Rather than invent a fake criterion, J9 cannot be
completed via `complete_stage()`; it must be explicitly skipped with a reason (skip is
only reachable when J9 is the current stage, i.e. after J2–J8).

BEFORE:
```python
        if stage == StageId.J9_RISK_TREATMENT:
            # Optional stage; completion is allowed only via explicit skip or when
            # the caller asserts risk work is recorded.
            return True, "", {}
```
AFTER:
```python
        if stage == StageId.J9_RISK_TREATMENT:
            # Option B: there is no reliable, unambiguous "risk treatment complete"
            # criterion in the existing risk model tied to a journey. J9 therefore
            # cannot be completed via complete_stage(); it must be explicitly
            # skipped (with a reason) at the correct point in the sequence.
            return (
                False,
                "J9 risk treatment cannot be auto-completed; it must be explicitly "
                "skipped with a reason.",
                {},
            )
```
Reason: the old code returned success unconditionally, so `complete_stage()` could
complete J9 with no risk work and without any domain confirmation.
Verification: `test_j9_cannot_be_completed_only_skipped` (complete rejected; skip needs
reason; skip with reason advances to J10).