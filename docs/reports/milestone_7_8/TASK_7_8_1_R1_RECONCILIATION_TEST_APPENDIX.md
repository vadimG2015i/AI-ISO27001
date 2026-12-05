# TASK 7.8.1-R1-RECONCILIATION — Test Appendix

Complete test files are provided as byte-identical copies in
`reconciliation_appendices/`.

| Repository path | SHA-256 | Appendix copy | Match |
|-----------------|---------|---------------|-------|
| `tests/unit/services/test_project_service.py` | `9AB5CC2B273D5C466FA59E6D5FF198311A21617B9BE258A0D20AA76908A41338` | `reconciliation_appendices/REC_A4_test_project_service.py` | YES |
| `tests/integration/services/test_project_integrity.py` | `BEE41D8FE03FA1AE4251D17490286C6E45F0840F1BDF20FB2BAABFEB47B83F71` | `reconciliation_appendices/REC_A5_test_project_integrity.py` | YES |

## Node IDs and source locations

`tests/unit/services/test_project_service.py`:

- L23 `test_create_project_grants_membership_and_audits`
- L49 `test_create_project_requires_admin`
- L68 `test_create_project_validation`
- L75 `test_create_project_rejects_duplicate`
- L83 `test_db_level_duplicate_is_translated_and_chained`
- L110 `test_create_project_rejects_when_duplicates_already_exist`
- L124 `test_create_project_does_not_commit`
- L136 `test_create_project_rolls_back_on_audit_failure`
- L157 `test_membership_fk_violation_is_not_reported_as_duplicate`
- L184 `test_audit_integrity_failure_is_not_reported_as_duplicate`
- L208 `test_create_project_does_not_own_transaction`
- L222 `test_failed_transaction_recovers_after_caller_rollback`

`tests/integration/services/test_project_integrity.py`:

- L35 `test_db_uniqueness_rejects_duplicate`
- L42 `test_db_uniqueness_allows_same_name_different_org`
- L68 `test_migration_creates_single_unique_index_on_fresh_db`
- L116 `test_migration_rejects_legacy_duplicates`
- L142 `test_migration_applies_to_clean_legacy_db`
- L152 `test_service_translates_integrity_error`
- L160 `test_concurrent_duplicate_creation_one_winner`

## Independently reproduced run

Command:

```
python -m pytest tests/unit/services/test_project_service.py \
  tests/integration/services/test_project_integrity.py \
  tests/unit/test_migration_and_safety.py tests/unit/test_migrations.py \
  -q -p no:cacheprovider
```

Output: `46 passed, 2 skipped in 15.06s` (`REC_C1_targeted_rerun.txt`).

No test was modified, skipped or weakened by this task.