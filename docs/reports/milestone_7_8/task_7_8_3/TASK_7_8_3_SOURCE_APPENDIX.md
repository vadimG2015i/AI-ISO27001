# TASK 7.8.3 — Source Appendix

No production source file was changed in TASK 7.8.3. The audited implementation
is the TASK 7.8.2-R1 code, unchanged:

| Repository path | Role in 7.8.3 | Change |
|-----------------|---------------|--------|
| `ui/context.py` | `transition_project`, `clear_project_context`, `clear_document_context`, `widget_key` | none |
| `ui/navigation.py` | `PROJECT_SCOPED_STATE_KEYS`, `MAIN_PAGE_TARGETS` | none |
| `ui/auth.py` | `get_valid_selected_project` (l.369), `render_project_selector` (l.472), `run_app` (l.783) | none |
| `ui/runtime.py` | `execute_page` boundary | none |

Verified call sites:

- `ui/auth.py:375` — no accessible projects → `clear_project_context`.
- `ui/auth.py:384` — selected project changed/invalid → `transition_project`.
- `ui/auth.py:476` — selector with no projects → `clear_project_context`.
- `ui/auth.py:495` — selector change → `transition_project`.

The only new files are tests (see `TASK_7_8_3_TEST_APPENDIX.md`).