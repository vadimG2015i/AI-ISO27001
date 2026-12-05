# TASK 6.3.8 — Stage 2 Document Workspace Progress UI Integration

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.3.8 Stage 1  
Stage: 2 UI integration. No database schema changes.

## Objective

Integrate the existing nine-stage `DocumentWorkflowProgress` read model into the Document Workspace so the operator can see completed, current, pending, and blocked stages without duplicating workflow-state logic in the UI.

## UI Changes

`ui/document_workspace.py`

Added a **Workflow progress** section immediately after the overview metrics:

- prominent current-stage indicator;
- all nine stages in order:
  `Document`, `Processing`, `Analysis`, `Findings`, `Review`, `Risks`, `Treatment`, `Report`, `Export`;
- stage status from the service read model (`COMPLETE`, `CURRENT`, `PENDING`);
- existing service detail text;
- available action text;
- next-action label and navigation button;
- safe fallback for unknown navigation targets;
- permission-aware action availability.

The UI does not calculate completion, review state, risk treatment, report scope, or export state. It only renders `DocumentWorkspace.workflow`.

## Navigation

Recognized targets reuse existing session-state handoffs:

- `Evidence`;
- `Automation Center`;
- `Findings Review`;
- `Risk Register`;
- `Assessment Reports`.

Navigation callbacks preserve the selected project and `workspace_document_id`. They set view state before the target page creates widgets and do not mutate widget-bound state after instantiation.

Unknown targets are displayed without navigation.

## Permission-Aware Behavior

The read model may describe an action, but the UI checks the actual trusted context before rendering the action button:

| Target/action | Required permission |
|---|---|
| Evidence | `VIEW_PROJECT` |
| Run analysis | `RUN_ANALYSIS` |
| Review findings | `REVIEW_GAP_ASSESSMENT` or `APPROVE_GAP_ASSESSMENT` |
| Create risk | `CREATE_RISK` |
| Open risk register for treatment | `UPDATE_RISK` |
| Generate/export report | `RUN_ANALYSIS` |
| View existing detail | `VIEW_PROJECT` |

Unavailable actions are shown as unavailable for the role; the underlying state remains visible. Service-layer RBAC remains authoritative.

## Tests

### Service progress tests

`tests/integration/services/test_document_workspace_service.py`

Added coverage for:

- processing failure;
- new document with no analysis;
- failed analysis;
- rejected finding completing review;
- treatment in progress;
- report without export;
- all stages complete with export.

Existing tests continue to cover legacy unlinked documents, cross-project rejection, accepted findings, and report/export aggregation.

### Browser tests

`tests/integration/browser/test_task_6_3_5_browser_journeys.py`

Extended `test_document_workspace_browser_journey` to:

- generate and export a PDF report;
- verify all nine stage names are present;
- use the next-action `Review findings` navigation;
- return to the workspace and verify document/project context remains.

Added `test_document_workspace_read_only_browser_scenario` to:

- upload as administrator;
- switch to auditor;
- open the workspace;
- verify progress remains visible;
- verify `Run analysis` and `Generate report` actions are unavailable.

Screenshots:

- `30_document_workspace.png`
- `31_workspace_to_finding.png`
- `32_workspace_to_report.png`
- `33_workspace_to_run.png`
- `40_read_only_workspace.png`

## Validation

### Browser and service tests

```text
.venv\Scripts\python.exe -m pytest tests\integration\browser\test_task_6_3_5_browser_journeys.py tests\integration\services\test_document_workspace_service.py -q
```

Result: `15 passed in 142.38s`.

### Full regression

```text
.venv\Scripts\python.exe -m pytest -q
```

Result: `1455 passed, 7 skipped, 1 warning in 278.62s`.

The 7 skips are the previously documented live-LLM and symlink-privilege skips. The warning is the existing Pydantic `copy` deprecation in an unrelated automation test.

### Lint and formatting

Changed files pass Ruff check and formatting.

## Acceptance Mapping

- All nine stages are displayed in order.
- Status and detail text come from `DocumentWorkspaceService`.
- Current stage and next action are prominent.
- Later-stage pending reasons come from service detail text.
- Recognized next-action targets navigate to existing pages.
- Unknown targets are safe.
- Read-only users retain progress visibility.
- Protected actions are hidden or marked unavailable without weakening service RBAC.
- No new service, repository, entity, migration, or dependency was added.
- No direct database or ORM access was added to the UI.

## Known Limitations

- The supplied Stage 2 task text was truncated after “Capture screenshots as evidence. Do not”; later reporting/export requirements were not available.
- `soffice` remains absent, so real DOCX/XLSX visual rendering is still blocked.
- Live LLM integration remains NOT RUN.
- Manual human visual review remains separate from automated browser QA.