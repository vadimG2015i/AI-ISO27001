# D4 — J8 Human Review completeness (and J7 snapshot source)

File: `src/iso_assistant/services/journey_orchestrator_service.py`
Method: `validate_stage_completion()` (J7 and J8 branches)

Domain truth: `ComplianceAssessmentService.list_history(db, project_id, control_id, ctx)`
and `get_latest(db, project_id, control_id, ctx)` are keyed by **(project_id, control_id)**,
not by criterion-set id. A criterion set identifies the control (`criterion_set.control_id`).
The current decision is the **latest** snapshot's `approval_status`
(PENDING_HUMAN / APPROVED / REJECTED); an older superseded version does not prove the
current assessment was reviewed.

## J7 — BEFORE
```python
            if not job.assessment_id:
                return False, "No assessment scope is set.", {}
            history = ComplianceAssessmentService.list_history(
                db, job.assessment_id, trusted
            )
            if not history:
                return False, "No compliance assessment snapshot exists.", {}
            return True, "", {"assessment_id": job.assessment_id}
```
## J7 — AFTER
```python
            if not job.assessment_id:
                return False, "No assessment scope is set.", {}
            criterion_set = ComplianceAssessmentService.get_criterion_set(
                db, job.assessment_id, trusted
            )
            if criterion_set.project_id != project_id:
                return False, "Criterion set is outside this project.", {}
            # Snapshots are per control; the criterion set identifies the control.
            latest = ComplianceAssessmentService.get_latest(
                db, project_id, criterion_set.control_id, trusted
            )
            if latest is None:
                return False, "No compliance assessment snapshot exists.", {}
            return True, "", {"assessment_id": criterion_set.criterion_set_id}
```
Reason: the old call passed `assessment_id` as `project_id` and `trusted` as `control_id`
(wrong signature) — J7 validation was effectively broken.

## J8 — BEFORE
```python
            if not job.assessment_id:
                return False, "No assessment scope is set.", {}
            history = ComplianceAssessmentService.list_history(
                db, job.assessment_id, trusted
            )
            decided = [
                s
                for s in history
                if getattr(s, "approval_status", None) in ("APPROVED", "REJECTED")
            ]
            if not decided:
                return False, "No human review decision has been recorded.", {}
            return True, "", {"assessment_id": job.assessment_id}
```
## J8 — AFTER
```python
            if not job.assessment_id:
                return False, "No assessment scope is set.", {}
            criterion_set = ComplianceAssessmentService.get_criterion_set(
                db, job.assessment_id, trusted
            )
            if criterion_set.project_id != project_id:
                return False, "Criterion set is outside this project.", {}
            # The current (latest) snapshot must carry a human decision. Merely
            # having one decided snapshot in history is not sufficient: an older
            # superseded version does not prove the current assessment was reviewed.
            latest = ComplianceAssessmentService.get_latest(
                db, project_id, criterion_set.control_id, trusted
            )
            if latest is None:
                return False, "No compliance assessment snapshot exists.", {}
            if latest.approval_status not in ("APPROVED", "REJECTED"):
                return (
                    False,
                    f"Human review is still pending (approval_status="
                    f"'{latest.approval_status}').",
                    {},
                )
            return True, "", {"assessment_id": criterion_set.criterion_set_id}
```
Reason: the old code used the wrong `list_history` signature and treated a single decided
snapshot anywhere in history as proof of review.
Verification: `test_j8_requires_current_snapshot_decision` (none / pending / newer approved).