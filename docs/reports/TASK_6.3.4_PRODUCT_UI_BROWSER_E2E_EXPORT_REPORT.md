# TASK 6.3.4 — Product-Level UI, Browser E2E & Export Verification

Date: 2026-11-26  
Repo: `C:\projects\backup\1511\AI-ISO27001`  
Baseline regression report: `docs/reports/TASK_6.3.3_TEST_INFRASTRUCTURE_STABILIZATION_REPORT.md`

## 1. Executive summary

- Playwright 1.65.2 and Chromium build 1255 are already installed. No dependency was installed.
- A real Chromium browser smoke test now logs into the Streamlit application and opens Automation Center, Findings Review, Assessment Reports, and Risk Register.
- Deterministic service-level E2E coverage exists for document ingestion, extraction, preparation, chunking, provenance, Semantic Analysis with ScriptedLLM, findings persistence, human review, report snapshot/versioning, and PDF/DOCX/XLSX export.
- A new deterministic Risk Management E2E journey covers initial/current/residual risk, treatment action lifecycle, progress, overdue calculation, review scheduling/performance, notifications, escalation, and audit history.
- UI RBAC regression verifies that Findings Review, Assessment Reports, and Risk Register deny cross-project access.
- Full regression after the additions: `1430 passed, 7 skipped`, exit `0`.
- No production business logic, RBAC, or data model was changed. Only test files and this report were added/updated.

## 2. Stage A — UI architecture audit

### 2.1 Application shell

`ui/app.py` delegates to `ui.auth.run_app()`.

Real shell flow:

1. `_ensure_app_initialized()` runs schema init and seeds ISO controls when missing.
2. `resolve_trusted_session()` revalidates the opaque session token against the DB on every render.
3. Login screen supports first-admin bootstrap or local login.
4. Password-change screen is enforced when `must_change_password` is true.
5. Project selector lists only active memberships for the trusted user.
6. Sidebar shows current user, role, project, navigation, change-password, and logout.
7. Dashboard metrics are loaded through `GapAnalysisService` and `RiskService` with project access checks.

Navigation currently exposes:

- Dashboard;
- Evidence;
- Automation Center;
- ISO Controls (Placeholder);
- Gap Analysis (Placeholder);
- Risk Register (Placeholder);
- Reports (Placeholder);
- Settings.

Important finding: the sidebar labels Risk Register and Reports as placeholders, but the real pages are reachable as tabs inside Automation Center. This is a discoverability/UX issue, not a missing implementation.

### 2.2 Automation Center

`ui/automation_center.py` builds `AutomationCenterService` and provides tabs:

- Workflows;
- History;
- Run detail;
- Findings Review;
- Assessment Reports;
- Risk Register.

The page executes workflows synchronously and shows history/recovery-related fields. It does not expose raw node outputs.

### 2.3 Findings Review

`ui/findings_review.py` provides List and Details views.

Service calls:

- `FindingsService.list_findings`
- `FindingsService.get_finding`
- `FindingsService.allowed_transitions`
- `FindingsService.review_history`
- `FindingsService.list_source_locations`
- `FindingsService.transition_status`

The page renders evidence, source coordinates, allowed transitions, comments, and history.

### 2.4 Assessment Reports

`ui/assessment_reports.py` provides List, Generate, and Report detail views.

Service calls:

- `AssessmentReportService.list_reports`
- `AssessmentReportService.list_scope_options`
- `AssessmentReportService.generate_report`
- `AssessmentReportService.get_report`
- `AssessmentReportService.get_report_sources`
- `AssessmentReportExportService.export_report`
- `AssessmentReportExportService.list_exports`
- `AssessmentReportExportService.get_export_download`

The page exposes scope, executive summary, findings overview, detailed findings, evidence register, limitations, versions, superseded reports, and export downloads.

### 2.5 Risk Register

`ui/risk_register.py` provides List, Create, Assess & treat, and Detail views.

Service calls include:

- `RiskAssessmentService.list_risks`
- `create_risk`
- `assess_risk`
- `create_treatment_plan`
- `create_treatment_action`
- `transition_treatment_action`
- `update_treatment_progress`
- `get_treatment_progress`
- `schedule_risk_review`
- `perform_risk_review`
- `assess_residual_risk`
- `get_residual_risk_history`
- `compare_initial_and_residual_risk`
- `list_notifications`
- `list_escalations`
- `create_escalation`
- `resolve_escalation`
- `get_risk_history`

The page shows initial/current/residual values, actions, owners, due dates, progress, overdue state, review schedule, notifications, escalations, and history.

### 2.6 UI component map

| UI component | Service layer | Database/domain |
|---|---|---|
| Login/bootstrap/password | `AuthenticationService`, `BootstrapService`, `UserManagementService` | `local_users`, `auth_sessions`, `project_memberships` |
| Project selector/dashboard | `DocumentService`, `GapAnalysisService`, `RiskService` | `projects`, `documents`, `gap_assessments`, `risks` |
| Automation Center | `AutomationCenterService` | `workflow_runs`, workflow history/recovery tables |
| Findings Review | `FindingsService` | `findings`, `evidence`, `evidence_source_locations`, `audit_logs` |
| Assessment Reports | `AssessmentReportService`, `AssessmentReportExportService` | `assessment_reports`, `assessment_report_exports`, snapshots |
| Risk Register | `RiskAssessmentService` | `risks`, `risk_treatment_actions`, `risk_reviews`, `risk_notifications`, `risk_escalations`, `audit_logs` |
| Evidence | `DocumentService`, `ControlMappingService` | `documents`, `control_evidence_links` |

