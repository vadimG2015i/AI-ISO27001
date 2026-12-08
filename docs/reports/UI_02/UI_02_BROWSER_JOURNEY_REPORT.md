# UI-02 Browser Journey Report

## 1. Metadata

| Field | Value |
|---|---|
| Task | UI-02 — Browser (Playwright) acceptance journeys |
| Date | 2026-12-06 |
| Repository | `C:\projects\backup\0312\AI-ISO27001` |
| Git HEAD | `aafa881` (unchanged during task) |
| Application under test | Streamlit UI (`ui/app.py`) |
| App URL | `http://127.0.0.1:8601` |
| App process | `.venv\Scripts\python.exe -m streamlit run ui/app.py --server.port 8601 --server.headless true` |
| Python (venv) | 3.13.14 |
| Automation | Playwright (Chromium, headless, 1440×1000) |
| Harness | `%TEMP%\kilo\ui02_journeys.py` |
| Evidence root | `docs/reports/UI_02/evidence/` |

## 2. Scope & Method

Ten end-to-end browser journeys (J1–J10) were executed against the running Streamlit
application using Playwright. Each journey drives the real UI (navigation, forms, tabs,
radios, expanders, file upload) and captures a full-page screenshot plus a machine-readable
status in `evidence/ui02_results.json`.

Journeys are isolated by creating per-run, uniquely named projects
(`Project Alpha <HHMMSS>` / `Project Beta <HHMMSS>`) so repeated runs never collide with
state left by earlier iterations.

## 3. Environment & Isolation

- The application was already running on port 8601 (PID 15180) and was used as-is; it was
  **not** restarted or reconfigured.
- The app's default DB URI is `sqlite:///<BASE_DIR>/data/app.db` (`config.py:47`), but the
  running process uses an environment-configured DB. This was verified non-destructive:
  - `data/app.db` mtime = 2026-11-25, SHA-256 `7F52AAA1…` — **unchanged**.
  - `data/app.db-wal` / `-shm` mtime = 2026-12-05 — **not written today**.
  - No `*.db` file was modified during the task.
- `README.md` SHA-256 `43E85456…` — **unchanged**.
- No production source code was modified to make journeys pass; only the test harness and
  evidence files were written.

## 4. Journey Results

| ID | Journey | Status | Evidence |
|---|---|---|---|
| J1 | Create + select project | PASS | `J1/01_project_created.png` |
| J2 | Project isolation (empty evidence in second project) | PASS | `J2/01_isolation.png` |
| J3 | Evidence document upload | PASS | `J3/01_uploaded.png`, `J3/policy.docx` |
| J4 | Automation analyze (fail-closed) | PASS WITH LIMITATIONS | `J4/01_failed_closed.png` |
| J5 | Findings review view | PARTIAL | `J5/01_findings_view.png` |
| J6 | Risk create + assess | PASS | `J6/01_risk_assessed.png` |
| J7 | Asset inventory create | PASS | `J7/01_asset.png` |
| J8 | Statement of Applicability draft | PASS | `J8/01_soa_draft.png` |
| J9 | ISMS objective create | PASS | `J9/01_objective.png` |
| J10 | Reports | PARTIAL | `J10/01_reports_state.png` |

Totals: **7 PASS**, **1 PASS WITH LIMITATIONS**, **2 PARTIAL**, **0 FAIL**.
Console errors: **0**. Uncaught page errors: **0**.

## 5. Per-Journey Detail

### J1 — Create + select project (PASS)
Sign in as `admin`, open **Create project**, submit name/org/scope, then open the
**Active project** combobox and confirm the new option
`Project Alpha <run> (Synthetic Org)` exists. Verified via option presence.

### J2 — Project isolation (PASS)
Create a second project (`Project Beta <run>`), select it, open **Evidence**, and assert the
empty-state text is shown (no leakage from the first project). Switch back to the first
project.

