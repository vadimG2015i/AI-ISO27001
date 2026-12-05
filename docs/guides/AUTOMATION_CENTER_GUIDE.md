# Automation Center — User Guide

Describes the **real, implemented** Automation Center (`ui/automation_center.py`,
`services/automation_center_service.py`). It does not describe planned features as available.

## What it is
A Streamlit page for authenticated project members to **run registered workflows** and **review
execution history**. It is a presentation layer only: all discovery, validation, execution and history
go through the UI-independent `AutomationCenterService`.

## Access
- Requires a trusted, revalidated session and the `VIEW_PROJECT` permission.
- You must select a project you are a member of; the page shows an access error otherwise.
- The catalogue is **not** defined in the UI; it comes from the composition root
  (`runtime/composition.py::build_workflow_catalogue`). Only workflows whose tasks are registered and
  whose permissions you hold are listed.

## Views
The page has three views (radio selector): **Workflows**, **History**, **Run detail**.

### 1. Workflows
- Select a workflow from the catalogue.
- If the workflow declares external inputs, fill them in (e.g. `filename`, `content_b64`).
- Optionally set a **correlation id** (must be a valid UUID if provided).
- Click **Run workflow**. Execution is **synchronous** — the page waits for completion.
- On success you see node outputs; on failure a structured error; persistence warnings are shown if
  the observer reported any.

### 2. History
- Filter by **status** (`succeeded`/`failed`/`running`/`pending`), **correlation id**,
  **recovery state** (`active`/`interrupted`/`unknown`/`none`), and a **date range**.
- Table columns: Run ID, Status, **Recovery** (blank when `none`), Workflow, Started, Duration,
  Correlation.
- Select a run and open **Run detail**.

### 3. Run detail
- Shows run metadata (workflow/version, project, actor, status, started/finished, duration,
  correlation, error if any).
- Shows the **node execution sequence** with per-node status and an output availability indicator
  (`available` / `truncated/not stored` / `none`). Raw node output content is **not** exposed.

## Current limitations
- **Synchronous only.** There are no background jobs, queues, or schedules. A long run blocks the page.
- **No retry / re-run button.** Failed or interrupted runs are not auto-retried (see the recovery guide).
- **Analysis stage not included.** The shipped `iso27001.document_processing` workflow stops at
  chunking; semantic analysis requires a registered `DocumentAnalyzer`.
- **Browser E2E is NOT VERIFIED** by automated tests (AppTest-level only).

## Related
- [Workflow execution](WORKFLOW_EXECUTION.md)
- [Workflow history & recovery](WORKFLOW_HISTORY_AND_RECOVERY.md)
- `../IMPLEMENTATION_STATUS.md` §3.3