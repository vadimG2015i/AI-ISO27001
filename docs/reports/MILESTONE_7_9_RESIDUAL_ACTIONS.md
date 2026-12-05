# Milestone 7.9 — Residual Actions

**Date:** 2026-12-04
**Disposition:** Open; do not treat as completed by the source-snapshot package.

| ID | Residual action | Priority | Closure evidence |
|---|---|---|---|
| R-01 | Run combined patch `git apply --check` against the current Windows checkout and confirm it preserves all pre-existing working-tree changes. | Critical | Exact branch/HEAD, `git status --short`, apply-check exit code 0. |
| R-02 | Apply the combined patch only after R-01 passes; inspect diff and verify migration 17 is additive. | Critical | Post-apply `git diff --check`, expected file list and no unrelated overwrite. |
| R-03 | Back up the actual application database and verify migration 16 → 17 on a copy before first application startup. | Critical | Backup identifier/hash, migration result, SQLite integrity and FK checks. |
| R-04 | Run final targeted tests in the live Windows environment. | High | 122+ relevant tests pass on the live checkout; record exact command and exit code. |
| R-05 | Run full repository regression at the agreed milestone/release gate. | High | Full pytest summary with collected/passed/failed/skipped counts and exit code. |
| R-06 | Run Ruff in the project's configured environment. | Medium | Ruff command and clean result or explicit findings. |
| R-07 | Run real Streamlit acceptance for objectives, audit plan/engagement, finding disposition, CAPA verification, management review and dashboard; test project switching and RBAC. | High | Screenshots/logs or a signed manual acceptance record; no UI exception. |
| R-08 | Add dashboard source drill-down/deep links and consider configurable management-review inputs. | Medium | Approved product decision and implementation evidence. |
| R-09 | Decide whether an auditor-independence exception process is required; current behavior is fail-closed with no bypass. | Medium | Explicit policy decision; if exceptions are approved, implement a separately authorized, auditable workflow. |
| R-10 | Consider integration with existing report snapshot/export services for audit and management-review outputs. | Medium | Versioned export tests proving rendered output comes from retained snapshots. |

## Scope exclusions / not defects by themselves

- No automated scheduling, external auditor portal, external ticketing, AI approval or AI-only root-cause decisions.
- No new analytics warehouse or composite compliance score.
- No live LLM/provider integration is required for these workflows.
- Milestone 7.8 residual actions remain governed by the 7.8 residual register and are not closed by Milestone 7.9.

No commit or push is authorized by this register.
