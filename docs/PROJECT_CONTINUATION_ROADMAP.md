# Project Continuation Roadmap — AI-ISO27001

> **DOC-03 (2026-12-10): HISTORICAL POINTER — SUPERSEDED as strategic roadmap by [`MASTER_ROADMAP.md`](MASTER_ROADMAP.md).** Baseline of the text below is `aafa881` (2026-12-05, TASK DOC-01). Content is preserved unchanged for provenance; do not use it as the current plan or status source. Current plan: `MASTER_ROADMAP.md`; current status: `IMPLEMENTATION_STATUS.md`; tasks: `PROJECT_CONTINUATION_BACKLOG.md` (DOC-03 addendum at end).


## 1. Назначение и статус документа

- **Статус документа:** Действующий единый roadmap продолжения работ (reconciled baseline по результатам **TASK DOC-01**).
- **Назначение:** Зафиксировать фактическое, подтверждённое кодом и артефактами состояние проекта `AI-ISO27001`, устранить расхождения между устаревшими статусными документами и кодовой базой, определить зависимости и задать последовательный план дальнейшего развития до подтверждённой приёмки работающей системы.
- **Правило использования:** Исторические отчёты (`docs/reports/*`, `MILESTONE_7_7`, `milestone_7_8`, `TASK_7_9_*`, `MILESTONE_7_10_*`) **не переписываются задним числом** и рассматриваются как исторические свидетельства на момент их создания. Все решения по дальнейшему исполнению принимаются по настоящему документу и связанному backlog ([`PROJECT_CONTINUATION_BACKLOG.md`](PROJECT_CONTINUATION_BACKLOG.md)).

---

## 2. Базовые параметры анализа (текущий checkout)

| Параметр | Фактическое значение на момент аудита |
|---|---|
| Дата анализа | `2026-12-05` |
| Абсолютный путь к репозиторию | `C:\projects\backup\0312\AI-ISO27001` |
| Текущая Git-ветка | `feature/milestone-7-10` |
| Полный HEAD commit | `aafa8817c22e1c8773cb6136a707f8416fd444dc` (`chore: consolidate project work and repository hygiene`) |
| Предыдущий контрольный commit | `66c94f8d1721abc62bd17c7ed06cdea723ffe7ad` (упомянут в отчётах 7.9/7.10.0) |
| Схема БД в коде | `SCHEMA_VERSION = 17`, `len(MIGRATIONS) = 17`, `len(Base.metadata.tables) = 73` (`src/iso_assistant/db/migrations.py`, `models.py`) |
| Рабочее дерево до изменений DOC-01 | 3 unstaged удаления (` D TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md`, ` D TASK_6.6.1_SOURCE_DELIVERY.md`, ` D TASK_6.6.3_SOURCE_PRODUCTION.md` — их содержимое сохранено в commit `aafa8817...`, см. `TASK_7_10_G_FULL_REPOSITORY_COMMIT_REPORT.md`); 100+ untracked артефактов/логов/бэкапов/архивов (`docs/reports/TASK_7_10_G_*`, `TASK_7_10_H_*`, `.log`, `.zip`, `.bak`, `src.zip`, `tatus --short`) |
| Окружение `.venv` | Python `3.13.14`, `pytest 9.2.0`, `ruff 0.17.4`, `streamlit 1.67.0`, `playwright 1.65.2`, `openai 3.46.0`, `httpx 0.28.1` (системный `python` в PATH: `3.14.0`, `pytest 9.2.0`, без streamlit/ruff) |

---

## 3. Executive Summary

Анализ фактического дерева исходного кода (`src/iso_assistant/`, `ui/`, `tests/`) показал **крупный разрыв между реальным кодом и обзорными документами первого уровня** (`README.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/MASTER_ROADMAP.md`, `docs/architecture/DATABASE.md`, `docs/architecture/ARCHITECTURE.md`):

1. **Кодовая база ушла значительно дальше Phase 1 / Phase 6.1.x:** в текущем checkout присутствуют модули **Milestones 7.1–7.10**, включая `DocumentIntelligenceService`, `PassageEvidenceService`, `ComplianceAssessmentService`, `StatementOfApplicabilityService` + `ControlImplementationService`, `RiskAssessmentService` + `RiskGovernanceService`, `AssetInventoryService`, `AssessmentReportService` + `AssessmentReportExportService`, `JourneyOrchestratorService`, полный набор сервисов ISMS Governance 7.9 (`ISMSGovernanceService`, `InternalAuditService`, `CorrectiveActionService`, `ManagementReviewService`, `GovernanceDashboardService`), а также консолидацию Milestone 7.10 (`services/governance_facade.py`, `ai/pipeline/`, `tests/integration/workflow_contracts/test_workflow_contracts.py` и `model_copy`).
2. **В то же время высокая зрелость backend-сервисов не означает подтверждённой UI/E2E-приёмки на живом checkout:**
   - В отчётах 7.7, 7.9 и 7.10 Streamlit, Ruff и браузерные прогоны либо не запускались в контейнерной среде сборки, либо выполнялись на реконструированных snapshot-архивах до/отдельно от текущего консолидированного commit `aafa8817...`.
   - При инспекции исходного кода в рамках DOC-01 выявлены **конкретные реальные дефекты/расхождения в UI и контрактах стыковки**:
     - `ui/compliance_workspace.py:204-206` вызывает `JourneyOrchestratorService.complete_stage` **без `result_refs`**, хотя `validate_stage_completion` для `J4_SCOPE` требует `assessment_id`, а для `J10_REPORT` требует `report_id`;
     - `JourneyOrchestratorService.validate_stage_completion` (`src/iso_assistant/services/journey_orchestrator_service.py:946`) проверяет `classification.status != "COMPLETED"`, тогда как `DocumentIntelligenceService.process_document` (`src/iso_assistant/services/document_intelligence_service.py:65-74, 430, 474`) выставляет `"CLASSIFIED"` / `"NEEDS_REVIEW"` / `"FAILED"`;
     - `JourneyOrchestratorService.validate_stage_completion` (`journey_orchestrator_service.py:1051`) проверяет `latest.approval_status not in ("APPROVED", "REJECTED")`, тогда как `ComplianceAssessmentService.approve_snapshot` (`src/iso_assistant/services/compliance_assessment_service.py:66, 1639`) сохраняет `"APPROVED_HUMAN"`;
     - `ui/compliance_workspace.py:301-302` использует вложенную кнопку (`if H.is_terminal(state) and st.button("Start a new journey"): _render_start_form(...)`), что нарушает жизненный цикл Streamlit rerun;
     - `ui/compliance_workspace_helpers.py:36-38` направляет `J8_HUMAN_REVIEW`, `J9_RISK_TREATMENT`, `J10_REPORT` в `"Automation Center"`, хотя в `ui/navigation.py::NAV_PAGE_TARGETS` уже выделены `"Risk Register"` и `"Reports"`;
     - каталог `ui/pages/` всё ещё содержит legacy-заглушки (`2_📊_Gap_Analysis.py`, `3_🛡️_Risk_Register.py`, `5_📑_Reports_Export.py`) и самостоятельную страницу `4_📋_Statement_of_Applicability.py` (отсутствующую в `MAIN_PAGE_TARGETS`), при этом `.streamlit/config.toml` в репозитории отсутствует;
     - `ui/isms_governance.py`, `ui/isms_governance_extended.py` и `src/iso_assistant/services/isms_governance_service.py` фактически содержат байты двойной UTF-8 кодировки (`â€”`, `â€“`), несмотря на утверждение в историческом `TASK_7_9_FINAL_CLOSURE_REPORT.md` об их очистке;
     - `src/iso_assistant/services/report_service.py` по-прежнему содержит два `NotImplementedError` («Phase 5»), дублируя по имени реальный `assessment_report_service.py` / `assessment_report_export_service.py`.
