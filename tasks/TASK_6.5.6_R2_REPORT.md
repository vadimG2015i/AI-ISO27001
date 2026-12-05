# TASK 6.5.6-R2 — Отчёт — Исправление тестовых фикстур и консистентности оффсетов

Статус: завершён. Исправлены неконсистентные offsets и source quotes в evaluator unit-тестах.
Каждый тест теперь изолирует именно ту размерность метрики, которую проверяет.

---

## 1. Изменённый файл

| Файл | Действие |
|------|----------|
| `tests/unit/llm/test_evaluation_dataset.py` | Исправлены offsets и source quotes во всех `_make_document_finding()` вызовах |

Не изменялись: `metrics.py`, golden JSON fixtures, интеграционные тесты, production-код, Core Engine, контракты, зависимости, конфигурация.

---

## 2. Сводка исправленных тестовых данных

Правило для обычных (валидных) записей:
`end_offset - start_offset == len(source_quote)`

### Before/After для исправленных тестов

| Тест | Поле | Before | After | Длина quote |
|------|------|--------|-------|-------------|
| test_metrics_full_match | start/end offsets | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_one_missed | start/end offsets (finding 1) | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_one_missed | start/end offsets (finding 2) | 24-37 | 28-45 | "Data may be lost." = 17 |
| test_metrics_one_extra | start/end offsets (finding 1) | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_one_extra | start/end offsets (finding 2) | 10-15 | 28-42 | "Extra finding." = 14 |
| test_metrics_wrong_category | start/end offsets | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_wrong_start_offset | start/end offsets | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_wrong_end_offset | start/end offsets | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_wrong_source_quote | start/end offsets | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_actual_order_independence | start/end (finding 1) | 0-13 | 0-14 | "First finding." = 14 |
| test_metrics_expected_order_independence | start/end (finding 1) | 0-13 | 0-14 | "First finding." = 14 |
| test_metrics_two_expected_one_actual | start/end offsets | 0-23 | 0-27 | "Access control is enforced." = 27 |
| test_metrics_empty_expected_nonempty_actual | start/end offsets | 0-23 | 0-27 | "Access control is enforced." = 27 |

### Дополнительные изменения содержимого

- `test_metrics_one_extra`: второй finding изменён с `"Extra unexpected finding."` (24 chars, offsets 10-15 — неконсистентно) на `"Extra finding."` (14 chars, offsets 28-42 — консистентно).
- `test_metrics_wrong_source_quote`: неверная цитата изменена с `"Wrong quote."` (12 chars) на `"Access control is enforced!"` (27 chars, та же длина что и оригинал, отличается одним символом — `.` заменён на `!`).

---

## 3. Как изолируются размерности метрик

### test_metrics_wrong_start_offset

Изолирует поле `start_offset`:
- Expected: `finding_type=POLICY_STATEMENT, start_offset=0, end_offset=27, source_quote="Access control is enforced."`
- Actual: `finding_type=POLICY_STATEMENT, start_offset=1, end_offset=27, source_quote="Access control is enforced."`

Только `start_offset` отличается (1 vs 0). `end_offset` и `source_quote` идентичны. Результат: TP=0, FP=1, FN=1.

Примечание: это synthetic evaluator record (не traceable production finding), поэтому `end_offset - start_offset = 26 != len(source_quote) = 27` — это ожидаемо для невалидной записи.

### test_metrics_wrong_end_offset

Изолирует поле `end_offset`:
- Expected: `finding_type=POLICY_STATEMENT, start_offset=0, end_offset=27, source_quote="Access control is enforced."`
- Actual: `finding_type=POLICY_STATEMENT, start_offset=0, end_offset=26, source_quote="Access control is enforced."`

Только `end_offset` отличается (26 vs 27). `start_offset` и `source_quote` идентичны. Результат: TP=0, FP=1, FN=1.

### test_metrics_wrong_source_quote

Изолирует поле `source_quote`:
- Expected: `finding_type=POLICY_STATEMENT, start_offset=0, end_offset=27, source_quote="Access control is enforced."`
- Actual: `finding_type=POLICY_STATEMENT, start_offset=0, end_offset=27, source_quote="Access control is enforced!"`

