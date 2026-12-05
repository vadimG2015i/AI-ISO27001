# TASK 6.5.6-R2-FIX — Отчёт об исправлении несоответствий оффсетов

## 1. Цель

Исправить два оставшихся несоответствия в `tests/unit/llm/test_evaluation_dataset.py`, обнаруженных при независимом аудите: диапазон `0–23` для цитаты `Access control is enforced.` (длина которой 27 символов). Исправления приводят `end_offset` / `source_end_offset` в соответствие с `len(source_quote) == 27`.

## 2. Изменения (только test_evaluation_dataset.py)

### Исправление 1 — `test_metrics_one_expected_three_actual_same`

Все три actual finding и один expected finding:

| Поле | Было | Стало |
|------|------|-------|
| expected `end_offset` | 23 | 27 |
| actual f1 `source_end_offset` | 23 | 27 |
| actual f2 `source_end_offset` | 23 | 27 |
| actual f3 `source_end_offset` | 23 | 27 |

`start_offset` / `source_start_offset` = 0 (без изменений).  
`source_quote` = `Access control is enforced.` (без изменений).  
Ожидаемая длина диапазона: 27 символов.

### Исправление 2 — `test_metrics_nonempty_expected_empty_actual`

Expected finding:

| Поле | Было | Стало |
|------|------|-------|
| `end_offset` | 23 | 27 |

`start_offset=0` и `source_quote` без изменений.

## 3. Файлы, которые НЕ изменялись

- `tests/fixtures/llm_evaluation/metrics.py` — без изменений
- Golden JSON fixtures (iso_policy_sample.json, iso_access_control_sample.json, iso_incident_management_sample.json) — без изменений
- `tests/integration/llm/test_llm_evaluation_regression.py` — без изменений
- Production-код (включая `src/iso_assistant/`, Core Engine, контракты) — без изменений
- Зависимости и конфигурация — без изменений
- Git-операции не выполнялись; OpenAI API не вызывалось

## 4. Проверки

### Запуск 1 — целевые тесты (детальный вывод)

```powershell
.venv\Scripts\python.exe -m pytest tests/unit/llm/test_evaluation_dataset.py tests/integration/llm/test_llm_evaluation_regression.py -v
```

**Результат:** `53 passed in 1.52s`

Все 53 теста прошли:
- 32 теста целостности датасета и регрессии анализатора (`test_evaluation_dataset.py`)
- 21 тест метрик (`test_evaluation_dataset.py`)
- 3 теста FakeLLMClient (`test_evaluation_dataset.py`)
- 1 тест multi-chunk (`test_evaluation_dataset.py`)
- 7 функций / 11 параметризованных случаев (`test_llm_evaluation_regression.py`)

### Запуск 2 — полная регрессия (краткий вывод)

```powershell
.venv\Scripts\python.exe -m pytest tests/unit/llm/ tests/integration/llm/ tests/unit/automation/tasks/ -q
```

**Результат:** `379 passed in 2.05s`

Общее число пройденных тестов: 379, отказов 0.

### Запуск 3 — ruff

```powershell
.venv\Scripts\python.exe -m ruff check tests/unit/llm/test_evaluation_dataset.py
```

**Результат:** `All checks passed!`

### Дополнительная проверка оффсетов

Поиск `end_offset=23` / `source_end_offset=23` в `test_evaluation_dataset.py` — ноль вхождений.  
Никаких диапазонов `0–23` для цитаты `Access control is enforced.` не осталось.  
Единственные намеренные несоответствия `end_offset - start_offset != len(source_quote)` сохранены только в двух synthetic-записях:
- `test_metrics_wrong_start_offset` (source_start_offset=1 vs 0)
- `test_metrics_wrong_end_offset` (source_end_offset=26 vs 27)

## 5. Подтверждение

Исправлено ровно два несоответствия в одном файле `tests/unit/llm/test_evaluation_dataset.py`. Все три проверочных запуска пройдены успешно. ruff чист. Никаких других изменений не вносилось. TASK 6.5.6 не объявляется закрытой — ожидается независимый аудит.
