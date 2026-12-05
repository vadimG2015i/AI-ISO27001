# T1 — Tests

File: `tests/unit/ui/test_compliance_workspace_helpers.py` (modified)

Added:
- `test_nav_updates_only_for_document_pages` — only Document Workspace/Evidence carry
  `workspace_document_id`; others get `{}`; None document → `{}`.
- `test_default_document_index` — incoming id selects its index; unknown/None → 0.

BEFORE: no context tests.
AFTER: context scoping + preselect covered.

Verification:
`PYTHONPATH=src python -m pytest tests/unit/ui tests/integration/ui -q` → 9 passed, 1 skipped
(Streamlit smoke skipped — not installed).