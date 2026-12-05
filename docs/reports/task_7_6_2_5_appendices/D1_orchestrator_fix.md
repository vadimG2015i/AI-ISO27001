# Appendix D1 — Orchestrator defect fix (J4/J10 completion)

File: `src/iso_assistant/services/journey_orchestrator_service.py`

## Before

```python
def validate_stage_completion(db, trusted, job, stage) -> tuple[bool, str, dict[str, str]]:
    ...
    if stage == StageId.J4_SCOPE:
        if not job.assessment_id:                      # <-- never set at completion time
            return False, "No assessment scope (criterion set) is confirmed.", {}
        criterion_set = ComplianceAssessmentService.get_criterion_set(db, job.assessment_id, trusted)
    ...
    if stage == StageId.J10_REPORT:
        if not job.report_id:                          # <-- never set at completion time
            return False, "No assessment report has been generated.", {}
        report = AssessmentReportService.get_report(db, trusted, project_id, job.report_id)
```

`complete_stage()` called `validate_stage_completion(db, trusted, job, stage)` and only
afterwards copied `result_refs` onto the journey — so J4/J10 could never satisfy their
own gate.

## After

```python
def validate_stage_completion(db, trusted, job, stage, refs: dict[str, str] | None = None):
    ...
    supplied = refs or {}
    document_id = supplied.get("document_id") or job.document_id
    assessment_id = supplied.get("assessment_id") or job.assessment_id
    report_id = supplied.get("report_id") or job.report_id
    ...
    if stage == StageId.J4_SCOPE:
        if not assessment_id:
            return False, "No assessment scope (criterion set) is confirmed.", {}
        criterion_set = ComplianceAssessmentService.get_criterion_set(db, assessment_id, trusted)
    ...
    if stage == StageId.J10_REPORT:
        if not report_id:
            return False, "No assessment report has been generated.", {}
        report = AssessmentReportService.get_report(db, trusted, project_id, report_id)
```

Call site:

```python
ok, reason, verified_refs = JourneyOrchestratorService.validate_stage_completion(
    db, trusted, job, stage, refs
)
```

All other stage checks (J2/J3/J5/J6/J7/J8) were switched to the same effective-id
locals for consistency. No behavioural change for stages that already had the id on
the journey.

## Coverage

- `test_full_journey.py::test_full_journey_j2_through_j10` completes J4 (via
  `result_refs={"assessment_id": ...}`) and J10 (via `result_refs={"report_id": ...}`).