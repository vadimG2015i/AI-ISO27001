# Project Continuation Backlog — AI-ISO27001

**Основание:** [`PROJECT_CONTINUATION_ROADMAP.md`](PROJECT_CONTINUATION_ROADMAP.md) и отчёт аудита [`reports/DOC_01/DOC_01_COMPLETION_REPORT.md`](reports/DOC_01/DOC_01_COMPLETION_REPORT.md).
**Базовый checkout:** ветка `feature/milestone-7-10`, HEAD `aafa8817c22e1c8773cb6136a707f8416fd444dc` (`2026-12-05`).
**Правило нумерации:** искусственные номера новых Milestone (например, «Milestone 8») и неподтверждённые фазы не вводятся.

---

## 1. Решения по кандидатным направлениям DOC-01

| Кандидат | Решение | Порядок | Краткое обоснование |
|---|---|---|---|
| **UI-01** (`TASK 7.10.UI-01`) | **Включить в ближайший план (№1)** | Шаг 1 | Единственный безопасный способ проверить живую сборку `ui/app.py` в Windows `.venv` на изолированной БД и закрыть пробелы приёмки 7.7/7.8/7.9/7.10 без преждевременных правок кода. |
| **UI-02** | **Включить в ближайший план (№2)** | Шаг 2 | Код `ui/compliance_workspace.py` и `journey_orchestrator_service.py` уже содержит подтверждённые нестыковки (отсутствующие `result_refs`, `COMPLETED` vs `CLASSIFIED`, `APPROVED` vs `APPROVED_HUMAN`, вложенная кнопка); необходима полная трассировка J1–J10 на уровне UI до начала правок. |
| **UI-04** | **Включить в ближайший план (№3)** | Шаг 3 | В `.venv` установлен `streamlit 1.67.0` — 11 ранее пропущенных проверок `resolve_renderer` в `test_workflow_contracts.py` теперь можно выполнить реально и сопоставить boundary-покрытие с живым UI. |
| **ARCH-01** | **Включить в ближайший план (№4)** | Шаг 4 | Устраняет острое расхождение между `PHASE2_SPECIFICATION.md` / `PHASE3_SPECIFICATION.md` / `analysis/` / `report_service.py` и реально реализованными модулями 7.x без повторной реализации сервисов. |
| **UI-03** | **Включить после выполнения зависимостей (`UI-01`, `UI-02`, `UI-04`)** | Шаг 5 | Исправления допустимы строго по подтверждённому списку дефектов (`result_refs`, J3/J8 статусы, вложенная кнопка, `STAGE_PAGE` / `SoA` / `ui/pages/` и mojibake 7.9), без смешивания диагностики и ремонта. |
| **DOC-02** | **Включить после выполнения зависимостей (`UI-01`, `UI-02`, `UI-04`, `ARCH-01`, `UI-03`)** | Шаг 6 | Обновляет `README.md`, `IMPLEMENTATION_STATUS.md`, `MASTER_ROADMAP.md`, `REQUIREMENTS_TRACEABILITY.md`, `DATABASE.md`, `ARCHITECTURE.md`, `ACCEPTANCE_MATRIX.md` только на основе фактической приёмки. |
| **SEC-01** | **Включить после функциональной UI-стабилизации (hardening-этап)** | Шаг 7 | Пробелы Phase 1 (`FileValidator` ZIP-bomb, orphan-file reconciliation, политика сканирования/ACL/retention) реальны, но не блокируют UI-диагностику на изолированной БД; требуют риск-приоритизации. |
| **AUTO-01** | **Отложить до закрытия UI/ARCH; оформить как decision gate** | Шаг 8 | Синхронный `AutomationService` покрывает текущие сценарии; переход к worker runtime, DB-очереди и расписаниям требует подтверждённой продуктовой потребности, а не автоматического старта разработки. |

---

## 2. Граф зависимостей и правила последовательности

