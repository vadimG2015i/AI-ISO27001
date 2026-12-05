# TASK 7.6.1.2 — Pre-Implementation Analysis

## 1. Что уже реализовано (подтверждено исходниками)
- Asset domain + `AssetInventoryService` (24 метода), 5 таблиц, migration 12.
- `link_control`/`unlink_control` связывают актив с `ISOControl` (каталог);
  `get_asset_risk_context` проецирует `ControlImplementation.implementation_status`
  (read-only). `ControlImplementation` не создаётся/не меняется.
- `_record_trigger` используется для material-change и link/unlink.
- Snapshot 10.0.0 + `ReportAssetContext` + fingerprint pruning; экспорт PDF/DOCX/XLSX
  с секцией/листом Asset Context (DOCX уже содержит "Asset context").
- `AssetControlLinkView.implementation_status` (default None).

## 2. Подтверждено существующими тестами
- `test_asset_inventory_service.py` (27): lifecycle, ownership, relationships, risk,
  control/evidence, RBAC, audit, cycle.
- `test_asset_remediation_service.py` (26): criticality, owner/custodian clear,
  linkable risks, control impl-status projection, unlink не вредит ControlImplementation,
  risk-link integrity.
- `test_report_snapshot_7_6_1.py` (3): fingerprint, legacy 9 read, PDF+XLSX asset.

## 3. Необходимые изменения (точечные)
- F1: исправить вводящий в заблуждение docstring `AssetControlLink` ("implemented
  control" → catalog association); добавить docstring `link_control`; уточнить UI-заголовок.
  Поведение кода не меняется.
- F2: добавить тесты транзакционной целостности (rollback при отказе
  `_record_trigger`, `AuditLogger.log_action`, sync) — без `commit()` в сервисе.
- F3: интеграционный тест неизменности сохранённого snapshot после изменения актива.
- F4: DOCX-тест Asset Context (реальный `render_docx`, без mock).
- F5: проверить doc/test на overstated claims; исправить только реальные несоответствия.

## 4. Файлы к изменению
- `src/iso_assistant/db/models.py` (docstring AssetControlLink) — сделано.
- `src/iso_assistant/services/asset_inventory_service.py` (docstring link_control) — сделано.
- `ui/asset_inventory.py` (заголовок controls) — сделано.
- `tests/integration/services/test_asset_remediation_service.py` (F2, F3) — добавить.
- `tests/unit/reports/test_report_snapshot_7_6_1.py` (F4 DOCX) — добавить.

## 5. Архитектура без изменений
- Нет второго Risk Engine; нет дублирования ControlImplementation/SoA/Evidence.
- Нет `commit()` в сервисах; транзакцию ведёт вызывающий.
- Нет изменения исторических snapshots; версионирование без изменений.
- Нет прямых ORM-записей из UI; бизнес-логика в сервисе.
- Схема/миграции не меняются (задача решается без изменения схемы).

## 6. Риски обратной совместимости
- Изменения только docstrings/UI-текст + новые тесты → нулевой риск для БД/снапшотов.
- Новые тесты используют существующие фикстуры; rollback проверяется через БД.