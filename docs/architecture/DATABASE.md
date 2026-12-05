# Документация базы данных AI-ISO27001

## 1. Общие принципы хранения

- **СУБД**: SQLite 3 (локальное хранилище в `data/app.db`).
- **ORM**: SQLAlchemy 2.0 (декларативные модели).
- **Режим целостности**: при каждом подключении активируются директивы:
  ```sql
  PRAGMA foreign_keys = ON;
  PRAGMA journal_mode = WAL;
  ```
- **Инициализация**: `init_db()` использует `Base.metadata.create_all(bind=engine)` с последующей проверкой совместимости схемы `_check_schema_compatibility()`. При обнаружении несовместимой структуры таблицы выбрасывается `DatabaseSchemaError`. Автоматические миграции на текущем этапе отключены.

---

## 2. Реализованная схема: Phase 1 (Document Ingestion)

### Таблица `projects`
Представляет проект или рабочую область организации:
- `id` (VARCHAR(36), PK): UUID проекта.
- `name` (VARCHAR(128)): Название проекта.
- `organization_name` (VARCHAR(128)): Наименование организации.
- `scope_description` (TEXT): Границы области действия системы менеджмента (ISMS Scope).
- `created_at`, `updated_at` (DATETIME).

### Таблица `documents`
Метаданные и сырой текст загруженных документов:
- `id` (VARCHAR(36), PK): UUID документа.
- `project_id` (VARCHAR(36), FK `projects.id` ON DELETE CASCADE).
- `filename` (VARCHAR(255)): Санитизированное исходное имя файла.
- `stored_path` (VARCHAR(512)): Безопасный путь к файлу на диске в `data/uploads/`.
- `file_type` (VARCHAR(16)): PDF, DOCX, XLSX.
- `file_extension` (VARCHAR(16)): `.pdf`, `.docx`, `.xlsx`.
- `file_hash` (VARCHAR(64)): SHA-256 хеш исходного двоичного файла.
- `file_size_bytes` (INTEGER): Размер файла в байтах.
- `extraction_status` (VARCHAR(32)): `SUCCESS`, `EMPTY`, `FAILED`.
- `raw_text` (TEXT): Полный текст, извлечённый экстрактором Phase 1 до любой нормализации.
- `extracted_metadata` (TEXT): JSON с техническими метаданными извлечения.
- `processing_error` (TEXT): Текст ошибки при сбое извлечения.
- `uploaded_at` (DATETIME).
- **Ограничение уникальности**: `UniqueConstraint("project_id", "file_hash", name="uq_document_project_hash")`.

### Базовые таблицы управления и аудита (Phase 1 Baseline)
- `iso_controls`: Каталог контролей и пунктов ISO/IEC 27001:2022 (структура без проприетарного текста).
- `gap_assessments`: Записи оценок разрывов (AI Draft vs Human Approved).
- `risk_items`: Реестр рисков информационной безопасности (ISO 27005).
- `soa_items`: Записи Statement of Applicability (SoA).
- `audit_logs`: Журнал аудита действий пользователей (append-only на уровне приложения; физическая неизменяемость файла базы данных на уровне ОС/диска не гарантируется SQLite и требует внешних средств WORM/ACL).

---

## 3. Спецификация схемы данных: Phase 2 (Планируемые сущности)

> **Внимание:** сущности Phase 2 являются проектной спецификацией и ещё не созданы в исходном коде.

