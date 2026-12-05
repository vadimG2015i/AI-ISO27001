# D1 — Stage sequence enforcement

File: `src/iso_assistant/services/journey_orchestrator_service.py`

A shared guard `_assert_stage_mutable(job, stage)` was added and invoked by every
stage-mutating method (`begin_stage`, `complete_stage`, `wait_for_user`, `fail_stage`,
`skip_stage`, `retry_stage`).

## New helper (added)

```python
@staticmethod
def _assert_stage_mutable(job: AssessmentJob, stage: StageId) -> None:
    if JourneyStatus(job.status) in (JourneyStatus.COMPLETED, JourneyStatus.CANCELLED):
        raise JourneyTransitionError(
            f"Journey is terminal ('{JourneyStatus(job.status).value}'); "
            "it cannot be modified."
        )
    if StageId(job.current_stage) != stage:
        raise JourneyTransitionError(
            f"Stage '{stage.value}' is not the current stage "
            f"('{job.current_stage}')."
        )
```

## begin_stage()

BEFORE:
```python
        if StageId(job.current_stage) != stage:
            raise JourneyTransitionError(
                f"Stage '{stage.value}' is not the current stage "
                f"('{job.current_stage}')."
            )
        if JourneyStatus(job.status) != JourneyStatus.RUNNING:
```
AFTER:
```python
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        if JourneyStatus(job.status) != JourneyStatus.RUNNING:
```
Reason: begin only checked current_stage, not terminal journey.
Verification: `test_cannot_modify_completed_stage_or_terminal_journey`.

## complete_stage()

BEFORE:
```python
            return JourneyOrchestratorService._to_state(job)
        if current not in (StageStatus.RUNNING, StageStatus.WAITING_FOR_USER):
```
AFTER:
```python
            return JourneyOrchestratorService._to_state(job)
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        if current not in (StageStatus.RUNNING, StageStatus.WAITING_FOR_USER):
```
Reason: complete did not verify the stage was the current stage of a non-terminal journey.
Verification: `test_cannot_act_on_future_stage`, `test_cannot_modify_completed_stage_or_terminal_journey`.

## wait_for_user()

BEFORE:
```python
        current = JourneyOrchestratorService._stage_status(states, stage)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.WAITING_FOR_USER
        )
```
AFTER:
```python
        current = JourneyOrchestratorService._stage_status(states, stage)
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.WAITING_FOR_USER
        )
```
Reason: relied only on the transition table; a future/terminal stage was not explicitly blocked.
Verification: `test_cannot_act_on_future_stage`.

## fail_stage()

BEFORE:
```python
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        states = _loads_list(job.stage_state)
        new_states = JourneyOrchestratorService._set_stage_state(
            states, stage, status=StageStatus.FAILED.value,
```
AFTER:
```python
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.FAILED
        )
        new_states = JourneyOrchestratorService._set_stage_state(
            states, stage, status=StageStatus.FAILED.value,
```
Reason: fail_stage had NO current-stage, terminal or stage-status guard — it could fail a
future/completed stage or a terminal journey.
Verification: `test_cannot_act_on_future_stage`, `test_cannot_modify_completed_stage_or_terminal_journey`.

## skip_stage()

BEFORE:
```python
        if stage not in _SKIPPABLE:
            raise JourneyTransitionError(
                f"Stage '{stage.value}' is not skippable; it must be completed."
            )
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
```
AFTER:
```python
        if stage not in _SKIPPABLE:
            raise JourneyTransitionError(
                f"Stage '{stage.value}' is not skippable; it must be completed."
            )
        if not reason.strip():
            raise JourneyTransitionError(
                "A reason is required to skip an optional stage."
            )
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
```
Reason: skip had no current-stage guard (the dangerous "skip J9 while on J2 → jump to J10")
and no reason requirement.
Verification: `test_cannot_skip_j9_before_mandatory_stages`, `test_cannot_act_on_future_stage`,
`test_j9_cannot_be_completed_only_skipped`.

## retry_stage()

BEFORE:
```python
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        # A prior operation still marked RUNNING is ambiguous; require reconciliation.
```
AFTER:
```python
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        # A prior operation still marked RUNNING is ambiguous; require reconciliation.
```
Reason: retry did not verify the stage was current/non-terminal.
Verification: `test_cannot_act_on_future_stage`.