```text
UI-01 (Live UI Bring-Up & Architecture Acceptance)
  ├──► UI-02 (Workspace Journey J1–J10 UI Acceptance)
  │       │
  │       └──► UI-03 (Targeted UI Remediation)
  │               ▲
  └──► UI-04 (12 Workflow Boundary Acceptance) ───┘
                                                  │
ARCH-01 (Phase 2/3 Architecture Reconciliation) ──┴──► DOC-02 (Update Stale Docs)
                                                            │
                                                            ├──► SEC-01 (Ingestion Security Gaps)
                                                            └──► AUTO-01 (Worker Runtime Decision)
```

Обязательные ограничения порядка:
1. Диагностика (`UI-01`, `UI-02`, `UI-04`) **не смешивается** с исправлениями (`UI-03`).
2. Архитектурная сверка (`ARCH-01`) **предшествует** любым доработкам Phase 2/3.
3. Обновление документации (`DOC-02`) **не фиксирует** неподтверждённые предположения до завершения `UI-01`/`UI-02`/`UI-04`/`ARCH-01`.
4. `AUTO-01` — решение о необходимости, а **не** задача на внедрение очереди/воркера.

---

## 3. Детализированные карточки задач

### UI-01 (`TASK 7.10.UI-01`) — Live UI Bring-Up & Architecture Acceptance

- **ID:** `UI-01` (алиас: `TASK 7.10.UI-01`)
- **Название:** Живой запуск UI, проверка архитектуры навигации и приёмка базовых страниц
- **Цель:** Проверить фактическую работоспособность Streamlit-приложения `ui/app.py` в текущем Windows `.venv` против изолированной временной БД и зафиксировать реальный список доступных/недоступных страниц и UI-дефектов.
- **Обоснование и подтверждённый источник:**
  - `MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md` §11 (`streamlit`/`playwright` не были доступны);
  - `MILESTONE_7_9_RESIDUAL_ACTIONS.md` (`R-07` — реальная Streamlit-приёмка открыта);
  - `MILESTONE_7_10_ACCEPTANCE_MATRIX.md` (11 проверок renderer пропущены);
  - кодовая инспекция DOC-01: наличие `ui/pages/` с заглушками `2_📊_Gap_Analysis.py`, `3_🛡️_Risk_Register.py`, `5_📑_Reports_Export.py`, отсутствие `.streamlit/config.toml`, отсутствие `StatementOfApplicability` в `ui/navigation.py::MAIN_PAGE_TARGETS`, mojibake в `ui/isms_governance*.py`.
- **Scope:**
  - Создание изолированной временной БД SQLite (копия/новая БД в `%TEMP%`) и прогон миграций 1–17 без касания `data/app.db`;
  - Запуск `streamlit run ui/app.py` (без внешних AI/API-вызовов, на `mock`/`FakeLLM` или без AI);
  - Проверка входа (`ui/auth.py::render_login_screen`), выбора и переключения проекта (`render_project_selector`, очистка `PROJECT_SCOPED_STATE_KEYS`);
  - Smoke-обход всех 15 страниц из `MAIN_PAGE_TARGETS` (`Dashboard`, `Compliance Workspace`, `Evidence`, `Document Workspace`, `Control Monitoring`, `Asset Inventory`, `Automation Center`, `ISMS Governance`, `ISO Controls`, `Gap Analysis`, `Risk Register`, `Reports`, `Backup & Restore`, `Data Integrity`, `Settings`);
  - Проверка видимости/поведения legacy `ui/pages/*` в боковом меню Streamlit и доступности SoA UI;
  - Фиксация ошибок, traceback, пустых/сломанных состояний и проблем кодировки.
- **Что не входит в scope:**
  - Исправление найденных дефектов, изменение кода `src/` или `ui/`, создание миграций;
  - Прогон полного J1–J10 сценария (вынесено в `UI-02`);
  - Вызовы реального OpenAI API, операции над рабочей `data/app.db`, `git commit`/`push`.
- **Зависимости:** `DOC-01` (выполнена).
- **Необходимые проверки:**
  - Логи старта Streamlit и stderr/console ошибок без секретов;
  - Smoke-прогон `tests/integration/test_task_05_6a_streamlit_shell.py`, `tests/integration/ui/test_navigation_ui.py`, `tests/integration/ui/test_project_switch_isolation_apptest.py`, `tests/integration/ui/test_create_project_ui.py` (если применимо без правки кода);
  - Ручная/скриптовая проверка рендера каждой страницы в браузере (или Playwright smoke при наличии бинарников) с фиксацией скриншотов/логов.