### 3.1. Таблица `analysis_runs`
Журнал прогонов сессий анализа содержимого документов:
- `id` (VARCHAR(36), PK): UUID сессии анализа.
- `document_id` (VARCHAR(36), FK `documents.id` ON DELETE SET NULL, nullable=True): Ссылка на документ. При физическом удалении документа ссылка зануляется, сохраняя историю анализа.
- `project_id` (VARCHAR(36), FK `projects.id` ON DELETE SET NULL, nullable=True): Ссылка на проект. Для предотвращения неявного каскадного уничтожения истории при удалении проекта связь на уровне SQLite разрывается (`SET NULL`), сохраняя снимок.
- `source_project_name` (VARCHAR(128)): Денормализованное имя проекта на момент анализа.
- `source_organization_name` (VARCHAR(128)): Денормализованное наименование организации.
- `source_document_name` (VARCHAR(255)): Денормализованное имя исходного документа на момент анализа.
- `source_file_hash` (VARCHAR(64)): Денормализованный SHA-256 хеш бинарного файла (`Document.file_hash`).
- `run_version` (INTEGER): Инкрементный номер версии анализа для данного документа (1, 2, 3...).
- `status` (VARCHAR(32)): Жизненный цикл `PENDING` -> `RUNNING` -> `COMPLETED` / `FAILED`.
- `lease_token` (VARCHAR(36), nullable=True): UUID токена эксклюзивного владения прогоном текущим воркером. Генерируется заново при резервировании. Очищается при переходе в терминальные статусы `COMPLETED` и `FAILED`.
- `worker_id` (VARCHAR(128), nullable=False): Идентификатор процесса/хоста воркера (`hostname:pid:uuid`), инициировавшего или захватившего прогон. Сохраняется как неизменяемый исторический след исполнителя даже после перехода в терминальные статусы (`COMPLETED`/`FAILED`).
- `heartbeat_at` (DATETIME, nullable=True): Время последнего подтверждения жизнедеятельности процесса воркера (строго в UTC). Заполняется только для `RUNNING`.
- `lease_expires_at` (DATETIME, nullable=True): Время истечения эксклюзивного права на выполнение прогона (строго в UTC). Для `PENDING` равно `created_at + LEASE_DURATION_PENDING` (60 с); для `RUNNING` устанавливается при переходе в `started_at + LEASE_DURATION_RUNNING` (180 с) и продлевается через heartbeat. Очищается в терминальных статусах (`NULL`).
- `created_at` (DATETIME): Время резервирования записи прогона (`PENDING`, строго в UTC).
- `started_at` (DATETIME, nullable=True): Время фактического начала выполнения конвейера воркером (`RUNNING`, строго в UTC).
- `finished_at` (DATETIME, nullable=True): Время окончательного завершения прогона (строго в UTC) — фиксируется как для успешного `COMPLETED`, так и для аварийного `FAILED`. Устраняет неоднозначность успешности и семантически объединяет момент выхода из обработки.
- `document_content_hash` (VARCHAR(64)): SHA-256 исходного текста `Document.raw_text.encode("utf-8")` до нормализации Phase 2.
- `engine_version` (VARCHAR(32)): Версия алгоритмов нормализации (`2.0.0`).
- `ruleset_version` (VARCHAR(32)): Версия лексических правил (`rules-v1`).
- `configuration_digest` (TEXT): Каноническая JSON-строка полной конфигурации анализа.
- `composite_run_hash` (VARCHAR(64), INDEX): SHA-256 детерминированной JSON-сериализации параметров прогона.
- `classified_type` (VARCHAR(64)): Выявленный тип документа по таксономии ИБ.
- `classification_confidence` (FLOAT, CHECK(classification_confidence >= 0.0 AND classification_confidence <= 1.0)): Уверенность классификации.
- `classification_details` (TEXT): JSON с ключевыми совпавшими признаками.
- `chunk_count`, `finding_count`, `evidence_count` (INTEGER): Статистика прогона.
- `execution_time_ms` (INTEGER): Длительность выполнения в миллисекундах.
- `processing_error` (TEXT, nullable=True): Текст и диагностический контекст ошибки, сохраняемые исключительно при статусе `FAILED`.
- **Ограничение уникальности**: `UniqueConstraint("document_id", "run_version", name="uq_analysis_run_doc_version")`.
- **Каноническая модель времени (UTC Canonical Storage Model)**:
  - **Фактический формат в SQLite**: стандартный диалект SQLAlchemy 2.0 (`sqlite+pysqlite`) сериализует значения `DateTime` в строковый формат ISO 8601 с микросекундами: `YYYY-MM-DD HH:MM:SS.ffffff` (26 символов, без суффикса `Z`).
  - **Преобразование в SQLAlchemy 2.0**: используется кастомный тип `UTCDateTime(TypeDecorator)` с базовым типом `DateTime(timezone=False)`:
    - *На запись (Python -> SQLite)*: datetime-объект обязан быть timezone-aware (`dt.tzinfo is not None`). Передача наивного `naive datetime` строго запрещена и вызывает исключение `ValueError("Naive datetime is prohibited; explicit UTC timezone is required")`, предотвращая неявную интерпретацию относительно локальной временной зоны хоста. Объект нормализуется к UTC и конвертируется в наивный UTC (`dt.astimezone(timezone.utc).replace(tzinfo=None)`), который dialect SQLite сериализует в `YYYY-MM-DD HH:MM:SS.ffffff`.
    - *На чтение (SQLite -> Python)*: наивный datetime, возвращаемый драйвером SQLite, восстанавливается как timezone-aware UTC (`dt.replace(tzinfo=timezone.utc)`).
  - **Параметры запросов и вычисление времени блокировок**:
    - Все сравнительные параметры `:now` передаются как строковые bind-параметры в едином формате микросекунд `now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")`, что обеспечивает корректное лексикографическое сравнение строк в SQLite (`lease_expires_at >= :now`, `lease_expires_at < :now`).
    - Серверные `CURRENT_TIMESTAMP` или `datetime('now', 'localtime')` не используются для lease-проверок во избежание несовпадения форматов (секунды vs микросекунды) и рассинхронизации локального времени хоста.
    - Временная метка `:now` вычисляется строго **после** успешного захвата блокировки SQLite (`BEGIN IMMEDIATE`), исключая устаревание дедлайнов во время ожидания очереди на запись.
