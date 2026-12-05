# Git Checkpoint Preparation Report

Date: 2026-12-04  
Final status: **STAGED — AWAITING USER REVIEW**

## Objective and safety

Prepared a checkpoint of project source, tests, UI, and necessary root
configuration for review. No commit or push was made. No branch switch, reset,
clean, checkout, or stash was performed. Dependencies were not installed or
updated, and the full test suite was not run.

No source, test, or existing user file was edited by this checkpoint
preparation. The index was changed by staging the explicitly listed files.
This report is new, remains unstaged, and is not included in the checkpoint.

## Initial repository state

Commands recorded before staging:

```text
git status --short --untracked-files=all
git branch --show-current
git rev-parse HEAD
git diff --stat
git diff --check
```

Results:

- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Staged paths: 0
- Tracked status entries: 42 (33 modified, 9 deleted)
- Untracked files: 1,663
- Initial tracked diff: 42 files, 7,419 insertions, 3,820 deletions
- `git diff --check`: exit 0

Initial untracked files by top-level directory:

| Directory | Count |
|---|---:|
| `_evidence_05_6a_final/` | 107 |
| `_evidence_06_2_7/` | 4 |
| `.kilo/` | 1 |
| Repository root | 10 |
| `data/` | 201 |
| `docs/` | 969 |
| `src/` | 102 |
| `tasks/` | 49 |
| `tests/` | 205 |
| `ui/` | 15 |
| **Total** | **1,663** |

Initial untracked files by extension:

| Extension | Count | Extension | Count |
|---|---:|---|---:|
| `.csv` | 1 | `.docx` | 1 |
| `.json` | 17 | `.jsonc` | 1 |
| `.log` | 138 | `.md` | 476 |
| `.patch` | 1 | `.pdf` | 203 |
| `.png` | 91 | `.py` | 533 |
| `.sha256` | 2 | `.txt` | 190 |
| `.xlsx` | 1 | `.zip` | 8 |

## Staging scope and review

Staged files were individually enumerated from Git status and filtered to
project paths, then passed as explicit file paths to `git add --`; no
`git add .` or `git add -A` was used.

- Root configuration: `.env.example`, `.ruff.toml`, and `pyproject.toml`.
  The environment template contains configuration defaults and commented
  placeholders, not credentials. The dependency floor supports the OpenAI
  Responses API adapter; the pytest marker supports opt-in live tests.
- `src/`: application implementation, including the Verification Architecture
  and Python 3.11 compatibility change. These are source modules, not generated
  artifacts.
- `tests/`: unit/integration tests and their maintained fixtures. Evidence
  verifier tests that require excluded `docs/reports` files were not staged.
- `ui/`: application UI modules, not screenshots or browser output.

The staged project files were reviewed by purpose and type. Complete staged
inventory, including change type:

### Root configuration

```text
M .env.example
M .ruff.toml
M pyproject.toml
```

### Application source (`src/`)