3. **Необходимая стратегия:** первым шагом является **не написание новых подсистем (worker/queues/Phase 4/5/Milestone 8)** и **не слепое исправление**, а контролируемая живая диагностика UI и контрактов на изолированной временной БД (`UI-01` → `UI-02` → `UI-04`), затем точечное устранение подтверждённых дефектов (`UI-03`), архитектурная сверка Phase 2/3 (`ARCH-01`) и обновление устаревших статусных документов (`DOC-02`).

---

## 4. Сводная таблица состояния Phase 1–6 и Milestone 7.x

Классификация использует строгий словарь статусов DOC-01:
`IMPLEMENTED` · `PARTIALLY IMPLEMENTED` · `IMPLEMENTED, NOT ACCEPTANCE-VERIFIED` · `PLANNED` · `BLOCKED` · `NEEDS RECONCILIATION` · `NOT APPLICABLE / DEFERRED`.

| Направление | Статус DOC-01 | Фактические доказательства (код / тесты / отчёты) | Ключевые ограничения и разрывы |
|---|---|---|---|
| **Phase 1 — Document Ingestion** | `IMPLEMENTED` *(с зафиксированными hardening-пробелами; не production-hardened)* | `src/iso_assistant/security/file_validator.py` (`FileValidator`), `src/iso_assistant/services/document_service.py` (`DocumentService.ingest_document`), `src/iso_assistant/extractors/*`; тесты `tests/unit/test_security.py`, `test_extractors.py`, `test_document_pipeline.py`, `tests/integration/test_pipeline.py` | Эвристический `_scan_for_malware` (3 сигнатуры), нет лимитов ZIP-bomb в `zf.testzip()`, неатомарная связка файл-ФС ↔ БД (есть компенсационная очистка `_cleanup_owned_file`, но нет orphan-reconciliation после краша), нет ACL/шифрования storage/retention. |
| **Phase 2 — Document Intelligence Pipeline** | `NEEDS RECONCILIATION` *(реализованы два параллельных/дополняющих контура, но спецификация помечена `PLANNED`)* | Реализованы: (а) `src/iso_assistant/services/document_intelligence_service.py` (`DocumentIntelligenceService`), `document_taxonomy.py`, `passage_evidence_service.py` (`PassageEvidenceService`), таблицы миграций 2–3; (б) `src/iso_assistant/analysis/engine.py` (`SemanticAnalysisEngine`), `persistence.py`; (в) `src/iso_assistant/ai/pipeline/service.py` (`DocumentPipelineService` v1.0). Тесты: `tests/unit/test_document_intelligence_service.py`, `test_passage_evidence_service.py`, `tests/unit/ai/test_document_pipeline_contract.py`, `tests/unit/analysis/*`, `tests/integration/services/test_document_intelligence_service.py` | `PHASE2_SPECIFICATION.md` и `IMPLEMENTATION_STATUS.md` по-прежнему утверждают, что Phase 2 не реализован. При этом в коде не реализован lease/heartbeat-протокол `AnalysisRun` из `PHASE2_SPECIFICATION.md` §8; контур `analysis/` и контур `document_intelligence_service.py` требуют явной архитектурной сверки (`ARCH-01`). |
| **Phase 3 — Compliance Assessment (Mapping, Gap, Risk, SoA)** | `NEEDS RECONCILIATION` *(доменные сервисы 7.x реализованы поверх ранних заглушек, но docs устарели; остаётся legacy stub)* | Реализованы: `ControlMappingService` (`control_mapping.py`), `GapAnalysisService` (`gap_analysis.py` — `NotImplementedError` убраны), `ComplianceAssessmentService` (`compliance_assessment_service.py`), `FindingsService`, `RiskService`, `RiskAssessmentService` (`risk_assessment_service.py`), `RiskGovernanceService` (`risk_governance_service.py`), `StatementOfApplicabilityService` (`soa/service.py`), `ControlImplementationService` (`soa/implementation_service.py`), `AssessmentReportService` + `AssessmentReportExportService`. Тесты: `tests/unit/services/test_compliance_assessment_service.py`, `test_soa.py`, `test_soa_lifecycle.py`, `tests/integration/test_compliance_assessment_e2e.py`, `test_risk_e2e_journey.py`, `test_soa_assessment_integration.py` | `PHASE3_SPECIFICATION.md`, `MASTER_ROADMAP.md` и `IMPLEMENTATION_STATUS.md` всё ещё описывают заглушки `NotImplementedError`; при этом `services/report_service.py` действительно остаётся заглушкой с `NotImplementedError`; статус `SoA` не вынесен в `ui/navigation.py::MAIN_PAGE_TARGETS`; не закрыты отдельные продуктовые решения из `PHASE3_SPECIFICATION.md` §16. |
| **Phase 4 / Phase 5 (UI & Export/Ops по README)** | `NOT APPLICABLE / DEFERRED` *(отдельные утверждённые спецификации отсутствуют; де-факто функции распределены в UI 6.x/7.x)* | `MASTER_ROADMAP.md` §6, `IMPLEMENTATION_STATUS.md` §5, `PHASE3_SPECIFICATION.md` §3; фактически в репозитории существуют `ui/*` (22 модуля) и `assessment_report_service.py` / `assessment_report_export_service.py`, `backup_*` CLI/UI | Отдельных спецификаций `PHASE4_*` / `PHASE5_*` нет; не следует выдумывать новые фазы без отдельного решения владельца. |
| **Phase 6 — Automation Engine (Core, Tasks, LLM, Service, Recovery)** | `IMPLEMENTED` *(синхронное ядро)* / `PLANNED` *(worker runtime, queue, schedules, parallelism, plugins)* | `src/iso_assistant/automation/*`, `src/iso_assistant/llm/*`, `src/iso_assistant/runtime/composition.py`, `services/automation_service.py`, `services/workflow_persistence_observer.py`, `services/workflow_history_service.py`, `services/workflow_recovery_service.py`, `ui/automation_center.py`. Тесты: `tests/unit/automation/**`, `tests/unit/llm/**`, `tests/unit/test_automation_service.py`, `test_workflow_recovery_service.py`, `tests/integration/automation/**` | `SequentialWorkflowExecutor` выполняет DAG строго синхронно и последовательно; `RetryPolicy` задекларирован в `contracts.py`, но не исполняется; нет DB-очереди, worker CLI, lease/heartbeat, расписаний, domain events/outbox; live OpenAI API не верифицирован (`tests/integration/llm_live/` требует `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1`). |
| **Milestone 7.1–7.5 (Intelligence, Evidence, Assessment, SoA, Risk Governance)** | `IMPLEMENTED, NOT ACCEPTANCE-VERIFIED` *(на текущем commit `aafa8817...` с живым UI)* | Модули и миграции 2–11 в `src/iso_assistant/db/migrations.py`, сервисы и UI (`document_workspace.py`, `evidence.py`, `control_monitoring.py`, `risk_register.py`, `assessment_reports.py`) | Исторический регресс в `TASK_7_9_FINAL_CLOSURE_REPORT.md` и `TASK_7_10_0` относится к pre-`aafa8817` состоянию без live Streamlit UI acceptance. |
| **Milestone 7.6 — Asset Inventory & Workspace Journey (J1–J10)** | `PARTIALLY IMPLEMENTED` *(backend/tests есть, но UI-стыковка и статусы J3/J4/J8/J10 дефектны)* | `AssetInventoryService` + `ui/asset_inventory.py` (миграция 12); `JourneyOrchestratorService` (`journey_orchestrator_service.py`, миграция 13) + `ui/compliance_workspace.py` + `tests/integration/compliance_workspace/*` | **Подтверждены кодом 5 проблем:** (1) `ui/compliance_workspace.py` не передаёт `result_refs` (блокирует J4/J10); (2) J3 проверяет `"COMPLETED"` вместо `"CLASSIFIED"`; (3) J8 проверяет `"APPROVED"`/`"REJECTED"` вместо `"APPROVED_HUMAN"`/`"REJECTED_HUMAN"`; (4) вложенная кнопка перезапуска journey; (5) `STAGE_PAGE` ведёт J8–J10 на `"Automation Center"`. UI-тесты проверяют лишь пустое состояние и helpers. |
| **Milestone 7.7 — Navigation, Project Context & Acceptance Baseline** | `IMPLEMENTED, NOT ACCEPTANCE-VERIFIED` | `ui/navigation.py` (`MAIN_PAGE_TARGETS`, `NAV_PAGE_TARGETS`, `PROJECT_SCOPED_STATE_KEYS`, `resolve_renderer`), `services/project_service.py`, `ui/auth.py::run_app`, миграция 14–15 | В отчёте 7.7 принят `ACCEPTED WITH LIMITATIONS` (остаточные риски `D2-b` динамических ключей виджетов и отсутствие живого Streamlit/Playwright-прогона в той среде); legacy-страницы `ui/pages/*` всё ещё лежат в репозитории без `.streamlit/config.toml`. |
| **Milestone 7.8 — Quality, Traceability & Audit Hardening** | `IMPLEMENTED, NOT ACCEPTANCE-VERIFIED` | `src/iso_assistant/verification/*`, `AuditLogger` (`security/audit_logger.py`), миграция 14–15, отчёты `docs/reports/milestone_7_8/*` | Принят `ACCEPTED WITH LIMITATIONS`: `RA-01` (живая браузерная/AppTest приёмка), `RA-02` (99 точек `AuditLogger` проверены статически, не fault-injection), `RA-03` (полный регресс после финального 7.8.5 патча покрыт позднее 7.9, но до `7.10`). |
| **Milestone 7.9 — Operational ISMS Cycle** | `IMPLEMENTED, NOT ACCEPTANCE-VERIFIED` | `isms_governance_service.py`, `internal_audit_service.py`, `corrective_action_service.py`, `management_review_service.py`, `governance_dashboard_service.py`, миграции 16–17, `ui/isms_governance.py`, `ui/isms_governance_extended.py`, тесты `tests/unit/governance/*` | Остаточные действия `MILESTONE_7_9_RESIDUAL_ACTIONS.md` (`R-04`..`R-10`): живая Streamlit-приёмка (`R-07`) не выполнялась; в коде 3 файлов сохранилась двойная кодировка UTF-8 (`â€”`, `â€“`); deep links дашборда и экспорт отчётов 7.9 отложены (`R-08`, `R-10`). |
| **Milestone 7.10 — Consolidation & Contract Hardening (7.10.1–7.10.4)** | `IMPLEMENTED, NOT ACCEPTANCE-VERIFIED` | `services/governance_facade.py` (7.10.1), `ai/pipeline/{contracts,service}.py` (7.10.2), `tests/integration/workflow_contracts/test_workflow_contracts.py` (7.10.3), удаление `.copy(update=...)` → `model_copy` (7.10.4) | В текущем checkout **все 4 slice фактически присутствуют**, однако отчёты 7.10 основаны на реконструированном snapshot без установленного Streamlit (`11 skipped`) и Ruff, а также без живого UI/browser-прогона на текущем `aafa8817...`. |

