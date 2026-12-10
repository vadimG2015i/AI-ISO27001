# ARCH-01 Current Architecture AS-IS

> Read-only audit evidence. Method: AST static inventory of 214 Python modules (`src/` 169, `ui/` 22, `tools/` 10, tests excluded from module count but inspected by reference), 723 internal import edges, DB model/migration parse, read-only import-boundary scanner run. Full per-module table: `ARCH_01_APPENDIX_MODULE_INVENTORY_P01/P02.txt`. Labels: **VERIFIED FACT** = directly observed in source; **INFERENCE** = reasoned from evidence.

## 1. Repository/module map (VERIFIED FACT)

- `src/iso_assistant/` package root modules include: `config.py` (Settings), `constants.py` (ISO enums/permissions), `domain_config.py`, `cli.py`, `backup_cli.py`, `db/` (models/migrations/connection/repository), `security/` (authentication, authorization_adapter, audit_logger, bootstrap, user_management), `services/` (44 modules: assessment/risk/SoA/assets/governance/backup/automation/task-queue), `automation/` (contracts, registry, workflow/, execution/, tasks/iso27001/, workflows/iso27001/, bootstrap), `platform/` (contracts.py only + `__init__`), `runtime/` (composition.py, analyzer_registry.py), `llm/` (contracts, adapters, provider_identity), `worker/` (runtime/cli), `analysis/`, `ai/`, `extractors/`, `soa/`, `verification/`.
- `ui/` — 22 Streamlit page/helper modules (app entry, auth, workspace, evidence, risk, SoA, automation center, backup/restore, governance…).
- `tools/` — `architecture/` (boundary scanner), `worker/` (safe-venv/runner/monitor tooling).
- Total inventoried: **214 modules, 72,939 lines**; `db/models.py` defines **75 tables**; `SCHEMA_VERSION = 19`, migrations 1–19 sequential (`db/migrations.py`).

## 2. Actual dependency direction (VERIFIED FACT, static import graph)

Group edge counts (internal imports): services→pkgroot 136, services→services 95, services→db 46, services→security 22, services→automation 25; ui→services 33, ui→db 23, ui→pkgroot 43, ui→security 5; automation→automation 38, automation→pkgroot 6; runtime→automation 8; security→db 5; platform→automation 1.

```
ui (Streamlit) ──33──> services (concrete) ──46──> db (SQLite/SQLAlchemy)
     │  └──23──> db.connection/models/repository   │  ▲
     └──43──> pkgroot (config/constants/domain_config)│  │
services ──25──> automation CORE ──(protected, scanner-clean)
services ──22──> security (auth/audit) ──> pkgroot constants x domain_config x
runtime/composition ──> automation + ISO registration (hard-coded)
llm ──> llm (protocol + Ollama/OpenAI/deterministic adapters)
worker/runtime ──> pkgroot constants/domain_config (ISO vocabulary)
```

**VERIFIED FACT:** the dominant direction is `SHELL → concrete DOMAIN services → DB/infra`, with Core consumed by services (25 edges). The idealized `Shell → Domain/Core → Adapters` holds only for the protected automation/platform core. UI skips the service boundary to DB internals in 15 files.

## 3. Significant module classification (VERIFIED FACT unless noted)

