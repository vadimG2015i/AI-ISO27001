# D4 — Pure context helpers

File: `ui/compliance_workspace_helpers.py` (modified — added helpers)

Added:
```python
def default_document_index(option_ids: list[str], incoming: str | None) -> int:
    if incoming is not None and incoming in option_ids:
        return option_ids.index(incoming)
    return 0

def nav_updates(page: str | None, document_id: str | None) -> dict:
    if page in ("Document Workspace", "Evidence") and document_id:
        return {"workspace_document_id": document_id}
    return {}
```
Purpose: keep document-context decisions pure and unit-testable (no Streamlit import).
Verification: `test_default_document_index`, `test_nav_updates_only_for_document_pages`.