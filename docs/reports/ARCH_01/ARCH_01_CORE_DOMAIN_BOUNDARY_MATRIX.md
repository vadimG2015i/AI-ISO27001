# ARCH-01 Core/Domain Boundary Matrix

> Companion: `ARCH_01_CURRENT_ARCHITECTURE_AS_IS.md` (module map), `ARCH_01_FINDINGS_REGISTER.md` (F-Ids). Scanner re-run in this audit: **OK, exit 0**.

## 1. Layer inventory

| Layer | Contents (verified) | Boundary state |
|---|---|---|
| CORE | `automation/contracts|errors|registry|workflow|execution`, `platform/contracts.py` (contracts), `tools/architecture` scanner | **Enforced** for protected prefixes (AST scanner + pytest; exceptions empty) |
| ISO_DOMAIN | `automation/tasks/iso27001`, `workflows/iso27001`, ~40 `services/*`, `soa/`, ISO tables/enums in `constants.py`+`domain_config.py` | Correctly *outside* protected core; but its vocabulary leaks upward into shared modules |
| APPLICATION_SHELL | `ui/*` (22), `runtime/composition.py`, `automation/bootstrap.py`, CLIs | Not a reusable shell: ISO-bound composition, direct DB/service imports |
| ADAPTERS | `llm/*` adapters, `authorization_adapter.py`, `workflow_persistence_observer.py`, `db/*` mechanics, extractors | Partial: real adapters exist for authz/persistence-observer/LLM; neutral adapter *contracts* missing for persistence/audit/provider |

## 2. Confirmed coupling (direction = actual)

| # | Coupling | Evidence | Severity | Disposition |
|---|---|---|---|---|
| C1 | Shared pkgroot → ISO vocabulary: `security/*`, `worker/runtime.py`, `cli.py`, `backup_cli.py`, `ai/pipeline/service.py` import `constants` and/or `domain_config` | import graph (pkgroot/security/worker importers listed in AS-IS §3) | HIGH (F01) | SPLIT vocabulary into neutral contracts + ISO adapter |
| C2 | Composition → ISO registration hard-coded | `runtime/composition.py:112 register_iso27001_tasks`, `:132 create_iso27001_runtime`, `:174` call site, `:221 create_default_analyzer` | HIGH (F02) | EXTRACT DomainManifest registration |
| C3 | UI → DB internals | 23 ui→db edges; `db.connection` in 15 UI files; `db.models`/`repository` in auth, document_workspace, evidence, compliance_workspace, evidence_to_control | HIGH (F03) | EXTRACT shell DTO/services boundary (P8-06) |
| C4 | UI → concrete domain services | 33 ui→services edges (e.g. automation_center→AutomationCenterService, risk_register→RiskAssessmentService) | HIGH (F03) | EXTRACT (same package) |
| C5 | Services → DB concrete models/repository | 46 services→db edges; normal for monolith, blocks persistence swap | MEDIUM (F06) | REPLACE via PersistenceAdapter (P8-03) |
| C6 | Platform tables inside ISO schema | `workflow_runs:1727`, `workflow_node_runs:1789`, `task_queue:1835`, `task_attempts:1883`, `audit_logs:541` in `db/models.py` | HIGH (F04) | SPLIT ownership map (P8-03), no rewrite now |
| C7 | Audit → ISO enum | `AuditLogger.log_action` + `AuditAction` (`constants.py:354`) | MEDIUM (F05) | EXTRACT AuditEvent contract |
| C8 | Worker → ISO vocab | `worker/runtime.py` imports constants/domain_config | MEDIUM (F13) | EXTRACT via neutral permission/audit contracts |
| C9 | Domain handlers → services/db/llm (allowed) | `automation.tasks.iso27001.backup → services.backup_set_service, db.connection` | INFORMATIONAL (correct direction) | KEEP |
| C10 | Circular pairs ×5 | AS-IS §5 | MEDIUM/LOW (F10) | INVESTIGATE/SPLIT per pair in P8-01 |

## 3. What is genuinely reusable today (VERIFIED FACT)

Task contracts/registry/compiler/validator, sequential executor + persistence-observer protocol, platform neutral contracts (Identity/AuthorizationDecision/AuthorizationExtension/Runtime), import-boundary scanner, LLMClient protocol + allowlist mechanics, AnalyzerRegistry scope mechanics, auth session mechanics (token hashing — implementation reusable, vocabulary not), project-membership isolation mechanics.

## 4. What exists only conceptually (DOCUMENTED ONLY)

DomainSolution/DomainManifest/DomainCapability; PersistenceAdapter; AuditEvent/AuditSink; ProviderAdapter registration; generic RuntimeScope\<T\>; Application Shell DTOs; per-domain migration ownership; contract versioning rules. (Specs: `docs/architecture/platform/*`, consolidated in `PHASE8_PLATFORM_CORE_SPECIFICATION.md` §3/§7.)

## 5. Healthy directions confirmed

Domain→Core consumption (services→automation 25 edges; runtime→automation 8); Core→Domain **absent** inside protected prefixes (scanner exit 0, empty exceptions); observer-error isolation (accepted ADR-0008) keeps persistence failures from breaking execution.
