# Milestone 7.8 — Residual Actions and Risk Disposition

**Decision context:** accepted with limitations
**Date:** 2026-12-04

This document is the disposition overlay for the original `MILESTONE_7_8_RISK_REGISTER.md`. It does not rewrite historical task reports or change their recorded statuses.

| ID | Residual risk / action | Current disposition | Owner | Trigger for further work | Priority |
|---|---|---|---|---|---|
| RA-01 | UI AppTest/browser acceptance evidence | Accepted limitation. Earlier 7.8.2/7.8.3 reports contain blocked/skipped UI gates; final 7.8.4 closure summary separately reports G1–G9 pass. Preserve both records and cite exact final gate logs for release claims. | UI / QA owner | Before a release that requires browser-level acceptance, or after changes to UI runtime/context/navigation. | Medium |
| RA-02 | Runtime audit evidence across 99 AuditLogger call sites | Accepted limitation. Static inventory is corrected to 99 sites in 20 modules; no blanket runtime fault-injection run exists. | Domain service owners | When a listed service's state-transition/audit behavior changes, or when a concrete audit discrepancy is reported. | Medium |
| RA-03 | Full regression after final TASK 7.8.5 patch | Accepted limitation. Focused post-patch tests (4 traceability + 5 security) and Ruff passed; 2,483/23/1 full regression predates this patch. | QA / release owner | At the next release gate or if subsequent changes materially affect audit, persistence, security or shared infrastructure. | Medium |
| RA-04 | Historical browser artifacts provenance | Irrecoverable historical limitation: 23 screenshots and `streamlit_debug.log` may have been overwritten; original contents/hashes were unavailable. Do not claim restoration or unchanged provenance. | Repository / QA owner | No retroactive action possible; preserve new evidence immutably on future runs. | Low |
| RA-05 | Pre-task Git provenance for earlier 7.8 tasks | Historical limitation. Earlier reports lacked a reliable pre-task commit baseline. Current published checkpoint `66c94f8` is a forward baseline only. | Repository maintainer | From the next authorized change onward, record branch, HEAD, status, diffstat and untracked inventory before work. | Low |
| RA-06 | Ruff and static checks | Recent 7.8.4/7.8.5 closure evidence reports Ruff success; do not carry forward old “Ruff unavailable” notes as current environment facts. | QA | Re-run scoped lint for changed Python files; full lint only at release gate. | Low |

## Explicitly not scheduled as new Milestone 7.8 tasks

- Do not create a separate task to re-count the 99 audit call sites; the corrected matrix already records the count.
- Do not run fault injection across all 99 call sites without a concrete risk-based test selection.
- Do not repeat the full regression solely to replace a historical number; run it at the next justified release gate or after material changes.
- Do not reconstruct or overwrite missing historical screenshots/logs.
- Do not create a new commit or push as part of milestone closure.

## Follow-up policy

Residual actions move to the next release-readiness/product milestone. Each follow-up must identify a changed risk or a release requirement, not simply repeat a previous verification task.
