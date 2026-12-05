# TASK 7.8.1-R1 — Test Appendix

Full raw output: `r1_appendices/C1_targeted.txt`, `r1_appendices/C2_full.txt`.

## Targeted

Command:

```
python -m pytest tests/unit/services/test_project_service.py \
  tests/integration/services/test_project_integrity.py \
  tests/unit/test_migration_and_safety.py tests/unit/test_migrations.py \
  tests/unit/test_upgrade_service.py tests/unit/test_database_backup_service.py -q
```

Output (tail):

```
100 passed, 6 skipped in 95.69s
```

## Full regression

Command:

```
python -m pytest tests/unit tests/integration -q \
  --continue-on-collection-errors --tb=no
```

Output (tail):

```
8 failed, 1949 passed, 21 skipped, 1 warning, 27 errors in 574.97s
```

## Environment failures (cause)

```
python -m pytest tests/unit/runtime/test_default_analyzer.py \
  "tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret" \
  "tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network" \
  -q --tb=line
E   ModuleNotFoundError: No module named 'httpx'
8 failed in 1.99s
```

## New / changed test node IDs

- `tests/unit/services/test_project_service.py::test_db_level_duplicate_is_translated_and_chained`
- `tests/unit/services/test_project_service.py::test_membership_fk_violation_is_not_reported_as_duplicate`
- `tests/unit/services/test_project_service.py::test_audit_integrity_failure_is_not_reported_as_duplicate`
- `tests/unit/services/test_project_service.py::test_create_project_does_not_own_transaction`
- `tests/unit/services/test_project_service.py::test_failed_transaction_recovers_after_caller_rollback`
- `tests/integration/services/test_project_integrity.py::test_migration_rejects_legacy_duplicates`
- `tests/integration/services/test_project_integrity.py::test_migration_applies_to_clean_legacy_db`
- `tests/integration/services/test_project_integrity.py::test_migration_creates_single_unique_index_on_fresh_db`
- `tests/integration/services/test_project_integrity.py::test_concurrent_duplicate_creation_one_winner` (three rounds)

## Classification

| Category | Count | Status |
|----------|-------|--------|
| Passed | 1949 | PASSED |
| Failed | 8 | BLOCKED BY ENVIRONMENT (`httpx`) |
| Skipped | 21 | SKIPPED |
| Errors | 27 | BLOCKED BY ENVIRONMENT (`streamlit`/`playwright`) |
| Lint | — | BLOCKED BY ENVIRONMENT (`ruff` not installed) |