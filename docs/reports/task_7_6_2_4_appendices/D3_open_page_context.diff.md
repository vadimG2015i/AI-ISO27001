# D3 — Open linked page carries document context

File: `ui/compliance_workspace.py`
Method: `_render_stage_actions()`

BEFORE:
```python
    if row["page"] and st.button(f"Open {row['page']}", key=f"open-{stage.value}"):
        st.session_state["nav_requested"] = row["page"]
        st.rerun()
```
AFTER:
```python
    if row["page"] and st.button(f"Open {row['page']}", key=f"open-{stage.value}"):
        st.session_state.update(H.nav_updates(row["page"], state.document_id))
        st.session_state["nav_requested"] = row["page"]
        st.rerun()
```
Reason: the journey's document (already project-validated) is handed to Document Workspace
/ Evidence so the user lands on the right document; other pages get no document context.
Navigation only sets `nav_requested` — it never creates a journey or changes
`current_stage`.
Verification: `test_nav_updates_only_for_document_pages`.