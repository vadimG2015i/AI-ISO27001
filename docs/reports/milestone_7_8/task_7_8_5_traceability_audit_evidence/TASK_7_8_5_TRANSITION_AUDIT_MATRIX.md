# TASK 7.8.5 — Transition-to-Audit Inventory

**Source basis:** supplied `docs(3).zip` snapshot, re-verified against the current working tree (`feature/document-ingestion`, HEAD `66c94f8`).
**Method:** Python AST inventory of direct `AuditLogger.log_action(...)` call sites.
**Important:** this is a source inventory, not proof that every call path has passed runtime tests.

## Summary

- Direct `AuditLogger.log_action(...)` call sites: **99** (re-verified; the initial patch reported 89 and omitted `risk_service.py` and `gap_analysis.py`).
- Source modules containing call sites: **20** (re-verified; the initial patch reported 18).
- Test files containing `AuditLog`, `AuditLogger` or `audit_logs`: **36** (static presence only).
- Audit events are persisted by `AuditLogger` in the caller-owned SQLAlchemy transaction; the logger itself does not commit.
- Workflow lifecycle persistence has a separate observer contract: workflow run/node rows are persisted through per-callback transactions; workflow start and terminal completion/failure create AuditLog rows. Node lifecycle details are stored in `WorkflowNodeRun`, not as separate AuditLog rows.

## Coverage interpretation

- **Source callsite found** means an AST call to `AuditLogger.log_action` was found.
- **Dynamic action/entity** means the call receives a variable or conditional expression; its runtime value cannot be established from this static inventory alone.
- Candidate test paths below are naming-based pointers only. They are not claims that the tests assert every listed event.
- Transaction atomicity must be verified per service operation; a callsite's presence does not prove the business mutation and audit insert share the same commit/rollback boundary.

## Call-site matrix