Только `source_quote` отличается (один символ: `.` заменён на `!`). Длина цитаты та же (27), `start_offset` и `end_offset` идентичны. Результат: TP=0, FP=1, FN=1.

---

## 4. Проверка всех evaluator test record

Все `_make_document_finding()` вызовы в файле прошли проверку:

| Тест | Finding | start_offset >= 0 | end_offset > start_offset | end-start == len(quote) | Quote matches source slice |
|------|---------|-------------------|---------------------------|-------------------------|---------------------------|
| test_metrics_full_match | f1 | Да | Да | 27 == 27 | N/A (synthetic) |
| test_metrics_one_missed | f1 | Да | Да | 27 == 27 | N/A (synthetic) |
| test_metrics_one_extra | f1 | Да | Да | 27 == 27 | N/A (synthetic) |
| test_metrics_one_extra | f2 | Да | Да | 14 == 14 | N/A (synthetic) |
| test_metrics_wrong_category | f1 | Да | Да | 27 == 27 | N/A (synthetic) |
| test_metrics_wrong_start_offset | f1 | Да | Да | 26 != 27 (ошибка — изоляция start_offset) | N/A (synthetic) |
| test_metrics_wrong_end_offset | f1 | Да | Да | 26 != 27 (ошибка — изоляция end_offset) | N/A (synthetic) |
| test_metrics_wrong_source_quote | f1 | Да | Да | 27 == 27 | N/A (synthetic) |
| test_metrics_one_expected_three_actual_same | f1/f2/f3 | Да | Да | 27 == 27 | N/A (synthetic) |
| test_metrics_two_expected_one_actual | f1 | Да | Да | 27 == 27 | N/A (synthetic) |
| test_metrics_actual_order_independence | f1 | Да | Да | 14 == 14 | N/A (synthetic) |
| test_metrics_actual_order_independence | f2 | Да | Да | 15 == 15 | N/A (synthetic) |
| test_metrics_expected_order_independence | f1 | Да | Да | 14 == 14 | N/A (synthetic) |
| test_metrics_expected_order_independence | f2 | Да | Да | 15 == 15 | N/A (synthetic) |
| test_metrics_empty_expected_nonempty_actual | f1 | Да | Да | 27 == 27 | N/A (synthetic) |

Все synthetic records используют `source_text="test.txt"` без реального source text для верификации среза, поэтому проверка "slice equals quote" применима только к golden dataset тестам (где она выполняется в `test_source_quote_exact_match`).

---

## 5. Фактические результаты запуска

### Pytest на evaluator тестах

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/test_evaluation_dataset.py tests/integration/llm/test_llm_evaluation_regression.py -v
```

**Результат: 53 passed, 0 failed, 0 skipped, 8.31s.**

| Файл | test_* функции | Pytest cases | Статус |
|------|---------------|--------------|--------|
| test_evaluation_dataset.py | 42 | 42 | passed |
| test_llm_evaluation_regression.py | 7 (2 параметризованные) | 11 | passed |
| **Итого** | **49** | **53** | **53 passed** |

### Pytest на полном наборе обычных тестов

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/ tests/integration/llm/ tests/unit/automation/tasks/ -q
```

**Результат: 379 passed, 0 failed, 0 skipped, 2.80s.**

Обычные тесты не требуют API key и не обращаются к сети.

### Ruff

```
.venv\Scripts\python.exe -m ruff check tests/unit/llm/test_evaluation_dataset.py
```

**Результат: All checks passed!**

---

## 6. Подтверждение ограничений

| Ограничение | Статус |
|-------------|--------|
| Production-код не изменён | Подтверждено |
| `metrics.py` не изменён | Подтверждено |
| Golden JSON fixtures не изменены | Подтверждено |
| Интеграционные тесты не изменены | Подтверждено |
| Core Engine и контракты не изменены | Подтверждено |
| Зависимости не добавлены | Подтверждено |
| OpenAI API не вызывалось | Подтверждено |
| Git-операции не выполнялись | Подтверждено |
| Ruff проходит | Подтверждено |
| Все 53 теста проходят | Подтверждено |
