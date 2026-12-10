# Phase Documentation Coverage Matrix (Phase 1–9)

> **DOC-03 (2026-12-10).** Standard per phase: OVERVIEW · SPECIFICATION · ARCHITECTURE · IMPLEMENTATION PLAN · ACCEPTANCE CRITERIA · TRACEABILITY · RISK REGISTER · OPERATIONS. A phase may satisfy elements inside combined documents. Statuses: COMPLETE · COMPLETE WITH LIMITATIONS · UPDATE REQUIRED · MISSING · OWNER DECISION REQUIRED. Baseline: `54f0f7b`.

| Phase | OVERVIEW | SPECIFICATION | ARCHITECTURE | PLAN | ACCEPTANCE | TRACEABILITY | RISKS | OPERATIONS | Overall |
|---|---|---|---|---|---|---|---|---|---|
| 1 Ingestion | ✓ PHASE1_SPEC §1 | ✓ PHASE1_SPECIFICATION | ✓ PHASE1_SPEC | ◐ milestones in spec | ✓ test suites | ✓ TRACEABILITY §1 | ◐ SEC-01 residuals | ◐ runbook refs | COMPLETE WITH LIMITATIONS (F05/F06 owner decisions) |
| 2 Understanding | ✓ PHASE2_SPEC §1 | ✓ PHASE2_SPECIFICATION (target) | ✓ AI_PIPELINE + M7_AI_PIPELINE | ✓ spec §10 (2.1–2.5) | ◐ ARCH-01 | ✓ TRACEABILITY §1/§6 | ◐ spec §4 | ◐ pipeline ops in guides | UPDATE REQUIRED (§9.3 reconciliation decision) |
| 3 ISO Domain | ✓ PHASE3_SPEC | ✓ PHASE3_SPECIFICATION | ✓ M7_9/M7_10 architecture docs | ◐ M7 task reports | ✓ M7.7/7.8 matrices | ✓ TRACEABILITY §1 | ◐ | ✓ OPERATIONS_RUNBOOK | COMPLETE WITH LIMITATIONS (methodology owner decisions) |
| 4 UX | ✓ PHASE4_SPEC §1 (DOC-03) | ✓ PHASE4_SPECIFICATION (DOC-03) | ✓ PHASE4 §2 + WORKSPACE_JOURNEY_* | ◐ PHASE4 §5 remaining plan | ◐ M7.10/M7.16 matrices | ✓ TRACEABILITY §1 | ✓ PHASE4 §7 | ✓ RUNBOOK | UPDATE REQUIRED (POST-01/02 + browser acceptance) |
| 5 Reporting/Ops | ✓ PHASE5_SPEC §1 (DOC-03) | ✓ PHASE5_SPECIFICATION (DOC-03) | ◐ BACKUP_RESTORE_ARCHITECTURE + guides | ◐ M7.13/7.14 gates | ◐ release matrices | ✓ TRACEABILITY §1 | ✓ PHASE5 §7 | ✓ deployment/operations dirs | COMPLETE WITH LIMITATIONS (G4–G7 owner actions) |
| 6 Automation Engine | ✓ PHASE6_OVERVIEW | ✓ AUTOMATION_ENGINE_SPECIFICATION | ✓ PHASE6_OVERVIEW + ARCHITECTURE.md | ✓ spec milestones 6.0–6.9 + MASTER_ROADMAP §5 | ✓ ACCEPTANCE_MATRIX model + AUTO-02 closure | ✓ TRACEABILITY §2/§4 | ✓ AUTO risk docs | ✓ WORKFLOW_HISTORY_AND_RECOVERY guide | COMPLETE WITH LIMITATIONS (operational acceptance pending) |
| 7 Umbrella M7.1–7.16 | ✓ PHASE7_OVERVIEW (DOC-03) | ◐ per-milestone specs (varied depth) | ✓ PHASE7 §3 map | ✓ M7.9/M7.10 roadmaps | ✓ per-milestone matrices | ✓ TRACEABILITY §1 | ◐ residual-action docs | ◐ | COMPLETE WITH LIMITATIONS (7.5 rollup missing) |
| 8 Platform Core | ✓ PHASE8_SPEC §1 (DOC-03) | ✓ PHASE8_PLATFORM_CORE_SPECIFICATION (DOC-03) + platform/ set | ✓ ARCHITECTURE_TO_BE + BOUNDARIES | ✓ PLATFORM_MIGRATION_ROADMAP P0–P4 (reconciled §7) | ◐ VALIDATION_MATRIX Q1–Q10 (design-time) | ✓ TRACEABILITY §5 | ✓ PLATFORM_ARCHITECTURE_RISK_REGISTER | ◐ shell ops N/A yet | COMPLETE WITH LIMITATIONS (implementation partial; ADR approvals OWNER DECISION REQUIRED) |
| 9 Second Domain | ✓ PHASE9_SPEC §1 (DOC-03) | ✓ PHASE9_SECOND_DOMAIN_SPECIFICATION (DOC-03) | ✓ PHASE9 §3 contract | ◐ PHASE9 §7 (post-selection) | ✓ PHASE9 §5 criteria | ◐ future | ✓ PHASE9 §6 | ◐ future | PLANNED — OWNER DECISION REQUIRED (domain selection) |

## Gaps register (explicit; no invented content)

1. **Phase 2 §9.3** — HUMAN_VERIFIED/verification_scope fidelity and per-analysis lease/heartbeat/recovery: UPDATE REQUIRED (decision: implement or formally accept variance).
2. **Phase 4 POST-01/POST-02** — approval-permission enforcement point; navigation direct-access consistency; Streamlit/browser acceptance re-run: UPDATE REQUIRED.
3. **Phase 3** — methodological decisions awaiting owner approval: OWNER DECISION REQUIRED.
4. **Phase 5/AUTO-02 G4–G7** — staging backup/restore drill, monitoring acceptance, supervisor/rollback rehearsal, signed GO: OWNER DECISION REQUIRED.
5. **Phase 7.5** — consolidated milestone rollup missing: UPDATE REQUIRED (produce rollup or waive).
6. **Phase 8** — platform ADR proposals 001–005 and ADR-0010 unaccepted; P1.3/P2.1/P2.2/P2.3/P3.x/P4.1 unimplemented: OWNER DECISION REQUIRED + implementation plan.
7. **Phase 9** — domain not selected: OWNER DECISION REQUIRED.

## Maintenance

Each phase spec must keep AS-IS / TO-BE / PLAN / ACCEPTANCE visibly separated. New documents must reference this matrix row for their phase.