| # | Source call site | Audit action expression | Entity type expression | Actor expression | State snapshot arguments | Candidate test files (static match) |
|---:|---|---|---|---|---|---|
| 1 | `src/iso_assistant/services/assessment_report_export_service.py:194` | `AuditAction.ASSESSMENT_REPORT_EXPORTED` | `"AssessmentReportExport"` | `trusted.user_id` | new_state | `tests/integration/services/test_assessment_report_export_service.py` |
| 2 | `src/iso_assistant/services/assessment_report_export_service.py:315` | `AuditAction.ASSESSMENT_REPORT_EXPORT_DOWNLOADED` | `"AssessmentReportExport"` | `trusted.user_id` | new_state | `tests/integration/services/test_assessment_report_export_service.py` |
| 3 | `src/iso_assistant/services/assessment_report_export_service.py:388` | `AuditAction.ASSESSMENT_REPORT_EXPORT_FAILED` | `"AssessmentReport"` | `user_id` | new_state | `tests/integration/services/test_assessment_report_export_service.py` |
| 4 | `src/iso_assistant/services/assessment_report_service.py:928` | `AuditAction.ASSESSMENT_REPORT_GENERATED` | `"AssessmentReport"` | `trusted.user_id` | new_state | `tests/integration/services/test_assessment_report_export_service.py`, `tests/integration/services/test_assessment_re… |
| 5 | `src/iso_assistant/services/asset_inventory_service.py:248` | `AuditAction.ASSET_CREATED` | `"InformationAsset"` | `trusted.user_id` | new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 6 | `src/iso_assistant/services/asset_inventory_service.py:351` | `AuditAction.ASSET_UPDATED` | `"InformationAsset"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 7 | `src/iso_assistant/services/asset_inventory_service.py:403` | `AuditAction.ASSET_STATUS_CHANGED` | `"InformationAsset"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 8 | `src/iso_assistant/services/asset_inventory_service.py:443` | `AuditAction.ASSET_ARCHIVED` | `"InformationAsset"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 9 | `src/iso_assistant/services/asset_inventory_service.py:767` | `AuditAction.ASSET_RELATIONSHIP_ADDED` | `"AssetRelationship"` | `trusted.user_id` | new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 10 | `src/iso_assistant/services/asset_inventory_service.py:821` | `AuditAction.ASSET_RELATIONSHIP_REMOVED` | `"AssetRelationship"` | `trusted.user_id` | previous_state | `tests/integration/services/test_asset_inventory_service.py` |
| 11 | `src/iso_assistant/services/asset_inventory_service.py:930` | `AuditAction.ASSET_RISK_LINKED` | `"AssetRiskLink"` | `trusted.user_id` | new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 12 | `src/iso_assistant/services/asset_inventory_service.py:1012` | `AuditAction.ASSET_RISK_UNLINKED` | `"AssetRiskLink"` | `trusted.user_id` | previous_state | `tests/integration/services/test_asset_inventory_service.py` |
| 13 | `src/iso_assistant/services/asset_inventory_service.py:1089` | `AuditAction.ASSET_CONTROL_LINKED` | `"AssetControlLink"` | `trusted.user_id` | new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 14 | `src/iso_assistant/services/asset_inventory_service.py:1132` | `AuditAction.ASSET_CONTROL_UNLINKED` | `"AssetControlLink"` | `trusted.user_id` | previous_state | `tests/integration/services/test_asset_inventory_service.py` |
| 15 | `src/iso_assistant/services/asset_inventory_service.py:1193` | `AuditAction.ASSET_EVIDENCE_LINKED` | `"AssetEvidenceLink"` | `trusted.user_id` | new_state | `tests/integration/services/test_asset_inventory_service.py` |
| 16 | `src/iso_assistant/services/asset_inventory_service.py:1238` | `AuditAction.ASSET_EVIDENCE_UNLINKED` | `"AssetEvidenceLink"` | `trusted.user_id` | previous_state | `tests/integration/services/test_asset_inventory_service.py` |
| 17 | `src/iso_assistant/services/compliance_assessment_service.py:990` | `AuditAction.ASSESSMENT_AI_GENERATED` | `"AssessmentCriterionSet"` | `trusted.user_id` | new_state | `tests/integration/services/test_compliance_assessment_report_integration.py`, `tests/integration/test_compliance_ass… |
| 18 | `src/iso_assistant/services/compliance_assessment_service.py:1064` | `AuditAction.ASSESSMENT_HUMAN_REVISED` | `"AssessmentCriterionSet"` | `trusted.user_id` | new_state | `tests/integration/services/test_compliance_assessment_report_integration.py`, `tests/integration/test_compliance_ass… |
| 19 | `src/iso_assistant/services/compliance_assessment_service.py:1131` | `AuditAction.ASSESSMENT_HUMAN_REVISED` | `"AssessmentCriterionEvidenceLink"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_compliance_assessment_report_integration.py`, `tests/integration/test_compliance_ass… |
| 20 | `src/iso_assistant/services/compliance_assessment_service.py:1382` | `AuditAction.ASSESSMENT_AI_GENERATED` | `"AssessmentSnapshot"` | `trusted.user_id` | new_state | `tests/integration/services/test_compliance_assessment_report_integration.py`, `tests/integration/test_compliance_ass… |
| 21 | `src/iso_assistant/services/compliance_assessment_service.py:1663` | `AuditAction.ASSESSMENT_HUMAN_APPROVED` | `"AssessmentSnapshot"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_compliance_assessment_report_integration.py`, `tests/integration/test_compliance_ass… |
| 22 | `src/iso_assistant/services/compliance_assessment_service.py:1799` | `AuditAction.ASSESSMENT_HUMAN_REJECTED` | `"AssessmentSnapshot"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_compliance_assessment_report_integration.py`, `tests/integration/test_compliance_ass… |
| 23 | `src/iso_assistant/services/control_mapping.py:151` | `AuditAction.CONTROL_MAPPED` | `"ControlEvidenceLink"` | `user_context.user_id` | new_state | `tests/unit/test_control_mapping.py` |
| 24 | `src/iso_assistant/services/control_mapping.py:352` | `AuditAction.CONTROL_MAPPED` | `"ControlEvidenceLink"` | `user_context.user_id` | previous_state, new_state | `tests/unit/test_control_mapping.py` |
| 25 | `src/iso_assistant/services/data_lifecycle_service.py:457` | `AuditAction.DATA_LIFECYCLE_DELETION` | `"AssessmentReportExport"` | `context.user_id` | previous_state | `tests/unit/test_data_lifecycle_service.py` |
| 26 | `src/iso_assistant/services/data_lifecycle_service.py:611` | `AuditAction.DATA_FILE_QUARANTINED` | `"File"` | `context.user_id` | new_state | `tests/unit/test_data_lifecycle_service.py` |
| 27 | `src/iso_assistant/services/document_intelligence_service.py:688` | `AuditAction.DOCUMENT_CLASSIFIED` | `"Document"` | `trusted.user_id` | new_state | `tests/integration/services/test_document_intelligence_service.py`, `tests/unit/test_document_intelligence_service.py` |
| 28 | `src/iso_assistant/services/document_intelligence_service.py:703` | `AuditAction.DOCUMENT_INDEXED` | `"Document"` | `trusted.user_id` | new_state | `tests/integration/services/test_document_intelligence_service.py`, `tests/unit/test_document_intelligence_service.py` |
| 29 | `src/iso_assistant/services/document_intelligence_service.py:775` | `AuditAction.DOCUMENT_CLASSIFICATION_CORRECTED` | `"Document"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_document_intelligence_service.py`, `tests/unit/test_document_intelligence_service.py` |
| 30 | `src/iso_assistant/services/document_service.py:248` | `AuditAction.DOCUMENT_UPLOAD` | `"Document"` | `user_context.user_id` | new_state | `tests/integration/automation/tasks/test_document_analysis_workflow.py`, `tests/integration/automation/tasks/test_doc… |
| 31 | `src/iso_assistant/services/document_service.py:403` | `AuditAction.DOCUMENT_DELETE` | `"Document"` | `user_context.user_id` | previous_state | `tests/integration/automation/tasks/test_document_analysis_workflow.py`, `tests/integration/automation/tasks/test_doc… |
| 32 | `src/iso_assistant/services/findings_service.py:164` | `AuditAction.ASSESSMENT_AI_GENERATED` | `"SemanticAnalysisRun"` | `trusted.user_id` | none | `tests/integration/services/test_findings_persistence.py`, `tests/integration/test_findings_review_ui.py`, `tests/uni… |
| 33 | `src/iso_assistant/services/findings_service.py:520` | `action` | `"Finding"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_findings_persistence.py`, `tests/integration/test_findings_review_ui.py`, `tests/uni… |
| 34 | `src/iso_assistant/services/journey_orchestrator_service.py:307` | `AuditAction.JOURNEY_CREATED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 35 | `src/iso_assistant/services/journey_orchestrator_service.py:395` | `AuditAction.JOURNEY_PAUSED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 36 | `src/iso_assistant/services/journey_orchestrator_service.py:423` | `AuditAction.JOURNEY_RESUMED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 37 | `src/iso_assistant/services/journey_orchestrator_service.py:451` | `AuditAction.JOURNEY_CANCELLED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 38 | `src/iso_assistant/services/journey_orchestrator_service.py:499` | `AuditAction.JOURNEY_STAGE_STARTED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 39 | `src/iso_assistant/services/journey_orchestrator_service.py:587` | `AuditAction.JOURNEY_STAGE_COMPLETED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 40 | `src/iso_assistant/services/journey_orchestrator_service.py:592` | `AuditAction.JOURNEY_COMPLETED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 41 | `src/iso_assistant/services/journey_orchestrator_service.py:637` | `AuditAction.JOURNEY_WAITING_FOR_USER` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 42 | `src/iso_assistant/services/journey_orchestrator_service.py:686` | `AuditAction.JOURNEY_STAGE_FAILED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 43 | `src/iso_assistant/services/journey_orchestrator_service.py:743` | `AuditAction.JOURNEY_STAGE_SKIPPED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 44 | `src/iso_assistant/services/journey_orchestrator_service.py:748` | `AuditAction.JOURNEY_COMPLETED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 45 | `src/iso_assistant/services/journey_orchestrator_service.py:860` | `AuditAction.JOURNEY_RESUMED` | `"AssessmentJob"` | `trusted.user_id` | new_state | `tests/integration/services/test_journey_orchestrator_hardening.py`, `tests/integration/services/test_journey_orchest… |
| 46 | `src/iso_assistant/services/passage_evidence_service.py:304` | `AuditAction.EVIDENCE_CONTROL_ASSOCIATED` | `"PassageEvidenceControlLink"` | `created_by` | new_state | `tests/integration/services/test_passage_evidence_service.py`, `tests/unit/test_passage_evidence_service.py` |
| 47 | `src/iso_assistant/services/passage_evidence_service.py:405` | `AuditAction.EVIDENCE_SUGGESTED if origin == ORIGIN_SUGGESTED else AuditAction.EVIDENCE_CREAT…` | `"PassageEvidence"` | `trusted.user_id` | new_state | `tests/integration/services/test_passage_evidence_service.py`, `tests/unit/test_passage_evidence_service.py` |
| 48 | `src/iso_assistant/services/passage_evidence_service.py:562` | `AuditAction.EVIDENCE_SUGGESTED` | `"ISOControl"` | `trusted.user_id` | new_state | `tests/integration/services/test_passage_evidence_service.py`, `tests/unit/test_passage_evidence_service.py` |
| 49 | `src/iso_assistant/services/passage_evidence_service.py:622` | `AuditAction.EVIDENCE_ACCEPTED if decision == STATUS_ACCEPTED else AuditAction.EVIDENCE_REJECTED` | `"PassageEvidence"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_passage_evidence_service.py`, `tests/unit/test_passage_evidence_service.py` |
| 50 | `src/iso_assistant/services/passage_evidence_service.py:701` | `AuditAction.EVIDENCE_CONTROL_ASSOCIATED` | `"PassageEvidenceControlLink"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_passage_evidence_service.py`, `tests/unit/test_passage_evidence_service.py` |
| 51 | `src/iso_assistant/services/passage_evidence_service.py:742` | `AuditAction.EVIDENCE_CONTROL_REMOVED` | `"PassageEvidenceControlLink"` | `trusted.user_id` | previous_state | `tests/integration/services/test_passage_evidence_service.py`, `tests/unit/test_passage_evidence_service.py` |
| 52 | `src/iso_assistant/services/project_service.py:128` | `AuditAction.PROJECT_CREATED` | `"Project"` | `trusted.user_id` | new_state | `tests/integration/compliance_workspace/test_journey_project_isolation.py`, `tests/integration/services/test_project_… |
| 53 | `src/iso_assistant/services/risk_assessment_service.py:394` | `AuditAction.RISK_CREATED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 54 | `src/iso_assistant/services/risk_assessment_service.py:423` | `AuditAction.RISK_FINDING_LINKED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 55 | `src/iso_assistant/services/risk_assessment_service.py:452` | `AuditAction.RISK_FINDING_UNLINKED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 56 | `src/iso_assistant/services/risk_assessment_service.py:524` | `AuditAction.RISK_ASSESSED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 57 | `src/iso_assistant/services/risk_assessment_service.py:585` | `AuditAction.RISK_TREATMENT_PLANNED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 58 | `src/iso_assistant/services/risk_assessment_service.py:628` | `AuditAction.TREATMENT_ACTION_ASSIGNED` | `"RiskTreatment"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 59 | `src/iso_assistant/services/risk_assessment_service.py:677` | `AuditAction.RISK_UPDATED` | `"RiskTreatment"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 60 | `src/iso_assistant/services/risk_assessment_service.py:742` | `AuditAction.RISK_UPDATED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 61 | `src/iso_assistant/services/risk_assessment_service.py:781` | `AuditAction.RISK_SUBMITTED_FOR_REVIEW` | `"Risk"` | `trusted.user_id` | none | `tests/integration/services/test_risk_assessment_service.py` |
| 62 | `src/iso_assistant/services/risk_assessment_service.py:827` | `AuditAction.RISK_TREATMENT_REVIEWED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 63 | `src/iso_assistant/services/risk_assessment_service.py:888` | `AuditAction.RISK_ACCEPTED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 64 | `src/iso_assistant/services/risk_assessment_service.py:940` | `AuditAction.RISK_CLOSED` | `"Risk"` | `trusted.user_id` | none | `tests/integration/services/test_risk_assessment_service.py` |
| 65 | `src/iso_assistant/services/risk_assessment_service.py:1128` | `AuditAction.TREATMENT_ACTION_CREATED` | `"RiskTreatmentAction"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 66 | `src/iso_assistant/services/risk_assessment_service.py:1184` | `AuditAction.TREATMENT_ACTION_UPDATED` | `"RiskTreatmentAction"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 67 | `src/iso_assistant/services/risk_assessment_service.py:1214` | `AuditAction.TREATMENT_ACTION_ASSIGNED` | `"RiskTreatmentAction"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 68 | `src/iso_assistant/services/risk_assessment_service.py:1279` | `action_audit` | `"RiskTreatmentAction"` | `trusted.user_id` | previous_state, new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 69 | `src/iso_assistant/services/risk_assessment_service.py:1392` | `AuditAction.RISK_REVIEW_SCHEDULED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 70 | `src/iso_assistant/services/risk_assessment_service.py:1483` | `audit_action` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 71 | `src/iso_assistant/services/risk_assessment_service.py:1772` | `AuditAction.RISK_TREATMENT_REVIEWED` | `"RiskTreatment"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 72 | `src/iso_assistant/services/risk_assessment_service.py:1965` | `AuditAction.RESIDUAL_RISK_ASSESSED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 73 | `src/iso_assistant/services/risk_assessment_service.py:2158` | `AuditAction.RISK_ACCEPTANCE_REVIEWED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 74 | `src/iso_assistant/services/risk_assessment_service.py:2258` | `AuditAction.RISK_ACCEPTANCE_REVIEWED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 75 | `src/iso_assistant/services/risk_assessment_service.py:2532` | `AuditAction.RISK_UPDATED` | `"RiskReassessmentTrigger"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 76 | `src/iso_assistant/services/risk_assessment_service.py:2583` | `AuditAction.RISK_UPDATED` | `"RiskReassessmentTrigger"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 77 | `src/iso_assistant/services/risk_assessment_service.py:2633` | `AuditAction.RISK_REVIEW_SCHEDULED` | `"Risk"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 78 | `src/iso_assistant/services/risk_assessment_service.py:2669` | `AuditAction.RISK_UPDATED` | `"RiskReview"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 79 | `src/iso_assistant/services/risk_assessment_service.py:2729` | `AuditAction.RISK_REVIEW_SCHEDULED` | `"RiskReview"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 80 | `src/iso_assistant/services/risk_assessment_service.py:2767` | `AuditAction.RISK_UPDATED` | `"RiskReview"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 81 | `src/iso_assistant/services/risk_assessment_service.py:2804` | `AuditAction.RISK_UPDATED` | `"RiskReview"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 82 | `src/iso_assistant/services/risk_assessment_service.py:3158` | `AuditAction.RISK_ESCALATED` | `"RiskEscalation"` | `trusted.user_id` | new_state | `tests/integration/services/test_risk_assessment_service.py` |
| 83 | `src/iso_assistant/services/risk_assessment_service.py:3251` | `AuditAction.RISK_ESCALATION_RESOLVED` | `"RiskEscalation"` | `trusted.user_id` | none | `tests/integration/services/test_risk_assessment_service.py` |
| 84 | `src/iso_assistant/services/risk_governance_service.py:75` | `action` | `entity` | `actor_id` | new_state | `tests/integration/services/test_risk_governance_service.py` |
| 85 | `src/iso_assistant/services/workflow_persistence_observer.py:178` | `AuditAction.WORKFLOW_STARTED` | `"WorkflowRun"` | `self.actor_user_id` | none | — |
| 86 | `src/iso_assistant/services/workflow_persistence_observer.py:354` | `action` | `"WorkflowRun"` | `self.actor_user_id` | none | — |
| 87 | `src/iso_assistant/services/workflow_recovery_service.py:300` | `AuditAction.WORKFLOW_RECOVERED` | `"WorkflowRun"` | `actor_user_id` | new_state | `tests/unit/test_workflow_recovery_service.py` |
| 88 | `src/iso_assistant/soa/implementation_service.py:580` | `action` | `"ControlImplementation"` | `performed_by` | previous_state, new_state | `tests/integration/test_control_implementation_chain.py`, `tests/unit/test_control_implementation_migration.py`, `tes… |
| 89 | `src/iso_assistant/soa/service.py:405` | `action` | `"SoAVersion"` | `performed_by` | previous_state, new_state | `tests/integration/services/test_assessment_report_export_service.py`, `tests/integration/services/test_assessment_re… |
| 90 | `src/iso_assistant/services/risk_service.py:178` | `AuditAction.RISK_CREATED` | `"RiskItem"` | `user_context.user_id` | new_state | `tests/unit/test_risk_service.py` (candidate) |
| 91 | `src/iso_assistant/services/risk_service.py:414` | `AuditAction.RISK_AI_DRAFT_GENERATED` | `"AIRiskDraftRun"` | `user_context.user_id` | new_state | `tests/unit/test_risk_service.py` (candidate) |
| 92 | `src/iso_assistant/services/risk_service.py:597` | `AuditAction.RISK_UPDATED` | `"RiskItem"` | `user_context.user_id` | previous_state, new_state | `tests/unit/test_risk_service.py` (candidate) |
| 93 | `src/iso_assistant/services/risk_service.py:649` | `AuditAction.RISK_ACCEPTED` | `"RiskItem"` | `user_context.user_id` | previous_state, new_state | `tests/unit/test_risk_service.py` (candidate) |
| 94 | `src/iso_assistant/services/risk_service.py:708` | `AuditAction.RISK_UPDATED` | `"RiskItem"` | `user_context.user_id` | previous_state, new_state | `tests/unit/test_risk_service.py` (candidate) |
| 95 | `src/iso_assistant/services/risk_service.py:788` | `AuditAction.RISK_TREATED` | `"RiskItem"` | `user_context.user_id` | previous_state, new_state | `tests/unit/test_risk_service.py` (candidate) |
| 96 | `src/iso_assistant/services/gap_analysis.py:335` | `AuditAction.ASSESSMENT_AI_GENERATED` | `"GapAssessment"` | `actor` (`user_context.user_id`) | previous_state, new_state | `tests/unit/test_gap_analysis_service.py` (candidate) |
| 97 | `src/iso_assistant/services/gap_analysis.py:418` | `AuditAction.ASSESSMENT_HUMAN_APPROVED` | `"GapAssessment"` | `user_context.user_id` | previous_state, new_state | `tests/unit/test_gap_analysis_service.py` (candidate) |
| 98 | `src/iso_assistant/services/gap_analysis.py:474` | `AuditAction.ASSESSMENT_HUMAN_REJECTED` | `"GapAssessment"` | `user_context.user_id` | previous_state, new_state | `tests/unit/test_gap_analysis_service.py` (candidate) |
| 99 | `src/iso_assistant/services/gap_analysis.py:682` | `AuditAction.ASSESSMENT_HUMAN_REVISED` | `"GapAssessment"` | `"System (Evidence Change Monitor)"` | previous_state, new_state | `tests/unit/test_gap_analysis_service.py` (candidate) |

> **Correction note (TASK 7.8.5 finalization):** rows 90–99 were added after re-verifying the current working tree. The initial patch inventory (89 sites / 18 modules) omitted `src/iso_assistant/services/risk_service.py` (6 sites) and `src/iso_assistant/services/gap_analysis.py` (4 sites). Both modules import `AuditLogger` and issue real `AuditLogger.log_action(...)` calls inside service-owned `try/except` transaction boundaries (`db.commit()` on success, `db.rollback()` on failure); the logger itself still never commits. Candidate test files for rows 90–99 are naming-based pointers and are marked *(candidate)* because they were not executed in this finalization pass.

## Modules without a direct callsite

Absence from this list means only that the module did not contain a direct `AuditLogger.log_action` call in the supplied snapshot. It does not establish that the operation is unaudited: a call may be delegated through a helper, observer, repository, or generic governance service.

## Required follow-up before claiming complete domain coverage

1. Execute representative success and failure paths for each domain service.
2. Verify the business row and its audit row commit or roll back together.
3. Verify actor/project/entity attribution for each operation family.
4. Inspect dynamic action expressions and generic audit wrappers at runtime.
5. Verify read access to audit history is project-scoped and permission-checked.
