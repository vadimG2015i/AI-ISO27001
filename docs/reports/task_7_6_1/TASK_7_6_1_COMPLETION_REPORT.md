# TASK 7.6.1 — Asset Inventory & Risk Context Foundation — Completion Report

## 1. Краткое резюме

Реализован полноценный управляемый реестр информационных активов (Asset Inventory)
как первоклассная доменная сущность, интегрированная с Risk Register, Control
Implementation, Evidence, SoA и Assessment Snapshots. Второй Risk Engine не
создавался: существенные изменения активов переиспользуют существующий механизм
`RiskAssessmentService._record_trigger`. Все операции проходят через Service Layer
с RBAC, project-isolation и Audit. Добавлена миграция 12 (additive), snapshot schema
10.0.0 с обратной совместимостью, UI-страница «Asset Inventory» и полный набор тестов.

**Итоговый статус: PASS WITH LIMITATIONS** (ограничения — только окружение: нет
`streamlit`, `ruff`, legacy browser harness; см. раздел 10).

## 2. Результаты предварительного анализа

- Risk: две модели — legacy `RiskItem` (`risk_items`) и актуальная `Risk` (`risks`,
  `affected_assets_json`), которой управляет `RiskAssessmentService` (все методы
  `@staticmethod`, `require_trusted_context` → `require_permission` →
  `require_project_access`, project-scoped запросы, `AuditLogger.log_action` без commit).
- Identity: `LocalUser` + `ProjectMembership(status=ACTIVE)` + `AuthSession`;
  `require_trusted_context` ревалидирует сессию и активное членство.
- Control: `ControlImplementation` + `ISOControl` (PK `id`, напр. `A.5.1`);
  SoA-решения в `soa/service.py`.
- Evidence: `PassageEvidence` + `PassageEvidenceControlLink` (не дублируются).
- Migrations: `SCHEMA_VERSION`, `MIGRATIONS` tuple, additive `CREATE TABLE IF NOT EXISTS`.
- Snapshot: `AssessmentReportService`, `SNAPSHOT_VERSION`, fingerprint с pruning по версиям.
- Navigation: `ui/auth.py` `render_sidebar` + `run_app` dispatch.
- RBAC: `Permission` enum в `constants.py`; Asset-специфичного permission не было.
- Audit: `AuditAction` enum; asset-специфичных действий не было.

Вывод: дублирующие сущности не создавались; переиспользованы Risk, Control, Evidence,
RBAC, Audit, snapshot-механизмы.

## 3. Архитектурные решения

- Новый домен `iso_assistant.asset` (contracts) + `AssetInventoryService`.
- Новые таблицы: `information_assets`, `asset_relationships`, `asset_risk_links`,
  `asset_control_links`, `asset_evidence_links` (additive migration 12).
- Asset↔Risk: двусторонняя связь через `asset_risk_links` + синхронизация
  `Risk.affected_assets_json`; добавление/удаление логируется и создаёт
  reassessment-trigger через существующий `_record_trigger`.
- Material-change detection: набор `_MATERIAL_FIELDS` (criticality, CIA, owner,
  status); при изменении — trigger только для связанных рисков (без массовой
  переоценки, без изменения исторических snapshots/acceptance).
- Lifecycle: явные переходы `ASSET_STATUS_TRANSITIONS`, soft-delete через
  `INACTIVE`/`DISPOSED` (история не уничтожается).
- Relationships: реляционная модель + защита от циклов для `PARENT_CHILD`.
- Snapshot 10.0.0: `ReportAssetContext` с fingerprint; legacy 9.0.0 читается без
  asset-полей; экспорт старых отчётов не подменяется текущими данными.
- RBAC: новый `Permission.MANAGE_ASSETS` (ANALYST, RISK_OWNER, ADMIN);
  чтение — `VIEW_PROJECT`. Tenant isolation проверяется и в UI, и в Service Layer.

## 4. Перечень созданных и изменённых файлов

Созданы:
- `src/iso_assistant/asset/__init__.py`
- `src/iso_assistant/asset/contracts.py`
- `src/iso_assistant/services/asset_inventory_service.py`
- `ui/asset_inventory.py`
- `tests/integration/services/test_asset_inventory_service.py`
- `tests/unit/reports/test_report_snapshot_7_6_1.py`

Изменены:
- `src/iso_assistant/constants.py` (Asset* enums, `ASSET_STATUS_TRANSITIONS`,
  `Permission.MANAGE_ASSETS`, `AuditAction` asset-действия, ROLE_PERMISSIONS)
- `src/iso_assistant/db/models.py` (5 таблиц + `Project.assets`)
- `src/iso_assistant/db/migrations.py` (`SCHEMA_VERSION=12`, `_asset_inventory`)
- `src/iso_assistant/reports/contracts.py` (`ReportAssetContext`, `ReportRisk.assets`)
- `src/iso_assistant/services/assessment_report_service.py` (snapshot 10.0.0,
  asset-context build + fingerprint pruning)
- `src/iso_assistant/reports/export_renderers.py` (PDF/DOCX/XLSX asset columns)
- `ui/auth.py` (навигация + dispatch «Asset Inventory»)

## 5. Database migration details

- `SCHEMA_VERSION = 11 → 12`; `Migration(version=12, name="asset_inventory")`.
- Additive: 5 таблиц, unique-индексы в рамках организации
  (`uq_information_assets_project_code`, `uq_asset_risk_links_identity` и т.д.),
  индексы по project/status/category/owner/criticality и relationship-полям.
