# TASK 7.6.2.2-B — Pre-Implementation Audit

**Scope:** audit of the as-built Journey Orchestrator against the real domain models
(Evidence, Compliance Assessment, Risk) before changes. Repository is authoritative.

## 1. Confirmed defects (by source)
- **SEQ** `fail_stage`, `skip_stage`, `retry_stage`, `wait_for_user` did not verify
  `stage == current_stage`; `complete_stage`/`begin_stage` partially did. `fail_stage` had
  no transition/terminal guard at all. `skip_stage` could jump to J10 from J2 (skip J9
  while on J2). Confirmed in source.
- **J9** `validate_stage_completion` returned `(True, "", {})` unconditionally — J9 could
  be completed with no risk work. Confirmed.
- **J6** used `getattr(e, "review_status", None)` but `PassageEvidenceView` exposes
  `status` (PROPOSED/ACCEPTED/REJECTED) → `reviewed` always empty; and the logic accepted a
  single reviewed record. Confirmed (wrong attribute + partial).
- **J7/J8** called `ComplianceAssessmentService.list_history(db, job.assessment_id, trusted)`
  but the real signature is `list_history(db, project_id, control_id, user_context)` →
  wrong arguments; J8 also treated any one decided snapshot in history as sufficient.
  Confirmed.

## 2. Methods/transitions affected
`begin_stage`, `complete_stage`, `wait_for_user`, `fail_stage`, `skip_stage`, `retry_stage`;
`validate_stage_completion` (J6/J7/J8/J9).

## 3. Domain sources of truth
- **J6:** `PassageEvidence.status` via `PassageEvidenceService.list_for_document`
  (PROPOSED/ACCEPTED/REJECTED).
- **J8:** `ComplianceAssessmentService.get_latest(db, project_id, control_id, ctx)` →
  `AssessmentSnapshotView.approval_status` (PENDING_HUMAN/APPROVED/REJECTED); control from
  `get_criterion_set(...).control_id`.
- **J9:** `Risk.treatment_status` has many lifecycle values and no single journey-level
  completion flag → no reliable auto-criterion → Option B (skip only).

## 4. Planned changes
Add `_assert_stage_mutable` guard to all stage mutators; make J9 non-completable (skip
only, reason required); fix J6 to require all evidence reviewed using `.status`; fix J7/J8
to use `get_criterion_set` + `get_latest` and require the latest snapshot decided.

## 5. Existing tests to extend
`test_journey_orchestrator_service.py`, `test_journey_orchestrator_hardening.py`; new
`test_journey_stage_integrity.py`.

## 6. Architectural constraints preserved
No rewrite; no domain-logic duplication; `DocumentWorkspaceService`/Evidence/Assessment/Risk
remain authoritative; `AuditLogger`; caller-owned transaction (no `commit()`); RBAC +
project isolation; immutable `result_refs`; optimistic revision; no schema change needed.