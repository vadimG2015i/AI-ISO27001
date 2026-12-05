# D2 — Start form preselects incoming document

File: `ui/compliance_workspace.py`
Method: `_render_start_form()`

BEFORE:
```python
    options = {f"{d.filename}": d.id for d in documents}
    label = st.selectbox("Document", list(options.keys()))
    document_id = options[label]
```
AFTER:
```python
    options = {f"{d.filename}": d.id for d in documents}
    incoming = st.session_state.get("workspace_document_id")
    option_ids = list(options.values())
    label = st.selectbox(
        "Document",
        list(options.keys()),
        index=H.default_document_index(option_ids, incoming),
    )
    document_id = options[label]
```
Reason: when the user arrives from a document page, the same document is preselected;
`default_document_index` ignores ids not in the current project's document list (stale
context is not reused).
Verification: `test_default_document_index`.