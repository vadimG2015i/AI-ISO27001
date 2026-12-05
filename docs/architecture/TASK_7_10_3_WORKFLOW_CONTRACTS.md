# TASK 7.10.3 — End-to-End Workflow Contract Suite

## Objective

Make the twelve principal workflows individually traceable to a real page module and a callable backend service boundary.

## Workflow matrix

| ID | Workflow | Page | Service boundary |
|---|---|---|---|
| W01 | Login and trusted session | `ui.auth` | `AuthenticationService.validate_session` |
| W02 | Project create/select | Dashboard | `ProjectService.create_project` |
| W03 | Document ingestion and evidence | Document Workspace | `DocumentPipelineService.run` |
| W04 | Control monitoring | Control Monitoring | `ControlImplementationService.monitor` |
| W05 | Gap analysis | Gap Analysis | `GapAnalysisService.get_compliance_metrics` |
| W06 | Risk register and treatment | Risk Register | `RiskAssessmentService.list_risks` |
| W07 | Assessment report generation | Reports | `AssessmentReportService.generate_report` |
| W08 | ISMS objectives and measurements | ISMS Governance | `governance_services.objectives.list_objectives` |
| W09 | Governance operations and reviews | ISMS Governance | `governance_services.internal_audits.list_programs` |
| W10 | Automation execution | Automation Center | `AutomationCenterService.execute_workflow` |
| W11 | Backup and restore | Backup & Restore | `DatabaseSnapshotService.create` |
| W12 | Data integrity verification | Data Integrity | `DataIntegrityService.inventory` |

## Verification levels

1. Backend boundary: import module, resolve dotted symbol, assert callable.
2. Page registry: assert page label maps to a module and renderer; module source exists.
3. Streamlit renderer resolution: resolve actual renderer when Streamlit is installed.
4. Dispatch wrapper: exercise the shared `execute_page` success and controlled failure behavior.

Levels 1, 2 and 4 are runnable without a Streamlit runtime. Level 3 is skipped when Streamlit is unavailable. These tests are a contract inventory and dispatch-boundary suite, not browser-level end-to-end acceptance. The report must preserve that distinction.
