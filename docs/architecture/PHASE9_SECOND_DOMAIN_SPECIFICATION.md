# Phase 9 Specification — Second Domain Proof

> **Created by DOC-03 (2026-12-10).** Target specification only — **no second domain exists or is selected**. Baseline: `feature/milestone-7-10` @ `54f0f7b`. Selecting the domain is an **owner decision**; engineering must not choose it. Depends on Phase 8 exit criteria (`PHASE8_PLATFORM_CORE_SPECIFICATION.md` §8).

## 1. Purpose

Prove (or refute) platform universality: a second real Domain Solution registers and operates **without modifying Core** (`automation/` contracts/executor, `platform/contracts.py` neutral surface). Passing this phase is the only legitimate basis for calling the platform "universal"; afterwards, further industries are Domain Packs, not new phases.

## 2. Domain selection criteria (owner decision input)

| Criterion | Requirement |
|---|---|
| Real users & documents | Genuine workflows/documents, not a toy demo |
| Distinct rules | Domain rules that cannot be expressed as ISO configuration |
| Own authorization needs | At least one permission concept not in ISO vocabulary (tests AuthorizationExtension union) |
| Own persistence | Domain-owned tables/ownership map exercisable (tests P3.3) |
| Own providers | At least one non-default provider path or deterministic test provider (tests P3.2) |
| Audit needs | Domain events mappable to neutral AuditEvent when available (P3.1) |
| Shell scenarios | End-to-end user journeys via Application Shell DTOs (P4.1) |

Candidate industries (e.g. other management-system standards, regulatory reporting) are **not approved** and are not ranked here — that is the owner's decision record to create.

## 3. Domain Solution contract (TO-BE, from Phase 8 spec)

A Domain Solution provides: `DomainManifest` (id, capabilities, task/workflow packs, authorization extension, persistence ownership declaration), domain task handlers implementing neutral task contracts, domain workflow definitions passing the standard validator/compiler, an `AuthorizationExtension` implementation, persistence via the declared adapter/ownership, audit events via the audit abstraction, provider selection via registered `ProviderAdapter`s within runtime scope. Registration occurs only in the composition root; Core code must not import the domain (scanner-enforced).

## 4. Isolation requirements

Data isolation (domain tables/namespaces, no cross-domain joins except through declared contracts), test isolation (domain suites runnable without ISO fixtures), failure isolation (domain handler errors cannot corrupt Core execution state; observer isolation per accepted ADR-0008), authorization isolation (domain permissions evaluated by its extension; unknown → deny).

## 5. Acceptance criteria (exit)

1. Second domain registered with **zero Core diffs** (git evidence: changes confined to domain modules, composition registration, tests).
2. Domain workflow packs compile/execute/history/recovery through unchanged Core paths.
3. Authorization extension union verified (ISO + domain permissions; fail-closed unknowns).
4. Persistence ownership + audit events verified; no ISO-table leakage.
5. User scenarios pass through Application Shell.
6. Cross-domain tests + **ISO regression suite green**.
7. Import-boundary scanner green incl. new domain direction checks.

## 6. Risks and mitigations

Premature generalization from a single example (mitigation: ADR-002 gate — build DomainSolution only with the real second domain); lowest-common-denominator contracts (mitigation: domain-specific packs stay domain-side); schema coupling (P3.3 migration review before domain tables land); schedule pressure to fake the proof with an ISO clone (mitigation: §2 distinctness criteria).

## 7. Implementation plan (after owner selection)

(1) Domain selection decision record. (2) Manifest + packs skeleton with contract tests. (3) Persistence/audit/provider adapters as needed (Phase 8 P-items pulled forward only if truly required, via decision record). (4) Shell journeys + isolation tests. (5) Regression + universality report. Status until then: **PLANNED**.