---

## 5. Подтверждённые достижения

Ниже перечислены достижения, **подтверждённые прямым чтением исходного кода и структуры тестов в текущем checkout (`aafa8817...`)**:

1. **Единая точка входа, диспетчеризация и изоляция проекта в UI:**
   - `ui/app.py` настраивает `sys.path` и запускает `ui/auth.py::run_app`.
   - `ui/auth.py::run_app` выполняет `resolve_trusted_session()`, перепроверяет проект через `get_valid_selected_project(trusted)` и диспетчеризирует 15 страниц через `ui/navigation.py::resolve_renderer(..., MAIN_PAGE_TARGETS)` и `ui/runtime.py::execute_page(...)` (без хардкодных веток).
   - `ui/navigation.py::PROJECT_SCOPED_STATE_KEYS` очищает 30+ ключей выбора/кэша при переключении проекта.
2. **Полная схема БД v17 (73 таблицы) и аддитивные миграции:**
   - `src/iso_assistant/db/migrations.py` содержит 17 зарегистрированных миграций (`SCHEMA_VERSION = 17`), от `1 baseline` до `17 isms_governance_operations`, включая `document_intelligence` (2), `passage_evidence` (3), `assessment_snapshots` (4–6), `soa_lifecycle` (7), `control_implementation` (8), `risk_*` (9–11), `asset_inventory` (12), `journey_orchestration` (13), `project_uniqueness`/`project_index_dedup` (14–15), `isms_objectives_and_measurements` (16), `isms_governance_operations` (17).
   - `Base.metadata.tables` в текущем checkout насчитывает 73 таблицы.
