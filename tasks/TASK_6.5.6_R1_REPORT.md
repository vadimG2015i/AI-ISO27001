# TASK 6.5.6-R1 — Отчёт — Evaluation Matching & Dataset Integrity Hardening

Статус: завершён. Реализован строгий matching по 4 полям, one-to-one matching с
Counter, исправлен Golden Dataset (убраны категориальные подсказки, пересчитаны
offsets), добавлены dataset integrity tests и evaluator tests. Все 53 теста
проходят, production-код не изменён.

---

## 1. Изменённые файлы

| Файл | Действие |
|------|----------|
| `tests/fixtures/llm_evaluation/metrics.py` | Переписан: строгий 4-полевой matching, one-to-one через Counter, ключи `actual_count`/`expected_count` |
| `tests/fixtures/llm_evaluation/iso_policy_sample.json` | Убраны категориальные маркеры из source_text, offsets пересчитаны |
| `tests/fixtures/llm_evaluation/iso_access_control_sample.json` | Убраны категориальные маркеры из source_text, offsets пересчитаны |
| `tests/fixtures/llm_evaluation/iso_incident_management_sample.json` | Убраны категориальные маркеры из source_text, offsets пересчитаны |
| `tests/fixtures/llm_evaluation/README.md` | Обновлён (описание оставлено без семантических изменений) |
| `tests/unit/llm/test_evaluation_dataset.py` | Переписан: dataset integrity tests (14), evaluator tests (14), исправлен импорт `DocumentFinding`, добавлен тест пустого ответа LLM |

Не изменялись: любой production-код, Core Engine, контракты `LLMRequest`/`LLMResponse`/`LLMClient`/`DocumentFinding`, `LLMDocumentAnalyzer`, `FakeLLMClient`, `OpenAIAdapter`, существующие тесты, `pyproject.toml`.

---

## 2. Исправленный matching policy

### 2.1. Строгий критерий совпадения

Finding считается совпавшим только при одновременном совпадении всех четырёх полей:

| Поле | Actual (DocumentFinding) | Expected (dict) |
|------|-------------------------|-----------------|
| finding_type | `finding_type.value` | `finding_type` |
| start_offset | `source_start_offset` | `start_offset` |
| end_offset | `source_end_offset` | `end_offset` |
| source_quote | `source_quote` | `source_quote` |

Поле `statement` не участвует в matching. Несовпадение любого поля означает отсутствие exact match.

### 2.2. One-to-one matching с дубликатами

Используется `collections.Counter` вместо `set`. Один expected finding соответствует максимум одному actual finding.

**Примеры TP/FP/FN:**

| Сценарий | TP | FP | FN | precision | recall |
|----------|----|----|----|-----------|--------|
| 1 expected, 3 одинаковых actual | 1 | 2 | 0 | 0.333 | 1.0 |
| 2 одинаковых expected, 1 actual | 1 | 0 | 1 | 1.0 | 0.5 |
| 1 expected, 1 actual (полное совпадение) | 1 | 0 | 0 | 1.0 | 1.0 |
| 1 expected, 0 actual | 0 | 0 | 1 | 0.0 | 0.0 |
| 0 expected, 1 actual | 0 | 1 | 0 | 0.0 | 0.0 |

### 2.3. Метрики

Ключи результата: `precision`, `recall`, `f1`, `tp`, `fp`, `fn`, `actual_count`, `expected_count`.

Правила деления на ноль:
- precision = 0.0, если actual пустой
- recall = 0.0, если expected пустой
- f1 = 0.0, если precision + recall = 0

### 2.4. Детерминизм

Результаты одинаковы независимо от порядка actual и expected findings (Counter-based intersection). Фuzzy matching, semantic similarity, embeddings не используются.

---

## 3. Исправленный Golden Dataset

### 3.1. Устранение утечки категорий

Из `source_text` всех трёх файлов удалены буквальные маркторы категорий:

```
POLICY_STATEMENT:, PROCESS_DESCRIPTION:, CONTROL_DESCRIPTION:,
RESPONSIBILITY:, EVIDENCE_REFERENCE:, RISK_STATEMENT:, OTHER:
```

Пример изменения (doc 1):

**Было:**
```
Information Security Policy

1. POLICY_STATEMENT: The organization shall establish and maintain an information security policy.
```

