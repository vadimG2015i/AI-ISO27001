# TASK 7.7.4 — Session-State Inventory & Classification

Source: `Select-String` over `ui/*.py` for `st.session_state[...]` / `.pop(...)`.

## Project-scoped keys (cleared on project change via PROJECT_SCOPED_STATE_KEYS)
workspace_document_id, evidence_selected_id, assessment_selected_report_id,
assessment_selected_export_id, assessment_view, assessment_view_requested,
risk_selected_id, risk_view_requested, findings_selected_id, findings_view,
automation_selected_run_id, automation_view, asset_codes, data_integrity_plan,
data_integrity_recon_plan, restore_stage_result, restore_activation_result,
risk_open, risk_action_select, risk_option, selected_action, ar_open, ar_documents,
fr_open, fr_document, ws_open_finding, ws_open_report, ws_open_risk, ws_open_run,
view_run, evidence_detail_select, open_review_task, show_create_project.

## Preserved (auth / navigation / preferences — NOT cleared)
auth_session_token, selected_project_id, show_password_change, nav_selection,
nav_requested, ui_init_error.

## Notes
- D2 (7.7.3) closed: record-id widget keys (risk_open, ar_open, fr_open, ws_open_*,
  view_run, evidence_detail_select, open_review_task, etc.) added.
- D4 (7.7.3) closed: show_create_project added.
- Remaining widget keys are transient form inputs (e.g. risk_title, acc_comment) that do
  not reference a persisted record id; they are not project-data caches.
- Service layer remains authoritative for project scoping; UI clearing is defense-in-depth.