- **Критерии приёмки:**
  - Приложение запускается на изолированной БД с миграциями 1–17, рабочая `data/app.db` не изменялась;
  - Для каждой из 15 страниц `MAIN_PAGE_TARGETS` и legacy `ui/pages/*` зафиксирован статус (`PASS` / `FAIL` / `DEGRADED`) и точная причина при отказе;
  - Проверены отсутствие утечки контекста при переключении проекта и отсутствие реальных сетевых AI-вызовов;
  - Оформлен формальный дефект-реестр для последующей задачи `UI-03`.
- **Требуемые отчётные артефакты:** `docs/reports/UI_01/UI_01_COMPLETION_REPORT.md`, матрица состояния страниц, воспроизводимые логи запуска (без секретов) и SHA-256 манифест.
- **Блокирующие условия:** Отсутствие свободного локального порта для Streamlit, повреждение виртуального окружения `.venv`, либо попытка запуска против рабочей БД вместо изолированной.
- **Рекомендуемый порядок исполнения:** **Шаг 1 (выполнять первой сразу после DOC-01).**

---

### UI-02 — Workspace Journey J1–J10 UI Acceptance

- **ID:** `UI-02`
- **Название:** Приёмка пользовательского сценария Workspace Journey J1–J10 в UI
- **Цель:** Проверить сквозное прохождение всех этапов `J1–J10` через `ui/compliance_workspace.py` и связанные экраны, зафиксировав все подтверждённые и скрытые блокеры цепочки.
- **Обоснование и подтверждённый источник:**
  - При инспекции DOC-01 выявлены прямые расхождения между backend-сервисами и UI:
    - `ui/compliance_workspace.py:204-206` не передаёт `result_refs` при вызове `Svc.complete_stage`;
    - `journey_orchestrator_service.py:946` ждёт `"COMPLETED"` вместо `"CLASSIFIED"` (`document_intelligence_service.py:430, 474`);
    - `journey_orchestrator_service.py:1051` ждёт `"APPROVED"`/`"REJECTED"` вместо `"APPROVED_HUMAN"`/`"REJECTED_HUMAN"` (`compliance_assessment_service.py:66, 1639`);
    - `ui/compliance_workspace.py:301-302` использует вложенную кнопку для перезапуска нового journey;
    - `ui/compliance_workspace_helpers.py:36-38` ведёт `J8–J10` в `"Automation Center"`.
  - Существующие UI-тесты (`tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py` и `tests/integration/ui/test_compliance_workspace.py`) проверяют только пустой state (`None, None`) и чистые helper-функции.
- **Scope:**
  - Пошаговая проверка в UI (на изолированной временной БД) каждого перехода J1 → J2 → J3 → J4 → J5 → J6 → J7 → J8 → J9 (skip/path) → J10;
  - Проверка паузы/возобновления/отмены/восстановления (`pause`, `resume`, `cancel`, `recover`) и RBAC-разграничения человеческих шлюзов (J6, J8);
  - Проверка точности навигационных переходов (`Open <page>`) и сохранения `workspace_document_id`.
- **Что не входит в scope:**
  - Правки `ui/compliance_workspace.py`, `journey_orchestrator_service.py` или тестов;
  - Настройка живого LLM-провайдера.
- **Зависимости:** `UI-01`.
- **Необходимые проверки:**
  - Интерактивный/браузерный или Streamlit `AppTest` прогон J1–J10 с реальными вызовами `DocumentService`, `DocumentIntelligenceService`, `PassageEvidenceService`, `ComplianceAssessmentService`, `AssessmentReportService` на изолированной БД;
  - Сопоставление фактического поведения каждого этапа с `WORKSPACE_JOURNEY_ARCHITECTURE.md` и `WORKSPACE_JOURNEY_CONTRACTS.md`.
