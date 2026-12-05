# D1 — Clear document context on project switch

File: `ui/auth.py`
Methods: new `_clear_document_context()`, `get_valid_selected_project()`,
`render_project_selector()`

## New helper (added before get_valid_selected_project)
```python
def _clear_document_context() -> None:
    """Drop document-scoped UI context that belongs to the previous project."""
    for key in ("workspace_document_id", "evidence_selected_id"):
        st.session_state.pop(key, None)
```

## get_valid_selected_project()
BEFORE:
```python
    selected = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    allowed_ids = {p.id for p in projects}
    if selected not in allowed_ids:
        selected = projects[0].id
        st.session_state[SELECTED_PROJECT_ID_KEY] = selected
```
AFTER:
```python
    previous = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    selected = previous
    allowed_ids = {p.id for p in projects}
    if selected not in allowed_ids:
        selected = projects[0].id
    if selected != previous:
        # Project changed (or was invalid): drop the previous project's document
        # context so a stale document is never reused with the new project.
        _clear_document_context()
    st.session_state[SELECTED_PROJECT_ID_KEY] = selected
```
Reason: a document selected under the old project could otherwise be reused with a new
project. The id is validated against accessible projects (no cross-project access).
Verification: `test_nav_updates_only_for_document_pages` (context scoping) + manual audit.

## render_project_selector()
BEFORE:
```python
    st.session_state[SELECTED_PROJECT_ID_KEY] = options[selected_label]
    return get_valid_selected_project(trusted)
```
AFTER:
```python
    previous = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    new_id = options[selected_label]
    st.session_state[SELECTED_PROJECT_ID_KEY] = new_id
    if new_id != previous:
        _clear_document_context()
    return get_valid_selected_project(trusted)
```
Reason: an explicit user switch in the selector must also clear stale document context.