3. **Реализованная сервисная основа по всей цепочке ISO 27001:**
   - **Ingestion & Extraction:** `FileValidator`, `DocumentService`, `ExtractorFactory` (`pdfplumber`/`pypdf`, `python-docx`, `openpyxl`).
   - **Document Intelligence & Pipeline v1.0:** `DocumentIntelligenceService` (классификация, секционирование, пассажная сегментация, лексический поиск), `PassageEvidenceService` (provenance с проверкой `CURRENT`/`STALE`/`MISSING`, review `PROPOSED`/`ACCEPTED`/`REJECTED`), `DocumentPipelineService` (`ai/pipeline/service.py`, `DOCUMENT_PIPELINE_CONTRACT_VERSION = "1.0"`, частичное завершение `PARTIAL` с сохранением `document_id` для доиндексации).
   - **Compliance Assessment, Risk & SoA:** `ComplianceAssessmentService` (неизменяемые `AssessmentSnapshot`, `criterion_set`, fingerprint-валидация, запрет `NON_COMPLIANT` без подтверждённого противоречия), `GapAnalysisService`, `RiskAssessmentService` + `RiskGovernanceService`, `StatementOfApplicabilityService` (93 контроля, версионный SoA lifecycle) + `ControlImplementationService`, `AssetInventoryService`.
   - **Reporting & Snapshot Export:** `AssessmentReportService` (неизменяемые снимки отчётов) и `AssessmentReportExportService`.
   - **Operational ISMS Cycle (7.9) + Facade (7.10.1):** `GovernanceServiceFacade` (`governance_services`) объединяет `ISMSGovernanceService`, `InternalAuditService`, `CorrectiveActionService`, `ManagementReviewService`, `GovernanceDashboardService`; `ui/isms_governance.py` и `ui/isms_governance_extended.py` импортируют фасад.
   - **Automation Engine (Core + Service + Recovery):** `TaskRegistry`, `WorkflowValidator`, `WorkflowCompiler`, `SequentialWorkflowExecutor`, `AutomationService`, `DatabasePersistenceObserver`, `WorkflowHistoryService`, `WorkflowRecoveryService`, `AutomationCenterService`, `ISO_DOCUMENT_PROCESSING_WORKFLOW` (`v2.0.0`).
   - **Pydantic v2 cleanup (7.10.4):** поиск по `src/` и `tests/` подтвердил 0 вхождений `.copy(update=`.

---

## 6. Ограничения и непроверенные области

1. **Отсутствие живой UI- и браузерной приёмки на текущем checkout (`aafa8817...`):**
   - Несмотря на то что в `.venv` установлены `streamlit 1.67.0`, `playwright 1.65.2`, `ruff 0.17.4`, `pytest 9.2.0`, в текущем checkout **не выполнялись** ни живой запуск `ui/app.py`, ни полный прогон `pytest`, ни `test_workflow_contracts.py` со Streamlit (ранее 11 проверок `resolve_renderer` пропускались), ни Playwright-тесты (`tests/integration/browser/*`).