- **Критерии приёмки:**
  - Каждый из этапов J1–J10 проверен в реальном UI-потоке и имеет однозначный вердикт (`PASS` / `FAIL` с точным traceback/сообщением об ошибке);
  - Все подтверждённые и вновь выявленные дефекты задокументированы для `UI-03` с привязкой к строкам кода.
- **Требуемые отчётные артефакты:** `docs/reports/UI_02/UI_02_COMPLETION_REPORT.md`, таблица J1–J10 pass/fail, подтверждённый список дефектов для `UI-03`.
- **Блокирующие условия:** Неработающий базовый запуск UI (`UI-01`).
- **Рекомендуемый порядок исполнения:** **Шаг 2 (сразу после `UI-01`).**

---

### UI-04 — 12 Workflow Boundary Acceptance

- **ID:** `UI-04`
- **Название:** Проверка 12 контрактных границ workflow (W01–W12) и их фактического UI/сервисного покрытия
- **Цель:** Выполнить контрактную приёмку W01–W12 в полном Windows `.venv` (включая ранее пропущенные проверки рендереров Streamlit) и чётко разграничить покрытие «вызываемая граница» от реального сквозного выполнения сценариев.
- **Обоснование и подтверждённый источник:**
  - `docs/architecture/TASK_7_10_3_WORKFLOW_CONTRACTS.md` и `tests/integration/workflow_contracts/test_workflow_contracts.py`;
  - `MILESTONE_7_10_ACCEPTANCE_MATRIX.md` (11 проверок `test_streamlit_registry_resolves_real_renderer_when_available` были `SKIPPED` из-за отсутствия Streamlit);
  - В `.venv` установлен `streamlit 1.67.0`.
- **Scope:**
  - Запуск `tests/integration/workflow_contracts/test_workflow_contracts.py` и `tests/unit/ui/test_navigation_targets.py` в `.venv`;
  - Проверка всех 12 границ W01–W12 на совпадение с результатами живого обхода `UI-01` (включая W05 `Gap Analysis`, W08/W09 `ISMS Governance`, W11/W12 `Backup & Restore` / `Data Integrity`, а также пробел покрытия SoA).
- **Что не входит в scope:**
  - Рефакторинг сервисов или переработка навигации (выносится в `UI-03` при подтверждении дефекта);
  - Подмена browser E2E контрактным тестом границ.
- **Зависимости:** `UI-01`.
- **Необходимые проверки:**
  - `pytest` на `tests/integration/workflow_contracts/test_workflow_contracts.py` с 0 skipped;
  - Сопоставление каждого из W01–W12 с результатами `UI-01` и существующими integration-тестами.
- **Критерии приёмки:**
  - Все 11 ранее пропущенных проверок `resolve_renderer` выполнены в `.venv` и зафиксированы с точным выводом;
  - Для каждого W01–W12 отдельно указаны уровни доказательств: backend callable / page target / renderer execution / live data flow.
- **Требуемые отчётные артефакты:** `docs/reports/UI_04/UI_04_COMPLETION_REPORT.md` с таблицей W01–W12 по 4 уровням проверки.
- **Блокирующие условия:** Отказ окружения `.venv` запускать Streamlit-тесты.
- **Рекомендуемый порядок исполнения:** **Шаг 3 (после `UI-01`, может идти сразу после или параллельно с `UI-02`).**

---

### ARCH-01 — Phase 2/3 Architecture-to-Code Reconciliation

- **ID:** `ARCH-01`
- **Название:** Архитектурная сверка спецификаций Phase 2 и Phase 3 с фактической кодовой базой
- **Цель:** Устранить противоречия между `PHASE2_SPECIFICATION.md`, `PHASE3_SPECIFICATION.md` и фактически реализованными модулями 6.x/7.x, зафиксировав каноническую модель контуров без дублирования сервисов.
- **Обоснование и подтверждённый источник:**
  - `PHASE2_SPECIFICATION.md` помечена «Не реализовано», описывает lease/heartbeat `AnalysisRun`; в коде есть 3 связанных контура: `analysis/` (`SemanticAnalysisEngine`), `services/document_intelligence_service.py` + `passage_evidence_service.py` и `ai/pipeline/service.py` (`v1.0`);
  - `PHASE3_SPECIFICATION.md` §2 ссылается на устаревшие `NotImplementedError`, хотя `GapAnalysisService`, `RiskService`, `StatementOfApplicabilityService` реализованы, а рядом добавлены `ComplianceAssessmentService`, `RiskAssessmentService`, `RiskGovernanceService`, `ControlImplementationService`;
  - `src/iso_assistant/services/report_service.py` до сих пор содержит `NotImplementedError`, тогда как реальный экспорт работает через `assessment_report_service.py` и `assessment_report_export_service.py`;
  - `PHASE3_SPECIFICATION.md` §16 содержит 10 открытых продуктовых решений.