- **CHECK-ограничения SQLite**:
  - `CHECK(status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED'))`
  - `CHECK(classification_confidence IS NULL OR (classification_confidence >= 0.0 AND classification_confidence <= 1.0))`
  - **Инварианты жизненного цикла**:
    - `CHECK(status != 'PENDING' OR (started_at IS NULL AND finished_at IS NULL AND worker_id IS NOT NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL AND heartbeat_at IS NULL AND processing_error IS NULL))`
    - `CHECK(status != 'RUNNING' OR (started_at IS NOT NULL AND finished_at IS NULL AND worker_id IS NOT NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL AND heartbeat_at IS NOT NULL AND processing_error IS NULL))`
    - `CHECK(status != 'COMPLETED' OR (started_at IS NOT NULL AND finished_at IS NOT NULL AND worker_id IS NOT NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND processing_error IS NULL))`
    - `CHECK(status != 'FAILED' OR (finished_at IS NOT NULL AND worker_id IS NOT NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND processing_error IS NOT NULL))`

### 3.2. Таблица `document_chunks`
Смысловые фрагменты текста с контекстной привязкой:
- `id` (VARCHAR(36), PK): UUID чанка.
- `analysis_run_id` (VARCHAR(36), FK `analysis_runs.id` ON DELETE CASCADE): Каскадное удаление чанков при удалении прогона.
- `sequence_index` (INTEGER): Порядковый номер фрагмента в документе (0, 1, 2...).
- `chunk_type` (VARCHAR(32)): `TEXT`, `HEADING`, `TABLE`, `LIST`.
- `document_name` (VARCHAR(255)): Исходное имя файла.
- `section_breadcrumb` (VARCHAR(512), nullable=True): Хлебные крошки разделов (`"4. Доступ > 4.1 Пароли"`).
- `page_number` (INTEGER, nullable=True): Номер страницы для PDF.
- `sheet_name` (VARCHAR(128), nullable=True): Имя листа для XLSX.
- `table_index` (INTEGER, nullable=True): Номер таблицы.
- `location_precision` (VARCHAR(32)): `EXACT`, `SECTION_ONLY`, `DOCUMENT_ONLY`, `UNKNOWN`.
- `content` (TEXT): Текст смыслового фрагмента (1200 символов, перекрытие 150 символов).
- `char_length` (INTEGER): Длина фрагмента в символах.
- **Ограничения уникальности**:
  - `UniqueConstraint("analysis_run_id", "sequence_index", name="uq_chunk_run_seq")`
  - `UniqueConstraint("analysis_run_id", "id", name="uq_chunk_run_id")` *(для составного внешнего ключа)*
- **CHECK-ограничения SQLite**:
  - `CHECK(chunk_type IN ('TEXT', 'HEADING', 'TABLE', 'LIST'))`
  - `CHECK(location_precision IN ('EXACT', 'SECTION_ONLY', 'DOCUMENT_ONLY', 'UNKNOWN'))`

> [!NOTE] Нормализация `document_id`
> Поле `document_id` исключено из таблиц `document_chunks`, `content_findings` и `evidence_references`. Принадлежность к документу однозначно определяется через родительский `AnalysisRun.document_id`.