| Path | Main symbols | Class | Responsibilities / domain assumptions |
|---|---|---|---|
| `src/iso_assistant/automation/contracts.py` | task contracts | SHARED_CONTRACT | Neutral task ctx/input/output contract |
| `src/iso_assistant/automation/registry.py`, `workflow/`, `execution/` (SequentialWorkflowExecutor, compiler/validator, PersistenceObserver protocol in `execution/observer.py:52`) | registry/compiler/executor | CORE | Domain-neutral compile/execute/persist-observer lifecycle; scanner-protected |
| `src/iso_assistant/automation/errors.py` | core errors | CORE | Neutral error types |
| `src/iso_assistant/automation/tasks/iso27001/*`, `workflows/iso27001/*` | ISO handlers (document_analysis, extraction, backup, llm analyzer…) | ISO_DOMAIN | Domain adapters; import services/db/llm/analysis — allowed direction, outside protected core |
| `src/iso_assistant/automation/bootstrap.py` | `create_default_registry()` | MIXED | Composition helper hard-coding ISO registration entry |
| `src/iso_assistant/platform/contracts.py` (`Identity:26`, `AuthorizationDecision:56`, `AuthorizationExtension:80`, `TaskRegistryProtocol:106`, `Runtime:136`) | neutral contracts | SHARED_CONTRACT | 6 neutral contracts; `manifest: Any` (no DomainManifest type) |
| `src/iso_assistant/constants.py` (`UserRole:79`, `Permission:88`, `ROLE_PERMISSIONS:118`, `AuditAction:354`, ISO statuses) | enums/vocab | ISO_DOMAIN | **Shared-location leakage:** top-level module imported by security/worker/CLI |
| `src/iso_assistant/domain_config.py` | ISO config values | ISO_DOMAIN | Imported by security/ai/cli/worker |
| `src/iso_assistant/config.py` (`Settings:19`, `settings = Settings():423`) | app settings | MIXED | Generic settings + global mutable singleton consumed everywhere |
| `src/iso_assistant/security/authentication.py` | session/token auth | MIXED | Real authN (hashed tokens, sessions) but ISO constants/domain_config coupled |
| `src/iso_assistant/security/authorization_adapter.py` | `IsoAuthorizationAdapter` | ADAPTER | Sole ISO Permission mapping; ignores `Identity` (bound UserContext); fail-closed |
| `src/iso_assistant/security/audit_logger.py` (`AuditLogger.log_action:31`) | audit writer | MIXED | Writes `AuditLog` with ISO `AuditAction` enum; same-transaction participation |
| `src/iso_assistant/services/automation_service.py` | `AutomationService.authorize_workflow()` | MIXED | Auth bridge + execution + queue coordination; circular pair with task_queue_service |
| `src/iso_assistant/services/task_queue_service.py`, `task_queue_recovery_service.py` | queue claim/lease/recovery | MIXED | Generic queue mechanics + ISO audit actions/permissions |
| `src/iso_assistant/services/workflow_persistence_observer.py` | `DatabasePersistenceObserver:79` | ADAPTER | Sole persistence observer impl; writes WorkflowRun/NodeRun/AuditLog |
| `src/iso_assistant/services/*` (assessment, risk, SoA, assets, governance, backup…) | domain services | ISO_DOMAIN | All ISO business logic; numbering ~40 modules |
| `src/iso_assistant/db/models.py` (75 tables), `migrations.py` (v1–19), `connection.py`, `repository.py` | schema/session | MIXED | Infrastructure mechanics generic; schema/content ISO-dominated single schema |
| `src/iso_assistant/runtime/composition.py` (`register_iso27001_tasks:112`, `create_iso27001_runtime:132`, `register_analyzer:196` call, `create_default_analyzer:221`) | composition root | APPLICATION_SHELL (ISO-bound) | Hard-coded ISO registration + provider switch + legacy global registration |
| `src/iso_assistant/runtime/analyzer_registry.py` | `AnalyzerRegistry`, `use_runtime_registry` | CORE (concrete predecessor) | ContextVar scope, fail-closed empty; not generic RuntimeScope |
| `src/iso_assistant/llm/contracts.py` (`LLMClient:79`), `provider_identity.py`, adapters | provider protocol/adapters | SHARED_CONTRACT + ADAPTER | Ollama prod; OpenAI unwired; allowlist single-switch |
| `src/iso_assistant/worker/runtime.py`, `worker/cli.py` | worker execution | MIXED | Generic loop/fencing + ISO constants/domain_config vocabulary |
| `ui/*.py` (22) | pages | APPLICATION_SHELL | Streamlit pages; direct services+db imports; no DTOs |
| `tools/architecture/rules.py` + `import_boundary.py` | scanner | CORE (tooling) | AST enforcement over protected prefixes; pytest+CLI, not CI |
| `tools/worker/*.py/ps1` | ops tooling | ADAPTER | Safe-venv, runner, monitor (read-only), rehearsal |

Counts: CORE 21 · SHARED_CONTRACT 4 · ISO_DOMAIN 62 · APPLICATION_SHELL 22 · ADAPTER 15 · MIXED 47 · UNCLEAR 43 (mostly small leaves/appendix-adjacent modules under pkgroot subpackages not individually dispositioned — INVESTIGATE in P8-01).

## 4. Entry points & bootstrap (VERIFIED FACT)

No HTTP API. Entry surfaces: Streamlit `ui/app.py`; CLIs (`iso_assistant.cli`, `backup_cli`, `iso-assistant-worker`); composition via `runtime/composition.py` (`create_iso27001_runtime`), `automation/bootstrap.py` (`create_default_registry`). Bootstrap is **not domain-independent**: creating the runtime inherently registers ISO tasks and the ISO analyzer (legacy global + scope). **INFERENCE:** adding a domain today means editing composition/bootstrap — i.e., core-adjacent code.

## 5. Circular pairs (VERIFIED FACT, static)

5 bidirectional pairs: `automation_service ↔ task_queue_service`; `execution.observer ↔ execution.state`; `soa.implementation_service ↔ soa.service`; `verification.regression ↔ verification.result`; `backup_operations_service ↔ backup_restore_app_service`. (Static pairs may include TYPE_CHECKING/lazy imports — impact varies; see F10.)

## 6. Duplication (VERIFIED FACT)

Legacy analyzer resolution duplicates scope logic (global `_analyzer` in `automation/tasks/iso27001/document_analysis.py` + `AnalyzerRegistry` scope; composition registers both). Authorization evaluated in service layer (`require_trusted_context` + `RUN_ANALYSIS` baseline) **and** via extension — intentional defense-in-depth per M7.12, but transitional default construction duplicates wiring responsibility.