- FK: `project_id` CASCADE; `owner/custodian` SET NULL; link-таблицы CASCADE.
- Downgrade: код отклоняет БД новее кода (`IncompatibleSchemaError`); миграция
  идемпотентна (`IF NOT EXISTS`), существующие данные сохраняются.

## 6. Реализованные сервисы и API

`AssetInventoryService` (все `@staticmethod`):
- Lifecycle: `create_asset`, `update_asset`, `change_status`, `archive_asset`.
- Reads: `list_assets`, `get_asset`, `get_asset_risk_context`, `assets_for_risk`,
  `get_history`.
- Relationships: `add_relationship`, `remove_relationship` (+ `_assert_no_cycle`).
- Risk: `link_risk`, `unlink_risk` (с trigger через `RiskAssessmentService`).
- Control/Evidence: `link_control`/`unlink_control`, `link_evidence`/`unlink_evidence`.
- Material change: `_material_state`, `_trigger_material_change`.

## 7. UI functionality

`ui/asset_inventory.py` `render_asset_inventory(trusted, project)`:
- Asset Register: список, фильтры (category/status/owner/criticality), показатели,
  создание.
- Asset Details: классификация, owner/custodian, связанные риски/зависимости/
  контроли/evidence, история (через `get_history`).
- Управление: создание, смена статуса (по разрешённым переходам), архивирование,
  связывание риска. UI только через Service Layer, без прямого SQL/ORM-записи,
  без конструирования UserContext; RBAC в сервисе.

## 8. RBAC и Audit

- Write: `Permission.MANAGE_ASSETS`; read: `VIEW_PROJECT`; project access обязателен.
- Owner/custodian: проверка `LocalUser.is_active` + `ProjectMembership ACTIVE`.
- Tenant isolation: все запросы project-scoped; чужой asset по ID → `AssetNotFoundError`.
- Audit: `ASSET_CREATED/UPDATED/STATUS_CHANGED/ARCHIVED`, `ASSET_*_LINKED/UNLINKED`,
  `ASSET_RELATIONSHIP_ADDED/REMOVED` — всё в транзакции вызывающего.

## 9. Snapshot и export compatibility

- `SNAPSHOT_VERSION = 10.0.0`; `LEGACY_ASSET_SNAPSHOT_VERSION = 9.0.0` добавлен в
  `SUPPORTED_SNAPSHOT_VERSIONS`.
- `ReportRisk.assets: list[ReportAssetContext]` с `asset_fingerprint`.
- Fingerprint pruning: 10.0.0 включает assets; 9.0.0 и 7.0.0 strips `assets`.
- Экспорт PDF/DOCX/XLSX: колонка «Assets» + отдельная таблица/лист «Asset Context»
  из сохранённого snapshot (без обращения к текущему состоянию активов).

## 10. Запущенные команды и точные результаты

- `python -m compileall -q ...` → PASS.
- `pytest tests/integration/services/test_asset_inventory_service.py` → **27 passed**.
- `pytest tests/unit/reports/test_report_snapshot_7_6_1.py tests/unit/reports/test_report_snapshot_7_5_3.py` → **6 passed**.
- `pytest tests/unit/test_migrations.py tests/unit/test_migration_and_safety.py` → **23 passed, 2 skipped**.
- `pytest tests/integration/services tests/unit/reports tests/unit/test_risk_service.py tests/unit/test_control_implementation_service.py tests/unit/test_control_monitoring_service.py tests/unit/test_soa_lifecycle.py` → **215 passed**.
- Full regression (excluding env-blocked modules) → **1812 passed, 17 skipped, 8 failed, 8 errors**.
  - 8 failed: `tests/unit/runtime/test_default_analyzer.py`, `test_config_safety.py`,
    `test_diagnostics_service.py` — ollama/runtime config, окружение.
  - 8 errors: `tests/integration/browser/*` — legacy browser harness, окружение.
  - Collection errors (streamlit/httpx/legacy harness) — окружение.

## 11. Известные ограничения

- `ruff` недоступен (`No module named ruff`) — lint NOT VERIFIED.
- `streamlit` недоступен — UI runtime NOT VERIFIED (только compileall).
- Legacy browser harness и ollama-тесты падают по окружению, не по asset-коду.
- Полный PASS не объявляется: базируется на targeted + расширенном regression.

## 12. Оставшиеся проблемы

- Нет автоматического подтверждения соответствия по asset/control-связи (by design).
- Threat/Vulnerability/CMDB/сканеры — вне объёма (следующий этап).
- UI runtime и lint требуют окружения с `streamlit`/`ruff`.

## 13. Итоговый статус

**PASS WITH LIMITATIONS** — вся функциональность Asset Inventory реализована,
targeted-тесты зелёные, regression честно задокументирован; ограничения только
окружение (streamlit/ruff/legacy harness).

## Appendices (полные исходники)

| Appendix | Исходный файл |
|----------|---------------|
| A1 | `src/iso_assistant/asset/contracts.py` |
| A2 | `src/iso_assistant/asset/__init__.py` |
| A3 | `src/iso_assistant/services/asset_inventory_service.py` |
| A4 | `ui/asset_inventory.py` |
| A5 | `src/iso_assistant/constants.py` (asset-часть: enums, Permission, AuditAction, transitions) |
| A6 | `src/iso_assistant/db/models.py` (asset-таблицы) |
| A7 | `src/iso_assistant/db/migrations.py` (`_asset_inventory`, регистрация) |
| T1 | `tests/integration/services/test_asset_inventory_service.py` |
| T2 | `tests/unit/reports/test_report_snapshot_7_6_1.py` |