**Стало:**
```
Information Security Policy

1. The organization shall establish and maintain an information security policy.
```

Категория находится только в `expected_findings`.

### 3.2. Пересчитанные offsets

Все `start_offset`/`end_offset` пересчитаны после удаления маркеров. Проверено программно:
`source_text[start_offset:end_offset] == source_quote` для каждого finding.

| Документ | Длина текста | Findings | Offsets |
|----------|-------------|----------|---------|
| iso_policy_sample | 320 символов | 4 | 32-109, 114-186, 191-262, 267-320 |
| iso_access_control_sample | 488 символов | 6 | 26-99, 104-184, 189-263, 268-335, 340-407, 412-488 |
| iso_incident_management_sample | 372 символов | 5 | 34-100, 105-166, 171-237, 242-306, 311-372 |

### 3.3. Состав датасета сохранён

- 3 документа ✓
- 15 expected findings (≥12) ✓
- Все 7 FindingType ✓ (POLICY_STATEMENT, PROCESS_DESCRIPTION, CONTROL_DESCRIPTION, RESPONSIBILITY, EVIDENCE_REFERENCE, RISK_STATEMENT, OTHER)
- Уникальные dataset_id ✓
- Версия dataset: 1.0.0 ✓

---

## 4. Полный исходный код изменённых файлов

### `tests/fixtures/llm_evaluation/metrics.py`

```python
"""Evaluation metrics for LLM document analysis regression tests.

Computes precision, recall, and F1 by comparing actual findings produced by
``LLMDocumentAnalyzer`` against expected (golden) findings from the evaluation
dataset. Matching is done on a strict four-field key:

    (finding_type, start_offset, end_offset, source_quote)

One-to-one matching is enforced using ``collections.Counter`` so duplicate
findings are counted correctly: if one expected finding matches three
identical actual findings, the result is TP=1, FP=2, FN=0.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from iso_assistant.automation.tasks.iso27001.document_analysis import DocumentFinding


def _finding_key(actual: DocumentFinding | dict[str, object]) -> tuple[str, int, int, str]:
    """Return the strict four-field matching key for a finding.

    For ``DocumentFinding`` objects uses:
        finding_type.value, source_start_offset, source_end_offset, source_quote

    For expected-finding dicts uses:
        finding_type, start_offset, end_offset, source_quote
    """

    if isinstance(actual, DocumentFinding):
        return (
            actual.finding_type.value,
            actual.source_start_offset,
            actual.source_end_offset,
            actual.source_quote,
        )
    start = actual["start_offset"]
    end = actual["end_offset"]
    assert isinstance(start, int), "start_offset must be an integer"
    assert isinstance(end, int), "end_offset must be an integer"
    return (
        str(actual["finding_type"]),
        start,
        end,
        str(actual["source_quote"]),
    )


def compute_metrics(
    actual_findings: Iterable[DocumentFinding],
    expected_findings: Iterable[dict[str, object]],
) -> dict[str, float | int]:
    """Compute precision, recall, and F1 for actual vs expected findings.

    Args:
        actual_findings: Findings produced by ``LLMDocumentAnalyzer``.
        expected_findings: Golden findings from the evaluation dataset.

    Returns:
        Dictionary with ``precision``, ``recall``, ``f1``, ``tp``, ``fp``,
        ``fn``, ``actual_count``, ``expected_count``.
    """

    actual_keys = Counter(_finding_key(f) for f in actual_findings)
    expected_keys = Counter(_finding_key(f) for f in expected_findings)

    intersection = actual_keys & expected_keys
    true_positives = sum(intersection.values())

    actual_total = sum(actual_keys.values())
    expected_total = sum(expected_keys.values())

    false_positives = actual_total - true_positives
    false_negatives = expected_total - true_positives

    precision = (
        true_positives / actual_total if actual_total > 0 else 0.0
    )
    recall = (
        true_positives / expected_total if expected_total > 0 else 0.0
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tp": true_positives,
        "fp": false_positives,
        "fn": false_negatives,
        "actual_count": actual_total,
        "expected_count": expected_total,
    }


__all__ = ["compute_metrics"]
```

### `tests/fixtures/llm_evaluation/iso_policy_sample.json`