- **Scope:**
  - Read-only аудит границ и точек вызова между `analysis/`, `llm/`, `ai/pipeline/`, `document_intelligence_service.py`, `passage_evidence_service.py`, `gap_analysis.py`, `compliance_assessment_service.py`, `risk_service.py` vs `risk_assessment_service.py`, `report_service.py` vs `assessment_report_service.py`;
  - Оценка фактической реализации каждого требования `PHASE2_SPECIFICATION.md` (включая `HUMAN_VERIFIED`, `INFORMATION_ABSENT`, `location_precision`, `char_offsets`, `lease` vs синхронная модель) и `PHASE3_SPECIFICATION.md` (включая §16);
  - Формирование предложений по удалению/устареванию дублей (`report_service.py` и т.п.) и закрытию открытых решений §16.
- **Что не входит в scope:**
  - Реализация нового кода Phase 2/3, изменение схемы БД, создание нового workflow engine.
- **Зависимости:** `DOC-01` (можно выполнять параллельно с `UI-01`/`UI-02`/`UI-04`, но до `DOC-02`).
- **Необходимые проверки:**
  - Трассировка импортов и call-sites по `src/iso_assistant/`, `ui/`, `tests/`;
  - Выявление неиспользуемых/legacy символов (включая `report_service.py` и legacy `GapAnalysisService` vs `ComplianceAssessmentService`).
- **Критерии приёмки:**
  - Составлена точная матрица «Спецификация Phase 2/3 → фактический код → статус → решение владельца»;
  - Закрыты или вынесены на явное утверждение все пункты `PHASE3_SPECIFICATION.md` §16 и судьба `report_service.py`.
- **Требуемые отчётные артефакты:** `docs/reports/ARCH_01/ARCH_01_RECONCILIATION_REPORT.md`.
- **Блокирующие условия:** Нерешённые продуктовые вопросы из `PHASE3_SPECIFICATION.md` §16 (требуют эскалации владельцу проекта, не угадывания).
- **Рекомендуемый порядок исполнения:** **Шаг 4 (до `DOC-02`).**

---

### UI-03 — Targeted UI Remediation

- **ID:** `UI-03`
- **Название:** Точечное исправление подтверждённых дефектов UI и стыковки Workspace Journey
- **Цель:** Устранить исключительно те дефекты, которые подтверждены в `UI-01`, `UI-02` и `UI-04` (а также уже зафиксированные на старте в DOC-01, если они воспроизведены).
- **Обоснование и подтверждённый источник:**
  - Отчёты `UI-01`, `UI-02`, `UI-04`;
  - Предварительно подтверждённые в DOC-01 дефекты: отсутствие `result_refs` в `ui/compliance_workspace.py:204-206`, несоответствие статусов J3 (`"COMPLETED"` vs `"CLASSIFIED"`) и J8 (`"APPROVED"` vs `"APPROVED_HUMAN"`), вложенная кнопка `ui/compliance_workspace.py:301-302`, `STAGE_PAGE` в `ui/compliance_workspace_helpers.py:36-38`, legacy-файлы `ui/pages/*` / доступность SoA, двойная UTF-8 кодировка в `isms_governance*.py`.
