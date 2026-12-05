# TASK 7.6.2.2-A — Pre-Implementation Audit

**Scope:** audit of the as-built `JourneyOrchestratorService` and its contracts,
models, migration and tests. Repository is authoritative. No change made yet.

---

## 1. Actual behaviour of each public method
- `start_journey`: RBAC VIEW_PROJECT + project access; optional document-in-project
  check; returns an existing ACTIVE journey (status in {READY,RUNNING,WAITING_FOR_USER,
  PAUSED,RECOVERY_REQUIRED}) when present and compatible with the requested document,
  else inserts a new READY journey + audit. **No DB-level uniqueness** (see D1).
- `get_journey` / `list_journeys`: VIEW_PROJECT + project access; project-scoped read;
  cross-project id -> `JourneyNotFoundError`.
- `pause_journey` / `resume_journey` / `cancel_journey`: VIEW_PROJECT; transition-table
  guard; `_guarded_update` with revision.
- `begin_stage`: stage permission; PENDING/WAITING/FAILED -> RUNNING via transition
  table; refuses non-current stage and already-RUNNING stage; journey -> RUNNING.
- `complete_stage`: stage permission; requires stage RUNNING/WAITING; **verifies domain
  state first**, then claims a durable operation, then marks COMPLETED + advances; 
  early-returns when already COMPLETED (**but does not reconcile a lingering op — D2**).
- `wait_for_user`: stage RUNNING -> WAITING_FOR_USER; journey -> WAITING_FOR_USER.
- `fail_stage`: stage -> FAILED; journey -> FAILED; sanitized error stored.
- `skip_stage`: only J9 skippable; PENDING -> SKIPPED; advances.
- `retry_stage`: FAILED/RECOVERY -> RUNNING; refuses if an ambiguous RUNNING op exists.
- `recover_journey`: revalidates access; RECOVERY_REQUIRED -> RUNNING only if no
  ambiguous op; else `JourneyRecoveryRequiredError`.
- `validate_stage_completion`: reads authoritative services per stage. **Does not
  revalidate trusted context itself (D4).**
- `get_next_action`: VIEW_PROJECT; reports waiting stage / next permission.

## 2. Optimistic concurrency
`_guarded_update` issues `UPDATE assessment_jobs SET ... revision=job.revision+1 ...
WHERE id=:id AND revision=:expected_revision` via `Query.update(synchronize_session=False)`
and raises `JourneyConflictError` when rowcount == 0, then `db.refresh(job)`. The
conditional UPDATE genuinely checks the expected revision and does not ignore a zero
rowcount. No long locks are held during domain calls (validation is read-only, before
the write).

## 3. Active-journey uniqueness
Enforced only by a service-level SELECT (status IN active). Two concurrent transactions
can both observe "none" and both insert -> **two active journeys**. Confirmed defect D1.

## 4. Repeated operation_key
`_claim_operation` inserts under a savepoint; on `IntegrityError` it re-reads the row:
SUCCEEDED -> conflict, RUNNING/PENDING -> conflict, **FAILED -> conflict (D3: should be
re-claimable)**. Because claim+finish share the caller transaction, a RUNNING op never
persists across transactions under normal flow.

## 5. Ambiguous / unfinished operation
`retry_stage` and `recover_journey` treat a persisted `RUNNING` (or
`RECONCILIATION_REQUIRED`) op as ambiguous and require intervention. Given atomicity a
RUNNING op only arises from external tampering, but the guard is correct.

## 6. recover_journey
Revalidates session/role/membership via `_trusted`; if not RECOVERY_REQUIRED returns
state; if an ambiguous op exists raises `JourneyRecoveryRequiredError`; else transitions
to RUNNING. Correct.

## 7. Human gates
`wait_for_user` only sets WAITING_FOR_USER. `complete_stage` from WAITING_FOR_USER still
runs `validate_stage_completion` against the real domain and requires the stage
permission; it never treats the WAITING->RUNNING transition or an open screen as
approval. Correct; needs explicit tests (added).

## 8. Stage truth sources (J2–J10)
J2 document-in-project; J3 `DocumentIntelligenceService.get_classification().status ==
COMPLETED`; J4 criterion set project + `verified_by`; J5 evidence exists; J6 evidence
reviewed; J7 assessment history exists; J8 a decided snapshot exists; J9 optional;
J10 report in project. Sources match 7.6.2.1. No domain logic duplicated.

## 9. RBAC / isolation coverage
All public methods call `_trusted` (require_trusted_context + require_permission) and
`require_project_access`; `_load` is project-scoped; referenced ids validated in
`validate_stage_completion`. Gap: `validate_stage_completion` is public but does not
revalidate (D4).

## 10. Confirmed defects vs potential risks
Confirmed:
- **D1** concurrent `start_journey` can create duplicate active journeys (no DB guard).
- **D2** `complete_stage` on an already-COMPLETED stage does not reconcile a lingering
  PENDING/RUNNING operation row.
- **D3** `_claim_operation` treats a FAILED duplicate as an in-progress conflict instead
  of a safe re-claim.
- **D4** `validate_stage_completion` does not revalidate trusted context/permission.
- **D5** `StageState.result_refs` is a mutable dict inside a frozen model.

Potential risks (documented, not changed):
- WAITING_FOR_USER -> COMPLETED (final stage) is not in the journey transition table;
  `complete_stage` sets it directly. Acceptable; not a data-integrity risk.
- `document_id` NULL is not covered by the partial unique index (SQLite NULLs distinct);
  multiple active journeys without a document are allowed by design.
- A persisted RUNNING op is only reachable via external tampering (atomic claim+finish).

No defect found in: revision guard correctness, recover logic, skip rules, terminal-state
protection, audit transaction sharing (no `commit()` in the service).