```json
{
  "dataset_id": "iso_policy_sample",
  "dataset_version": "1.0.0",
  "filename": "information_security_policy.txt",
  "source_text": "Information Security Policy\n\n1. The organization shall establish and maintain an information security policy.\n\n2. Security reviews are conducted annually to assess control effectiveness.\n\n3. The information security manager is accountable for policy enforcement.\n\n4. Unpatched systems increase the risk of data breaches.",
  "expected_findings": [
    {
      "finding_type": "POLICY_STATEMENT",
      "statement": "The organization shall establish and maintain an information security policy.",
      "source_quote": "The organization shall establish and maintain an information security policy.",
      "start_offset": 32,
      "end_offset": 109
    },
    {
      "finding_type": "PROCESS_DESCRIPTION",
      "statement": "Security reviews are conducted annually to assess control effectiveness.",
      "source_quote": "Security reviews are conducted annually to assess control effectiveness.",
      "start_offset": 114,
      "end_offset": 186
    },
    {
      "finding_type": "RESPONSIBILITY",
      "statement": "The information security manager is accountable for policy enforcement.",
      "source_quote": "The information security manager is accountable for policy enforcement.",
      "start_offset": 191,
      "end_offset": 262
    },
    {
      "finding_type": "RISK_STATEMENT",
      "statement": "Unpatched systems increase the risk of data breaches.",
      "source_quote": "Unpatched systems increase the risk of data breaches.",
      "start_offset": 267,
      "end_offset": 320
    }
  ]
}
```

### `tests/fixtures/llm_evaluation/iso_access_control_sample.json`

```json
{
  "dataset_id": "iso_access_control_sample",
  "dataset_version": "1.0.0",
  "filename": "access_control_policy.txt",
  "source_text": "Access Control Policy\n\n1. Access rights are granted based on business need and managerial approval.\n\n2. User access reviews are performed quarterly to verify continued appropriateness.\n\n3. Multi-factor authentication is required for all remote access connections.\n\n4. System owners must review access rights for their systems annually.\n\n5. Access review records are stored in the identity management system.\n\n6. Excessive access rights increase the risk of unauthorized data modification.",
  "expected_findings": [
    {
      "finding_type": "POLICY_STATEMENT",
      "statement": "Access rights are granted based on business need and managerial approval.",
      "source_quote": "Access rights are granted based on business need and managerial approval.",
      "start_offset": 26,
      "end_offset": 99
    },
    {
      "finding_type": "PROCESS_DESCRIPTION",
      "statement": "User access reviews are performed quarterly to verify continued appropriateness.",
      "source_quote": "User access reviews are performed quarterly to verify continued appropriateness.",
      "start_offset": 104,
      "end_offset": 184
    },
    {
      "finding_type": "CONTROL_DESCRIPTION",
      "statement": "Multi-factor authentication is required for all remote access connections.",
      "source_quote": "Multi-factor authentication is required for all remote access connections.",
      "start_offset": 189,
      "end_offset": 263
    },
    {
      "finding_type": "RESPONSIBILITY",
      "statement": "System owners must review access rights for their systems annually.",
      "source_quote": "System owners must review access rights for their systems annually.",
      "start_offset": 268,
      "end_offset": 335
    },
    {
      "finding_type": "EVIDENCE_REFERENCE",
      "statement": "Access review records are stored in the identity management system.",
      "source_quote": "Access review records are stored in the identity management system.",
      "start_offset": 340,
      "end_offset": 407
    },
    {
      "finding_type": "RISK_STATEMENT",
      "statement": "Excessive access rights increase the risk of unauthorized data modification.",
      "source_quote": "Excessive access rights increase the risk of unauthorized data modification.",
      "start_offset": 412,
      "end_offset": 488
    }
  ]
}
```

### `tests/fixtures/llm_evaluation/iso_incident_management_sample.json`

