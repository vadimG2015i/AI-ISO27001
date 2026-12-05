# TASK 7.8.3 — Test Appendix

Complete test files are byte-identical copies in `appendices/`.

| Repository path | SHA-256 (repo = appendix) | Appendix copy | Match |
|-----------------|---------------------------|---------------|-------|
| `tests/unit/ui/test_context_isolation.py` | `C69B11D9D8F5EFF92E705D6DC499D022F357C92457626D3B34CD809000DA7790` | `appendices/A1_test_context_isolation.py` | YES |
| `tests/integration/ui/test_project_switch_isolation_apptest.py` | `CED9E0F59971C8D017D6C7D8F94F82DEE51B5DF16205A5639A36957781843E6A` | `appendices/A2_test_project_switch_isolation_apptest.py` | YES |

## Coverage

Unit isolation:

- every project-scoped key removed on A→B switch;
- no document from A visible after switch;
- global/auth state preserved across switches;
- document switch clears document state only;
- widget keys isolated per project and document;
- repeated switches never accumulate state;
- clear is idempotent;
- full prefix inventory detected;
- unknown keys untouched.

AppTest:

- real login + password change + two memberships;
- inject scoped state, switch project via the selectbox;
- scoped keys removed, `nav_selection` and `auth_session_token` preserved;
- no Streamlit exception.

## Exact output

```
python -m pytest tests/unit/ui/test_context_isolation.py tests/unit/ui/test_context.py \
  tests/unit/ui/test_navigation_targets.py tests/unit/ui/test_runtime.py -q -p no:cacheprovider
57 passed in 0.24s

python -m pytest tests/integration/ui/test_project_switch_isolation_apptest.py -q -p no:cacheprovider
1 skipped in 0.08s
```

No existing test was deleted, skipped or weakened.