```text
M src/iso_assistant/ai/provider_base.py
A src/iso_assistant/analysis/__init__.py
A src/iso_assistant/analysis/analyzer_adapter.py
A src/iso_assistant/analysis/collector.py
A src/iso_assistant/analysis/context.py
A src/iso_assistant/analysis/contracts.py
A src/iso_assistant/analysis/engine.py
A src/iso_assistant/analysis/errors.py
A src/iso_assistant/analysis/findings.py
A src/iso_assistant/analysis/persistence.py
A src/iso_assistant/analysis/profile.py
A src/iso_assistant/asset/__init__.py
A src/iso_assistant/asset/contracts.py
A src/iso_assistant/automation/bootstrap.py
A src/iso_assistant/automation/contracts.py
A src/iso_assistant/automation/errors.py
A src/iso_assistant/automation/execution/__init__.py
A src/iso_assistant/automation/execution/errors.py
A src/iso_assistant/automation/execution/input_resolver.py
A src/iso_assistant/automation/execution/observer.py
A src/iso_assistant/automation/execution/sequential_executor.py
A src/iso_assistant/automation/execution/state.py
A src/iso_assistant/automation/registry/__init__.py
A src/iso_assistant/automation/registry/task_registry.py
A src/iso_assistant/automation/tasks/__init__.py
A src/iso_assistant/automation/tasks/iso27001/__init__.py
A src/iso_assistant/automation/tasks/iso27001/backup.py
A src/iso_assistant/automation/tasks/iso27001/document_analysis.py
A src/iso_assistant/automation/tasks/iso27001/document_chunk.py
A src/iso_assistant/automation/tasks/iso27001/document_extraction.py
A src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py
A src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py
A src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py
A src/iso_assistant/automation/workflow/__init__.py
A src/iso_assistant/automation/workflow/compiler.py
A src/iso_assistant/automation/workflow/errors.py
A src/iso_assistant/automation/workflow/models.py
A src/iso_assistant/automation/workflow/validation.py
A src/iso_assistant/automation/workflows/__init__.py
A src/iso_assistant/automation/workflows/iso27001.py
A src/iso_assistant/backup_cli.py
M src/iso_assistant/cli.py
M src/iso_assistant/config.py
M src/iso_assistant/constants.py
M src/iso_assistant/db/__init__.py
M src/iso_assistant/db/connection.py
A src/iso_assistant/db/migrations.py
M src/iso_assistant/db/models.py
M src/iso_assistant/db/repository.py
A src/iso_assistant/db/workflow_repository.py
M src/iso_assistant/domain_config.py
M src/iso_assistant/extractors/base.py
M src/iso_assistant/extractors/docx_extractor.py
M src/iso_assistant/extractors/pdf_extractor.py
M src/iso_assistant/extractors/xlsx_extractor.py
A src/iso_assistant/journey/__init__.py
A src/iso_assistant/journey/contracts.py
A src/iso_assistant/journey/errors.py
A src/iso_assistant/llm/__init__.py
A src/iso_assistant/llm/contracts.py
A src/iso_assistant/llm/exceptions.py
A src/iso_assistant/llm/fake.py
A src/iso_assistant/llm/ollama_adapter.py
A src/iso_assistant/llm/openai_adapter.py
A src/iso_assistant/reports/__init__.py
A src/iso_assistant/reports/contracts.py
A src/iso_assistant/reports/export_contracts.py
A src/iso_assistant/reports/export_renderers.py
A src/iso_assistant/risk/__init__.py
A src/iso_assistant/risk/contracts.py
A src/iso_assistant/risk/profiles.py
A src/iso_assistant/runtime/__init__.py
A src/iso_assistant/runtime/composition.py
M src/iso_assistant/security/authentication.py
M src/iso_assistant/services/__init__.py
A src/iso_assistant/services/assessment_report_export_service.py
A src/iso_assistant/services/assessment_report_service.py
A src/iso_assistant/services/asset_inventory_service.py
A src/iso_assistant/services/automation_center_service.py
A src/iso_assistant/services/automation_service.py
A src/iso_assistant/services/backup_operations_service.py
A src/iso_assistant/services/backup_restore_app_service.py
A src/iso_assistant/services/backup_set_service.py
A src/iso_assistant/services/compliance_assessment_service.py
A src/iso_assistant/services/data_integrity_app_service.py
A src/iso_assistant/services/data_integrity_service.py
A src/iso_assistant/services/data_lifecycle_service.py
A src/iso_assistant/services/database_backup_service.py
A src/iso_assistant/services/diagnostics_service.py
A src/iso_assistant/services/document_intelligence_service.py
M src/iso_assistant/services/document_service.py
A src/iso_assistant/services/document_taxonomy.py
A src/iso_assistant/services/document_workspace_service.py
A src/iso_assistant/services/findings_service.py
M src/iso_assistant/services/gap_analysis.py
A src/iso_assistant/services/journey_orchestrator_service.py
A src/iso_assistant/services/passage_evidence_service.py
A src/iso_assistant/services/project_service.py
A src/iso_assistant/services/readiness_service.py
A src/iso_assistant/services/restore_activation_service.py
A src/iso_assistant/services/restore_staging_service.py
A src/iso_assistant/services/risk_assessment_service.py
A src/iso_assistant/services/risk_governance_service.py
A src/iso_assistant/services/upgrade_service.py
A src/iso_assistant/services/workflow_history_service.py
A src/iso_assistant/services/workflow_persistence_observer.py
A src/iso_assistant/services/workflow_recovery_service.py
A src/iso_assistant/soa/implementation_service.py
M src/iso_assistant/soa/models.py
M src/iso_assistant/soa/service.py
A src/iso_assistant/utils/correlation.py
M src/iso_assistant/utils/logger.py
A src/iso_assistant/verification/__init__.py
A src/iso_assistant/verification/capabilities.py
A src/iso_assistant/verification/catalog.py
A src/iso_assistant/verification/classifier.py
A src/iso_assistant/verification/commands.py
A src/iso_assistant/verification/evaluator.py
A src/iso_assistant/verification/regression.py
A src/iso_assistant/verification/result.py
A src/iso_assistant/verification/status.py
```

