# TASK 05.6B Stabilization Report — Evidence Management UI

## 1. Исходные проблемы
1. **Upload / List persistence:** интеграционный AppTest не подтверждал сохранение документа после повторного запуска/рендера (в списке после rerun документ не появлялся в тестовом сценарии).
2. **Validation / error assertion:** ожидания теста расходились с фактическим UI/контрактом обработки ошибок загрузки (`FileValidator`/`DocumentService`/UI).
3. **Evidence → Control Mapping:** интеграционный тест/покрытие mapping-сценария требовали завершения и подтверждения на существующем backend-контракте (без фиктивного unlink/unmap).

## 2. Найденные root causes
1. **AppTest взаимодействие с формой загрузки:** в тестовом хелпере `_upload_file` вызывался `file_uploader.upload(...).run()` до нажатия `Upload document`. В Streamlit AppTest это приводило к дополнительному rerun и потере staged-файла для submit формы; UI показывал `Select a file to upload.` и документ не создавался в тестовой БД. (Причина в тестовом harness/интеграции с AppTest; приложение использовало корректный существующий flow `st.form` + `st.form_submit_button` + `DocumentService.ingest_document`.)
2. **Detached ORM-объекты в тестовой фикстуре:** `_setup_admin_and_project` возвращал ORM-объекты после закрытия session; последующее обращение к `admin.id`/`project.id` вызывало `DetachedInstanceError`. Это ломало тестовые сценарии валидации/изоляции/mapping, а не указывало на дефект backend.
3. **Assertion на транзиентное UI-сообщение после delete:** после удаления выполнялся `st.rerun()`; success-сообщение не сохранялось между rerun, поэтому проверка текста `audit event recorded` была нестабильной/неверной для данного UI-потока. Фактические эффекты (удаление записи, audit `DOCUMENT_DELETE`) выполнялись корректно.
4. **Validation assertions:** часть ожиданий не соответствовала реальному безопасному UI-контракту (обобщённые сообщения вроде `could not be uploaded` при отклонении/ошибке) и требовала проверки по фактическому поведению без раскрытия внутренних деталей.

Дополнительно подтверждено по коду: `ui/evidence.py` реализован как presentation-слой поверх существующих `DocumentService`, `ControlMappingService`, `ControlRepository`, trusted session/project контекста и RBAC; прямых SQLAlchemy-мутаций/UI-конструкции `UserContext` нет. Unlink/unmap API в backend отсутствует, UI явно сообщает об этом ограничении (cascade при удалении документа).

## 3. Измененные файлы
- `tests/integration/test_task_05_6b_evidence_ui.py` — стабилизация AppTest-хелперов и assertions: корректная подача файла в форму без лишнего rerun, возврат/использование ID вместо detached ORM-объектов, проверки upload/list/rerun, безопасных validation-сообщений, duplicate/isolation/membership, delete по фактическому состоянию UI/БД/аудита, mapping/audit/ограничение unlink.
- `docs/reports/task_05_6b_stabilization_report.md` — данный отчёт.

> Примечание: в рабочем дереве уже присутствовали незакоммиченные изменения из предыдущих этапов (в т.ч. `ui/evidence.py`, `ui/pages/1_📁_Document_Upload.py`, `ui/auth.py`, `ui/state.py`, документация/отчёты и др.). Они сохранены; destructive git-команды не выполнялись.

## 4. Что исправлено
- **Upload/list persistence:** исправлен AppTest upload flow (`upload` без промежуточного `run`, затем submit формы), что позволило реальному `DocumentService.ingest_document()` выполниться в выбранном проекте; тест подтверждает сохранение в тестовой БД, наличие документа в списке после нового AppTest/rerun, отсутствие в другом проекте (isolation).
- **Validation/error handling:** assertions приведены к фактическому безопасному контракту UI (`DocumentValidationError`/общий безопасный fallback без traceback/SQL/абсолютных путей/секретов); подтверждается отсутствие сохранения невалидного Evidence и безопасное сообщение пользователю.
- **Mapping:** подтверждены существующие операции через `ControlMappingService`/UI (добавление mapping с обязательной причиной, запись `CONTROL_MAPPED`, отображение/обработка связей), изоляция по проекту, RBAC enforced backend (`REVIEW_GAP_ASSESSMENT` требуется для mapping/review-операций; UI скрывает/ограничивает действия по правам). Фиктивный Unmap не добавлен; UI отражает отсутствие unlink API/cascade-on-delete.
- **Delete contract/UI:** проверка удаления приведена к фактическому контракту `DocumentService.delete_document()` (DB delete + audit атомарно, физическая очистка файла best-effort после commit; метод не гарантирует физическое удаление). UI-сообщение в `ui/evidence.py` формулирует очистку как attempted-after-commit (без недостоверной гарантии).
- **Security checks (подтверждено):** операции через trusted `UserContext`/проверенный проект, backend повторно проверяет доступ/permissions, `stored_path` не отображается, raw text preview ограничен, ошибки безопасны, загрузка/mapping не меняют compliance status автоматически.

