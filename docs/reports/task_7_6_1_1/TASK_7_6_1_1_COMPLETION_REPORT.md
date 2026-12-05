# TASK 7.6.1.1 — Asset Inventory Architecture Audit Remediation — Completion Report

## 1. Краткое резюме

Выполнена целевая архитектурная и security-hardening ремедиация TASK 7.6.1 по
результатам независимого аудита. Устранены: отсутствие валидации business criticality,
невозможность очистить owner/custodian, прямое обращение UI к ORM Risk, неявная
семантика control-связи и нецентрализованная синхронизация `affected_assets_json`.
Архитектура сохранена: второй Risk Engine, дублирующие Control/Evidence/SoA сущности
не создавались; Service Layer, RBAC, Audit, immutable snapshots не изменены.

**Итоговый статус: PASS WITH LIMITATIONS** (ограничения — окружение: streamlit/ruff/legacy harness).

## 2. Подтверждённые находки и решения

| # | Находка | Решение |
|---|---------|---------|
| F1 | business_criticality не валидируется | `_CRITICALITIES` + проверка в create/update (пустое — legacy); UI selectbox |
| F2 | owner/custodian нельзя очистить | флаги `clear_owner`/`clear_custodian`; явный NULL; валидация не ослаблена |
| F3 | UI запрашивает Risk ORM напрямую | `AssetInventoryService.list_linkable_risks`; UI без ORM |
| F4 | семантика control-связи неявна | сохранена catalog-семантика (документация); read-model + `implementation_status` (best-effort из ControlImplementation) |
| F5 | affected_assets_json синхронизация inline | `_sync_affected_assets` (авторитет — asset_risk_links) |

Невоспроизводимые (уже блокируются): cross-tenant доступ, авто-соответствие по control-связи,
дублирование ControlImplementation.

## 3. Сохранённая архитектура
RiskAssessmentService/_record_trigger, ControlImplementation/ISOControl/SoA, PassageEvidence,
RBAC/Permission, AuditLogger (без commit), additive/idempotent migrations, snapshot-схема.

## 4. Изменённые/созданные файлы
- `src/iso_assistant/services/asset_inventory_service.py`
- `src/iso_assistant/asset/contracts.py` (+ `LinkableRisk`, `implementation_status`)
- `src/iso_assistant/asset/__init__.py`
- `ui/asset_inventory.py`
- `tests/integration/services/test_asset_remediation_service.py` (new)
- `docs/reports/TASK_7_6_1_1_PRE_IMPLEMENTATION_ANALYSIS.md` (new)

## 5. Database migration
Нет изменений схемы — миграция не требуется; существующие БД/снапшоты совместимы.

## 6. Сервисы/API
- `create_asset`/`update_asset`: валидация criticality; `clear_owner`/`clear_custodian`.
- `list_linkable_risks(db, ctx, project_id) -> list[LinkableRisk]`.
- `_sync_affected_assets(risk, asset_ids)` — единая точка синхронизации.
- `get_asset_risk_context`: control read-model с `implementation_status`.

## 7. UI
- Criticality — `st.selectbox` (канонические значения).
- Ownership — форма с «Clear owner/custodian».
- Link risk — через `list_linkable_risks` (без прямого Risk ORM).
- Controls — отображение `implementation_status`.

## 8. RBAC и Audit
- Все изменения — `MANAGE_ASSETS`, project access; чтение — `VIEW_PROJECT`.
- Owner/custodian: `is_active` + `ProjectMembership ACTIVE` для не-null.
- Audit `ASSET_UPDATED` отражает owner/custodian/criticality (previous+new).

## 9. Snapshot/export
Без изменений; исторические снапшоты не редактируются.

## 10. Команды и результаты
- `compileall` (service/contracts/ui) → PASS.
- `pytest test_asset_remediation_service.py test_asset_inventory_service.py` → **53 passed**.
- `pytest tests/integration/services tests/unit/reports test_migrations test_migration_and_safety` → **211 passed, 2 skipped**.

## 11. Известные ограничения
- `ruff` недоступен — lint NOT VERIFIED.
- `streamlit` недоступен — UI runtime NOT VERIFIED (только compileall).
- Legacy browser/ollama тесты падают по окружению.

## 12. Оставшиеся проблемы
- SoA applicability не встроена в asset read-model (получается через существующий SoA service) — by design.
- Threat/Vulnerability/CMDB — вне объёма.

## 13. Итоговый статус
**PASS WITH LIMITATIONS.**

## Appendices
| Appendix | Файл |
|----------|------|
| A1 | `src/iso_assistant/services/asset_inventory_service.py` |
| A2 | `src/iso_assistant/asset/contracts.py` |
| A3 | `ui/asset_inventory.py` |
| T1 | `tests/integration/services/test_asset_remediation_service.py` |