### Tests and maintained fixtures (`tests/`)

```text
M tests/conftest.py
A tests/fixtures/llm_evaluation/README.md
A tests/fixtures/llm_evaluation/__init__.py
A tests/fixtures/llm_evaluation/iso_access_control_sample.json
A tests/fixtures/llm_evaluation/iso_incident_management_sample.json
A tests/fixtures/llm_evaluation/iso_policy_sample.json
A tests/fixtures/llm_evaluation/metrics.py
A tests/integration/analysis/test_semantic_workflow.py
A tests/integration/automation/__init__.py
A tests/integration/automation/sample_iso_doc.txt
A tests/integration/automation/tasks/__init__.py
A tests/integration/automation/tasks/test_document_analysis_workflow.py
A tests/integration/automation/tasks/test_document_extraction_workflow.py
A tests/integration/automation/tasks/test_document_text_chunking_workflow.py
A tests/integration/automation/tasks/test_document_text_preparation_workflow.py
A tests/integration/automation/test_iso_document_processing_workflow.py
A tests/integration/automation/test_iso_workflow.py
A tests/integration/browser/__init__.py
A tests/integration/browser/test_backup_restore_browser_journeys.py
A tests/integration/browser/test_streamlit_browser_smoke.py
A tests/integration/browser/test_task_6_3_5_browser_journeys.py
A tests/integration/compliance_workspace/_journey_fixtures.py
A tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py
A tests/integration/compliance_workspace/test_full_journey.py
A tests/integration/compliance_workspace/test_journey_human_gates.py
A tests/integration/compliance_workspace/test_journey_project_isolation.py
A tests/integration/compliance_workspace/test_journey_recovery.py
A tests/integration/compliance_workspace/test_journey_transaction_integrity.py
A tests/integration/llm/__init__.py
A tests/integration/llm/test_llm_evaluation_regression.py
A tests/integration/llm/test_openai_adapter_integration.py
A tests/integration/llm_live/__init__.py
A tests/integration/llm_live/conftest.py
A tests/integration/llm_live/test_openai_live_integration.py
A tests/integration/services/test_assessment_report_export_service.py
A tests/integration/services/test_assessment_report_service.py
A tests/integration/services/test_asset_inventory_service.py
A tests/integration/services/test_asset_remediation_service.py
A tests/integration/services/test_asset_transaction_integrity.py
A tests/integration/services/test_compliance_assessment_report_integration.py
A tests/integration/services/test_document_intelligence_service.py
A tests/integration/services/test_document_workspace_service.py
A tests/integration/services/test_findings_persistence.py
A tests/integration/services/test_journey_orchestrator_hardening.py
A tests/integration/services/test_journey_orchestrator_service.py
A tests/integration/services/test_journey_stage_integrity.py
A tests/integration/services/test_passage_evidence_service.py
A tests/integration/services/test_project_integrity.py
A tests/integration/services/test_risk_assessment_service.py
A tests/integration/services/test_risk_governance_service.py
A tests/integration/services/test_risk_monitoring_service.py
A tests/integration/services/test_risk_review_workflow_service.py
A tests/integration/services/test_risk_treatment_effectiveness_service.py
A tests/integration/services/test_snapshot_provenance_integration.py
A tests/integration/services/test_source_locations.py
A tests/integration/services/test_stage2_document_traceability.py
A tests/integration/test_assessment_reports_ui.py
A tests/integration/test_backup_cli.py
A tests/integration/test_backup_operations_service.py
A tests/integration/test_backup_restore_ui.py
A tests/integration/test_backup_restore_workspace.py
A tests/integration/test_backup_set_service.py
A tests/integration/test_compliance_assessment_e2e.py
A tests/integration/test_control_implementation_chain.py
A tests/integration/test_criterion_provenance_e2e.py
A tests/integration/test_data_integrity_ui.py
A tests/integration/test_data_integrity_workspace.py
A tests/integration/test_deployment_upgrade.py
A tests/integration/test_e2e_assessment_pipeline.py
A tests/integration/test_findings_review_ui.py
A tests/integration/test_operational_acceptance.py
A tests/integration/test_restore_activation_service.py
A tests/integration/test_restore_staging_service.py
A tests/integration/test_risk_e2e_journey.py
A tests/integration/test_risk_register_ui.py
A tests/integration/test_soa_assessment_integration.py
A tests/integration/test_task_05_6a_streamlit_shell.py
A tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
A tests/integration/test_task_05_6b_evidence_ui.py
A tests/integration/test_task_6_3_8_operator_journey.py
A tests/integration/test_ui_rbac.py
A tests/integration/ui/test_compliance_workspace.py
A tests/integration/ui/test_create_project_ui.py
A tests/integration/ui/test_navigation_ui.py
A tests/integration/ui/test_project_switch_isolation_apptest.py
A tests/unit/analysis/test_analyzer_adapter.py
A tests/unit/analysis/test_contracts.py
A tests/unit/analysis/test_engine.py
A tests/unit/analysis/test_persistence.py
A tests/unit/analysis/test_profile.py
A tests/unit/automation/__init__.py
A tests/unit/automation/bootstrap/test_bootstrap.py
A tests/unit/automation/execution/test_input_resolver.py
A tests/unit/automation/execution/test_observer_contracts.py
A tests/unit/automation/execution/test_observer_integration.py
A tests/unit/automation/execution/test_sequential_executor.py
A tests/unit/automation/execution/test_state.py
A tests/unit/automation/tasks/__init__.py
A tests/unit/automation/tasks/test_document_analysis_handler.py
A tests/unit/automation/tasks/test_document_extraction_handler.py
A tests/unit/automation/tasks/test_document_text_chunking_handler.py
A tests/unit/automation/tasks/test_document_text_preparation_handler.py
A tests/unit/automation/tasks/test_llm_document_analyzer.py
A tests/unit/automation/test_task_registry.py
A tests/unit/automation/workflow/test_compiler.py
A tests/unit/automation/workflow/test_dag_validation.py
A tests/unit/automation/workflow/test_input_mapping.py
A tests/unit/automation/workflow/test_workflow_errors.py
A tests/unit/automation/workflow/test_workflow_models.py
A tests/unit/journey/test_journey_contracts.py
A tests/unit/journey/test_journey_transitions.py
A tests/unit/llm/__init__.py
A tests/unit/llm/test_contracts.py
A tests/unit/llm/test_evaluation_dataset.py
A tests/unit/llm/test_exceptions.py
A tests/unit/llm/test_fake.py
A tests/unit/llm/test_ollama_adapter.py
A tests/unit/llm/test_openai_adapter.py
A tests/unit/reports/test_export_renderers.py
A tests/unit/reports/test_report_snapshot_7_4_2.py
A tests/unit/reports/test_report_snapshot_7_5_1.py
A tests/unit/reports/test_report_snapshot_7_5_3.py
A tests/unit/reports/test_report_snapshot_7_6_1.py
A tests/unit/reports/test_report_snapshot_builder.py
A tests/unit/reports/test_snapshot_provenance.py
A tests/unit/risk/test_risk_profiles.py
A tests/unit/runtime/__init__.py
A tests/unit/runtime/test_composition.py
A tests/unit/runtime/test_default_analyzer.py
A tests/unit/services/test_compliance_assessment_service.py
A tests/unit/services/test_criterion_provenance.py
A tests/unit/services/test_findings_service.py
A tests/unit/services/test_project_service.py
A tests/unit/test_ai_provider_selection.py
A tests/unit/test_ai_schema_migration.py
A tests/unit/test_authentication.py
A tests/unit/test_automation_center_service.py
A tests/unit/test_automation_service.py
A tests/unit/test_backup_cli.py
A tests/unit/test_backup_operations_service.py
A tests/unit/test_backup_restore_app_service.py
A tests/unit/test_backup_set_service.py
A tests/unit/test_bootstrap.py
A tests/unit/test_cli_startup.py
A tests/unit/test_config.py
A tests/unit/test_config_safety.py
A tests/unit/test_control_implementation_migration.py
A tests/unit/test_control_implementation_service.py
A tests/unit/test_control_mapping.py
A tests/unit/test_control_monitoring_service.py
A tests/unit/test_correlation.py
A tests/unit/test_data_integrity_app_service.py
A tests/unit/test_data_integrity_service.py
A tests/unit/test_data_lifecycle_service.py
A tests/unit/test_database_backup_service.py
A tests/unit/test_diagnostics_cli.py
A tests/unit/test_diagnostics_runtime_smoke.py
A tests/unit/test_diagnostics_service.py
A tests/unit/test_document_intelligence_service.py
A tests/unit/test_domain_config.py
A tests/unit/test_e2e08_cleanup_helpers.py
A tests/unit/test_e2e08_runtime_context.py
A tests/unit/test_e2e08_smoke.py
A tests/unit/test_e2e_harness_integrity.py
A tests/unit/test_export_download_path.py
A tests/unit/test_gap_analysis_service.py
A tests/unit/test_helpers.py
A tests/unit/test_identity_models.py
A tests/unit/test_logging.py
M tests/unit/test_document_pipeline.py
A tests/unit/test_migrations.py
A tests/unit/test_ollama_provider.py
A tests/unit/test_passage_evidence_service.py
A tests/unit/test_provenance_extraction.py
A tests/unit/test_readiness_service.py
A tests/unit/test_restore_activation_service.py
A tests/unit/test_restore_staging_service.py
M tests/unit/test_migration_and_safety.py
M tests/unit/test_risk_service.py
A tests/unit/test_risk_treatment_migration.py
M tests/unit/test_security.py
A tests/unit/test_security_regression.py
A tests/unit/test_soa_lifecycle.py
A tests/unit/test_task_05_4_ai_integrity.py
A tests/unit/test_task_05_5_db_integrity.py
A tests/unit/test_task_05_6b_e2e_34_session_revocation.py
A tests/unit/test_upgrade_service.py
A tests/unit/test_user_context_factory.py
A tests/unit/test_user_management.py
A tests/unit/test_user_management_cli.py
A tests/unit/test_workflow_correlation.py
A tests/unit/test_workflow_history_and_concurrency.py
A tests/unit/test_workflow_persistence.py
A tests/unit/test_workflow_recovery_service.py
A tests/unit/ui/test_compliance_workspace_helpers.py
A tests/unit/ui/test_context.py
A tests/unit/ui/test_context_isolation.py
A tests/unit/ui/test_navigation_targets.py
A tests/unit/ui/test_runtime.py
A tests/unit/verification/test_capabilities.py
A tests/unit/verification/test_catalog.py
A tests/unit/verification/test_classifier.py
A tests/unit/verification/test_evaluator.py
A tests/unit/verification/test_regression.py
A tests/unit/verification/test_result.py
```