2. **Подтверждённые дефекты стыковки Workspace Journey (J1–J10):**
   - `ui/compliance_workspace.py:204-206` вызывает `Svc.complete_stage` без `result_refs` — в UI невозможно передать `assessment_id` на J4 и `report_id` на J10.
   - `journey_orchestrator_service.py:946` ожидает `classification.status == "COMPLETED"`, тогда как `DocumentIntelligenceService` записывает `"CLASSIFIED"` / `"NEEDS_REVIEW"` / `"FAILED"` (при этом `test_full_journey.py:44` искусственно сидирует `status="COMPLETED"`!).
   - `journey_orchestrator_service.py:1051` ожидает `latest.approval_status in ("APPROVED", "REJECTED")`, тогда как `ComplianceAssessmentService.approve_snapshot` записывает `"APPROVED_HUMAN"` (а `test_full_journey.py:97` искусственно сидирует `approval_status="APPROVED"`!).
   - `ui/compliance_workspace.py:301-302` содержит вложенную кнопку запуска нового journey после терминального статуса.
   - `ui/compliance_workspace_helpers.py:36-38` ведёт J8–J10 в `"Automation Center"` вместо профильных страниц `"Risk Register"` / `"Reports"`.
3. **Разрывы навигации и устаревшие страницы Streamlit:**
   - Каталог `ui/pages/` содержит 6 legacy-файлов (включая заглушки `2_📊_Gap_Analysis.py`, `3_🛡️_Risk_Register.py`, `5_📑_Reports_Export.py` и отдельную страницу `4_📋_Statement_of_Applicability.py`), а `.streamlit/config.toml` отсутствует — необходимо проверить в живом Streamlit-запуске (`UI-01`), отображается ли встроенное multipage-меню и как доступна SoA-страница.
   - `ui/findings_review.py` доступен только как вкладка внутри `ui/automation_center.py`, а `StatementOfApplicability` не включён в `ui/navigation.py::MAIN_PAGE_TARGETS`.
4. **Двойная UTF-8 кодировка (mojibake) в модулях 7.9:**
   - В `src/iso_assistant/services/isms_governance_service.py`, `ui/isms_governance.py` и `ui/isms_governance_extended.py` присутствуют байты `\xc3\xa2\xe2\x82\xac` (`â€”`, `â€“`).
5. **Phase 1 hardening-ограничения:**
   - `FileValidator._scan_for_malware` — эвристика из 3 байтовых шаблонов (не антивирус); `zf.testzip()` не ограничивает коэффициент сжатия/распакованный объём (ZIP bomb); при краше процесса между записью файла (`open(..., "xb")`) и `db.commit()` возможен orphan-файл в `data/uploads/`; отсутствуют storage ACL, шифрование at-rest и автоматическая политика retention/удаления файлов.
6. **Неверифицированные AI/LLM области:**
   - Живые вызовы OpenAI (`tests/integration/llm_live/`) и реальное качество LLM-ответов не проверялись (офлайн-регресс работает на `FakeLLMClient`).
   - В `src/iso_assistant/` сосуществуют две AI-абстракции: `iso_assistant.ai` (`Mock`/`Ollama` + `ai/pipeline`) и `iso_assistant.llm` (`LLMClient`/`FakeLLMClient`/`OpenAIAdapter`).
7. **Артефакты рабочего дерева:**
   - 3 root-документа (`TASK_6.1.7.3_*`, `TASK_6.6.1_*`, `TASK_6.6.3_*`) удалены в рабочей копии (` D`), но закоммичены в `aafa8817...`; в рабочей копии лежат 100+ незакоммиченных `.log`/`.bak`/`.zip` файлов (`TASK_7_10_G_APPENDIX_B_excluded_files.md`).

---

## 7. Устаревшие и противоречивые документы

| Документ | Выявленное противоречие / устаревание | Требуемое действие |
|---|---|---|
| `README.md` | Утверждает (§1, §7), что Phase 2 «specified; not implemented» и Phase 3 «implementation pending»; не отражает Milestones 7.1–7.10, схему БД v17 и актуальные UI-маршруты | Добавить обновление в scope задачи **`DOC-02`** (после UI-приёмки и `ARCH-01`) |
| `docs/IMPLEMENTATION_STATUS.md` | Описывает только ранний snapshot Phase 1–3 и Phase 6 (`TASK 6.1.8–6.1.14`); утверждает, что Phase 2 `PLANNED`, Report export без тестов, а Phase 3 — узкие unit-тесты; отсутствуют все модули Milestones 7.1–7.10; §6 ссылается на `httpx` как неустановленный (в `.venv` он установлен) | Добавлен banner со ссылкой на roadmap в рамках DOC-01; полное обновление — **`DOC-02`** |
| `docs/MASTER_ROADMAP.md` | Отражает только Phase 6 (`6.0–6.9`, `TASK 6.1.x`) и называет Phase 2 `PLANNED (spec only)`, Phase 3 `PARTIAL`, полностью пропуская Milestones 7.1–7.10 | Добавлен banner со ссылкой на roadmap в рамках DOC-01; полное обновление — **`DOC-02`** |
| `docs/REQUIREMENTS_TRACEABILITY.md` | Покрывает только Phase 6 (`AC-1..12`, `ISO-1..6`, `LLM-1..6`, `SVC/PER/HIS`), не покрывает требования 7.1–7.10 | Обновить в **`DOC-02`** |
| `docs/ACCEPTANCE_MATRIX.md` | Зафиксирован на Milestone 6.4.7 (`2026-11-28`); не отражает матрицы приёмки 7.7, 7.8, 7.9, 7.10 | Консолидировать/ссылаться в **`DOC-02`** |
| `docs/architecture/ARCHITECTURE.md` | Заголовок и примечания устарели на состоянии Phase 1 + Phase 6.1.x (`2026-11-08` + reconciliation 6.1.15); не отражает архитектуру 7.1–7.10 и `ui/navigation.py` | Согласовать в **`ARCH-01`** / **`DOC-02`** |
| `docs/architecture/DATABASE.md` | Описывает только таблицы Phase 1 и «планируемые» таблицы Phase 2 (`analysis_runs` и т.д.), а также «отключённые миграции», тогда как в коде `SCHEMA_VERSION = 17` и 73 таблицы с реестром `MIGRATIONS` | Согласовать в **`ARCH-01`** / **`DOC-02`** |
| `docs/architecture/PHASE2_SPECIFICATION.md` | Помечена «Не реализовано в исходном коде»; описывает lease/heartbeat-модель `analysis_runs`, тогда как реально в 7.1–7.2 и 7.10 реализованы `DocumentIntelligenceService`, `PassageEvidenceService` и `DocumentPipelineService` v1.0 (плюс `analysis/engine.py`) | Сверить код vs спецификацию в **`ARCH-01`** |
| `docs/architecture/PHASE3_SPECIFICATION.md` | §2 описывает `GapAnalysisService`, `RiskService`, `SoA` как заглушки с `NotImplementedError`, хотя в 7.3–7.5/7.8 они реализованы (и добавлены `ComplianceAssessmentService`, `RiskAssessmentService`, `RiskGovernanceService`, `ControlImplementationService`); при этом `report_service.py` остался заглушкой | Сверить код vs спецификацию и закрыть/подтвердить §16 в **`ARCH-01`** |
| `docs/MILESTONE_7_PRODUCT_ROADMAP.md` | Устаревший planning baseline от `2026-11-28` (`Task 7.0.0`): перечисляет как отсутствующие уже реализованные в 7.1–7.7 компоненты (classification, passage retrieval, SoA service, Risk/Reports в `NAV_PAGE_TARGETS`) | Сохранить как исторический baseline; статус перенесён в настоящий roadmap |
| `docs/MILESTONE_7_10_ROADMAP.md` и `reports/MILESTONE_7_10_*` | Статус «against reconstructed 7.9 snapshot; live-checkout compatibility remains to be confirmed» — фактически код уже интегрирован в commit `aafa8817...`, но live UI/Ruff/full regression в `.venv` не подтверждены | Сохранить как исторический отчёт; закрыть через **`UI-01`**, **`UI-04`** |
| `docs/reports/TASK_7_9_FINAL_CLOSURE_REPORT.md` | §8 утверждает «free of mojibake» для 3 файлов 7.9, тогда как проверка байтов в текущем checkout показывает `\xc3\xa2\xe2\x82\xac` во всех трёх файлах | Зафиксировано в DOC-01; исправление строк — в **`UI-03`** после **`UI-01`** |