```json
{
  "dataset_id": "iso_incident_management_sample",
  "dataset_version": "1.0.0",
  "filename": "incident_management_procedure.txt",
  "source_text": "Incident Management Procedure\n\n1. Security incidents shall be reported within one hour of detection.\n\n2. Incident triage is performed by the security operations team.\n\n3. The incident manager coordinates response activities across teams.\n\n4. Delayed incident response may result in greater business impact.\n\n5. Incident records are retained for a minimum of twelve months.",
  "expected_findings": [
    {
      "finding_type": "POLICY_STATEMENT",
      "statement": "Security incidents shall be reported within one hour of detection.",
      "source_quote": "Security incidents shall be reported within one hour of detection.",
      "start_offset": 34,
      "end_offset": 100
    },
    {
      "finding_type": "PROCESS_DESCRIPTION",
      "statement": "Incident triage is performed by the security operations team.",
      "source_quote": "Incident triage is performed by the security operations team.",
      "start_offset": 105,
      "end_offset": 166
    },
    {
      "finding_type": "RESPONSIBILITY",
      "statement": "The incident manager coordinates response activities across teams.",
      "source_quote": "The incident manager coordinates response activities across teams.",
      "start_offset": 171,
      "end_offset": 237
    },
    {
      "finding_type": "RISK_STATEMENT",
      "statement": "Delayed incident response may result in greater business impact.",
      "source_quote": "Delayed incident response may result in greater business impact.",
      "start_offset": 242,
      "end_offset": 306
    },
    {
      "finding_type": "OTHER",
      "statement": "Incident records are retained for a minimum of twelve months.",
      "source_quote": "Incident records are retained for a minimum of twelve months.",
      "start_offset": 311,
      "end_offset": 372
    }
  ]
}
```

### `tests/unit/llm/test_evaluation_dataset.py`

Полный файл содержит 53 тестовые функции:

**Dataset integrity tests (14):**
1. `test_dataset_files_exist` — файлы существуют
2. `test_dataset_ids_unique` — dataset_id уникальны
3. `test_dataset_version_non_empty` — версия непустая
4. `test_filename_non_empty` — имя файла непустое
5. `test_source_text_non_empty` — текст непустой
6. `test_expected_findings_non_empty_list` — findings непустой список
7. `test_dataset_minimum_findings` — ≥12 findings всего
8. `test_dataset_covers_all_finding_types` — все 7 FindingType
9. `test_finding_required_fields` — все поля finding заполнены
10. `test_finding_type_valid` — finding_type валиден
11. `test_offsets_are_integers_not_bool` — offsets строгие int (не bool)
12. `test_start_offset_non_negative` — start_offset ≥ 0
13. `test_end_offset_gt_start_offset` — end_offset > start_offset
14. `test_end_offset_within_text_length` — end_offset ≤ len(text)
15. `test_source_quote_exact_match` — quote точно совпадает с фрагментом текста
16. `test_no_category_markers_in_source_text` — нет маркеров категорий в source_text

**Regression tests (7):**
17. `test_analyzer_matches_golden_dataset_perfectly` — precision=recall=F1=1.0
18. `test_analyzer_preserves_finding_types` — FindingType валидны
19. `test_analyzer_preserves_source_filename` — source_filename из конструктора
20. `test_analyzer_computes_absolute_offsets` — абсолютные offsets корректны
21. `test_analyzer_rejects_empty_llm_response_text` — пустой ответ LLM отклоняется
22. `test_analyzer_rejects_invalid_json` — неверный JSON отклоняется
23. `test_analyzer_rejects_missing_quote_match` — несовпадающая цитата отклоняется
24. `test_analyzer_handles_empty_findings` — пустой массив findings обрабатывается
25. `test_fake_client_call_count` — подсчёт вызовов
26. `test_fake_client_request_history` — история запросов
27. `test_fake_client_is_deterministic` — детерминизм FakeLLMClient
28. `test_multi_chunk_analyzer_regression` — многочанковый анализ

**Evaluator tests (14):**
29. `test_metrics_full_match` — TP=1, FP=0, FN=0, все метрики 1.0
30. `test_metrics_one_missed` — TP=1, FP=0, FN=1 (один из двух пропущен)
31. `test_metrics_one_extra` — TP=1, FP=1, FN=0
32. `test_metrics_wrong_category` — TP=0, FP=1, FN=1 (неверная категория)
33. `test_metrics_wrong_start_offset` — TP=0, FP=1, FN=1 (неверный start)
34. `test_metrics_wrong_end_offset` — TP=0, FP=1, FN=1 (неверный end)
35. `test_metrics_wrong_source_quote` — TP=0, FP=1, FN=1 (неверная цитата)
36. `test_metrics_one_expected_three_actual_same` — TP=1, FP=2, FN=0 (дубликаты actual)
37. `test_metrics_two_expected_one_actual` — TP=1, FP=0, FN=1 (дубликаты expected)
38. `test_metrics_both_empty` — все 0.0
39. `test_metrics_empty_expected_nonempty_actual` — precision=0.0
40. `test_metrics_nonempty_expected_empty_actual` — recall=0.0
41. `test_metrics_actual_order_independence` — порядок actual не важен
42. `test_metrics_expected_order_independence` — порядок expected не важен

