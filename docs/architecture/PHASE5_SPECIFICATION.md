# Phase 5 Specification — Reporting, Deployment & Operational Readiness

> **Created by DOC-03 (2026-12-10).** Baseline: `feature/milestone-7-10` @ `54f0f7b`. Phase status: **IMPLEMENTED WITH LIMITATIONS**; production authorization **OWNER ACTION REQUIRED**. This specification separates *technical preparation*, *staging readiness*, and *production authorization* — they are different gates and must never be conflated.

## 1. Purpose and scope

Phase 5 makes the system reportable, installable, supportable and recoverable: assessment reports/exports, diagnostics/configuration, installation & upgrade, Backup/Restore, disaster recovery, monitoring/alerting, and the staged path to a signed production decision. Evidence base: Milestones 7.11/7.13/7.14 reports, `docs/deployment/`, `docs/operations/`, AUTO-02 closure (`docs/reports/AUTO_02/final_closure/`).

## 2. Reporting architecture

`AssessmentReportService` produces reproducible assessment snapshots; `AssessmentReportExportService` renders exports. Requirements: deterministic snapshot contents for a given assessment state (same inputs → same report hash chain), provenance links to evidence passages, no AI text presented as human-verified, export formats recorded with the report version. Acceptance: snapshot/reproducibility tests + M7.11 report evidence.

## 3. Installation, configuration, upgrade

Canonical guides: `INSTALLATION.md`, `DEPLOYMENT.md`, `UPGRADE.md`, `SUPPORTED_ENVIRONMENTS.md`, `DATABASE_MIGRATIONS.md`, `deployment/CONFIGURATION.md`. Requirements: supported-environment matrix honored (incl. SQLite runtime policy for worker acceptance: Python 3.15.3/SQLite ≥3.53.4-class venv, rejecting withdrawn/old SQLite), migrations forward-only with backup-before-upgrade, configuration via documented settings (no secrets in repo), upgrade rollback path documented and rehearsed in staging before production.

## 4. Backup/Restore and disaster recovery

Implemented & test-verified: Backup Set creation/verification, staged restore preflight, offline confirmation for destructive activation, recovery-journal read-only analysis (`CLI_BACKUP_RESTORE.md`, `USER_GUIDE_BACKUP_RESTORE.md`, `RECOVERY.md`, `operations/BACKUP_RESTORE_RUNBOOK.md`, `deployment/BACKUP_RESTORE_POLICY.md`). Integration evidence at AUTO-02 closure reproduction: 38 passed/1 skipped. **Operational gaps (owner):** real staging Backup Set + isolated restore drill with approved RPO/RTO and quiescence plan (AUTO-02 G4 / OA-03/OA-04) — synthetic fixtures are not drill evidence.

## 5. Monitoring and alerting

Read-only monitoring tooling exists (`tools/worker/phase_g_monitor.py`, Phase G/G456 evidence): heartbeat/lease/recovery/audit-gap alerts, `query_only` discipline, booleans-only output. **Operational gaps (owner):** approved receiver/routing, alert delivery observed and acknowledged in staging, named on-call (G5 / OA-05). Tooling PASS ≠ monitoring acceptance.

## 6. Deployment profiles and gates

| Profile | Meaning | Gate |
|---|---|---|
| Development/test | Local `.venv`, TEMP fixtures | Developer tests |
| Staging | Owner-provided isolated host/DB/identity | G4/G5/G6 evidence (OA-01…OA-07) |
| Production | Real users/data | G7 signed owner GO — **absent; NO-GO** |

Supervisor/process rehearsal, rollback rehearsal and identity/secret lifecycle are staging-profile deliverables (G3/G6 / OA-02/OA-06/OA-07), executed only by/on owner-authorized staging — never improvised during engineering tasks.

## 7. Risks

False confidence from synthetic evidence (mitigation: §2–6 gate separation); destructive restore mistakes (mitigation: typed/offline confirmations, staged candidates); config drift between profiles (mitigation: configuration reference + preflight); unmonitored worker stalls (mitigation: Phase 5 monitoring acceptance).

## 8. Acceptance criteria (exit)

(1) Reporting reproducibility verified. (2) Install/upgrade/backup/restore rehearsed on staging with evidence. (3) Monitoring delivery acknowledged by named owner. (4) Rollback rehearsed. (5) **Signed owner GO/NO-GO recorded.** Until (5), status remains IMPLEMENTED WITH LIMITATIONS + OWNER ACTION REQUIRED and production is NO-GO regardless of test results.