### 3.3. Таблица `content_findings`
Факты, требования, роли, меры и недостатки с многомерной семантической модальностью:
- `id` (VARCHAR(36), PK): UUID факта.
- `analysis_run_id` (VARCHAR(36), FK `analysis_runs.id` ON DELETE CASCADE).
- `chunk_id` (VARCHAR(36)).
- `finding_category` (VARCHAR(64)): `POLICY_MANDATE`, `OPERATIONAL_CLAIM`, `OPERATIONAL_RECORD`, `PROCESS_DESCRIPTION`, `ORGANIZATIONAL_ROLE`, `EXPLICIT_DEFICIENCY`.
- `statement_modality` (VARCHAR(32)): `OBLIGATION`, `PROHIBITION`, `RECOMMENDATION`, `PERMISSION`, `DECLARATIVE_FACT`.
- `is_negated` (BOOLEAN): Грамматическая/логическая полярность утверждения (`True` для отрицания реализации, не путать с нормативным запретом `PROHIBITION`).
- `temporal_status` (VARCHAR(32)): `NORMATIVE_CURRENT`, `HISTORICAL_RECORD`.
- `has_exception` (BOOLEAN): Наличие исключений или условий («за исключением...»).
- `statement_summary` (TEXT): Сжатая суть выявленного факта.
- `exact_quote` (TEXT): Дословная цитата из документа.
- `char_offset_start` (INTEGER, nullable=True): Индекс начала цитаты в `DocumentChunk.content` (0-based, включительно).
- `char_offset_end` (INTEGER, nullable=True): Индекс конца цитаты (исключительно).
- `char_offsets_available` (BOOLEAN): Флаг достоверности смещений.
- `document_name` (VARCHAR(255)): Имя файла.
- `location_precision` (VARCHAR(32)): `EXACT`, `SECTION_ONLY`, `DOCUMENT_ONLY`, `UNKNOWN`.
- `location_summary` (VARCHAR(255)): Текстовое описание местоположения.
- `responsible_role` (VARCHAR(128), nullable=True): Выявленная ответственная роль.
- `confidence_score` (FLOAT, CHECK(confidence_score >= 0.0 AND confidence_score <= 1.0)): Уверенность правила/модели.
- `extraction_rule_id` (VARCHAR(64), nullable=True): Идентификатор правила экстракции.
- **Ограничение уникальности**: `UniqueConstraint("analysis_run_id", "id", name="uq_finding_run_id")`.
- **Составной внешний ключ**:
  `ForeignKeyConstraint(["analysis_run_id", "chunk_id"], ["document_chunks.analysis_run_id", "document_chunks.id"], ondelete="CASCADE", name="fk_finding_to_chunk_run")`.
- **CHECK-ограничения SQLite**:
  - `CHECK(finding_category IN ('POLICY_MANDATE', 'OPERATIONAL_CLAIM', 'OPERATIONAL_RECORD', 'PROCESS_DESCRIPTION', 'ORGANIZATIONAL_ROLE', 'EXPLICIT_DEFICIENCY'))`
  - `CHECK(statement_modality IN ('OBLIGATION', 'PROHIBITION', 'RECOMMENDATION', 'PERMISSION', 'DECLARATIVE_FACT'))`
  - `CHECK(temporal_status IN ('NORMATIVE_CURRENT', 'HISTORICAL_RECORD'))`
  - `CHECK(location_precision IN ('EXACT', 'SECTION_ONLY', 'DOCUMENT_ONLY', 'UNKNOWN'))`
  - `CHECK(confidence_score >= 0.0 AND confidence_score <= 1.0)`
  - `CHECK(is_negated IN (0, 1) AND has_exception IN (0, 1) AND char_offsets_available IN (0, 1))`

### 3.4. Таблица `evidence_references`
Аудиторские свидетельства для передачи в Phase 3 (Gap Analysis):
- `id` (VARCHAR(36), PK): UUID свидетельства.
- `analysis_run_id` (VARCHAR(36), FK `analysis_runs.id` ON DELETE CASCADE).
- `finding_id` (VARCHAR(36)).
- `chunk_id` (VARCHAR(36)).
- `evidence_type` (VARCHAR(64)):
  - `EVIDENCE_OF_DESIGN` (дизайн контроля из нормативных документов);
  - `EVIDENCE_OF_CLAIM` (текстовое заявление автора документа о выполнении или дефекте);
  - `EVIDENCE_OF_OPERATION` (фактическое операционное свидетельство из машинных логов или технического артефакта);
  - `EVIDENCE_OF_NON_COMPLIANCE` (аудиторское несоответствие, исключительно при статусе `HUMAN_VERIFIED`).
