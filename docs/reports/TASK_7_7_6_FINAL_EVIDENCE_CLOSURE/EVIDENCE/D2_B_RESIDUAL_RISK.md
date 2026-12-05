# D2-b — Residual Risk (Dynamic Widget Keys)

- **Finding ID:** D2-b
- **Severity:** LOW (subject to source verification)
- **Affected area:** Streamlit UI session state
- **Description:** Dynamic widget keys that embed record identifiers are not cleared during
  project switching.
- **Known examples:** `ar_open_finding_{id}`, `ar_download_{export_id}`,
  `ws_accept_link_{id}`, `ws_reject_link_{id}`, `open_workspace_{doc.id}`,
  `use_in_automation_{doc.id}`, `map_*_{doc.id}`, `del_*_{doc.id}`.
- **Potential impact:** UI-state persistence / orphaned widget state; possible stale
  selection attempts after switching projects.
- **Why not a confirmed data leak:** all project-scoped service reads enforce
  `require_project_access`; a stale id from another project is rejected by the service, so
  no cross-project data is returned. No evidence of authorization bypass.
- **Dependence:** service-layer project authorization is the authoritative control.
- **Missing verification:** no Streamlit runtime available to exercise dynamic-key cleanup.
- **Recommended remediation:** pattern-based cleanup of dynamic prefixes in
  `_clear_document_context` (iterate `st.session_state` keys and drop matching prefixes).
- **Recommended tests:** Streamlit AppTest that opens a record in project A, switches to B,
  and asserts the dynamic widget keys are gone.
- **Status:** ACCEPTED RESIDUAL RISK — FOLLOW-UP RECOMMENDED