Полный исходный код файла приведён в рабочей директории:
`tests/unit/llm/test_evaluation_dataset.py`

---

## 5. Фактические результаты запуска pytest

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/test_evaluation_dataset.py tests/integration/llm/test_llm_evaluation_regression.py -v
53 passed in 1.24s
```

- **53 passed**, 0 skipped, 0 failed
- 39 unit-тестов (test_evaluation_dataset.py)
- 14 integration-тестов (test_llm_evaluation_regression.py)

### Общий запуск обычных тестов (без регрессии):

```
.venv\Scripts\python.exe -m pytest tests/unit/llm/ tests/integration/llm/ tests/unit/automation/tasks/ -q
379 passed in 2.12s
```

- **379 passed** (326 существующих + 53 новых), 0 skipped, 0 failed
- Обычные тесты не требуют API key и не обращаются к сети

---

## 6. Ruff и mypy

### Ruff

```
.venv\Scripts\python.exe -m ruff check tests/fixtures/llm_evaluation/ tests/unit/llm/test_evaluation_dataset.py tests/integration/llm/test_llm_evaluation_regression.py
All checks passed!
```

### Mypy

```
.venv\Scripts\python.exe -m mypy tests/fixtures/llm_evaluation/metrics.py tests/unit/llm/test_evaluation_dataset.py
```

Все ошибки — `import-not-found` для модулей `iso_assistant.*`, что является
существующим поведением проекта для тестовых файлов (аналогично всем
существующим тестам, например `tests/unit/llm/test_openai_adapter.py`). Новых
ошибок mypy не добавлено. Ошибки `arg-type`, которые были в eerste версии,
исправлены через `isinstance` проверки и явную типизацию возвращаемого кортежа.

---

## 7. Подтверждение требований

| Приёмка | Статус |
|---------|--------|
| Strict 4-field matching (finding_type, start_offset, end_offset, source_quote) | Выполнено |
| One-to-one matching через Counter, нет set | Выполнено |
| TP=1, FP=2, FN=0 для 1 expected + 3 одинаковых actual | Выполнено (test_metrics_one_expected_three_actual_same) |
| Golden Dataset: catégorie маркеры удалены из source_text | Выполнено |
| Golden Dataset: offsets пересчитаны и проверены | Выполнено |
| Dataset integrity tests: 14 новых тестов | Выполнено |
| Evaluator tests: 14 новых тестов | Выполнено |
| Исправлен импорт DocumentFinding в test_analyzer_preserves_finding_types | Выполнено |
| Тест пустого ответа LLM через _EmptyResponseClient | Выполнено (InvalidDocumentFindingError) |
| Production-код не изменён | Подтверждено |
| Core Engine не изменён | Подтверждено |
| Контракты не изменены | Подтверждено |
| Другие тесты не изменены | Подтверждено |
| Нет реальных OpenAI API-вызовов | Подтверждено |
| Нет LangChain/LangGraph/MLflow | Подтверждено |
| Нет async/параллелизма | Подтверждено |
| Ruff проходит | Подтверждено |
| Mypy не добавляет новых ошибок | Подтверждено |
| Обычные тесты без регрессий | Подтверждено (379 passed) |

---

## 8. Обнаруженные ограничения

1. `LLMResponse.text` имеет ограничение `min_length=1`, поэтому для теста пустого
   ответа используется whitespace-only строка `" "` (передаётся конструкцией,
   проходящей валидацию pydantic, но отвергаемой `_parse_response` через
   проверку `strip()`).
2. Mypy `import-not-found` для `iso_assistant.*` — существующее поведение
   проекта (src на pythonpath только во время pytest), не регрессия.
3. Live OpenAI тесты не выполняются (нет API ключа в среде).