## 5. Какие проверки выполнены
1. Целевые тесты: `pytest -q tests/integration/test_task_05_6b_evidence_ui.py`
2. Совместимость: `pytest -q tests/integration/test_task_05_6a_streamlit_shell.py tests/integration/test_task_05_6b_evidence_ui.py`
3. Полный набор: `pytest -q`
4. Линтинг: `ruff check .`
5. Browser verification: попытка полноценного автоматизированного browser smoke на временной SQLite DB в этой стабилизационной сессии не выполнена (см. раздел 10).

## 6. Результат каждого целевого теста (05.6B)
| Тест | Результат | Комментарий |
|---|---|---|
| `test_evidence_upload_list_details_search_delete_audit` | PASS | Upload/list/details/search/delete/audit на temp SQLite + реальный backend; rerun/persistence подтверждены; `stored_path`/секреты/traceback не отображаются. |
| `test_upload_validation_duplicate_isolation_membership` | PASS | Невалидный/пустой upload не создаёт корректную Evidence-запись, безопасное сообщение; duplicate handling; project isolation (`secret.pdf` другого проекта недоступен); revocation/membership отражается в доступе. |
| `test_control_mapping_audit_and_no_unlink` | PASS | Mapping через существующий `ControlMappingService`, обязательная причина, `CONTROL_MAPPED` audit, связь Evidence↔Control; UI отражает отсутствие unlink/unmap (cascade on delete). |

Команда: `pytest -q tests/integration/test_task_05_6b_evidence_ui.py` → **3 passed**.

## 7. Результат совместных тестов 05.6A + 05.6B
Команда: `pytest -q tests/integration/test_task_05_6a_streamlit_shell.py tests/integration/test_task_05_6b_evidence_ui.py`  
Результат: **8 passed** (`5 passed` из 05.6A + `3 passed` из 05.6B), регрессий не выявлено.

## 8. Полный результат `pytest -q`
`325 passed, 2 skipped in 40.92s` (0 failed, 0 errors).

## 9. Полный результат `ruff check .`
`All checks passed!` (PASS).

## 10. Browser verification
**NOT VERIFIED.**

Причина: автоматизированный Playwright browser smoke (Streamlit + временная SQLite DB, сценарии login/project select/upload/list/validation error/logout/protected-page access) не был выполнен в рамках данной стабилизационной сессии как воспроизводимый evidence-run с сохранёнными артефактами/скриншотами. Playwright доступен в окружении (`playwright 1.65.2`), однако запуск изолированного браузерного сценария против приложения с контролируемой temp-DB конфигурацией и сбор артефактов не завершён. AppTest-интеграция (реальные backend-сервисы, temp SQLite) пройдена, но **не является заменой Browser E2E**.

## 11. Оставшиеся ограничения
- Нет отдельного backend API для unlink/unmap Evidence↔Control и нет `CONTROL_UNMAPPED`; удаление mapping напрямую не поддерживается (cascade при удалении документа). UI не имитирует операцию.
- `DocumentService.delete_document()`: физическое удаление файла — best-effort после DB commit; UI формулирует это как attempted cleanup (не гарантия).
- Browser E2E для 05.6B не подтверждён в данной сессии (NOT VERIFIED).
- Наследуемые ограничения проекта: нет Alembic/versioned migrations; PostgreSQL не production-ready; legacy `audit_logs.project_id ON DELETE CASCADE` в старых БД только детектится/предупреждается; diagnostics без явного PASS/WARNING/ERROR; backup/restore SQLite с ограниченными гарантиями конкурентности; сетевая изоляция/allowlisting/TLS/DNS/egress не гарантируется кодом приложения.
- `stored_path`/внутренние детали не раскрываются UI; `raw_text` показывается ограниченно и не означает отсутствие Evidence.

## 12. Итоговый статус
**ACCEPTED FOR STABILIZATION SCOPE (AppTest/pytest/ruff)** — выявленные проблемы 05.6B расследованы и исправлены в рамках контракта существующего backend/UI без ослабления тестов и без фиктивного unlink/unmap. Browser E2E остаётся **NOT VERIFIED** (см. причину).
