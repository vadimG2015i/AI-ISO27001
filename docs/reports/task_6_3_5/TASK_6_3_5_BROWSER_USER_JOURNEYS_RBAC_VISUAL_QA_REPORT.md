# TASK 6.3.5 — Browser User Journeys, RBAC, Visual QA Report

Date: 2026-11-26  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Base HEAD: `6616788 chore: exclude task reports from project checkpoint`

## Scope

Real Chromium/Streamlit browser QA for the implemented product UI:

- Administrator end-to-end journey.
- RBAC and negative scenarios.
- Navigation and visual screenshot capture.
- PDF/DOCX/XLSX export creation and readability checks.
- No live LLM, no network, no production data, no new dependencies.

## Test Harness

`tests/integration/browser/test_task_6_3_5_browser_journeys.py` starts a real Streamlit subprocess against an isolated SQLite database. A test-only runner injects a deterministic `ScriptedLLMClient` into `ui.automation_center._RUNTIME`; production composition and business logic are unchanged.

The fixture creates:

- Bootstrap administrator `admin`.
- Direct `LocalUser` rows for `analyst`, `risk_owner`, and `auditor` with `PasswordHasher`.
- One accessible project and one inaccessible project.
- Synthetic DOCX containing Latin and Cyrillic text.
- Isolated upload and export directories.

Streamlit output is captured to `docs/reports/task_6_3_5/streamlit_debug.log`.

## Results

### Browser suite

Command:

```text
.venv\Scripts\python.exe -m pytest tests\integration\browser\test_task_6_3_5_browser_journeys.py -q
```

Result: `2 passed in 81.46s`.

### Focused regression

Command:

```text
.venv\Scripts\python.exe -m pytest tests\integration\test_assessment_reports_ui.py tests\integration\browser\test_task_6_3_5_browser_journeys.py -q
```

Result: `6 passed in 75.12s`.

### Full regression

Command:

```text
.venv\Scripts\python.exe -m pytest -q
```

Result: `1432 passed, 7 skipped, 1 warning in 213.39s`.

The 7 skips are the previously documented live-LLM and symlink-privilege skips.

### Lint

Command:

```text
.venv\Scripts\python.exe -m ruff check ui\assessment_reports.py ui\automation_center.py ui\findings_review.py ui\risk_register.py src\iso_assistant\services\assessment_report_service.py tests\integration\browser\test_task_6_3_5_browser_journeys.py
```

Result: `All checks passed!`

## Administrator Journey

The admin journey passed through:

1. Login and project dashboard.
2. Evidence upload and document details.
3. Automation Center workflow execution with deterministic LLM.
4. Workflow history and run detail.
5. Findings Review and human decision with review history.
6. Assessment report generation and report detail.
7. PDF, DOCX, and XLSX export creation.
8. Risk creation, assessment, treatment plan, treatment start, review submission, review recording, and acceptance.

Screenshots are under `docs/reports/task_6_3_5/screenshots`:

- `01_dashboard.png`
- `02_evidence_upload.png`
- `03_workflow_success.png`
- `04_run_detail.png`
- `05_finding_review.png`
- `06_report_detail.png`
- `07_report_exports.png`
- `08_risk_created.png`
- `09_risk_accepted.png`

All screenshots are `1440x1000` and nonblank by pixel-variance check.

## RBAC and Negative Scenarios

The RBAC/negative browser test passed:

- Invalid password shows `Authentication failed.`
- Auditor cannot see the Evidence upload control and sees the permission message.
- Auditor risk creation is denied with the generic access error.
- Analyst invalid base64 workflow input shows:
  `Workflow failed: ValueError: Invalid base64 content: Only base64 data is allowed`.

Screenshots:

- `10_invalid_login.png`
- `11_auditor_no_upload.png`
- `12_auditor_risk_denied.png`
- `13_invalid_workflow_input.png`

## Export Readability

After the browser exports completed, the test read the generated files from the isolated export directory:

- PDF starts with `%PDF`; `pypdf` extracted non-empty text.
- DOCX opened with `python-docx` and contained non-empty paragraphs.
- XLSX opened with `openpyxl` and exposed worksheet names.

This validates real artifact generation, not only button presence.

## Production Changes Made

Confirmed browser failures required production fixes:

- `ui/assessment_reports.py`: persist `assessment_view_requested` into the `assessment_view` widget key before widget creation. This prevents report detail from reverting to Generate after report generation or export reruns.
- `ui/automation_center.py`: history `View details` uses an `on_click` callback and sets the selected run ID before the callback.
- `ui/findings_review.py`: list `View details` uses a callback; removed post-transition session-state mutation.
- `ui/assessment_reports.py`: list `View report` and `Open finding` use callbacks; generate sets the requested view.
- `ui/risk_register.py`: list `View risk` uses a callback; create sets the requested view.
- `src/iso_assistant/services/assessment_report_service.py`: replaced invalid `a.filename` with `a.analysis_id` in report scope options.

No production business logic was changed without a confirmed browser failure.

## UX Gap Recorded

Workflow external inputs are text fields (`filename`, `content_b64`). Document upload is on the Evidence page. The workflow UI does not pass `document_id` into the workflow, so findings may have `document_id=None`. This is a traceability/UX gap to address in a later task; it was not changed here.

## Limitations

- Live LLM integration was not run.
- `soffice` is not installed, so real visual rendering of DOCX/XLSX was not possible. Structural readability was validated instead.
- Screenshot-based visual QA artifacts were captured and checked for nonblank output; manual human visual review remains a separate step.
- The browser suite uses a test-only deterministic LLM injection and does not validate provider behavior.

## Conclusion

TASK 6.3.5 browser QA is implemented and passing. The admin journey, RBAC matrix, negative scenarios, navigation flows, and real PDF/DOCX/XLSX export readability are covered. Full regression remains green at `1432 passed, 7 skipped`.