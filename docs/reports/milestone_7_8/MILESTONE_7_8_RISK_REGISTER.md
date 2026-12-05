# Milestone 7.8 — Risk Register

| ID | Risk | Likelihood | Impact | Mitigation | Owner | Status |
|----|------|-----------|--------|-----------|-------|--------|
| R1 | Legacy duplicate projects block migration 14 | Medium | High | Migration fails loud with remediation; no silent merge | Workstream C | Mitigated |
| R2 | Application-only uniqueness race | High | High | DB unique constraint + service translation | Workstream C | Closed by 7.8.1 |
| R3 | Test fixtures collide on project name | High | Low | Unique names derived from project id | Workstream C | Closed by 7.8.1 |
| R4 | Schema-mismatch tests break on indexed column | Medium | Low | Drop a non-indexed column in the drift test | Workstream C | Closed by 7.8.1 |
| R5 | UI gates never run locally | High | Medium | Recorded as BE; follow-up task with tooling | Workstream A/B | Open |
| R6 | Lint never runs locally | High | Low | Recorded as BE | Workstream D | Open |
| R7 | Evidence claims drift from raw logs | Medium | High | Seven-class taxonomy; exact node IDs | Workstream D | Mitigated |
| R8 | Context leak across project switch | Medium | High | Explicit clear path + isolation tests | Workstream B | Open |
| R9 | Renderer exception aborts page | Medium | Medium | Execution guard + fallback | Workstream A | Open |
| R10 | Audit gaps for new transitions | Low | High | Audit constants + emission tests | Workstream E | Open |
| R11 | Working-tree loss from destructive Git | Low | High | No reset/checkout/clean; additive only | All | Mitigated |
| R12 | Concurrency test flakiness | Medium | Low | Barrier-synchronised threads; single-winner assertion | Workstream C | Mitigated |

## Residual risk acceptance

R5, R6, R8, R9, R10 are accepted as residual limitations of Milestone 7.8 and
are carried into the follow-up tasks named in the roadmap.