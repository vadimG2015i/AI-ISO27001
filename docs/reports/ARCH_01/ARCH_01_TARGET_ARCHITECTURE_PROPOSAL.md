# ARCH-01 Target Architecture Proposal (Phase 8)

> Recommendation only — no code changed. Style: **modular monolith** (single Python process/SQLite deployment retained; modules enforce boundaries). Rationale (source-grounded): current execution is synchronous single-process by accepted design (decisions 0004/0006); deployment/ops tooling assumes one host/SQLite; microservices would add distributed-transaction and operations costs with no evidenced requirement. Boundaries are enforced in-process by the existing scanner pattern, extended.

## 1. Layers and responsibilities

| Layer | TO-BE contents | AS-IS today | MIGRATION |
|---|---|---|---|
| Universal Core | Task/workflow contracts, registry, compiler/validator, sequential executor, observer protocol; platform contracts (Identity, Authorization*, Runtime); domain registration/discovery; neutral audit event contract; settings/kernel config | Core parts exist & protected; registration/audit contracts missing | P8-01/P8-02 |
| Domain Packs | ISO pack: handlers, workflows, services, catalog/rules, ISO permissions adapter, ISO audit-action mapping, domain schema module; future packs identical shape | ISO everything monolith-embedded | P8-09 moves ISO behind pack interfaces incrementally |
| Application Shell | Streamlit composition root: auth session, navigation contributions, page hosting, DTO→service calls only | Pages import services+DB directly | P8-06 |
| Adapters | LLM providers, DB persistence adapter(s), audit sink(s), extractors, backup engines | Concrete impls exist; contracts missing | P8-03/P8-05 |

## 2. Contract boundaries (TO-BE)

- `DomainManifest` (typed, replaces `Any`): id, version, capabilities, task/workflow pack refs, `AuthorizationExtension`, persistence ownership declaration, audit mapping.
- `AuthorizationExtension` union semantics: Core queries all registered extensions; unknown permission → deny (current fail-closed preserved).
- `PersistenceAdapter` protocol mediating WorkflowRun/NodeRun/task-queue writes; `AuditEvent` (neutral fields + domain extension payload) → `AuditSink`; ISO `AuditAction` becomes mapping table inside ISO adapter, not core vocabulary.
- `ProviderAdapter` registration under generalized `RuntimeScope<T>`; single allowlist retained; legacy analyzer global removed after scope-only resolution proves out.
- Shell DTOs: pages depend on DTO contracts + application services facades; scanner forbids `ui → db.*` and `ui → concrete domain services` (facades only).

## 3. Persistence & migrations ownership

Domain schema modules own their tables; migration chains per owner (core chain, ISO chain, future pack chains) composed at bootstrap by installed packs. Strangler path: (1) ownership map in code/docs (done in DB assessment), (2) move model classes per group into owner modules with import shims, (3) split migration lists, (4) neutral audit/platform tables to core chain. No big-bang rewrite; each step keeps the single-DB deployment working.

## 4. Versioning & compatibility

Core contracts versioned (major.minor); DomainManifest declares `core_contract_range`; packs tested against contract suite (fake-domain conformance). Breaking core change requires ADR + adapter shims for ISO pack.

## 5. Testing & deployment

Conformance suite: fake minimal domain exercised in CI-less pytest (scanner + contract tests) proving registration→execution→audit→isolation without ISO imports. Deployment unchanged (modular monolith, SQLite) until/unless operational gates (Phase 5) justify otherwise; packs installed by composition configuration, not code edits.

## 6. What explicitly does not change

Synchronous sequential execution model; SQLite single-file deployment; Streamlit shell technology; AUTO-02 queue semantics (ADR-0009 no-replay); accepted decisions 0001–0009. Phase 8 is boundary extraction, not re-architecture of runtime behavior.