---

## 8. Приоритеты дальнейшей работы

1. **Приоритет 1 (Немедленный):** Подтвердить фактическую работоспособность живого приложения в `.venv` на изолированной временной БД: запуск `ui/app.py`, авторизация, переключение проектов, навигация `MAIN_PAGE_TARGETS`, поведение `ui/pages/*` и `Statement of Applicability`, а также сквозная проверка Workspace Journey J1–J10 (`UI-01` → `UI-02` → `UI-04`).
2. **Приоритет 2 (После диагностики):** Точечное исправление только подтверждённых дефектов (`UI-03`), включая стыковку J3/J4/J8/J10, вложенную кнопку перезапуска journey, доступность `SoA` / маршруты `STAGE_PAGE`, легаси-заглушки `ui/pages/*` и двойную UTF-8 кодировку в UI/сервисе 7.9.
3. **Приоритет 3 (Параллельно или сразу после UI-диагностики):** Архитектурная сверка Phase 2 и Phase 3 (`ARCH-01`) — зафиксировать реальные границы между `analysis/`, `document_intelligence_service.py`, `ai/pipeline/`, `gap_analysis.py` vs `compliance_assessment_service.py`, судьбу заглушки `report_service.py` и открытые решения `PHASE3_SPECIFICATION.md` §16.
4. **Приоритет 4 (После приёмки и сверки):** Обновление обзорной и статусной документации (`DOC-02`: `README.md`, `IMPLEMENTATION_STATUS.md`, `MASTER_ROADMAP.md`, `REQUIREMENTS_TRACEABILITY.md`, `DATABASE.md`, `ARCHITECTURE.md`, `ACCEPTANCE_MATRIX.md`).
5. **Приоритет 5 (Hardening по приоритетности):** Приоритизация и устранение подтверждённых security/integrity-пробелов Phase 1 (`SEC-01`: ZIP-bomb лимиты, orphan-file reconciliation, политика антивируса/ACL/retention).
6. **Приоритет 6 (Осознанное продуктовое решение):** Отдельное решение по развитию Automation Engine (`AUTO-01`) — нужен ли worker runtime / DB-очередь / расписания или синхронной модели достаточно для целевого сценария.

---

## 9. Зависимости между направлениями

```text
[DOC-01: Roadmap & Backlog (текущая задача)]
        │
        ├──► [UI-01: Live UI Bring-Up & Architecture Acceptance]  (ПЕРВАЯ ЗАДАЧА)
        │           │
        │           ├──► [UI-02: Workspace Journey J1–J10 UI Acceptance]
        │           │           │
        │           │           └──► [UI-03: Targeted UI Remediation] (только подтверждённые дефекты UI-01/02)
        │           │                       │
        │           └──► [UI-04: 12 Workflow Boundary + Live Env Acceptance]
        │                                   │
        ├──► [ARCH-01: Phase 2/3 Architecture-to-Code Reconciliation]
        │                                   │
        └───────────────────────────────────┴──► [DOC-02: Reconciliation устаревших docs]
                                                        │
                                                        ├──► [SEC-01: Phase 1 Security Gaps Prioritization & Hardening]
                                                        └──► [AUTO-01: Automation Worker/Runtime Decision Gate]
```

Ключевые инварианты зависимостей:
- **UI-приёмка (`UI-01`, `UI-02`) строго предшествует исправлениям (`UI-03`):** сначала полный реестр подтверждённых runtime-симптомов на изолированной БД, затем точечный патч и повторная проверка.
- **`ARCH-01` предшествует любому новому коду в Phase 2/3** и обновлению архитектурных разделов в `DOC-02`.
- **`DOC-02` выполняется после `UI-01`, `UI-02`, `UI-04`, `ARCH-01`** (и с учётом итогов `UI-03`), чтобы обновлённые документы опирались на реальные результаты приёмки в текущем checkout, а не на догадки.
- **`AUTO-01` — решение, а не реализация:** никакой worker runtime, DB-очередь или планировщик не стартуют без зафиксированной продуктовой потребности.