## 3. Stage B — Browser test infrastructure

Available:

- Playwright Python package: `1.65.2`
- Chromium: `chromium-1255`
- Chromium headless shell: `chromium_headless_shell-1255`
- No Selenium/Puppeteer dependency required.

No existing Playwright config or browser test suite was present. A new isolated browser smoke test was added at:

- `tests/integration/browser/test_streamlit_browser_smoke.py`

The test:

1. Creates a temporary SQLite DB, upload dir, and export dir.
2. Bootstraps a synthetic admin and project.
3. Starts `streamlit run ui/app.py` on a free port with isolated env vars.
4. Logs in through the real browser.
5. Opens Automation Center, Findings Review, Assessment Reports, and Risk Register.
6. Asserts no page errors, traceback, or application error text.

Result: `1 passed` in `13.82s`.

This is a real Chromium smoke test, not an AppTest substitute. It does not yet exercise a full document upload through the browser.

## 4. Stage C — End-to-end user journeys

### 4.1 Document to Assessment

Existing deterministic E2E: `tests/integration/test_e2e_assessment_pipeline.py::test_full_e2e_pipeline`.

Verified:

- document ingestion and validation;
- extraction, preparation, chunking;
- provenance and source locations;
- Semantic Analysis with `ScriptedLLMClient`;
- findings and evidence persistence;
- evidence quote/offset matches source chunk;
- analyst cannot approve;
- authorized reviewer can move finding through review;
- audit history contains the approval actor;
- report snapshot contains the finding and evidence.

### 4.2 Assessment Report

Same E2E verifies:

- report generation;
- scope and executive summary;
- findings overview;
- detailed findings;
- evidence register;
- limitations;
- new version creation;
- old snapshot immutability;
- superseded version remains stored;
- report source linkage.

### 4.3 Risk Management

New deterministic E2E: `tests/integration/test_risk_e2e_journey.py`.

Verified:

- risk creation;
- initial assessment;
- treatment action creation with owner and due date;
- overdue calculation;
- action status transition;
- progress calculation;
- review scheduling;
- review performance;
- residual assessment;
- initial risk is not rewritten;
- internal overdue notification generation;
- escalation creation and resolution;
- risk history and audit log.

The test explicitly verifies that completing/transitioning a treatment action does not automatically rewrite residual risk; residual risk is a separate assessed value.

### 4.4 Export

Existing E2E exports all formats and verifies:

- selected report version is exported;
- snapshot fingerprint validation;
- file is created in allowed storage;
- download is authorized;
- SHA-256 matches;
- PDF starts with `%PDF`;
- DOCX/XLSX start with `PK`;
- PDF/DOCX/XLSX parse successfully;
- content matches the selected snapshot;
- Cyrillic text is present;
- long text and tables retain data;
- internal storage paths are not leaked.

The no-leak assertions were added to `test_full_e2e_pipeline` for `stored_path`, `/tmp/`, `export_dir`, and `DATABASE_URL`.

## 5. Stage D — RBAC / UI regression

New UI RBAC tests: `tests/integration/test_ui_rbac.py`.

Verified for a context scoped to project A while rendering project B:

- Findings Review shows an access error and no data;
- Assessment Reports shows an access error and no data;
- Risk Register shows an access error and no data.

Existing service-level RBAC tests remain green for:

- analyst cannot approve findings;
- auditor cannot create treatment actions;
- cross-project risk access is denied;
- project isolation for reports, findings, and risk monitoring.

Browser-level multi-role RBAC was not added; the browser smoke uses an administrator. This is a remaining gap.

## 6. Findings and gaps

1. Sidebar discoverability: Risk Register and Reports are labelled placeholders even though real pages exist under Automation Center tabs.
2. Browser coverage is smoke-level: real Chromium login/navigation is verified, but document upload and review actions are not driven through the browser.
3. Browser RBAC is not covered across multiple roles; UI/service RBAC is covered.
4. Live LLM E2E remains opt-in and was not run.
5. Visual/layout validation of PDF/DOCX/XLSX and Streamlit pages was not performed.
6. No production code was changed during this task.

## 7. Regression results

Full suite:

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m pytest -q
```

Result: `1430 passed, 7 skipped`, exit `0`.

Focused E2E/UI/browser gate:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/integration/test_e2e_assessment_pipeline.py tests/integration/test_risk_e2e_journey.py tests/integration/test_ui_rbac.py tests/integration/browser/test_streamlit_browser_smoke.py -q
```

Result: `10 passed, 1 skipped`, exit `0`.

Artifacts:

- `docs/reports/task_6_3_3/30_browser_smoke.txt`
- `docs/reports/task_6_3_3/31_e2e_ui_browser.txt`
- `docs/reports/task_6_3_3/32_risk_journey.txt`
- `docs/reports/task_6_3_3/33_full_after_6_3_4.txt`
- `docs/reports/task_6_3_3/34_gate5_e2e_ui.txt`

## 8. Files changed

- `tests/integration/browser/__init__.py`
- `tests/integration/browser/test_streamlit_browser_smoke.py`
- `tests/integration/test_ui_rbac.py`
- `tests/integration/test_risk_e2e_journey.py`
- `tests/integration/test_e2e_assessment_pipeline.py` (export path-leak assertions)

No production files were modified.