- `title` (VARCHAR(255)): Заголовок свидетельства.
- `verbatim_text` (TEXT): Дословный текст свидетельства.
- `document_name` (VARCHAR(255)).
- `page_number`, `sheet_name`, `table_index` (nullable): Координаты источника.
- `section_breadcrumb` (VARCHAR(512), nullable=True).
- `location_precision` (VARCHAR(32)): `EXACT`, `SECTION_ONLY`, `DOCUMENT_ONLY`, `UNKNOWN`.
- `confidence_score` (FLOAT, CHECK(confidence_score >= 0.0 AND confidence_score <= 1.0)): Уверенность 0.0 - 1.0.
- `potential_themes` (TEXT, nullable=True): JSON-список потенциальных доменов ИБ.
- `verification_status` (VARCHAR(32)):
  - `UNVERIFIED_OPERATION` (для `EVIDENCE_OF_DESIGN`: подтверждает только дизайн, не доказывает эксплуатацию);
  - `UNVERIFIED_CLAIM` (для `EVIDENCE_OF_CLAIM`: декларативное утверждение);
  - `EXTRACTED_FROM_ARTIFACT` (для машинных технических записей);
  - `HUMAN_VERIFIED` (после проверки человеком с заполнением полей аудита).
- `verification_scope` (VARCHAR(32), nullable=True):
  - `DESIGN_AUTHENTICITY` (верификация человеком подлинности и утверждённости политики/дизайна; **не подтверждает** операционную эффективность);
  - `OPERATIONAL_EFFECTIVENESS` (верификация человеком фактической операционной работы контроля);
  - `NON_COMPLIANCE_CONFIRMATION` (верификация человеком наличия дефекта или несоответствия).
- `verified_by` (VARCHAR(128), nullable=True): Идентификатор аудитора (обязателен при `HUMAN_VERIFIED`).
- `verified_at` (DATETIME, nullable=True): Время проверки UTC (обязательно при `HUMAN_VERIFIED`).
- `verification_notes` (TEXT, nullable=True): Основание подтверждения (обязательно при `HUMAN_VERIFIED`).
- **Составные внешние ключи**:
  - `ForeignKeyConstraint(["analysis_run_id", "finding_id"], ["content_findings.analysis_run_id", "content_findings.id"], ondelete="CASCADE", name="fk_evidence_to_finding_run")`
  - `ForeignKeyConstraint(["analysis_run_id", "chunk_id"], ["document_chunks.analysis_run_id", "document_chunks.id"], ondelete="CASCADE", name="fk_evidence_to_chunk_run")`
- **CHECK-ограничения SQLite**:
  - `CHECK(evidence_type IN ('EVIDENCE_OF_DESIGN', 'EVIDENCE_OF_CLAIM', 'EVIDENCE_OF_OPERATION', 'EVIDENCE_OF_NON_COMPLIANCE'))`
  - `CHECK(verification_status IN ('UNVERIFIED_OPERATION', 'UNVERIFIED_CLAIM', 'EXTRACTED_FROM_ARTIFACT', 'HUMAN_VERIFIED'))`
  - `CHECK(confidence_score >= 0.0 AND confidence_score <= 1.0)`
  - **Полное соответствие матрице классификации свидетельств (без ложных срабатываний трёхзначной логики при NULL)**:
    ```sql
    CHECK(
        (evidence_type = 'EVIDENCE_OF_DESIGN' AND verification_status = 'UNVERIFIED_OPERATION' AND verification_scope IS NULL)
        OR
        (evidence_type = 'EVIDENCE_OF_DESIGN' AND verification_status = 'HUMAN_VERIFIED' AND verification_scope = 'DESIGN_AUTHENTICITY')
        OR
        (evidence_type = 'EVIDENCE_OF_CLAIM' AND verification_status = 'UNVERIFIED_CLAIM' AND verification_scope IS NULL)
        OR
        (evidence_type = 'EVIDENCE_OF_CLAIM' AND verification_status = 'HUMAN_VERIFIED' AND verification_scope IN ('OPERATIONAL_EFFECTIVENESS', 'NON_COMPLIANCE_CONFIRMATION'))
        OR
        (evidence_type = 'EVIDENCE_OF_OPERATION' AND verification_status = 'EXTRACTED_FROM_ARTIFACT' AND verification_scope IS NULL)
        OR
        (evidence_type = 'EVIDENCE_OF_OPERATION' AND verification_status = 'HUMAN_VERIFIED' AND verification_scope = 'OPERATIONAL_EFFECTIVENESS')
        OR
        (evidence_type = 'EVIDENCE_OF_NON_COMPLIANCE' AND verification_status = 'HUMAN_VERIFIED' AND verification_scope = 'NON_COMPLIANCE_CONFIRMATION')
    )
    ```
  - **Инвариант атрибутов человеческой верификации**:
    ```sql
    CHECK(
        (verification_status = 'HUMAN_VERIFIED' AND verified_by IS NOT NULL AND verified_at IS NOT NULL AND verification_notes IS NOT NULL AND verification_scope IS NOT NULL)
        OR
        (verification_status != 'HUMAN_VERIFIED' AND verified_by IS NULL AND verified_at IS NULL AND verification_notes IS NULL AND verification_scope IS NULL)
    )
    ```