### UI (`ui/`)

```text
M ui/app.py
A ui/assessment_reports.py
A ui/asset_inventory.py
M ui/auth.py
A ui/automation_center.py
A ui/backup_restore.py
A ui/compliance_workspace.py
A ui/compliance_workspace_helpers.py
A ui/context.py
A ui/control_monitoring.py
A ui/control_monitoring_contracts.py
A ui/data_integrity.py
A ui/document_workspace.py
M ui/evidence.py
A ui/findings_review.py
A ui/navigation.py
M ui/pages/4_📋_Statement_of_Applicability.py
A ui/risk_register.py
A ui/runtime.py
```

## Exclusions and unresolved items

Not staged:

- All `docs/` content (969 untracked files), including `docs/reports/`, evidence,
  logs, manifests, appendices, and task closure reports. The README changes and
  nine tracked documentation deletions remain unstaged; the README links into
  this broad documentation reorganization, which needs separate review.
- `data/` (201 files), including exports, user data, and generated artifacts.
- `_evidence_05_6a_final/` and `_evidence_06_2_7/` (111 files).
- `tasks/` (49 task/task-prompt files), `.kilo/` configuration, and the
  untracked root files listed below. Their purpose or provenance is not needed
  for the application checkpoint.
- `src/iso_assistant/automation/src.zip`, an archive rather than source.
- The five `tests/unit/verification/test_t7_verifier_*.py` tests. They invoke
  verifier scripts under `docs/reports/`, which are explicitly excluded.
