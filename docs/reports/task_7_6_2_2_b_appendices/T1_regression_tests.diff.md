# T1 — Regression tests (new file)

File: `tests/integration/services/test_journey_stage_integrity.py` (created)

New behaviour-level tests reproducing the audited defects. Full file is created new; key
cases:

- `test_cannot_act_on_future_stage` — wait/fail/retry/complete/skip on a future stage all
  raise `JourneyTransitionError` (D1).
- `test_cannot_skip_j9_before_mandatory_stages` — skip J9 while on J2 raises (D1).
- `test_cannot_modify_completed_stage_or_terminal_journey` — fail on completed stage and
  begin/fail on a cancelled journey raise (D1).
- `test_j9_cannot_be_completed_only_skipped` — complete J9 raises `JourneyStageError`;
  skip without reason raises; skip with reason advances to J10 (D2).
- `test_j6_requires_all_evidence_reviewed` — no evidence / partial / all reviewed (D3).
- `test_j8_requires_current_snapshot_decision` — no snapshot / pending / newer approved (D4).

Supporting helpers seed real domain rows (`Document`, `PassageEvidence`,
`AssessmentCriterionSet`, `AssessmentSnapshot`, `ISOControl`) and `_fast_forward` positions
the journey at a target stage. No domain logic is duplicated; the orchestrator reads the
real services.