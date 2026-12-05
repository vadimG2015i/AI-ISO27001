# TASK 7.8.2-R1 — Source Appendix

Complete source files are byte-identical copies in `appendices/`.

| Repository path | SHA-256 (repo = appendix) | Appendix copy | Match |
|-----------------|---------------------------|---------------|-------|
| `ui/runtime.py` | `B13804851C3174F306B2883824FE801CBB661C3115A99958CB330DE5BA694CAF` | `appendices/A1_ui_runtime.py` | YES |
| `ui/context.py` | `C9B6649BCFEB341DA8CDE4A6C329214987590C0179B0DE85C49F44E0742A1957` | `appendices/A2_ui_context.py` | YES |
| `ui/auth.py` | `38B96F6E71343FC2620093DD53F5538EA62DCE2A937F000092C0D5E59CCEDF16` | `appendices/A3_ui_auth.py` | YES |
| `ui/navigation.py` | `B15892F8011687E1FF44C44C74ACFD44F5D3EB9684B54A0378463CEF73DA2038` | `appendices/A4_ui_navigation.py` | YES |

No truncation or summary. `ui/runtime.py` was inspected and left unchanged in R1.

Key anchors:

- `ui/context.py` — `widget_key` length-prefixed encoding; `clear_project_context`.
- `ui/navigation.py` — `MAIN_PAGE_TARGETS`.
- `ui/auth.py` — `resolve_trusted_session` re-raises `SQLAlchemyError`;
  no-project branches call `clear_project_context`; `run_app` single
  `execute_page` dispatch.