# TASK 7.6.2.2-A — Completion Report

**Task:** Journey Orchestrator — Implementation Audit & Hardening
**Final status:** **COMPLETE**

---

## 1. Итоговый статус
COMPLETE. Подтверждённые дефекты исправлены, целевые и связанные тесты зелёные,
архитектура не переписывалась, новый orchestration engine не создавался, сервис не
вызывает `commit()`.

## 2. Результаты предварительного аудита
Полный аудит: `docs/reports/TASK_7_6_2_2_A_PRE_IMPLEMENTATION_AUDIT.md`.
Проверены все публичные методы, optimistic concurrency, уникальность активной Journey,
повторные `operation_key`, неоднозначные операции, `recover_journey`, human gates,
источники истины J2–J10, RBAC/isolation, переходы. Дефекты найдены в 5 областях (D1–D5);
в остальных областях дефектов не обнаружено (зафиксировано в аудите).

## 3. Подтверждённые дефекты
- **D1** Конкурентный `start_journey` мог создать две активные Journey (нет гарантии БД).
- **D2** `complete_stage` на уже COMPLETED этапе не реконсилил «зависшую» PENDING/RUNNING
  операцию (этап оставался ложно «неоднозначным» для recovery/retry).
- **D3** `_claim_operation` трактовал дубликат со статусом FAILED как конфликт «в процессе»
  вместо безопасного повторного захвата.
- **D4** Публичный `validate_stage_completion` не ревалидировал trusted-контекст/право.
- **D5** `StageState.result_refs` был изменяемым `dict` внутри frozen-модели.

## 4. Исправления и обоснование
- **D1** Добавлен частичный уникальный индекс
  `uq_assessment_jobs_active_document (project_id, document_id) WHERE status IN (active…)`
  в модель и в миграцию 13 (idempotent `CREATE UNIQUE INDEX IF NOT EXISTS`). `start_journey`
  обёрнут в savepoint: при `IntegrityError` (гонка) возвращается уже существующая активная
  Journey, иначе `JourneyConflictError`. Это DB-гарантия, совместимая с SQLite; исторические
  (COMPLETED/CANCELLED) и DRAFT/FAILED строки не блокируются.
- **D2** При `current == COMPLETED` вызывается `_reconcile_completed_operation`, который
  переводит PENDING/RUNNING-операцию в SUCCEEDED (без дублирования) — этап больше не
  считается неоднозначным.
- **D3** Дубликат FAILED теперь переводится в RUNNING (безопасный повтор, без доменных
  побочных эффектов). SUCCEEDED/PENDING/RUNNING остаются конфликтом.
- **D4** `validate_stage_completion` в начале делает `require_trusted_context` +
  `require_permission(VIEW_PROJECT)` + проверку доступа к проекту.
- **D5** `result_refs` обёрнут в `MappingProxyType` через `field_validator(mode="after")`
  и сериализуется обратно в `dict` через `field_serializer`; JSON round-trip сохранён,
  публичный контракт не изменён.

Ограничения (не дефекты, задокументированы): WAITING_FOR_USER→COMPLETED (финальный этап)
не в таблице переходов; `document_id IS NULL` не покрыт частичным индексом (NULL-строки
различны в SQLite — несколько активных Journey без документа допускаются по проектированию);
персистентный RUNNING-op достижим только при внешнем вмешательстве (claim+finish атомарны).

## 5. Файлы
Изменены:
- `src/iso_assistant/journey/contracts.py` — immutable `result_refs` (D5).
- `src/iso_assistant/services/journey_orchestrator_service.py` — D1–D4.
- `src/iso_assistant/db/models.py` — частичный уникальный индекс + `text` import.
- `src/iso_assistant/db/migrations.py` — индекс в миграции 13.
- `tests/integration/services/test_journey_orchestrator_service.py` — конкретные типы
  исключений вместо `pytest.raises(Exception)`.

Созданы:
- `tests/integration/services/test_journey_orchestrator_hardening.py` — hardening-тесты.
- `docs/reports/TASK_7_6_2_2_A_PRE_IMPLEMENTATION_AUDIT.md`.
- `docs/reports/task_7_6_2_2_a_appendices/` — полные тексты (A1–A6, T1–T4).

Удалены: нет. Посторонние модули не менялись. `constants.py` в этой задаче не менялся
(изменения из 7.6.2.2), но включён в приложения для полноты.

## 6. Тесты
- `PYTHONPATH=src python -m pytest tests/unit/journey tests/integration/services/test_journey_orchestrator_service.py tests/integration/services/test_journey_orchestrator_hardening.py tests/unit/test_migrations.py tests/unit/test_migration_and_safety.py -q`
  → **66 passed, 2 skipped**.
- `... tests/integration/services tests/unit/reports tests/unit/risk tests/unit/services -q`
  → **285 passed**.
- Полный `tests/unit` не собирается из-за отсутствия `httpx`/`streamlit`/legacy harness —
  ограничение среды, посторонние проблемы не исправлялись.
- Ограничения конкурентных тестов SQLite: multi-session тесты используют файловую БД
  (независимые соединения); сценарии разыгрываются детерминированно (последовательно между
  двумя сессиями), а не через настоящие параллельные потоки. DB-гарантия (частичный
  уникальный индекс) проверяется прямым вводом дублирующей активной строки.

## 7. Оставшиеся ограничения и риски
- Частичный уникальный индекс не покрывает `document_id IS NULL` (по проектированию).
- Переход WAITING_FOR_USER→COMPLETED не в таблице (краевой случай финального этапа).
- Истинная многопоточная гонка не проверяется (только детерминированная multi-session +
  DB-constraint); это документированное ограничение, а не заявление о проверенной гонке.

## 8. Git verification
`git status --short` (файлы задачи):
```
 M src/iso_assistant/constants.py
 M src/iso_assistant/db/models.py
?? docs/reports/TASK_7_6_2_2_A_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/task_7_6_2_2_a_appendices/
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/journey/
?? src/iso_assistant/services/journey_orchestrator_service.py
?? tests/integration/services/test_journey_orchestrator_hardening.py
?? tests/integration/services/test_journey_orchestrator_service.py
?? tests/unit/journey/
```
`git diff --stat`:
```
 src/iso_assistant/constants.py |  176 ++-
 src/iso_assistant/db/models.py | 2348 +++++++++++++++++++++++++++++++++++++---
 2 files changed, 2363 insertions(+), 161 deletions(-)
```
`git diff --check`: пусто (без whitespace-ошибок). Рабочее дерево не чистое (много
предсуществующих незакоммиченных файлов вехи); commit/push не выполнялись.

## Приложения (полные исходники)
`docs/reports/task_7_6_2_2_a_appendices/`:
A1 contracts, A2 errors, A3 orchestrator service, A4 db/models, A5 db/migrations,
A6 constants, T1 contracts test, T2 transitions test, T3 service test, T4 hardening test.