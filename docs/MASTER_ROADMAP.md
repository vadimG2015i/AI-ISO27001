# Master Roadmap — AI-ISO27001 / Universal Automation Platform

> **Canonical strategic roadmap (DOC-03, 2026-12-10).** Baseline at DOC-03 start: branch `feature/milestone-7-10`, HEAD `54f0f7b4bf301d5a711530329526ecf00b3e50dc`. This document supersedes the historical Phase-6-only roadmap that previously occupied this file (milestones 6.0–6.9 / TASK 6.1.x numbering is preserved in [`architecture/PHASE6_OVERVIEW.md`](architecture/PHASE6_OVERVIEW.md) and `docs/reports/`; the pre-DOC-03 text remains in git history). [`PROJECT_CONTINUATION_ROADMAP.md`](PROJECT_CONTINUATION_ROADMAP.md) is now a historical pointer. Status truth lives in [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md); task decomposition in [`PROJECT_CONTINUATION_BACKLOG.md`](PROJECT_CONTINUATION_BACKLOG.md).
>
> **Phase 6 ≠ Platform Migration P0–P4.** Phase 6 is the Automation Engine (milestones 6.x). Platform Migration P0–P4 is Phase 8 work. Executed `TASK 7.12.0-P*` IDs are a third namespace (see Phase 8 spec).

---

## 1. The nine phases (strategic order)

| # | Phase | Purpose | Exit criteria | Status |
|---|---|---|---|---|
| 1 | Secure Document Ingestion | Safe file acceptance, extraction, storage, dedup, audit | Baseline accepted; residual risks owner-accepted | IMPLEMENTED |
| 2 | Document Understanding & Content Analysis | Classification/normalization/chunking, facts, passage retrieval, provenance, human review | Spec §9.3 gaps closed or formally accepted | PARTIALLY IMPLEMENTED |
| 3 | ISO 27001 Domain Engine | Catalog/mapping, gap/risk/SoA, approvals, snapshots | Implemented scope verified; methodological decisions recorded | IMPLEMENTED WITH LIMITATIONS |
| 4 | User Experience & Guided Workflows | Auth/RBAC UI, workspace, guided journeys, human gates, isolation | J-scenarios verified in real Streamlit runtime | PARTIALLY IMPLEMENTED |
| 5 | Reporting, Deployment & Operational Readiness | Reports/exports, diagnostics, install/upgrade, Backup/Restore, DR, monitoring, gates | Staging acceptance + signed owner GO | IMPLEMENTED WITH LIMITATIONS; production authorization OWNER ACTION REQUIRED |
| 6 | Universal Automation Engine | Neutral tasks/workflows, registry, compile/execute, observer, history, recovery, authorization | Sync engine accepted; worker operational acceptance signed (G4–G7) | IMPLEMENTED WITH LIMITATIONS |
| 7 | Product Maturity & ISMS Governance (umbrella M7.1–7.16) | Mature ISO product end-to-end | Per-milestone limitations/owner actions closed | IMPLEMENTED WITH LIMITATIONS (per milestone) |
| 8 | Universal Platform Core | Core/Domain separation; ISO = first Domain Solution | P0–P4 reconciled complete; 2nd domain connectable without Core change | PARTIALLY IMPLEMENTED |
| 9 | Second Domain Proof | Prove universality on a real second domain | Domain Solution on unchanged Core; ISO regression pass | PLANNED |

After Phase 9: new industries/scenarios are **Domain Packs**, not new phases. Candidate domains are not approved until the owner decides.

## 2. Dependencies

```mermaid
flowchart LR
  P1[1 Ingestion] --> P2[2 Understanding]
  P2 --> P3[3 ISO Domain]
  P1 --> P4[4 UX]
  P3 --> P4
  P3 --> P5[5 Reporting/Ops]
  P4 --> P5
  P2 --> P6[6 Automation Engine]
  P6 --> P8[8 Platform Core]
  P3 --> P8
  P8 --> P9[9 Second Domain]
  P7[7 Umbrella M7.1-7.16] -. matures .- P3
  P7 -.-> P5
```

Hard gates: Phase 9 must not start before Phase 8 contract stabilization. Production promotion (Phase 5/AUTO-02 G7) requires signed owner GO regardless of phase order.

## 3. Execution order (current)

1. **DOC-03 (this consolidation):** one source of truth — README Phase 1–9, this roadmap, `IMPLEMENTATION_STATUS.md`, traceability, disposition & coverage matrices.
2. **Reconciliation residuals:** Phase 2 §9.3 (HUMAN_VERIFIED/lease semantics), Phase 3 methodological decisions, Phase 4 Streamlit/browser acceptance (incl. known navigation/approval-permission gaps POST-01/02 in `IMPLEMENTATION_STATUS.md`).
3. **Phase 8 continuation:** reconcile `PLATFORM_MIGRATION_ROADMAP.md` P0–P4 statuses (done in `PHASE8_PLATFORM_CORE_SPECIFICATION.md` §7); stabilize contracts/extension points **before** any module moves; no mass rewrites.
4. **Owner staging gates:** AUTO-02 G4 (Backup Set + restore drill), G5 (monitoring acceptance), G6 (supervisor/rollback rehearsal), G7 (signed GO/NO-GO).
5. **Phase 9:** owner selects second domain → register Domain Solution on unchanged Core → cross-domain + regression evidence.
6. **Domain Packs:** subsequent industries as extension packages.

## 4. What must not be started now

- Mass module relocation / service rewrites for Phase 8 before contracts freeze.
- Second-domain implementation before domain selection decision.
- Production deployment, scheduler/distributed execution claims, or automatic-retry enablement without their own acceptance gates.
- New milestone numbers for existing tracks (Phase 7 umbrella uses M7.1–7.16 identities).

## 5. Historical numbering preserved

| Namespace | Meaning | Where recorded |
|---|---|---|
| Milestones 6.0–6.9, sub-phases 6.1–6.6 | Automation Engine target plan & as-built overview | `architecture/AUTOMATION_ENGINE_SPECIFICATION.md`, `architecture/PHASE6_OVERVIEW.md` |
| TASK 6.1.x / 6.6.x | Executed engine work items | `docs/reports/task_6_*` |
| Milestones 7.1–7.16 | Phase 7 umbrella product maturation | `architecture/PHASE7_OVERVIEW.md` index |
| TASK 7.12.0-P0.1.x/P1.2/P2.1/P2.2 | Executed Milestone 7.12 chain (scanner, contracts, authz wiring, closure audit) | `docs/reports/milestone_7_12/` |
| Platform Migration P0–P4 | **Proposed** Phase 8 workstreams (Workstream F) | `architecture/platform/PLATFORM_MIGRATION_ROADMAP.md` — statuses reconciled in Phase 8 spec §7 |
| AUTO-01 / AUTO-02 | Queue/worker reliability design & engineering closure | `docs/reports/AUTO_01/`, `docs/reports/AUTO_02/` |

## 6. Change control

Update this roadmap only via a reviewed documentation change that also updates `IMPLEMENTATION_STATUS.md` if any status changes. Historical reports under `docs/reports/` are never rewritten.
