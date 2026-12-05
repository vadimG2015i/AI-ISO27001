# TASK 7.6.2.4 — Pre-Implementation Audit

## 1. Registered pages
Sidebar (`render_sidebar`, `ui/auth.py:509`) + dispatch (`run_app:743`): Dashboard,
Compliance Workspace, Evidence, Document Workspace, Control Monitoring, Asset Inventory,
Automation Center, Backup & Restore, Data Integrity, Settings, plus four placeholders
(ISO Controls / Gap Analysis / Risk Register / Reports).

## 2. Pages only reachable via internal links
Findings Review, Risk Register, Assessment Reports are nested inside **Automation Center**
(`automation_view`). SoA is an orphaned legacy page. The Stepper links to
`Automation Center` for J8/J9/J10.

## 3. Navigation duplication
`render_sidebar` builds the page list; `run_app` dispatches. `nav_requested` session key
drives cross-page jumps (popped in `render_sidebar`, line 536). No second menu system.
Placeholders duplicate real nested pages (Risk Register / Reports) — left as-is (out of
scope; removing them needs separate validation).

## 4. Project context
Single key `SELECTED_PROJECT_ID_KEY = "selected_project_id"` (auth.py:54).
`get_valid_selected_project` (329) validates against accessible projects each run;
`render_project_selector` (425) writes the key. This is the single source of truth — no
second store to build.

## 5. Pages using legacy project selection
None found: every page receives `project` (AccessibleProject) from `run_app` and uses
`project.id`. No page re-selects a project independently.

## 6. Document context
Passed via `st.session_state["workspace_document_id"]` (Document Workspace reads it at
document_workspace.py:793 and calls `get_workspace(project.id, document_id)`, which
rejects cross-project docs) and `evidence_selected_id` (Evidence/Automation Center).
Gap: the Stepper does not set `workspace_document_id` when opening Document Workspace /
Evidence, and the Start form does not preselect an incoming document.

## 7. Needed changes
- Clear document context (`workspace_document_id`, `evidence_selected_id`) when the
  active project changes (in `get_valid_selected_project` and `render_project_selector`).
- Stepper: set `workspace_document_id` (project-scoped) when opening Document Workspace /
  Evidence; preselect an incoming `workspace_document_id` in the Start form.
- No new Journey on navigation; navigation never changes `current_stage` (already true —
  nav only sets `nav_requested`).

## Constraints
No Workspace rewrite; no orchestrator/domain changes; no new models/migrations; no new
permissions; caller-owned transactions; backend keeps enforcing RBAC + project isolation.