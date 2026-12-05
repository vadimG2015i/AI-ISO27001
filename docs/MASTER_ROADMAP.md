# Master Roadmap

AI-ISO27001 / ISO Assistant — unified roadmap merging the **Automation Engine Specification**
(milestones 6.0–6.9), the **Phase 6 Technical Overview** (sub-phases 6.1–6.6), and the **actual
TASK 6.1.x work items** that were executed.

> **Document status:** Reconciled against source and tests.
> **Rule:** original task/milestone numbers are preserved. Implemented work is separated from target
> work. Phase 4/5 are **not** invented here (see §6).

---

## 1. Sources merged

| Source | File | Numbering it contributes |
|---|---|---|
| Automation Engine Specification | `docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md` §20 | Milestones **6.0 – 6.9** (target plan) |
| Phase 6 Technical Overview | `docs/architecture/PHASE6_OVERVIEW.md` §8 | Sub-phases **6.1 – 6.6** (as-built at time of writing) |
| Executed work items | this repo's task history | **TASK 6.1.7.3, 6.1.8 – 6.1.16** (and 6.6.1/6.6.2/6.6.3 source-delivery tasks) |

These three schemes use the same "6.x" labels for **different** things. The mapping in §2 removes the
ambiguity. When in doubt, the **TASK 6.1.x** number is the executed-work identifier.

---

## 2. Numbering cross-reference (old → new)

| Spec milestone (SPEC §20) | Phase 6 Overview sub-phase | Executed TASK id(s) | Notes |
|---|---|---|---|
| 6.0 Repository & Capability Inventory | (pre-6.1) | (inventory; no single TASK id) | Produced this reconciliation + ADRs |
| 6.1 Core Contracts & Registry | 6.1 Core Contracts & Task Registry | TASK 6.1.1 – 6.1.6 (contracts/registry/validation/compiler/executor/state) | Core engine |
| 6.2 Persistence & State Machine | (covered by 6.1.7.x–6.1.11) | TASK 6.1.7.3 (observer design), 6.1.8 (observer integration), 6.1.10 (persistence & audit), 6.1.11 (history) | Persistence + history |
| 6.3 Sequential Execution Runtime | 6.3 Workflow Execution Engine | TASK 6.1.3/6.1.5 (executor) + 6.1.11 (concurrency isolation) | No worker/queue yet |
| 6.4 First ISO Task Pack | 6.4 ISO 27001 Integration | TASK 6.1.4 (ISO task handlers) + 6.1.13 (first real ISO workflow) | Extraction→prep→chunk; analysis needs analyzer |
| 6.5 Automation Center UI | (6.5 in overview = LLM Integration) | TASK 6.1.12 (UI integration) | Overview's "6.5" = LLM; SPEC's 6.5 = UI |
| 6.6 Schedules & Domain Events | 6.6 Application Runtime & Workflow Integration | TASK 6.1.9 (service layer), 6.1.14 (recovery) | Schedules/events still PLANNED |
| 6.7 Controlled Parallelism & Advanced Nodes | — | not started | PLANNED |
| 6.8 External Integrations & Trusted Plugin Packs | — | not started | PLANNED |
| 6.9 Production Hardening | — | not started | PLANNED |
| (LLM Integration, overview 6.5) | 6.5 LLM Integration | Phase 6.5 (TASK id not in the confirmed 6.1.8–6.1.16 table) | `llm` pkg, FakeLLM, OpenAIAdapter |
| (Source delivery) | — | TASK 6.6.1, 6.6.2, 6.6.3 | Source packaging / external input design |

> **Two different "6.5"s exist.** In `PHASE6_OVERVIEW.md`, 6.5 = LLM Integration. In
> `AUTOMATION_ENGINE_SPECIFICATION.md` §20, 6.5 = Automation Center UI. This table is the
> disambiguation; both are retained with their original numbers.

---

## 3. Implemented (verified in code + tests)

