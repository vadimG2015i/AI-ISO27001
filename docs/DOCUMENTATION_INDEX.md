# Documentation Index

> **Canonical catalog (DOC-03, 2026-12-10).** Start here, then follow role links. Baseline: `feature/milestone-7-10` @ `54f0f7b`. Implementation status truth: [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md). Dispositions: [`DOCUMENTATION_DISPOSITION_MATRIX.md`](DOCUMENTATION_DISPOSITION_MATRIX.md). Phase completeness: [`PHASE_DOCUMENTATION_COVERAGE_MATRIX.md`](PHASE_DOCUMENTATION_COVERAGE_MATRIX.md).

## 1. Canonical entry points

| Document | Role |
|---|---|
| [`../README.md`](../README.md) | Product overview + full Phase 1–9 development plan |
| [`MASTER_ROADMAP.md`](MASTER_ROADMAP.md) | Strategic roadmap, dependencies, exit criteria, execution order |
| [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md) | Single source of truth for implementation status |
| [`REQUIREMENTS_TRACEABILITY.md`](REQUIREMENTS_TRACEABILITY.md) | Requirements → code → tests → evidence |
| [`ACCEPTANCE_MATRIX.md`](ACCEPTANCE_MATRIX.md) | General acceptance model + per-phase criteria pointers |
| [`PROJECT_CONTINUATION_BACKLOG.md`](PROJECT_CONTINUATION_BACKLOG.md) | Detailed tasks, dependencies, execution order |
| [`PROJECT_CONTINUATION_ROADMAP.md`](PROJECT_CONTINUATION_ROADMAP.md) | HISTORICAL pointer (superseded by MASTER_ROADMAP; content preserved below banner) |
| [`DOCUMENTATION_DISPOSITION_MATRIX.md`](DOCUMENTATION_DISPOSITION_MATRIX.md) | Canonical/historical/duplicate/deprecation dispositions |
| [`PHASE_DOCUMENTATION_COVERAGE_MATRIX.md`](PHASE_DOCUMENTATION_COVERAGE_MATRIX.md) | Phase 1–9 documentation standard coverage |

## 2. Architecture (`architecture/`)

| Document | Category | Note |
|---|---|---|
| `ARCHITECTURE.md` | CANONICAL | System architecture (as-built) |
| `PHASE1_SPECIFICATION.md` | SPECIFICATION | Phase 1 ingestion (implemented baseline) |
| `PHASE2_SPECIFICATION.md` | SPECIFICATION | Phase 2 target contract + §9.3 as-built distinction |
| `PHASE3_SPECIFICATION.md` | SPECIFICATION | Phase 3 ISO domain |
| `PHASE4_SPECIFICATION.md` | SPECIFICATION | Phase 4 UX (DOC-03) |
| `PHASE5_SPECIFICATION.md` | SPECIFICATION | Phase 5 reporting/ops (DOC-03) |
| `PHASE6_OVERVIEW.md` | CANONICAL (as-built) | Phase 6 engine overview; target spec below |
| `AUTOMATION_ENGINE_SPECIFICATION.md` | SPECIFICATION (target) | Engine milestones 6.0–6.9 |
| `PHASE7_OVERVIEW.md` | ROADMAP/INDEX | Phase 7 umbrella + M7.1–7.16 index (DOC-03) |
| `PHASE8_PLATFORM_CORE_SPECIFICATION.md` | SPECIFICATION (TO-BE + reconciled AS-IS) | Phase 8 consolidation (DOC-03) |
| `PHASE9_SECOND_DOMAIN_SPECIFICATION.md` | SPECIFICATION (target) | Phase 9 criteria (DOC-03) |
| `AI_PIPELINE.md`, `MILESTONE_7_AI_PIPELINE.md` | SPECIFICATION | Phase 2 pipeline (complementary, not duplicates) |
| `MILESTONE_7_TARGET_ARCHITECTURE.md` | ROADMAP (target) | Target vs as-built `ARCHITECTURE.md` — keep both, roles differ |
| `DATABASE.md`, `SECURITY.md`, `TESTING.md` | CANONICAL | Subsystem references |
| `platform/` (9 files) | SPECIFICATION/REPORT (Phase B design set) | AS-IS/TO-BE/boundaries/contracts/migration/risks/validation/ADR proposals @ `aafa881`/v18 snapshot; statuses reconciled in Phase 8 spec |
| `decisions/` | ADR | Accepted 0001–0009; ADR-0010 PROPOSED (separate series from platform ADR proposals 001–005) |

## 3. Operations, deployment, guides

| Document | Category |
|---|---|
| `INSTALLATION.md`, `DEPLOYMENT.md`, `UPGRADE.md`, `SUPPORTED_ENVIRONMENTS.md` | CANONICAL guides |
| `CLI_BACKUP_RESTORE.md`, `USER_GUIDE_BACKUP_RESTORE.md`, `RECOVERY.md`, `DATABASE_MIGRATIONS.md`, `OPERATIONS_RUNBOOK.md` | CANONICAL guides |
| `deployment/BACKUP_RESTORE_POLICY.md`, `deployment/CONFIGURATION.md`, `deployment/OPERATIONAL_DIAGNOSTICS.md` | CANONICAL |
| `operations/BACKUP_RESTORE_RUNBOOK.md` | CANONICAL |
| `guides/AUTOMATION_CENTER_GUIDE.md`, `guides/WORKFLOW_EXECUTION.md`, `guides/WORKFLOW_HISTORY_AND_RECOVERY.md` | CANONICAL |

## 4. Historical evidence (`reports/`)

All of `docs/reports/` is **REPORT/EVIDENCE (HISTORICAL)** — preserved, never rewritten. Major series: `ANALYSIS_01/02`, `ARCH_01`, `AUTO_01`, `AUTO_02`, `DOC_01`, `DOC_02`, `DOC_03` (this task), `SEC_01`, `UI_01…UI_04`, `milestone_7_8`, `milestone_7_9`, `milestone_7_11`…`milestone_7_16`, `MILESTONE_7_11`, `task_6_*`, `task_7_*`. Full per-file inventory: `reports/DOC_03/DOC_03_DOCUMENTATION_INVENTORY*.md` with SHA-256 manifest `DOC_03_SHA256SUMS.txt`. Duplicate-byte groups and cache artifacts are dispositioned (not deleted) in the disposition matrix.

## 5. How to read statuses

Use only the unified vocabulary in `IMPLEMENTATION_STATUS.md`. Historical reports keep their original status words (e.g. PASS WITH LIMITATIONS) as-written; canonical summaries translate them without altering source reports.
