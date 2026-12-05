# Task 7.3.2 Test Output

Environment: Windows, Python 3.14, `$env:PYTHONPATH="src;."`.

## Targeted

Command:

`python -m pytest tests/unit/services/test_compliance_assessment_service.py tests/integration/services/test_compliance_assessment_report_integration.py tests/integration/test_compliance_assessment_e2e.py tests/unit/test_migrations.py tests/unit/test_db.py tests/unit/reports -q`

Result: `45 passed in 4.78s`.

## Integration services

Command:

`python -m pytest tests/integration/services -q`

Result: `91 passed in 11.98s`.

## Unit suite

Command excluded modules requiring missing `httpx`, missing docs harness modules and environment-only files.

Result: `1444 passed, 11 skipped, 8 failed in 88.73s`.

All 8 failures are `ModuleNotFoundError: No module named 'httpx'` in default-analyzer, config-safety and diagnostics tests.

## Full integration

Attempted with UI/browser/live-LLM modules excluded. The command exceeded 300 seconds at 29%. No full-suite PASS is claimed.

## Ruff

Not installed. Ruff was not executed.