| TASK | Title | Primary files | Tests |
|---|---|---|---|
| 6.1.1–6.1.6 | Core contracts, registry, workflow models, validation, compiler, executor, state | `src/iso_assistant/automation/**` | `tests/unit/automation/**` |
| 6.1.7.3 | Execution state & persistence observer design | root `TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md` | design doc |
| 6.1.8 | Execution Lifecycle Observer Integration | `automation/execution/observer.py`, `sequential_executor.py`, `services/workflow_persistence_observer.py` | `tests/unit/automation/execution/test_observer_contracts.py`, `tests/unit/test_workflow_persistence.py` |
| 6.1.9 | Automation Service Layer | `services/automation_service.py` | `tests/unit/test_automation_service.py` |
| 6.1.10 | Workflow Persistence & Audit | `services/workflow_persistence_observer.py`, `db/models.py` (runs/nodes), `security/audit_logger.py` | `tests/unit/test_workflow_persistence.py` |
| 6.1.11 | Workflow History Service & Concurrency Safety | `services/workflow_history_service.py`, `automation_service.py` (isolated executor) | `tests/unit/test_workflow_history_and_concurrency.py` |
| 6.1.12 | Automation Center UI Integration | `ui/automation_center.py`, `services/automation_center_service.py` | AppTest-level shell tests, `tests/unit/test_automation_center_service.py` |
| 6.1.13 | First Real ISO Workflow | `automation/workflows/iso27001.py`, `automation/tasks/iso27001/*` | `tests/integration/automation/**`, `tests/unit/automation/tasks/*` |
| 6.1.14 | Workflow Run Recovery & Persistence Reconciliation | `services/workflow_recovery_service.py`, `db/models.py`, `db/connection.py`, observer | `tests/unit/test_workflow_recovery_service.py` |
| 6.1.15 | Documentation Reconciliation & Project Roadmap | `docs/*` (status/roadmap/index/traceability/ADR/guides) | n/a (docs) |
| 6.1.16 | Documentation QA & Repository Cleanup | `docs/*`, `.gitignore` | n/a (docs/cleanup) |
| Phase 6.5 | LLM Integration (TASK id not in confirmed range) | `src/iso_assistant/llm/*` | `tests/unit/llm/*` |
| 6.6.1 / 6.6.3 | Source delivery / external input injection | root `TASK_6.6.1_*`, `TASK_6.6.3_*` | source packaging |

---

## 4. Target (specified, not implemented)

| Spec milestone | Target outcome | Status |
|---|---|---|
| 6.3 (worker runtime) | DB-backed queue, worker CLI, claim/lease/heartbeat/recovery | PLANNED |
| 6.6 | Persisted schedules, domain events / outbox, dedup, trigger security | PLANNED |
| 6.7 | Controlled parallelism, branching/fan-in, approval-resume, per-node timeout | PLANNED |
| 6.8 | Webhooks/connectors (SSRF-safe), trusted plugin packs, external secrets | PLANNED |
| 6.9 | Load limits, backup/restore, worker supervision, runbooks, release checks | PLANNED |
| Phase 2 | DB-backed chunk→finding→evidence pipeline with taxonomy | PLANNED (spec only) |
| Phase 3 | Full gap/risk/SoA acceptance suites | PARTIAL |

---

## 5. Dependencies & next major stages

```
DONE   Core engine (6.1.1–6.1.6)          ─┐
DONE   Observer integration (6.1.8)        ─┤
DONE   Service layer (6.1.9)               ─┼─> DONE  Persistence+Audit (6.1.10)
DONE   Persistence+Audit (6.1.10)          ─┤            │
DONE   History + concurrency (6.1.11)      ─┘            │
DONE   UI integration (6.1.12) ──────────────────────────┤
DONE   First ISO workflow (6.1.13) ──────────────────────┤
DONE   Recovery (6.1.14) ────────────────────────────────┘
                                                          ▼
NEXT   Worker runtime + DB queue (SPEC 6.3)  ── depends on persistence schema (exists)
NEXT   Schedules & domain events (SPEC 6.6)  ── depends on worker runtime
LATER  Parallelism / advanced nodes (6.7)    ── depends on worker + state machine
LATER  External integrations (6.8)           ── depends on stable plugin contracts
LATER  Production hardening (6.9)            ── depends on all above
```

**Critical path:** the persistence schema and recovery model (done) unblock the worker runtime
(6.3), which unblocks schedules (6.6) and parallelism (6.7). No worker/queue exists today, so
schedules and parallel branches cannot be delivered before 6.3.

---

## 6. Open questions for the project owner

1. **Phase 4 / Phase 5 are unspecified.** No `PHASE4_*` / `PHASE5_*` files exist. The only Phase 4/5
   content is the aspirational `README.md` §7. Owner must decide whether to author Phase 4/5 specs or
   formally fold the existing Streamlit pages into a "Phase 4 (partial)" statement. **Do not assume
   Phase 4/5 content.**
2. **"6.5" collision** (LLM vs UI) — confirm the canonical numbering going forward.
3. **Worker runtime ownership** — is 6.3 (queue/worker) in scope for the next milestone, or is the
   synchronous Service-Layer execution the accepted terminal state for now?
4. **Live OpenAI verification** — required before any "LLM quality" claim.

---

## 7. Change log of this roadmap

- Initial unified roadmap created during documentation reconciliation (TASK 6.1.15). Preserves all
  original SPEC/Overview/TASK numbers; adds the cross-reference in §2.