- **Scope:**
  - Точечные правки UI-модулей и (при подтверждении контракта в `UI-02`/`ARCH-01`) стыковочных проверок `JourneyOrchestratorService.validate_stage_completion`;
  - Очистка mojibake в `ui/isms_governance.py`, `ui/isms_governance_extended.py`, `src/iso_assistant/services/isms_governance_service.py`;
  - Приведение маршрутизации `ui/pages/` / `MAIN_PAGE_TARGETS` (включая `Statement of Applicability` и устранение видимости заглушек) в согласованное состояние;
  - Добавление реальных интеграционных UI/AppTest-проверок для исправленных путей (особенно сквозного `J1–J10` без искусственного сидирования несовместимых статусов!).
- **Что не входит в scope:**
  - Редизайн интерфейса, добавление новых продуктовых модулей, изменение схемы БД, внедрение очередей/воркеров.
- **Зависимости:** `UI-01`, `UI-02`, `UI-04` (и согласование контрактных точек с `ARCH-01` при необходимости).
- **Необходимые проверки:**
  - Повторный живой UI-прогон `UI-01` и полного `J1–J10` из `UI-02` на изолированной БД;
  - `ruff check` по всем изменённым файлам;
  - Целевые unit/integration UI и compliance_workspace тесты + полный регресс `pytest` на release gate (если исправления затрагивают общие сервисы/маршрутизацию).
- **Критерии приёмки:**
  - Все критические/высокие дефекты из `UI-01`/`UI-02`/`UI-04` закрыты и повторно подтверждены;
  - Полный путь `J1–J10` проходится через UI от загрузки документа до генерации отчёта на реальных сервисах без подмены статусов;
  - `ruff` и целевые/регрессионные прогоны проходят без ошибок и без скрытых пропусков.
- **Требуемые отчётные артефакты:** `docs/reports/UI_03/UI_03_COMPLETION_REPORT.md` с точным diff-перечнем, результатами повторной UI-приёмки и логами.
- **Блокирующие условия:** Отсутствие подтверждённого реестра дефектов из `UI-01`/`UI-02`.
- **Рекомендуемый порядок исполнения:** **Шаг 5 (строго после `UI-01`, `UI-02`, `UI-04`).**

---

### DOC-02 — Обновление устаревших roadmap, status и index документов

- **ID:** `DOC-02`
- **Название:** Комплексное обновление устаревшей проектной и архитектурной документации
- **Цель:** Привести `README.md`, `IMPLEMENTATION_STATUS.md`, `MASTER_ROADMAP.md`, `REQUIREMENTS_TRACEABILITY.md`, `ACCEPTANCE_MATRIX.md`, `DATABASE.md` и `ARCHITECTURE.md` в полное соответствие с фактическим кодом и подтверждёнными итогами приёмки.
- **Обоснование и подтверждённый источник:**
  - Прямой аудит DOC-01 показал, что все перечисленные документы отражают устаревшее состояние до Milestone 7 (или 6.1.x/6.4.7), не знают о `SCHEMA_VERSION = 17` / 73 таблицах и содержат противоречия о статусе Phase 2 и Phase 3.
- **Scope:**
  - Обновление `README.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/MASTER_ROADMAP.md`, `docs/REQUIREMENTS_TRACEABILITY.md`, `docs/ACCEPTANCE_MATRIX.md`, `docs/architecture/ARCHITECTURE.md`, `docs/architecture/DATABASE.md`, `docs/DOCUMENTATION_INDEX.md` и `docs/PROJECT_CONTINUATION_ROADMAP.md`;
  - Актуализация описаний Phase 2 / Phase 3 по итогам `ARCH-01` и результатов UI-приёмки `UI-01`–`UI-04`.
- **Что не входит в scope:**
  - Переписывание или удаление исторических отчётов (`MILESTONE_7_7`, `milestone_7_8`, `TASK_7_9_*`, `MILESTONE_7_10_*`, `DOC_01`);
  - Любые изменения исходного кода, тестов или миграций.
- **Зависимости:** `UI-01`, `UI-02`, `UI-04`, `UI-03`, `ARCH-01`.
- **Необходимые проверки:**
  - Проверка всех относительных ссылок в `docs/` и `README.md`;
  - Проверка соответствия указанных символов, таблиц и путей фактическому коду;
  - Повторный `git status --short` (только документация).
