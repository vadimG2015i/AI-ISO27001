# Phase 8 Specification — Universal Platform Core

> **Consolidated by DOC-03 (2026-12-10).** This is the single Phase 8 specification: AS-IS facts, TO-BE target, implementation plan and acceptance in one place, reconciling the nine Phase B design documents in `platform/` with the executed Milestone 7.12 chain and current code. Nothing here claims proposed items are implemented. Baseline: `feature/milestone-7-10` @ `54f0f7b`; platform design snapshot @ `aafa881` (schema v18 era; current schema v19).

## 1. Purpose and target

Convert the ISO-oriented engine into a reusable platform: **ISO 27001 becomes the first Domain Solution that uses the Core without defining its internal contracts.** Core = automation contracts/executor, platform contracts, composition/runtime abstractions. Domain = ISO tasks, catalog, permissions vocabulary, ISO tables/services. Extension happens via registration (DomainSolution/DomainManifest), adapters (persistence/audit/provider/authorization) and an Application Shell — all specified below, most not yet built.

## 2. AS-IS (factual, DOC-03 verified)

| Item | Fact |
|---|---|
| Import-boundary enforcement | IMPLEMENTED locally: custom AST scanner `tools/architecture/rules.py` + `import_boundary.py`, pytest `test_real_src_tree_is_clean`, CLI exit 0/1/2, `POINT_EXCEPTIONS=()`. **Not CI/ruff/import-linter** (platform ADR-005 proposal altered). Checks protected Core only. |
| Neutral contracts | PARTIALLY: `iso_assistant/platform/contracts.py` — `Identity`, `AuthorizationDecision`, `AuthorizationExtension` (Protocol, `Any` manifest), `TaskRegistryProtocol`, `PersistenceObserver`, `Runtime`. Task/workflow/persistence pre-existing contracts remain in `automation/`. No `tests/unit/contracts/` freeze. |
| AuthorizationExtension | IMPLEMENTED+WIRED: `IsoAuthorizationAdapter` (`security/authorization_adapter.py`), consumed by `AutomationService.authorize_workflow()`; transitional per-execution default adapter still present (documented removal condition). Note: `Permission.RUN_ANALYSIS` baseline check re-entered `automation_service.py` post-7.12 — Core boundary unaffected (service layer unprotected), but old P2.1 "import removed" wording is stale. |
| DomainSolution/DomainManifest/DomainCapability | NOT IMPLEMENTED. Registration hard-coded: `register_iso27001_tasks()`, `create_iso27001_runtime()` (`runtime/composition.py`), `create_default_registry()` (`automation/bootstrap.py`). |
| RuntimeScope\<T\> | NOT IMPLEMENTED generically. Concrete `AnalyzerRegistry` (`runtime/analyzer_registry.py`, ContextVar 3-state, fail-closed) is the predecessor. |
| Legacy analyzer global | PRESENT, mitigated: scope authoritative (active-empty fails closed), legacy `_analyzer` fallback for direct calls; `composition.py` still registers globally. Removal (roadmap P2.3) not met. `settings` singleton also remains. |
| PersistenceAdapter / AuditEvent / AuditSink | NOT IMPLEMENTED. Only `PersistenceObserver` protocol + `DatabasePersistenceObserver`; concrete `AuditLogger.log_action()` with ISO `AuditAction` enum (now schema v19 actions included). |
| ProviderAdapter | NOT a named contract. `LLMClient` protocol + Ollama (prod), OpenAI (unwired), deterministic test client; single allowlist `llm/provider_identity.py`; hard-coded `create_default_analyzer()` switch. |
| Domain persistence isolation | NOT IMPLEMENTED. Single ISO schema (~74 tables + v19 queue tables). |
| Application Shell / UI DTO | NOT IMPLEMENTED. `ui/` imports concrete services; no `platform/shell/dto.py`. |
| Lifecycle split (roadmap P1.3) | NOT DONE. `AutomationService` remains the monolithic bridge; deferred until second consumer (M7.12 P2.2 audit). |

**Milestone 7.12 closed (executed `TASK 7.12.0-P*` chain):** P0.1.x scanner (+hardening, P0.1.6 close), P1.1 analysis/spec, P1.2 neutral contracts, P2.1 authorization wiring, P2.2 closure audit ("CLOSE MILESTONE 7.12" for boundary scope). Residuals accepted there: transitional default adapter, `auth_method="unknown"`, no composition-root injection, scanner walk/symlink limits, CI out of scope, P1.3 deferred.

## 3. TO-BE contracts and extension points