### J3 — Evidence upload (PASS)
Upload a generated `policy.docx` through the file input, wait for the upload response, and
confirm the **Document details** view renders.

### J4 — Automation analyze (PASS WITH LIMITATIONS)
Open the document in **Automation Center**, supply `filename` + `content_b64`, and run the
workflow. The analyze node **fails closed**: the mock analyzer is rejected for real semantic
analysis, so no findings are produced. This is expected behavior with the mock backend, not
a UI defect.

### J5 — Findings review (PARTIAL)
The **Findings Review** view renders correctly, but no findings exist because real semantic
analysis is unavailable under the mock backend.

### J6 — Risk create + assess (PASS)
On **Risk Register**, select the **Create** radio, fill Title/Category/Description, create the
risk, then select **Assess & treat**, set Likelihood/Impact, and confirm `Status: ASSESSED`.

### J7 — Asset inventory (PASS)
On **Asset Inventory**, expand **Create new asset**, fill code/name, create, and confirm the
asset code appears.

### J8 — SoA draft (PASS)
On **Statement of Applicability**, create a draft SoA and confirm it renders.

### J9 — ISMS objective (PASS)
On **ISMS Governance**, open the **Create objective** tab, fill code/title, create a draft
objective, and confirm the code appears.

### J10 — Reports (PARTIAL)
The **Reports** page renders, but report generation is blocked because no semantic analyses
are available under the mock backend. Recorded as PARTIAL (not a failure).

## 6. Harness Fixes (interaction patterns)

The initial harness failed on four journeys because it targeted native inputs that Streamlit
hides or nests. Corrections applied (test-harness only):

- **Project select** — click the **Active project** combobox, then click the matching
  `role=option` (the native select is not directly usable).
- **Risk Register** — the create/assess forms are gated behind a **Risk view** radio; click
  the radio *label* (`radiogroup` → text `Create` / `Assess & treat`), not the hidden input.
- **Asset Inventory** — the create form lives inside a collapsed **Create new asset**
  expander; expand it first.
- **ISMS Governance** — the create form is in the **Create objective** tab; activate the tab
  first.
- **Reports** — treat absence of analyses as PARTIAL rather than hard-waiting for a
  `Generate report` button.

## 7. Limitations & Deferred Items

- **J4 / J5 / J10** are limited by the **mock analysis backend**: no real LLM/semantic
  analysis runs, so findings and report generation cannot be exercised end-to-end. These are
  environment/backend limitations, not UI regressions.
- Journeys were run against the pre-existing running instance; a fully clean-DB run was not
  performed to avoid disturbing the live session. Per-run unique project names keep results
  deterministic regardless of residual state.

## 8. Integrity Verification

| Item | Expected | Actual | Result |
|---|---|---|---|
| Git HEAD | `aafa881` | `aafa881` | unchanged |
| `data/app.db` SHA-256 | `7F52AAA1…` | `7F52AAA1…` | unchanged |
| `README.md` SHA-256 | `43E85456…` | `43E85456…` | unchanged |
| Working tree | no staged changes | 0 staged | clean (untracked evidence only) |

## 9. Evidence Index

```
docs/reports/UI_02/evidence/
├── ui02_results.json          # machine-readable status for J1–J10
├── J1/01_project_created.png
├── J2/01_isolation.png
├── J3/01_uploaded.png
├── J3/policy.docx             # uploaded fixture
├── J4/01_failed_closed.png
├── J5/01_findings_view.png
├── J6/01_risk_assessed.png
├── J7/01_asset.png
├── J8/01_soa_draft.png
├── J9/01_objective.png
└── J10/01_reports_state.png
```

## 10. Conclusion

All ten browser journeys executed against the live Streamlit UI with **zero console or page
errors**. Seven journeys pass outright, one passes with a documented mock-backend limitation,
and two are partial solely because real semantic analysis is unavailable under the mock
backend. No production source, `data/app.db`, or `README.md` was modified, and the working
tree remains clean apart from the new untracked UI-02 evidence.