- **Критерии приёмки:**
  - Ни один основной документ в корне или `docs/` не противоречит фактическому коду и не декларирует реализованные модули 7.x как несуществующие;
  - Исторические отчёты сохранены в неизменном виде;
  - Нет битых ссылок.
- **Требуемые отчётные артефакты:** `docs/reports/DOC_02/DOC_02_COMPLETION_REPORT.md` и SHA-256 манифест.
- **Блокирующие условия:** Незавершённость `UI-01`–`UI-04` или `ARCH-01` (без них обновление статуса снова окажется предположением).
- **Рекомендуемый порядок исполнения:** **Шаг 6.**

---

### SEC-01 — Приоритизация и проверка Phase 1 ingestion security gaps

- **ID:** `SEC-01`
- **Название:** Приоритизация, проверка и планирование закрытия пробелов безопасности Phase 1
- **Цель:** Провести риск-ориентированную оценку известных пробелов безопасности загрузки документов (`PHASE1_SPECIFICATION.md` §14, `SECURITY.md` §3) и реализовать/задокументировать приоритетные меры без блокировки текущей UI-приёмки.
- **Обоснование и подтверждённый источник:**
  - `PHASE1_SPECIFICATION.md` §4.3, §4.4, §14 и прямое чтение `file_validator.py:164-223`, `document_service.py:159-296`:
    - отсутствие лимитов на распакованный объём / число записей / compression ratio при проверке ZIP OpenXML (ZIP bomb);
    - эвристический `_scan_for_malware` (только 3 шаблона);
    - окно между `open(..., "xb")` и `db.commit()` (риск orphan-файлов при аварийном останове);
    - отсутствие retention/удаления физического файла при удалении документа;
    - отсутствие storage ACL / шифрования at-rest в коде (эксплуатационные меры).
- **Scope:**
  - Классификация каждого пробела по риску (High/Medium/Low) и типу меры (код vs deployment runbook);
  - Добавление детерминированных ZIP-bomb лимитов (max entries, max uncompressed size, max ratio) в `FileValidator` + unit-тесты;
  - Определение и реализация (или документация) политики orphan-file reconciliation и связи удаления записи `Document` с физическим файлом;
  - Проверка обработки гонки `IntegrityError` при параллельной загрузке идентичного файла.
- **Что не входит в scope:**
  - Внедрение внешнего антивирусного демона или облачного объектного хранилища без инфраструктурного решения;
  - Изменение UX-логики UI или схемы Governance.
- **Зависимости:** `DOC-02` (или параллельно после `UI-03`, если требуется release hardening).
- **Необходимые проверки:**
  - Негативные security-тесты в `tests/unit/test_security.py` и `tests/unit/test_document_pipeline.py` (синтетическая ZIP-bomb, гонка дубликатов, crash/orphan-cleanup);
  - `ruff check` и `tests/unit/test_security_regression.py`.
- **Критерии приёмки:**
  - Каждый пробел из `PHASE1_SPECIFICATION.md` §14 имеет явный статус (закрыт в коде / закрыт в `SECURITY.md` как deployment-контроль / принятый остаточный риск);
  - ZIP-bomb лимиты и обработка гонки дубликатов подтверждены тестами.
- **Требуемые отчётные артефакты:** `docs/reports/SEC_01/SEC_01_COMPLETION_REPORT.md`.
- **Блокирующие условия:** Требует продуктового решения по политике удаления физических файлов (`DocumentRepository.delete_document`) и допустимости отказа от внешнего AV.
- **Рекомендуемый порядок исполнения:** **Шаг 7.**

---

### AUTO-01 — Решение о необходимости worker runtime и развития Automation Engine

