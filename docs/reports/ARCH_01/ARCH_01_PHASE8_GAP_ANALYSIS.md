# ARCH-01 Phase 8 Gap Analysis

Source of truth compared: `docs/architecture/PHASE8_PLATFORM_CORE_SPECIFICATION.md` (DOC-03) vs live source @ `54f0f7b`. Platform design set (9 docs @ `aafa881`) treated as design history.

## 1. Implemented (verified — Phase 8 spec correctly reflects)

- Import-boundary scanner over protected prefixes, empty exceptions (re-run exit 0 in ARCH-01). Spec §2 accurate; note vehicle is pytest/CLI, not CI.
- Six neutral contracts in `platform/contracts.py`; `AuthorizationExtension` wired via `IsoAuthorizationAdapter` with fail-closed behavior; M7.12 executed chain (P0.1.x/P1.2/P2.1/P2.2) closed for boundary scope — **not reopened** (no contradictory evidence found).
- Core execution stack (contracts/registry/compiler/validator/sequential executor/observer protocol) domain-neutral and consumed by domain services.

## 2. Partially implemented (spec accurate; work remains)

- Authorization: transitional per-execution default adapter remains; adapter ignores `Identity` (bound UserContext); `auth_method="unknown"`; no composition-root injection. `Permission` import returned to `automation_service.py` (baseline RUN_ANALYSIS check) — spec §2 already notes this; Core boundary unaffected.
- Contracts freeze (roadmap P1.1): contracts stable, but `tests/unit/contracts/` does not exist (tests under `tests/unit/platform/`).
- RuntimeScope: concrete `AnalyzerRegistry` only; legacy global analyzer retained + still registered (`composition.py:196`), mitigated fail-closed via scope.
- Provider: allowlist + construction-time capture exist; registration mechanism and OpenAI wiring absent.
- Documentation reconciliation (P0.2): DOC-03 canonical consolidation done; legacy docs labeled, not deleted (by design).

## 3. Not implemented (spec §7 correctly lists as PLANNED/DEFERRED)

DomainSolution/DomainManifest/DomainCapability; generic RuntimeScope\<T\>; PersistenceAdapter; AuditEvent/AuditSink; ProviderAdapter registration; domain persistence isolation + per-domain migrations; Application Shell/UI DTOs; lifecycle split (roadmap P1.3, DEFERRED until second consumer); CI enforcement; contract/domain versioning.

## 4. Underspecified in the Phase 8 spec (audit additions)

1. **Vocabulary extraction plan:** spec names constants leakage but gives no staged plan to move Permission/Role/AuditAction vocabularies behind neutral contracts — ARCH-01 adds P8-01.
2. **UI→DB prohibition:** spec targets DTOs (P4.1) but doesn't call out the current 23 UI→db edges as the first extraction step.
3. **Schema ownership mechanics:** spec §7/P3.3 lacks the strangler steps (new neutral tables, dual behavior, cutover per consumer) — supplied in TARGET proposal §7.
4. **Circular pairs:** spec silent; audit F10 lists 5 static pairs needing triage.
5. **Versioning:** spec mentions compatibility as principle only; no semver/compat-matrix proposal — P8-08 must define.

## 5. Conflicts with accepted architecture (must resolve by decision, not by drift)

- Platform proposals 001–005 (PROPOSED) vs accepted decisions 0001–0009: e.g. proposal-005 (CI/ruff enforcement) partially implemented in altered form without acceptance — owner should accept/amend/reject.
- ADR-0010 (sync runtime) PROPOSED while AUTO-02 engineering proceeded on queue/worker design — not a code conflict (sync executor unchanged), but decision hygiene needs closing.
- Roadmap P1.3 lifecycle split vs M7.12 P2.2 deferral-until-second-consumer: keep deferred; do not let Phase 8 spec imply it's scheduled next.

## 6. Owner decisions required

D1: Accept/amend platform proposals 001–005 + ADR-0010. D2: Approve P8-01 vocabulary de-ISO-ing scope. D3: Persistence ownership model (strangler vs schema-per-domain-module). D4: Shell DTO boundary style (service facades vs DTO contracts). D5: CI enforcement venue. D6: Second-domain selection gate (after P8-01…03) — owner only.

## 7. M7.12 & AUTO-02 reconciliation (per audit §9)

M7.12 delivered exactly: scanner, neutral contracts, authz wiring, closure audit. Incomplete vs original roadmap P0–P4 is expected and was never claimed otherwise by P2.2. AUTO-02 delivered queue/worker **engineering** (schema v19, fencing, recovery, runner evidence); G4–G7 operational gates open; neither fact changes core-boundary completeness either way.
