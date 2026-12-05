# TASK 7.8.2 — Source Appendix

Complete source files are byte-identical copies in `task_7_8_2_appendices/`.

| Repository path | SHA-256 | Appendix copy | Match |
|-----------------|---------|---------------|-------|
| `ui/runtime.py` | `B13804851C3174F306B2883824FE801CBB661C3115A99958CB330DE5BA694CAF` | `task_7_8_2_appendices/A1_ui_runtime.py` | YES |
| `ui/context.py` | `AED6EBA9FAB20A93298B8F9562CB11D4481E23AE9E2B7A5476A79C22D86163A4` | `task_7_8_2_appendices/A2_ui_context.py` | YES |
| `ui/auth.py` | `3707C7A6E4FAEAD74EF4517B1B460B5C91C01D866B680B171420F0BA92EB3D47` | `task_7_8_2_appendices/A3_ui_auth.py` | YES |

No truncation or summary. `ui/navigation.py` was inspected but not modified.

Key anchors:

- `ui/runtime.py` — `ErrorSeverity`, `classify_exception`, `safe_user_message`,
  `execute_component`, `execute_page`.
- `ui/context.py` — `PROJECT_SCOPED_KEY_PREFIXES`,
  `DOCUMENT_SCOPED_STATE_KEYS`, `transition_project`, `widget_key`.
- `ui/auth.py` — `_report_render_error`, `_clear_document_context` delegation,
  `execute_page` around the resolved renderer.