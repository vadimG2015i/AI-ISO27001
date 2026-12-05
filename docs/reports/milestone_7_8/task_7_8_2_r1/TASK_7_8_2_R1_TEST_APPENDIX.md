# TASK 7.8.2-R1 — Test Appendix

Complete test files are byte-identical copies in `appendices/`.

| Repository path | SHA-256 (repo = appendix) | Appendix copy | Match |
|-----------------|---------------------------|---------------|-------|
| `tests/unit/ui/test_runtime.py` | `5AAE1F606153C8EFEC18200F97859690138CE6F742C926F0161486F33B8112DD` | `appendices/A5_test_runtime.py` | YES |
| `tests/unit/ui/test_context.py` | `AE37005963472B747CA1359B539FFA3A343818AF365180F7ABC758FB8AF0A065` | `appendices/A6_test_context.py` | YES |
| `tests/unit/ui/test_navigation_targets.py` | `37A85AF22FCBE3D1A94233B6E283CE244E7CA6D135D6DF393F36E6E2B52CE2BC` | `appendices/A7_test_navigation_targets.py` | YES |

## New / changed coverage

- F-782-01: no-project clear, access-revoked transition, first-login preservation.
- F-782-02: `IntegrityError`/`OperationalError`/`SQLAlchemyError` are CRITICAL and
  never rendered as a logout message.
- F-782-03: `MAIN_PAGE_TARGETS` completeness, subset relation, `run_app` uses
  `execute_page` and no direct renderer calls.
- F-782-04: delimiter collision, Unicode, empty parts, multi-part, arity.

## Exact output

```
python -m pytest tests/unit/ui/test_runtime.py tests/unit/ui/test_context.py \
  tests/unit/ui/test_navigation_targets.py \
  tests/unit/ui/test_compliance_workspace_helpers.py -q -p no:cacheprovider
55 passed in 0.27s
```

No test was deleted, skipped or weakened.