### 3.5. Процедура человеческой верификации (Human Verification Workflow)

> [!IMPORTANT] Полная изоляция от автоматического конвейера Phase 2
> Автоматический конвейер анализа (Phase 2 Pipeline) **никогда не создает записи со статусом `HUMAN_VERIFIED`** и никогда самостоятельно не присваивает тип `EVIDENCE_OF_NON_COMPLIANCE`.

Человеческая верификация представляет собой отдельную пользовательскую операцию:
1. **Авторизованный пользователь и проверка полномочий**:
   - Операция доступна исключительно авторизованному пользователю с подтверждённой ролью аудитора/комплаенс-офицера (`ISMS_AUDITOR` / `SECURITY_OFFICER`).
   - Идентификатор пользователя фиксируется в `verified_by`.
2. **Обязательные атрибуты верификации**:
   - `verified_by` (VARCHAR(128)): идентификатор аудитора.
   - `verified_at` (DATETIME, UTC): момент подтверждения (генерируется в UTC).
   - `verification_scope`: предмет подтверждения согласно матрице допустимых значений (`DESIGN_AUTHENTICITY` для политик; `OPERATIONAL_EFFECTIVENESS` или `NON_COMPLIANCE_CONFIRMATION` для заявлений; `OPERATIONAL_EFFECTIVENESS` для первичных технических артефактов; `NON_COMPLIANCE_CONFIRMATION` для несоответствий).
   - `verification_notes` (TEXT): обоснование решения аудитора со ссылкой на фактические обстоятельства проверки.
3. **Защита человеческой верификации от перезаписи автоматическим анализом**:
   - Каждый автоматический прогон Phase 2 создаёт **новую изолированную сессию** с инкрементным `run_version` и собственными наборами записей `document_chunks`, `content_findings` и `evidence_references`.
   - Записи предыдущих прогонов (включая проверенные человеком свидетельства) **не модифицируются и не удаляются** последующими запусками конвейера.
   - Межверсионная преемственность аудита в Phase 3/4 опирается на неизменяемые исторические снимки конкретных `analysis_run_id`.

---

## 4. Политика сохранения истории и разграничение ORM/DB

1. **Архивирование проекта (`Soft Delete`)**:
   - Поле `projects.status = "ARCHIVED"` или `is_archived = True`.
   - Проект и все вложенные сущности (документы, прогоны, свидетельства) сохраняются в режиме чтения.
2. **Физическое удаление документа**:
   - `AnalysisRun.document_id` устанавливается в `NULL` (`ON DELETE SET NULL`).
   - Все результаты анализов, чанки и свидетельства сохраняются.
3. **Защита истории при удалении проекта**:
   - **DB-уровень**: `AnalysisRun.project_id` оформляется как `ON DELETE SET NULL`.
   - **ORM-уровень**: отношение в SQLAlchemy ORM `Project.analysis_runs` настраивается с `passive_deletes=True` без каскада `all, delete-orphan`. Это предотвращает автоматическое удаление строк в сессии ORM.
   - **Снимки контекста**: поля `source_project_name` и `source_organization_name` сохраняют организационную привязку прогона.
   - Полное физическое уничтожение истории допускается только по специальной административной процедуре с подтверждением.