- **ID:** `AUTO-01`
- **Название:** Архитектурно-продуктовое решение по worker runtime, очередям и расписаниям Automation Engine
- **Цель:** Принять обоснованное решение, требуется ли проекту переход от синхронного `SequentialWorkflowExecutor` к асинхронному worker runtime (`SPEC` §6.3), расписаниям (§6.6) и исполнению `RetryPolicy`, либо синхронная модель остаётся целевым состоянием.
- **Обоснование и подтверждённый источник:**
  - `MASTER_ROADMAP.md` §6 п. 3 (открытый вопрос владельца: является ли 6.3 worker/queue следующим этапом или синхронный Service Layer достаточен);
  - `PHASE6_OVERVIEW.md` §5.1, `IMPLEMENTATION_STATUS.md` §3.4 (`SequentialWorkflowExecutor` синхронный; `RetryPolicy` задекларирован, но не исполняется; worker/queue/schedules отсутствуют);
  - `WORKSPACE_JOURNEY_ARCHITECTURE.md` §8 (Workspace Journey намеренно выделен в отдельный stateful coordinator `AssessmentJob` вместо монолитного DAG).
- **Scope:**
  - Анализ реального времени выполнения workflow (`iso27001.document_processing`) на представительных документах с учётом live/mock LLM;
  - Оценка операционной стоимости внедрения worker CLI + SQLite write-lock при параллелизме vs сохранения синхронного исполнения с прогресс-индикацией;
  - Оформление ADR (согласованного с владельцем) о заморозке или планировании `6.3/6.6`.
- **Что не входит в scope:**
  - Реализация worker runtime, DB-очереди, lease-таблиц, планировщика, Celery/Redis/Temporal или plugin packs.
- **Зависимости:** `UI-03`, `ARCH-01`, `DOC-02`.
- **Необходимые проверки:**
  - Замеры длительности синхронного прогона `AutomationService` на тестовых документах;
  - Проверка совместимости выбранного варианта с SQLite WAL.
- **Критерии приёмки:**
  - Оформлен ADR (`docs/architecture/decisions/ADR-0010-...`) с явным решением: либо оставить синхронную модель как достаточную, либо утвердить конкретные требования и ограничения для отдельной задачи по 6.3;
  - Закрыт открытый вопрос №3 из `MASTER_ROADMAP.md` §6.
- **Требуемые отчётные артефакты:** `docs/reports/AUTO_01/AUTO_01_DECISION_REPORT.md` и ADR-документ.
- **Блокирующие условия:** Отсутствие замеров на реальном UI/пайплайне (`UI-01`–`UI-03`) и решения владельца по допустимым таймаутам Streamlit-запроса.
- **Рекомендуемый порядок исполнения:** **Шаг 8 (закрывающий decision gate; не реализовывать код воркеров автоматически).**

---

## DOC-03 addendum (2026-12-10) — continuation after AUTO-02 engineering closure

Baseline updated: `feature/milestone-7-10` @ `54f0f7b`. Historical steps above are preserved; the following replaces their forward-looking parts. Strategic order: [`MASTER_ROADMAP.md`](MASTER_ROADMAP.md) §3.

| # | Task | Depends on | Acceptance |
|---|---|---|---|
| DOC03-01 | Documentation consolidation (this task): README Phase 1–9, canonical 7 docs, disposition + coverage matrices, DOC_03 evidence | — | DOC_03 completion report; links validated; no code change |
| DOC03-02 | Phase 2 §9.3 reconciliation decision (HUMAN_VERIFIED fidelity, lease semantics) | DOC03-01 | Recorded owner/architecture decision; spec or code aligned |
| DOC03-03 | Phase 4 POST-01/POST-02 decisions + Streamlit/browser acceptance re-run | DOC03-01 | Enforcement points decided; blocked checks executed |
| DOC03-04 | Phase 8 P0–P4 execution in reconciled order (contracts first, no mass moves) | DOC03-01, Phase 8 spec §7 | Per-item tests + import-boundary scanner green |
| DOC03-05 | AUTO-02 operational gates G4/G5/G6/G7 (staging Backup Set/restore, monitoring, supervisor rehearsal, signed GO/NO-GO) | DOC03-04 (not blocking docs) | Signed owner decision; production remains NO-GO until then |
| DOC03-06 | Phase 9 second-domain selection (owner) → registration on unchanged Core | DOC03-04 exit criteria | Cross-domain + ISO regression evidence |
| DOC03-07 | Domain Packs expansion | DOC03-06 success | Per-pack criteria in Phase 9 spec |

Explicitly not tasks: production deployment without G7; scheduler/distributed execution; selecting a second domain by engineering fiat.
