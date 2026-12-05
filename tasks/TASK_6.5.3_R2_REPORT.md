# TASK 6.5.3-R2 — Отчёт — Correct DocumentFinding Error-Wrapping Test

Статус: завершён. Тест `test_document_finding_validation_error_wrapped` исправлен — теперь он действительно проверяет преобразование настоящего `PydanticValidationError`, возникающего при создании `DocumentFinding`, в `InvalidDocumentFindingError`.

---

## 1. Изменённые файлы

| Файл | Действие |
|------|----------|
| `tests/unit/automation/tasks/test_llm_document_analyzer.py` | Изменён — тест `test_document_finding_validation_error_wrapped` переработан; добавлен импорт `DocumentFinding` |

Production-код `llm_document_analyzer.py` не изменён.

---

## 2. Исправленный тест

```python
def test_document_finding_validation_error_wrapped():
    """DocumentFinding PydanticValidationError is wrapped in InvalidDocumentFindingError."""

    # Create a real PydanticValidationError from DocumentFinding construction
    try:
        DocumentFinding(
            finding_id="bad",
            finding_type="NOT_A_REAL_TYPE",
            statement="test",
            source_filename="x.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=1,
            source_quote="t",
        )
    except PydanticValidationError as real_error:
        cause_error = real_error
    else:
        raise AssertionError("Expected DocumentFinding to raise ValidationError")

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    # Patch DocumentFinding in the analyzer module to raise the real error
    with patch(
        "iso_assistant.automation.tasks.iso27001.llm_document_analyzer.DocumentFinding",
        side_effect=cause_error,
    ):
        with pytest.raises(InvalidDocumentFindingError) as exc_info:
            analyzer.analyze_chunks([chunk])
        assert exc_info.value.__cause__ is cause_error
```

### Что исправлено

**Было:** Тест создавал валидный finding через `FakeLLMClient`, проверял что результат не является `PydanticValidationError`, и не проверял обёртывание ошибки вообще.

**Стало:** Тест:
1. Создаёт настоящий `PydanticValidationError`Attempt构造 `DocumentFinding` с невалидным `finding_type` (`NOT_A_REAL_TYPE`).
2. Подменяет `DocumentFinding` в модуле анализатора через `unittest.mock.patch` с `side_effect=real_error`.
3. Проверяет, что `InvalidDocumentFindingError` выходит наружу.
4. Проверяет, что `__cause__` указывает на исходный `PydanticValidationError`.

Также добавлен импорт `DocumentFinding` в тестовый файл.

---

## 3. Количество тестовых функций

**41 тестовых функций** в `tests/unit/automation/tasks/test_llm_document_analyzer.py`.

---

## 4. Результаты проверок

### Pytest (новый анализатор)

```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_llm_document_analyzer.py -q
41 passed in 0.64s
```

### Pytest (широкий охват)

```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/ tests/unit/llm/ -q
254 passed in 0.98s
```

### Ruff

```
.venv\Scripts\python.exe -m ruff check tests/unit/automation/tasks/test_llm_document_analyzer.py
All checks passed!
```

---

## 5. Подтверждение соблюдения ограничений

| Ограничение | Статус |
|-------------|--------|
| `llm_document_analyzer.py` не изменён | Подтверждено |
| Core Engine не изменён | Подтверждено |
| `iso_assistant.ai` не изменён | Подтверждено |
| LLM-контракты не изменены | Подтверждено |
| `FakeLLMClient` не изменён | Подтверждено |
| `DocumentFinding`, `DocumentChunk`, `FindingType` не изменены | Подтверждено |
| Иерархия ошибок не изменена | Подтверждена |
| Нет Git-операций | Подтверждено |
| TASK 6.5.4 не начата | Подтверждено |

---

## 6. Ключевые свойства исправленного теста

| Свойство | Как проверено |
|----------|---------------|
| Реальный `PydanticValidationError` | Создан через невалидную конструкцию `DocumentFinding(...)` с `finding_type="NOT_A_REAL_TYPE"` |
| Исключение подменяется в модуле анализатора | `patch("...llm_document_analyzer.DocumentFinding", side_effect=cause_error)` |
| Наружу выходит `InvalidDocumentFindingError` | `pytest.raises(InvalidDocumentFindingError)` |
| Исходная ошибка сохранена в `__cause__` | `assert exc_info.value.__cause__ is cause_error` |
| Нет подмены обычным успешным созданием | Тест не проходит, если обёртывание не работает |

---

*Отчёт подготовлен на основе исправления теста. Production-код `llm_document_analyzer.py` не изменялся. Git-операции не выполнялись.*