## 5. Phase 3: целевые сущности Gap Analysis, Risk Register и SoA

В текущем снимке ORM уже содержит `ISOControl`, `GapAssessment`, `RiskItem`, `StatementOfApplicabilityItem`, однако бизнес-сервисы для этих процессов частично являются заглушками. Подробные правила см. в [`PHASE3_SPECIFICATION.md`](PHASE3_SPECIFICATION.md).

Перед реализацией требуется отдельное проектирование миграций. Рекомендуемые расширения: версия каталога контролей; нормализованная таблица `control_evidence_links`; `risk_control_links` вместо JSON-only `mapped_controls`; при необходимости `risk_treatments` для нескольких мер на один риск; version/revision для assessment и SoA.

Критически важно разделить содержательный статус оценки и workflow review status, сохранять AI draft отдельно от human-approved decision, а также фиксировать версии evidence/catalog/methodology. Изменение доменной записи и соответствующий `AuditLog` должны коммититься одной транзакцией. Текущие поля и связи не следует считать достаточными для всех этих гарантий без миграции и тестов.


## 6. Phase 6: персистентность workflow (реализовано)

> **Статус:** реализовано. Персистентность и аудит — TASK 6.1.10; history и concurrency safety —
> TASK 6.1.11; recovery и дополнительные поля — TASK 6.1.14. Модели — `src/iso_assistant/db/models.py`,
> миграция — `src/iso_assistant/db/connection.py` (`_ensure_additive_schema_compatibility`),
> репозиторий — `src/iso_assistant/db/workflow_repository.py`.
> Это **не** целевая модель `automation_*` из спецификации (§13 SPEC), а фактическая реализация.
> Целевые таблицы `automation_workflows/_runs/_task_runs/_attempts/_events` остаются **planned**.

### 6.1. Таблица `workflow_runs`

Хранит один прогон workflow. Ключ `run_id` (UUID). Поля: `project_id` (FK → `projects.id`,
`ON DELETE CASCADE`), `actor_user_id`, `workflow_id`, `workflow_version`, `status`
(`pending`/`running`/`succeeded`/`failed`), `started_at`, `finished_at`, `duration_ms`,
`error_type`, `error_message`, `correlation_id`, `created_at`.

Recovery/activity-поля (TASK 6.1.14, additive, nullable/default-safe):

| Колонка | Тип | Назначение |
|---|---|---|
| `owner_id` | VARCHAR(36), NULL | Идентификатор процесса/исполнения-владельца |
| `heartbeat_at` | DATETIME, NULL | Последняя подтверждённая активность |
| `lease_expires_at` | DATETIME, NULL | Граница «молчания» владельца |
| `recovery_state` | VARCHAR(32), NOT NULL DEFAULT 'none' | `none`/`active`/`interrupted`/`unknown` |
| `recovery_attempted_at` | DATETIME, NULL | Время последней реконсиляции |

Индексы: `ix_workflow_runs_project_created`, `ix_workflow_runs_status`,
`ix_workflow_runs_correlation`, `ix_workflow_runs_recovery`.

**Важно:** `recovery_state` — это классификация уровня персистентности; он **никогда** не
переписывает базовый `status`.

### 6.2. Таблица `workflow_node_runs`

Одна строка на `(workflow_run_id, node_id)`; `UniqueConstraint("workflow_run_id", "node_id")`
делает обновления жизненного цикла идемпотентными. Поля: `id`, `workflow_run_id` (FK →
`workflow_runs.run_id`, `ON DELETE CASCADE`), `node_id`, `task_type`, `task_version`,
`task_run_id` (NULL для resolution-stage failures — идентификатор не фабрикуется), `status`,
`started_at`, `finished_at`, `error_type`, `error_message`, `output_json` (size-bounded),
`output_truncated` (True, если вывод намеренно не сохранён), `created_at`.

### 6.3. Миграция

`_ensure_additive_schema_compatibility` добавляет recovery-колонки к существующим БД через
`ALTER TABLE ... ADD COLUMN` (default-safe, без потери данных). Проверено тестом
`tests/unit/test_workflow_recovery_service.py::test_additive_migration_adds_recovery_columns`.
