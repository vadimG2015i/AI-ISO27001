# ARCH-01 Universal Core Capability Matrix

> Statuses: IMPLEMENTED (verified in source incl. consumers) · PARTIALLY IMPLEMENTED · DOCUMENTED ONLY · NOT IMPLEMENTED. Evidence abbreviated; full paths in EVIDENCE_INDEX.

| # | Capability | Status | Evidence & limitations |
|---|---|---|---|
| 1 | Application bootstrap | PARTIALLY IMPLEMENTED | Composition exists (`runtime/composition.py`) but ISO-hard-coded (`create_iso27001_runtime:132`); no domain-independent startup. |
| 2 | Domain registration | NOT IMPLEMENTED | No DomainSolution/registry-of-domains; `register_iso27001_tasks:112` + `create_default_registry` (bootstrap) are ISO-only paths. |
| 3 | Domain manifest | DOCUMENTED ONLY | Specified (`platform/PLATFORM_CONTRACTS…` contracts 2–3); no symbol in `src/` (grep-verified in M7.12 audit, re-confirmed by inventory absence). |
| 4 | Shared contracts | IMPLEMENTED | Automation contracts/registry/workflow/execution + `platform/contracts.py` (Identity:26, AuthorizationDecision:56, AuthorizationExtension:80, Runtime:136); consumers: services→automation 25 edges; scanner-protected. Limitation: no DomainManifest type (`Any`). |
| 5 | Extension mechanism | DOCUMENTED ONLY | Design in platform docs; real extension today = copy ISO handler pattern + edit composition (manual). |
| 6 | Authentication | PARTIALLY IMPLEMENTED | Session/token auth mechanics real (`security/authentication.py`, `auth_sessions`); coupled to ISO constants/domain_config; no pluggable authN contract. |
| 7 | Authorization | PARTIALLY IMPLEMENTED | `AuthorizationExtension` protocol + `IsoAuthorizationAdapter` wired in `AutomationService`; transitional default adapter; adapter ignores `Identity`; ISO Permission vocabulary in shared modules. |
| 8 | Tenant/project isolation | PARTIALLY IMPLEMENTED | Project membership isolation enforced in services/UI paths; project = ISO concept; no domain-level isolation. |
| 9 | Persistence | PARTIALLY IMPLEMENTED | SQLAlchemy/SQLite mechanics generic; schema ISO-dominated single models.py (75 tables); no PersistenceAdapter contract (observer protocol only). |
| 10 | Audit | PARTIALLY IMPLEMENTED | Concrete `AuditLogger.log_action:31` works incl. same-transaction audit; ISO `AuditAction` enum; no neutral AuditEvent/AuditSink. |
| 11 | Task execution | IMPLEMENTED | Neutral task contracts + registry + handlers via contracts; ISO handlers are domain adapters over the same contract (consumer-verified in services/automation_service paths). |
| 12 | Workflow execution | IMPLEMENTED | Compiler/validator + `SequentialWorkflowExecutor`; scanner-clean core; persistence via observer. (Sync/sequential only — by accepted design.) |
| 13 | Worker/runtime | PARTIALLY IMPLEMENTED | Worker runtime + queue engineering verified (AUTO-02); vocabulary ISO-coupled; operational acceptance G4–G7 pending; not production-deployed. |
| 14 | File/document infrastructure | PARTIALLY IMPLEMENTED | Ingestion/extraction/storage/dedup implemented; extraction/validator mechanics reusable, classification/semantics ISO-flavored; settings singleton global. |
| 15 | AI/provider abstraction | PARTIALLY IMPLEMENTED | `LLMClient` protocol (`llm/contracts.py:79`) + allowlist; Ollama prod, OpenAI unwired; hard-coded `create_default_analyzer:221`; no ProviderAdapter registration; legacy analyzer global. |
| 16 | Configuration | PARTIALLY IMPLEMENTED | `Settings` (config.py:19) generic-ish; global singleton `:423`; ISO `domain_config` separate but widely imported by shared code. |
| 17 | Observability | PARTIALLY IMPLEMENTED | Audit logs + diagnostics tooling + worker monitor (read-only); no neutral logging/event abstraction; errors propagate via exceptions/observer isolation only. |
| 18 | UI composition | NOT IMPLEMENTED | `ui/` pages hard-import concrete services (33 edges) and DB (23 edges); no DTOs/contribution mechanism. |
| 19 | Domain-specific migrations | DOCUMENTED ONLY | Design intent (P3.3); reality: single global chain v1–v19 in `db/migrations.py`. |
| 20 | Versioning | NOT IMPLEMENTED | No core/contract/domain compatibility rules or version fields (task `get(task_type, version)` signature exists; no policy/artifacts). |
| 21 | Testing | PARTIALLY IMPLEMENTED | Core-adjacent tests exist (automation, platform contracts, architecture scanner); no domain conformance/fake-domain suite; scanner not in CI. |
| 22 | Installation/deployment | PARTIALLY IMPLEMENTED | Install/upgrade/backup guides + tooling exist; single-domain packaging only; production unauthorized (Phase 5 gates). |

**Totals:** IMPLEMENTED 3 · PARTIALLY IMPLEMENTED 11 · DOCUMENTED ONLY 3 · NOT IMPLEMENTED 5 (rows 2, 18, 20 + registration-dependent deployment coherence counted partial; manifest+extension+migrations documented-only). No capability was marked IMPLEMENTED on interface existence alone — each required a consumer path.