- Logs, screenshots, PDFs, databases, uploads, caches, virtual environments,
  secrets, and temporary files.

Untracked root files excluded:

```text
README.zip
TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
TASK_6.6.1_SOURCE_DELIVERY.md
TASK_6.6.3_SOURCE_PRODUCTION.md
TASK_7_8_4_CLOSURE_R2_ACCEPTANCE_PACKAGE.zip
TASK_7_8_4_CLOSURE_R2_REMEDIATION_PACKAGE.zip
TASK_7_8_4_R2_GATE_RESULT_FIX.patch
TASK_7_8_4_R2_GATE_RESULT_FIX_PACKAGE.zip
isolation_test.py
src.zip
```

The untracked project files excluded under `docs/`, `data/`, and `tasks/` were
not deleted or modified. Their individual provenance remains unresolved and
they remain available for separate review.

## Staged verification

Commands and results after staging:

```text
git diff --cached --name-status
348 entries: 316 added files and 32 modified files

git diff --cached --stat
348 files changed, 116573 insertions(+), 471 deletions(-)

git diff --cached --check
exit 2
```

`git diff --cached --check` found whitespace issues in these staged files; no
content was edited to hide or silently repair them:

```text
src/iso_assistant/automation/contracts.py:171: new blank line at EOF
src/iso_assistant/automation/registry/task_registry.py:110: new blank line at EOF
tests/integration/services/test_assessment_report_export_service.py:327: new blank line at EOF
tests/integration/test_e2e_assessment_pipeline.py:664: new blank line at EOF
tests/integration/test_task_05_6b_evidence_ui.py:735: new blank line at EOF
tests/unit/analysis/test_engine.py:234: trailing whitespace
tests/unit/automation/execution/test_observer_contracts.py:108: new blank line at EOF
tests/unit/automation/test_task_registry.py:262: new blank line at EOF
tests/unit/test_gap_analysis_service.py:261: trailing whitespace
tests/unit/test_security_regression.py:61: trailing whitespace
```

The command `git diff --check` on the remaining unstaged tracked changes exited
0. An excluded-path scan found no staged paths under `docs/reports/`, `data/`,
evidence directories, or archive/log/image/PDF extensions.

## Final Git state

- Branch remains `feature/document-ingestion`.
- HEAD remains `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.
- Staged: 348 files (121 under `src/`, 205 under `tests/`, 19 under `ui/`, and
  3 root configuration files).
- Unstaged tracked changes: `README.md` plus the nine deleted legacy docs.
- Other unstaged untracked files: 1,347 before this report was created.
- No source/test contents were modified by this preparation; no existing
  working-tree changes were discarded or overwritten.
- No commit or push.

The staged set is **STAGED — AWAITING USER REVIEW**. Review the inventory and
the reported whitespace findings before authorizing any commit.
