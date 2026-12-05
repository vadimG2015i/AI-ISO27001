# TASK 7.8.2 — Test Appendix

Complete test files are byte-identical copies in `task_7_8_2_appendices/`.

| Repository path | SHA-256 | Appendix copy | Match |
|-----------------|---------|---------------|-------|
| `tests/unit/ui/test_runtime.py` | `0183D65437B587996D947B1DFDC5E105DE734B4488143C91CD633AA2C5BC922E` | `task_7_8_2_appendices/A4_test_runtime.py` | YES |
| `tests/unit/ui/test_context.py` | `668D8F11D4C4E463033D93A3849A6AA3A0B3852030C36E1744BCDBACB8B67EB8` | `task_7_8_2_appendices/A5_test_context.py` | YES |

## Coverage map

`test_runtime.py`: classification (PAGE/CRITICAL/COMPONENT), safe messages
(validation preserved, authorization not leaked, integrity fallback), diagnostic
summary, component recovery, component CRITICAL re-raise, page report+stop, page
CRITICAL re-raise without stop.

`test_context.py`: project/document scoped detection, project clear preserves
global prefs, document clear keeps project selection, transition clears previous
context, same-id no-op, repeated switching, deterministic/distinct widget keys,
empty-part handling, empty-key rejection.

## Exact output

```
python -m pytest tests/unit/ui/test_runtime.py tests/unit/ui/test_context.py \
  tests/unit/ui/test_navigation_targets.py \
  tests/unit/ui/test_compliance_workspace_helpers.py -q
44 passed in 0.17s
```

No test was modified, skipped or weakened.