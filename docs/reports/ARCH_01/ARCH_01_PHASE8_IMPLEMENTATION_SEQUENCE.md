# ARCH-01 Phase 8 Implementation Sequence (proposed packages)

Order follows discovered dependencies (vocabulary/contracts before registration; persistence before shell DTOs complete; fake-domain proof last). Each package: objective · depends · likely modules · risk · acceptance · owner decision?

## P8-01 — Boundary hardening & vocabulary de-ISO-ing
- **Objective:** extend scanner rules to UI→db and shared-vocab directions; move Permission/Role/AuditAction usage behind neutral contracts + ISO adapter mappings; triage 5 circular pairs; remove transitional authz default (inject at composition roots).
- **Depends:** none. **Modules:** `tools/architecture/rules.py`, `constants.py` consumers (`security/*`, `worker/runtime.py`, CLIs), `services/automation_service.py`, `task_queue_service.py`.
- **Risk:** MEDIUM (wide import churn; behavior must not change). **Acceptance:** scanner green incl. new rules; existing authorization/queue tests pass; no core/shared module imports `domain_config`.
- **Owner decision:** YES (D1/D2: approve proposal dispositions + scope).

## P8-02 — Domain manifest & registration
- **Objective:** typed `DomainManifest`/`DomainSolution` contracts; registry/discovery at composition; ISO registers as first pack through the same path (no behavior change).
- **Depends:** P8-01. **Modules:** `platform/contracts.py`, `runtime/composition.py`, `automation/bootstrap.py`, ISO handler registration.
- **Risk:** MEDIUM. **Acceptance:** ISO runtime boots via manifest registration; fake test domain registers in tests without touching ISO code.
- **Owner decision:** YES (D2).

## P8-03 — Persistence & audit contracts + schema ownership map
- **Objective:** `PersistenceAdapter` + neutral `AuditEvent`/`AuditSink`; ownership map implemented as module split with shims; per-owner migration lists composed at bootstrap.
- **Depends:** P8-02. **Modules:** `db/models.py`, `db/migrations.py`, `workflow_persistence_observer.py`, `audit_logger.py`.
- **Risk:** HIGH (schema-adjacent; backup/restore interplay). **Acceptance:** observer/audit behavior identical (tests); ISO chain + core chain apply on fresh DB; backup/restore suites green.
- **Owner decision:** YES (D3).

## P8-04 — Authorization extension completion
- **Objective:** remove transitional default fully; typed manifest in extension signature; union semantics tested with fake second extension.
- **Depends:** P8-02 (typed manifest), P8-01. **Risk:** MEDIUM (security). **Acceptance:** authz tests incl. deny-by-default matrix; no per-execution adapter construction.
- **Owner decision:** NO (within P8-01/02 approvals).

## P8-05 — Provider/runtime generalization
- **Objective:** generic `RuntimeScope<T>`; `ProviderAdapter` registration; remove legacy analyzer global (scope-only after parity tests); wire or formally park OpenAI adapter.
- **Depends:** P8-02. **Modules:** `runtime/analyzer_registry.py`, `composition.py:196/221`, `llm/*`, document_analysis handler.
- **Risk:** MEDIUM. **Acceptance:** scope-only resolution tests; legacy symbols gone; provider allowlist tests green.
- **Owner decision:** NO.

## P8-06 — Application Shell & UI composition
- **Objective:** DTO/facade boundary for pages; navigation contributions from packs; scanner forbids `ui→db.*` and concrete-service imports; fake-domain page contribution test.
- **Depends:** P8-02, P8-03 (DTOs over adapters). **Modules:** `ui/*`, `composition.py`.
- **Risk:** MEDIUM (22 UI modules). **Acceptance:** scanner UI rules green; UI tests pass; POST-01/02 decided & implemented here if owner so directs.
- **Owner decision:** YES (D4 DTO style; POST-01 enforcement point).

## P8-07 — Observability contracts
- **Objective:** neutral log/event emission points aligned with AuditEvent; monitor tooling consumes contracts not ISO tables directly.
- **Depends:** P8-03. **Risk:** LOW. **Acceptance:** monitor/readiness tools green against contract outputs.
- **Owner decision:** NO.

## P8-08 — Versioning & conformance suite
- **Objective:** contract versioning policy + fake-domain conformance suite (registration→execution→authz→audit→isolation) runnable without ISO fixtures.
- **Depends:** P8-02…P8-06. **Risk:** LOW. **Acceptance:** conformance suite green; compat rules documented + tested.
- **Owner decision:** YES (D5 venue: local pytest now, CI later).

## P8-09 — ISO 27001 as Domain Pack (extraction completion)
- **Objective:** ISO handlers/services/schema/UI contributions fully behind pack interfaces; composition contains zero ISO imports except pack registration line.
- **Depends:** P8-01…P8-08. **Risk:** HIGH (largest move; strangler steps with green suites per step). **Acceptance:** scanner proves core+shell ISO-free except pack; full regression green.
- **Owner decision:** NO (execution of approved plan).

## P8-10 — Independent domain conformance proof (pre-Phase-9)
- **Objective:** in tests, register fake domain end-to-end (tasks, permissions, persistence, audit, UI contribution, isolation, removal) with zero core edits — the Phase 9 dress rehearsal.
- **Depends:** P8-09. **Risk:** LOW. **Acceptance:** SECOND_DOMAIN test re-scored PASS/PARTIAL→PASS on file-based evidence.
- **Owner decision:** YES — only now select real second domain (D6).

**Not in Phase 8:** production deployment, scheduler/distributed execution, AUTO-02 G4–G7 operational gates (parallel owner track, Phase 5).