---

## 10. Последовательный план исполнения

| Шаг | Задача | Основной результат |
|---|---|---|
| 1 | **`UI-01`** *(TASK 7.10.UI-01)* — Live UI Bring-Up & Architecture Acceptance | Безопасный запуск `ui/app.py` на изолированной временной БД, проверка входа, project switch, всех страниц `MAIN_PAGE_TARGETS`, `ui/pages/*` и фиксация дефектов без правок кода. |
| 2 | **`UI-02`** — Workspace Journey J1–J10 UI Acceptance | Сквозная проверка J1–J10 в `ui/compliance_workspace.py` (AppTest + браузерный/интерактивный сценарий), подтверждение/дополнение дефектов `result_refs`, J3, J8, перезапуска и переходов. |
| 3 | **`UI-04`** — 12 Workflow Boundary Acceptance | Прогон `tests/integration/workflow_contracts/test_workflow_contracts.py` и `tests/integration/ui/*` в живом `.venv` (без skip на Streamlit), оценка покрытия границ vs реальных потоков W01–W12. |
| 4 | **`ARCH-01`** — Phase 2/3 Architecture-to-Code Reconciliation | Протокол сверки `PHASE2_SPECIFICATION.md` / `PHASE3_SPECIFICATION.md` с кодом (`analysis/`, `document_intelligence_service.py`, `ai/pipeline/`, `compliance_assessment_service.py`, `report_service.py`), матрица решений по §16 Phase 3. |
| 5 | **`UI-03`** — Targeted UI Remediation | Точечное исправление только подтверждённых дефектов из `UI-01`/`UI-02`/`UI-04` + повторная верификация и закрытие UI-вопросов. |
| 6 | **`DOC-02`** — Обновление устаревших roadmap/status/index документов | Синхронизация `README.md`, `IMPLEMENTATION_STATUS.md`, `MASTER_ROADMAP.md`, `REQUIREMENTS_TRACEABILITY.md`, `DATABASE.md`, `ARCHITECTURE.md`, `ACCEPTANCE_MATRIX.md` по подтверждённым фактам. |
| 7 | **`SEC-01`** — Приоритизация и проверка ingestion security gaps | Инвентаризация и приоритизация пробелов Phase 1 (`FileValidator` ZIP-bomb, orphan-file reconciliation, ACL/encryption/retention, heuristic scan policy) с планом внедрения критичных мер. |
| 8 | **`AUTO-01`** — Решение о необходимости worker runtime и развития Automation Engine | ADR / решение владельца о целесообразности DB-очереди, worker CLI, `RetryPolicy`, расписаний и event outbox на основе фактических нагрузок и требований продукта. |

---

## 11. Критерии завершения ключевых этапов

1. **Этап UI-верификации (`UI-01`, `UI-02`, `UI-04`):**
   - Приложение `ui/app.py` запускается в `.venv` против изолированной временной БД с применёнными миграциями 1–17;
   - рабочая `data/app.db` не затронута, реальные AI/API-вызовы не выполнялись;
   - для каждой страницы `MAIN_PAGE_TARGETS`, legacy `ui/pages/*`, стадий J1–J10 и 12 workflow W01–W12 зафиксирован явный статус (`PASS` / `FAIL` / `BLOCKED`) с воспроизводимыми шагами и логами.
2. **Этап стабилизации UI (`UI-03`):**
   - Все критические и блокирующие дефекты из `UI-01`/`UI-02` исправлены и повторно прогнаны в Streamlit AppTest/браузере;
   - полный сквозной сценарий J1–J10 проходится через UI без ручных костылей в БД;
   - Ruff по изменённым файлам чист; регрессионные тесты зелёные.
3. **Этап архитектурной и документационной согласованности (`ARCH-01`, `DOC-02`):**
   - Нет ни одного «официально запланированного» документа, противоречащего реально работающему коду 7.1–7.10;
   - зафиксирована судьба `report_service.py`, `analysis/` vs `document_intelligence_service.py`, и открытых вопросов `PHASE3_SPECIFICATION.md` §16.
4. **Этап hardening и стратегического решения (`SEC-01`, `AUTO-01`):**
   - Риски ingestion классифицированы по критичности с чётким разделением «код» vs «deployment controls»;
   - принято документированное решение по `AUTO-01` без преждевременного усложнения архитектуры.

---

## 12. Что пока не следует реализовывать

До завершения этапов `UI-01`–`UI-04`, `ARCH-01` и явного решения владельца продукта **запрещено начинать**:

1. **Worker runtime, DB-очередь задач, claim/lease-поллинг и фоновые воркеры** (`AUTOMATION_ENGINE_SPECIFICATION.md` §6.3, `PHASE2_SPECIFICATION.md` §8) — отсутствуют подтверждённая нагрузка и решение `AUTO-01`.
2. **Расписания, domain events / outbox и триггеры** (`SPEC` §6.6) — зависят от `AUTO-01` и worker runtime.
3. **Параллельное выполнение узлов DAG, fan-in и внешние plugin packs / webhooks** (`SPEC` §6.7–6.8) — преждевременно.
4. **Переписывание Phase 2 или Phase 3 «с нуля»** либо создание «нового движка» вместо существующих `DocumentIntelligenceService`, `PassageEvidenceService`, `ComplianceAssessmentService`, `RiskAssessmentService`, `StatementOfApplicabilityService`.
5. **Обязательные live OpenAI / внешние LLM вызовы в CI**, внедрение векторных БД/эмбеддингов или OCR-конвейера без отдельного продуктового решения.
6. **Консолидацию 19 таблиц governance (`C5` из `TASK_7_10_0`)** — высокий риск разрушения миграций при отсутствии подтверждённой проблемы.
7. **Выдумывание «Phase 4 / Phase 5» спецификаций или «Milestone 8»** без решения владельца проекта.
8. **Автоматический `git commit` / `git push` или очистку untracked-файлов пользователя** без явной авторизации.

