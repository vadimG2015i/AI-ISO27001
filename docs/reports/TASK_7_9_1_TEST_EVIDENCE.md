# TASK 7.9.1 — Targeted Test Evidence

**Runtime:** Python 3.13.5
**Test runner:** pytest
**Final targeted run:** 108 passed, exit code 0
**Full regression:** NOT RUN

## Command

```bash
PYTHONPATH=/mnt/data/m79_test_stubs:src pytest -q tests/unit/test_authentication.py tests/unit/services/test_project_service.py tests/unit/governance/test_isms_governance_service.py tests/unit/test_migrations.py tests/unit/ui/test_navigation_targets.py --disable-warnings --maxfail=1
```

## Result

```text
........................................................................ [ 66%]
....................................                                     [100%]
108 passed in 19.04s
```

## Covered test modules

- `tests/unit/test_authentication.py`
- `tests/unit/services/test_project_service.py`
- `tests/unit/governance/test_isms_governance_service.py`
- `tests/unit/test_migrations.py`
- `tests/unit/ui/test_navigation_targets.py`

## New governance test scenarios

- Project-scoped objective creation and audit event.
- Invalid date range and duplicate objective code rejection.
- Approval requires an owner, due date and active metric.
- Creator/owner cannot approve their own objective.
- Measurements do not count until independently verified.
- Administrator cannot self-verify a measurement they recorded.
- Objective achievement requires verified on-target measurements.
- Cross-project objective lookup rejection.
- Read/write permission separation.
- Explicit reopen transition.
- Dashboard does not count unverified data as off-target or zero.
- Metric aggregation uses all verified records as configured.
- Objective links validate target existence and record provenance.
- Evidence documents from another project are rejected.
- Objective updates create immutable revisions; no-op updates do not.
- Caller rollback removes objective, revision and audit event together.

## Migration checks

- Fresh schema migration reaches version 16 and creates all five governance tables.
- Existing schema version 15 upgrades by applying migration 16 only.
- SQLite integrity check passes after migration.

## Additional checks

- `python -m compileall -q` over new and modified Python modules: PASS.
- Navigation mapping unit tests: included in the 108 passing tests.
- Ruff: NOT RUN (not installed in execution container).
- Streamlit runtime/browser tests: NOT RUN (Streamlit not installed in execution container).
- Full pytest: NOT RUN by design for this delivery stage.

## Test environment caveat

The container lacks the OpenAI SDK, while the repository's `services` package eagerly imports its OpenAI adapter. The test process used a temporary stub module located outside the repository (`/mnt/data/m79_test_stubs/openai.py`) to allow import-time collection. The stub does not implement provider behavior and no OpenAI functionality was exercised.