From `platform/PLATFORM_CONTRACTS_AND_EXTENSION_POINTS.md` (14 contracts; 4–9 exist): `DomainSolution`, `DomainManifest`, `DomainCapability` (registration/discovery), `ProviderAdapter` (bound to generalized `RuntimeScope<T>` + single allowlist), `PersistenceAdapter` + neutral `AuditEvent`/`AuditSink` (ISO tables retained by default per platform ADR-003 proposal), `ArtifactReference`, `AuthorizationExtension` (union semantics across domains), Application Shell DTOs as the only UI→core path. Domain registration must be explicit (composition root), catalogs discoverable, provider identity captured in runtime scope, lifecycle interaction only via handlers/scope/observer (`platform/PLATFORM_CORE_BOUNDARIES.md` rules §5). Execution model stays synchronous/sequential/single-process unless a future accepted ADR says otherwise (platform ADR-001 proposal; accepted decisions 0004/0006 in `decisions/`).

## 4. Namespace discipline (mandatory)

- **Roadmap `Pn`**: proposed Platform Migration workstreams (Workstream F). **Executed `TASK 7.12.0-Pn`**: actual M7.12 tasks with shifted meanings (e.g. executed P2.1 = authz wiring ≠ roadmap P2.1 = DomainSolution; executed P2.2 = closure audit ≠ roadmap P2.2 = RuntimeScope). Always cite the full namespace.
- **Platform ADR proposals 001–005** (`platform/ADR_PROPOSALS.md`, all PROPOSED) ≠ **accepted decisions 0001–0009** (`decisions/`) ≠ **ADR-0010** (PROPOSED, synchronous runtime). Never cite bare "ADR-001/005" for platform proposals.

## 5. Decisions status

Accepted (decisions/): 0001 Python-native core, 0002 Core/Service separation, 0003 RBAC outside Core, 0004 sequential execution, 0005 PersistenceObserver, 0006 executor-per-run, 0007 transactional observer, 0008 observer-error isolation, 0009 recovery-without-replay. Proposed: ADR-0010; platform proposals 001 (sync freeze), 002 (DomainSolution only with real 2nd domain — followed de facto), 003 (PersistenceAdapter/AuditEvent), 004 (ProviderAdapter+RuntimeScope), 005 (CI enforcement — implemented in altered local form, ADR never flipped). Owner approval required before treating proposals as decisions.

## 6. Testing strategy

Contract tests per adapter (fake second adapter in tests), import-boundary scanner in pytest (and CI when ADR-005 is accepted), cross-domain isolation tests at Phase 9, regression suite must stay green through every migration step. Validation matrix Q1–Q10 (`platform/ARCHITECTURE_VALIDATION_MATRIX.md`): 7 PASS / 3 PARTIAL at design time — Q2/Q8/Q9 partials map to open P-items above; Q3's "ADR-001 freezes" overstates a PROPOSED item.

## 7. Roadmap P0–P4 reconciled status (authoritative for DOC-03)

| Roadmap ID | Workstream | Reconciled status |
|---|---|---|
| P0.1 | Import-boundary enforcement | IMPLEMENTED (altered form: AST scanner+pytest; CI/ruff variant PLANNED under ADR-005) |
| P0.2 | Documentation reconciliation | IMPLEMENTED WITH LIMITATIONS (DOC-03 canonical consolidation; legacy docs labeled, not deleted) |
| P1.1 | Freeze shared contracts + contract tests | PARTIALLY IMPLEMENTED (contracts stable; `tests/unit/contracts/` absent) |
| P1.2 | Neutral identity/authz; Core stops ISO imports | IMPLEMENTED (as executed P1.2+P2.1; `Identity` not `Principal`) |
| P1.3 | Lifecycle split to `platform/services/workflow_lifecycle.py` | DEFERRED (until second consumer) |
| P2.1 | DomainSolution/DomainManifest + registration | PLANNED (spec only; ADR-002 gate = real second domain) |
| P2.2 | Generalize RuntimeScope\<T\> | PLANNED |
| P2.3 | Remove legacy analyzer global | PLANNED (mitigated only) |
| P3.1 | PersistenceAdapter + AuditEvent | PLANNED |
| P3.2 | ProviderAdapter registration | PLANNED (allowlist exists; registration mechanism absent) |
| P3.3 | Domain persistence isolation | PLANNED (only schema-implicating item; needs migration review) |
| P4.1 | Application Shell / UI DTO boundary | PLANNED |

Execution principles (from roadmap): no rewrite, preserve behavior, separate structural from functional change, stabilize contracts before moving modules.

## 8. Acceptance criteria (Phase 8 exit)

P0–P4 items implemented or formally deferred by owner decision; scanner-enforced boundary incl. UI direction; a test fake domain registers and runs without Core changes (pre-Phase-9 smoke); ISO regression green. Until then Phase 8 = **PARTIALLY IMPLEMENTED** and Phase 9 must not begin mass implementation.