---

## 13. Правила обновления roadmap по итогам каждой задачи

После завершения любой задачи из [`PROJECT_CONTINUATION_BACKLOG.md`](PROJECT_CONTINUATION_BACKLOG.md) исполнитель обязан:

1. Обновить статус соответствующего направления в §4 и §10 настоящего документа, указывая **дату, ветку, HEAD commit** и конкретные файлы/команды/результаты тестов.
2. Не удалять и не переписывать исторические отчёты; при расхождении с прежними выводами добавлять датированную запись об изменении статуса.
3. Не переносить статус с unit-тестов или headless-заглушек на браузерную/UI-приёмку; всегда разделять уровни доказательств (код / unit / integration / UI AppTest / browser E2E / production readiness).
4. Новые обнаруженные дефекты оформлять как уточнение scope `UI-03` или отдельную задачу в `PROJECT_CONTINUATION_BACKLOG.md`, не расширяя неконтролируемо текущую задачу.

---

## 14. Ссылки на первичные спецификации и acceptance reports

- **Backlog исполнения:** [`PROJECT_CONTINUATION_BACKLOG.md`](PROJECT_CONTINUATION_BACKLOG.md)
- **Индекс и обзоры:** [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md), [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md), [`MASTER_ROADMAP.md`](MASTER_ROADMAP.md), [`REQUIREMENTS_TRACEABILITY.md`](REQUIREMENTS_TRACEABILITY.md), [`ACCEPTANCE_MATRIX.md`](ACCEPTANCE_MATRIX.md)
- **Фазовые спецификации и архитектура:**
  - [`architecture/ARCHITECTURE.md`](architecture/ARCHITECTURE.md), [`architecture/DATABASE.md`](architecture/DATABASE.md), [`architecture/SECURITY.md`](architecture/SECURITY.md), [`architecture/TESTING.md`](architecture/TESTING.md)
  - [`architecture/PHASE1_SPECIFICATION.md`](architecture/PHASE1_SPECIFICATION.md), [`architecture/PHASE2_SPECIFICATION.md`](architecture/PHASE2_SPECIFICATION.md), [`architecture/PHASE3_SPECIFICATION.md`](architecture/PHASE3_SPECIFICATION.md)
  - [`architecture/PHASE6_OVERVIEW.md`](architecture/PHASE6_OVERVIEW.md), [`architecture/AUTOMATION_ENGINE_SPECIFICATION.md`](architecture/AUTOMATION_ENGINE_SPECIFICATION.md)
- **Milestone 7.x архитектура и отчёты:**
  - [`MILESTONE_7_PRODUCT_ROADMAP.md`](MILESTONE_7_PRODUCT_ROADMAP.md), [`architecture/WORKSPACE_JOURNEY_ARCHITECTURE.md`](architecture/WORKSPACE_JOURNEY_ARCHITECTURE.md), [`architecture/WORKSPACE_JOURNEY_CONTRACTS.md`](architecture/WORKSPACE_JOURNEY_CONTRACTS.md)
  - [`reports/TASK_7_6_CONSOLIDATED_AUDIT_REPORT.md`](reports/TASK_7_6_CONSOLIDATED_AUDIT_REPORT.md), [`reports/MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md`](reports/MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md), [`reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md`](reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md)
  - [`reports/milestone_7_8/MILESTONE_7_8_FINAL_ACCEPTANCE_MATRIX.md`](reports/milestone_7_8/MILESTONE_7_8_FINAL_ACCEPTANCE_MATRIX.md), [`reports/milestone_7_8/MILESTONE_7_8_RESIDUAL_ACTIONS.md`](reports/milestone_7_8/MILESTONE_7_8_RESIDUAL_ACTIONS.md)
  - [`MILESTONE_7_9_PRODUCT_ROADMAP.md`](MILESTONE_7_9_PRODUCT_ROADMAP.md), [`architecture/MILESTONE_7_9_ISMS_GOVERNANCE_ARCHITECTURE.md`](architecture/MILESTONE_7_9_ISMS_GOVERNANCE_ARCHITECTURE.md), [`reports/MILESTONE_7_9_FINAL_ACCEPTANCE_MATRIX.md`](reports/MILESTONE_7_9_FINAL_ACCEPTANCE_MATRIX.md), [`reports/MILESTONE_7_9_RESIDUAL_ACTIONS.md`](reports/MILESTONE_7_9_RESIDUAL_ACTIONS.md), [`reports/TASK_7_9_FINAL_CLOSURE_REPORT.md`](reports/TASK_7_9_FINAL_CLOSURE_REPORT.md)
  - [`MILESTONE_7_10_ROADMAP.md`](MILESTONE_7_10_ROADMAP.md), [`architecture/MILESTONE_7_10_ARCHITECTURE.md`](architecture/MILESTONE_7_10_ARCHITECTURE.md), [`reports/TASK_7_10_0_PRODUCT_ARCHITECTURE_ASSESSMENT.md`](reports/TASK_7_10_0_PRODUCT_ARCHITECTURE_ASSESSMENT.md), [`reports/MILESTONE_7_10_IMPLEMENTATION_REPORT.md`](reports/MILESTONE_7_10_IMPLEMENTATION_REPORT.md), [`reports/MILESTONE_7_10_ACCEPTANCE_MATRIX.md`](reports/MILESTONE_7_10_ACCEPTANCE_MATRIX.md), [`reports/TASK_7_10_G_FULL_REPOSITORY_COMMIT_REPORT.md`](reports/TASK_7_10_G_FULL_REPOSITORY_COMMIT_REPORT.md), [`reports/TASK_7_10_H_GITHUB_PUBLISH_REPORT.md`](reports/TASK_7_10_H_GITHUB_PUBLISH_REPORT.md)
- **Пакет аудита DOC-01:** [`reports/DOC_01/DOC_01_COMPLETION_REPORT.md`](reports/DOC_01/DOC_01_COMPLETION_REPORT.md)
