# AI ISO 27001 Compliance Assistant

A Python/SQLite/Streamlit application intended to support ISO/IEC 27001:2022 readiness work. The supplied source snapshot contains the Phase 1 document-ingestion baseline and supporting project, gap-analysis, risk and SoA modules; the advanced Phase 2 semantic-analysis pipeline remains a design specification.

---

## 1. Project Overview

Achieving and maintaining ISO/IEC 27001:2022 compliance requires analyzing extensive organizational policies, procedures, and evidence against the standard's mandatory management system clauses (Clauses 4â€“10) and 93 Annex A information security controls.

The **AI ISO 27001 Compliance Assistant** streamlines this process:
1. Accepts and extracts text/tables from supported compliance artifacts (PDF, DOCX, XLSX).
2. Provides project, gap-assessment, risk-register and Statement of Applicability workflows present in the current application.
3. Provides a Streamlit interface for interacting with those workflows.
4. Persists application data in SQLite through SQLAlchemy.
5. Specifies (but does not yet implement) the planned Phase 2 evidence-oriented semantic analysis pipeline.

---

## Documentation map

Start here for the current, code-verified state:

- [Implementation status](docs/IMPLEMENTATION_STATUS.md) — what is actually built
- [Master roadmap](docs/MASTER_ROADMAP.md) — unified plan and task-number cross-reference
- [Documentation index](docs/DOCUMENTATION_INDEX.md) — full map of docs & evidence
- [Requirements traceability](docs/REQUIREMENTS_TRACEABILITY.md)

Architecture & specifications (under `docs/architecture/`):

- [Architecture overview](docs/architecture/ARCHITECTURE.md) (canonical)
- [Phase 6 overview](docs/architecture/PHASE6_OVERVIEW.md)
- [Automation Engine Specification](docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md) (target)
- [Phase 1 — Secure Document Ingestion](docs/architecture/PHASE1_SPECIFICATION.md)
- [Phase 2 — specification](docs/architecture/PHASE2_SPECIFICATION.md)
- [Phase 3 — specification](docs/architecture/PHASE3_SPECIFICATION.md)
- [AI pipeline](docs/architecture/AI_PIPELINE.md)
- [Database design](docs/architecture/DATABASE.md)
- [Security](docs/architecture/SECURITY.md)
- [Testing strategy](docs/architecture/TESTING.md)

User guides (under `docs/guides/`):

- [Automation Center guide](docs/guides/AUTOMATION_CENTER_GUIDE.md)
- [Workflow execution](docs/guides/WORKFLOW_EXECUTION.md)
- [Workflow history & recovery](docs/guides/WORKFLOW_HISTORY_AND_RECOVERY.md)

Phase 1 documentation describes the implementation visible in the source tree. Phase 2/3 and the
Automation Engine worker/scheduler milestones are design specifications unless a feature is
separately marked as implemented in `docs/IMPLEMENTATION_STATUS.md`.

---

## 2. System Architecture

The project follows a modular, layered architecture ensuring clean separation of concerns between presentation, business services, AI orchestration, data extraction, and persistence.

```
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚                        Streamlit Presentation                          â”‚
â”‚   (Upload Dashboard | Gap Analysis Matrix | Risk Register | Reports)   â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                   â”‚
                                   â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚                           Service Layer                                â”‚
â”‚   â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”   â”‚
â”‚   â”‚   Document Service    â”‚ Gap Analysis Service â”‚  Risk Service   â”‚   â”‚
â”‚   â”‚ (Ingestion & Storage) â”‚  (Audit Evaluation)  â”‚ (Matrix & SoA)  â”‚   â”‚
â”‚   â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”´â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”´â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”˜   â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¼â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                â”‚                      â”‚                    â”‚
                â–¼                      â–¼                    â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”  â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”  â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚    Extractor Engine     â”‚  â”‚  AI Orchestrator â”‚  â”‚ Persistence (SQLite)â”‚
â”‚ â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”‚  â”‚ â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”‚  â”‚ â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â” â”‚
â”‚ â”‚ PDF (pdfplumber)    â”‚ â”‚  â”‚ â”‚ Ollama / Mockâ”‚ â”‚  â”‚ â”‚ SQLAlchemy 2.0  â”‚ â”‚
â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ Client Layer â”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚
â”‚ â”‚ DOCX (python-docx)  â”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ SQLite DB Engineâ”‚ â”‚
â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ Prompt Engineâ”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚
â”‚ â”‚ XLSX (openpyxl)     â”‚ â”‚  â”‚ â”œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¤ â”‚  â”‚ â”‚ Data Models &   â”‚ â”‚
â”‚ â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜ â”‚  â”‚ â”‚ Pydantic v2  â”‚ â”‚  â”‚ â”‚ Audit Logs      â”‚ â”‚
â”‚                         â”‚  â”‚ â”‚ Schemas      â”‚ â”‚  â”‚ â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜ â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜  â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜  â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                       â”‚
                                       â–¼
                             â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
                             â”‚ ISO 27001:2022 KB â”‚
                             â”‚ 93 Annex A + Cls  â”‚
                             â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
```

---

## 3. Technology Stack & Rationale

| Category | Technology | Rationale |
| :--- | :--- | :--- |
| **Language** | Python 3.12 / 3.13 | Optimal balance of modern language features, ecosystem stability, and library compatibility on Windows. |
| **Web Interface** | Streamlit | Rapid interactive dashboard development, built-in state management, native support for data tables, metrics, and file upload components. |
| **Database & ORM** | SQLite + SQLAlchemy 2.0 | Zero-configuration, file-based relational storage with full ACID compliance; SQLAlchemy 2.0 provides type-safe, declarative models and additive schema compatibility checks. |
| **Document Parsing** | pdfplumber, python-docx, openpyxl | Robust extraction for enterprise document formats: text, hierarchy, tables, and multi-sheet workbooks without requiring external non-Python binaries. |
| **Data Validation** | Pydantic v2 | High-performance schema validation, settings management, and structured output parsing for AI responses. |
| **AI Orchestration** | Custom fail-closed provider client | Explicit provider selection. **Supported real provider:** ollama (HTTP API). **Explicit mock mode:** mock for tests/local deterministic runs only. Unsupported providers (openai, gemini, nthropic, zure, unknown) fail with UnsupportedProviderError; there is no silent fallback to mock. |
| **HTTP Client** | httpx | Used for remote Ollama requests with enforced connect/read timeouts and isolated request handling. |
| **Quality & Testing** | Ruff, Pytest | Linting and comprehensive unit/integration test coverage. |

---

## 4. Proposed Project Structure

```
AI-ISO27001/
â”œâ”€â”€ .env.example                     # Sample environment variables (API keys, settings)
â”œâ”€â”€ .gitignore                       # Git ignore configuration
â”œâ”€â”€ pyproject.toml                   # Project metadata, dependencies, and tool settings
â”œâ”€â”€ README.md                        # Project documentation and roadmap
â”œâ”€â”€ requirements.txt                 # Application dependencies
â”œâ”€â”€ requirements-dev.txt             # Development and testing dependencies
â”‚
â”œâ”€â”€ data/                            # Local application data storage (gitignored)
â”‚   â”œâ”€â”€ app.db                       # SQLite database
â”‚   â”œâ”€â”€ standards/
â”‚   â”‚   â””â”€â”€ iso27001_2022.json       # ISO 27001:2022 reference catalog (Clauses + Annex A)
â”‚   â””â”€â”€ uploads/                     # Secure local store for uploaded compliance docs
â”‚
â”œâ”€â”€ src/
â”‚   â””â”€â”€ iso_assistant/
â”‚       â”œâ”€â”€ __init__.py
â”‚       â”œâ”€â”€ config.py                # Pydantic BaseSettings for application configuration
â”‚       â”œâ”€â”€ constants.py             # ISO control definitions, status enums, risk matrices
â”‚       â”‚
â”‚       â”œâ”€â”€ db/                      # Persistence layer
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ connection.py        # SQLite engine, sessionmaker, database initialization
â”‚       â”‚   â”œâ”€â”€ models.py            # SQLAlchemy declarative database entities
â”‚       â”‚   â””â”€â”€ repository.py        # Data access objects (CRUD operations)
â”‚       â”‚
â”‚       â”œâ”€â”€ security/                # File validation & audit logging
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ file_validator.py    # Strict MIME/magic byte validation & sanitization
â”‚       â”‚   â””â”€â”€ audit_logger.py      # Tamper-evident change history & approval logs
â”‚       â”‚
â”‚       â”œâ”€â”€ extractors/              # Document extraction module
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ base.py              # AbstractBaseExtractor interface
â”‚       â”‚   â”œâ”€â”€ factory.py           # File-type detection and extractor factory
â”‚       â”‚   â”œâ”€â”€ pdf_extractor.py     # PDF text and table extraction (pdfplumber)
â”‚       â”‚   â”œâ”€â”€ docx_extractor.py    # DOCX paragraph and table extraction (python-docx)
â”‚       â”‚   â””â”€â”€ xlsx_extractor.py    # Spreadsheet sheets and data parsing (openpyxl)
â”‚       â”‚
â”‚       â”œâ”€â”€ ai/                      # AI orchestration and prompt management
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ provider_base.py     # Abstract base provider interface
â”‚       â”‚   â”œâ”€â”€ client.py            # Unified LLM provider client wrapper & Mock fallback
â”‚       â”‚   â”œâ”€â”€ prompts.py           # Domain prompts for Gap Analysis and Risk Register
â”‚       â”‚   â””â”€â”€ schemas.py           # Pydantic schemas for LLM structured outputs
â”‚       â”‚
â”‚       â”œâ”€â”€ soa/                     # Dedicated Statement of Applicability module
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ models.py            # SoA entry schemas and justification enums
â”‚       â”‚   â””â”€â”€ service.py           # 93-control applicability lifecycle & auditor sign-off
â”‚       â”‚
â”‚       â”œâ”€â”€ services/                # Core business logic
â”‚       â”‚   â”œâ”€â”€ __init__.py
â”‚       â”‚   â”œâ”€â”€ document_service.py  # Ingestion workflow, hashing, chunking, storage
â”‚       â”‚   â”œâ”€â”€ gap_analysis.py      # Clause & Annex A evaluation (AI draft vs Human review)
â”‚       â”‚   â”œâ”€â”€ risk_service.py      # Risk calculation (5x5 matrix), treatment, SoA mapping
â”‚       â”‚   â””â”€â”€ report_service.py    # Excel / PDF export generators
â”‚       â”‚
â”‚       â””â”€â”€ utils/                   # Shared utility functions
â”‚           â”œâ”€â”€ __init__.py
â”‚           â”œâ”€â”€ logger.py            # Structured logging setup
â”‚           â””â”€â”€ text.py              # Text cleaning, normalization, chunking
â”‚
â”œâ”€â”€ ui/                              # Streamlit Frontend
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ app.py                       # Main application entry point & dashboard overview
â”‚   â”œâ”€â”€ state.py                     # Session state management
â”‚   â”œâ”€â”€ components/                  # Reusable UI widgets
â”‚   â”‚   â”œâ”€â”€ __init__.py
â”‚   â”‚   â”œâ”€â”€ charts.py                # Plotly compliance gauges and risk heatmaps
â”‚   â”‚   â”œâ”€â”€ metrics.py               # Key metric cards
â”‚   â”‚   â””â”€â”€ tables.py                # Interactive styled data tables
â”‚   â”‚
â”‚   â””â”€â”€ pages/                       # Multi-page application structure
â”‚       â”œâ”€â”€ 1_ðŸ“_Document_Upload.py  # File upload, parsing status, text preview
â”‚       â”œâ”€â”€ 2_ðŸ“Š_Gap_Analysis.py     # Clause & control gap matrix with AI audit
â”‚       â”œâ”€â”€ 3_ðŸ›¡ï¸_Risk_Register.py    # Risk identification, 5x5 heatmap, treatment plans
â”‚       â”œâ”€â”€ 4_ðŸ“‹_Statement_of_Applicability.py # SoA management (93 Annex A controls)
â”‚       â”œâ”€â”€ 5_ðŸ“‘_Reports_Export.py   # Executive summary, XLSX/PDF report downloads
â”‚       â””â”€â”€ 6_âš™ï¸_Settings.py         # API keys, model configuration, standards browser
â”‚
â””â”€â”€ tests/                           # Automated testing suite
    â”œâ”€â”€ __init__.py
    â”œâ”€â”€ conftest.py                  # Pytest fixtures (in-memory SQLite, sample docs)
    â”œâ”€â”€ unit/
    â”‚   â”œâ”€â”€ __init__.py
    â”‚   â”œâ”€â”€ test_security.py         # File validation and audit logging unit tests
    â”‚   â”œâ”€â”€ test_extractors.py       # Unit tests for PDF, DOCX, XLSX parsers
    â”‚   â”œâ”€â”€ test_db.py               # Unit tests for models and repository CRUD
    â”‚   â”œâ”€â”€ test_gap_analysis.py     # Unit tests for AI draft vs human review separation
    â”‚   â”œâ”€â”€ test_risk_service.py     # Unit tests for risk scoring and matrix
    â”‚   â””â”€â”€ test_soa.py              # Unit tests for Statement of Applicability models
    â””â”€â”€ integration/
        â”œâ”€â”€ __init__.py
        â””â”€â”€ test_pipeline.py         # End-to-end ingestion and analysis flow
```

---

## 5. ISO/IEC 27001:2022 Domain Model

The assistant incorporates the complete 2022 standard specification:

### Mandatory Management System Clauses
- **Clause 4**: Context of the organization (4.1â€“4.4)
- **Clause 5**: Leadership (5.1â€“5.3)
- **Clause 6**: Planning & Risk Assessment (6.1â€“6.3)
- **Clause 7**: Support & Competence (7.1â€“7.5)
- **Clause 8**: Operation (8.1â€“8.3)
- **Clause 9**: Performance Evaluation (9.1â€“9.3)
- **Clause 10**: Improvement (10.1â€“10.2)

### Annex A Controls (93 controls across 4 domains)
1. **Organizational Controls** (A.5.1 â€“ A.5.37) â€” Policies, governance, asset management, supplier relationships.
2. **People Controls** (A.6.1 â€“ A.6.8) â€” Screening, awareness, remote working, disciplinary process.
3. **Physical Controls** (A.7.1 â€“ A.7.14) â€” Physical security perimeter, equipment protection, clear desk/screen.
4. **Technological Controls** (A.8.1 â€“ A.8.34) â€” Access control, cryptography, secure coding, network security, vulnerability management.

---

## 6. Database Schema Design (SQLite)

```sql
-- Organization / Compliance Project
CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    organization_name TEXT NOT NULL,
    scope_description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Ingested Documents
CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL, -- PDF, DOCX, XLSX
    file_hash TEXT NOT NULL, -- SHA-256 for deduplication
    file_size_bytes INTEGER NOT NULL,
    raw_text TEXT,
    extracted_metadata JSON,
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

-- ISO 27001:2022 Control Baseline Reference
CREATE TABLE iso_controls (
    id TEXT PRIMARY KEY,       -- e.g., "A.5.1" or "Clause.6.1.2"
    category TEXT NOT NULL,    -- "Clause" or "Annex A"
    theme TEXT NOT NULL,       -- "Organizational", "People", "Physical", "Technological"
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    guidance TEXT
);

-- Gap Analysis Assessment Records (AI Draft vs Human Approved Separation)
CREATE TABLE gap_assessments (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    control_id TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'AI Draft', -- "AI Draft", "Under Review", "Human Approved", "Human Rejected"
    -- AI Generated Evaluation
    ai_status TEXT, -- "Compliant", "Partially Compliant", "Non-Compliant", "Not Applicable"
    ai_compliance_score REAL,
    ai_evidence_found TEXT,
    ai_identified_gaps TEXT,
    ai_remediation_plan TEXT,
    ai_confidence_score REAL,
    ai_model_name TEXT,
    ai_assessed_at TIMESTAMP,
    -- Human Auditor Review & Override
    human_status TEXT,
    human_compliance_score REAL,
    human_notes TEXT,
    approved_by TEXT,
    approved_at TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (control_id) REFERENCES iso_controls(id)
);

-- Statement of Applicability (SoA)
CREATE TABLE soa_items (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    control_id TEXT NOT NULL,
    is_applicable BOOLEAN NOT NULL DEFAULT 1,
    justification TEXT NOT NULL, -- Mandatory justification for inclusion or exclusion
    implementation_status TEXT NOT NULL DEFAULT 'Planned', -- "Implemented", "In Progress", "Planned", "Not Implemented"
    responsible_role TEXT,
    target_date TEXT,
    auditor_verified BOOLEAN NOT NULL DEFAULT 0,
    verified_by TEXT,
    verified_at TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (control_id) REFERENCES iso_controls(id)
);

-- Information Security Risk Register
CREATE TABLE risk_items (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    risk_title TEXT NOT NULL,
    asset_or_process TEXT NOT NULL,
    threat TEXT NOT NULL,
    vulnerability TEXT NOT NULL,
    impacted_cia TEXT NOT NULL, -- "Confidentiality", "Integrity", "Availability" or combination
    inherent_likelihood INTEGER CHECK(inherent_likelihood BETWEEN 1 AND 5),
    inherent_impact INTEGER CHECK(inherent_impact BETWEEN 1 AND 5),
    inherent_risk_score INTEGER, -- Likelihood * Impact (1-25)
    inherent_risk_level TEXT NOT NULL,
    treatment_strategy TEXT NOT NULL, -- "Mitigate", "Avoid", "Transfer", "Accept"
    mapped_controls TEXT, -- JSON array of ISO control IDs (e.g. ["A.8.2", "A.8.24"])
    treatment_details TEXT,
    residual_likelihood INTEGER CHECK(residual_likelihood BETWEEN 1 AND 5),
    residual_impact INTEGER CHECK(residual_impact BETWEEN 1 AND 5),
    residual_risk_score INTEGER,
    residual_risk_level TEXT,
    risk_owner TEXT,
    status TEXT NOT NULL DEFAULT 'Open', -- "Open", "In Progress", "Mitigated", "Accepted"
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

-- Tamper-Evident Audit Trail
CREATE TABLE audit_logs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    performed_by TEXT NOT NULL,
    previous_state TEXT, -- JSON snapshot
    new_state TEXT,      -- JSON snapshot
    comment TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

---

## 7. Development Roadmap

### Phase 1: Foundation, Data Models & Document Ingestion (implemented baseline)
- [x] Initialize repository structure, configurations (`pyproject.toml`, `.env.example`).
- [x] Create SQLite database schema and SQLAlchemy ORM models (`Project`, `Document`, `ISOControl`, `AuditLog`).
- [x] Build file parsers (`pdfplumber` for PDF, `python-docx` for DOCX, `openpyxl` for XLSX).
- [x] Implement multi-layer file security (magic bytes, size limits, path traversal and symlink guards, atomic `xb` storage).
- [x] Implement document deduplication (SHA-256) per project.
- [x] Unit test suite for parsers, security guards, and database repository (38 passed, 2 skipped on Windows).

### Phase 2: Document Understanding & Content Analysis (specified; not implemented)
- [ ] Implement hierarchical document chunking preserving page, sheet, section, and table metadata.
- [ ] Build deterministic pre-filtering ruleset (`rules-v1`) with canonical composite hashing.
- [ ] Implement `MockLLMProvider` and structured Pydantic schema generation (offline, zero-cost default).
- [ ] Implement multi-dimensional semantic modality analysis (Obligation, Prohibition, Recommendation, Permission, Fact).
- [ ] Enforce audit-grade evidence taxonomy (`EVIDENCE_OF_DESIGN` vs `EVIDENCE_OF_CLAIM` vs `EVIDENCE_OF_OPERATION`).
- [ ] Implement historical analysis retention on document deletion (`ondelete="SET NULL"` with snapshot fields).
- [ ] Implement race-condition safe analysis versioning with `SQLITE_BUSY` backoff retries.
- [ ] Unit and integration tests for chunking, rules pre-filtering, and evidence extraction.

### Phase 3: Control Mapping, Gap Analysis, Risk Assessment & SoA (SPECIFIED; implementation pending)
- [ ] Implement versioned mapping from Phase 2 evidence to Clauses 4â€“10 and Annex A controls.
- [ ] Implement Gap Assessment drafts with explicit INFORMATION_ABSENT / INSUFFICIENT_EVIDENCE handling and human approval separation.
- [ ] Implement risk identification, organization-approved 5x5 likelihood/impact scoring, treatment and residual-risk review.
- [ ] Implement normalized risk-to-control links and evidence provenance.
- [ ] Implement the 93-control SoA baseline, applicability justifications and auditor sign-off.
- [ ] Make domain changes and audit events atomic; preserve approved history.
- [ ] Add unit, integration, migration, authorization and concurrency tests.

Detailed target behavior: [`docs/architecture/PHASE3_SPECIFICATION.md`](docs/architecture/PHASE3_SPECIFICATION.md). The current service methods are scaffolds; this phase is not represented as implemented.

### Phase 4: Streamlit Interactive Interface (after Phase 3 domain services)
- [ ] Build Streamlit core application shell and navigation state.
- [ ] Implement **Document Upload page**: multi-file dropzone, parsing feedback, and extracted text inspector.
- [ ] Implement **Gap Analysis page**: interactive matrix filtering by theme, compliance status filters, and detailed finding modals.
- [ ] Implement **Risk Register page**: editable risk table, 5x5 Plotly risk heatmap, and treatment management.
- [ ] Implement **Settings & Knowledge Base page**: API key management and control reference explorer.

### Phase 5: Reporting, Export & Production Readiness
- [ ] Implement XLSX and PDF export generators (Gap Analysis Report, Statement of Applicability - SoA, and Risk Register).
- [ ] End-to-end integration testing with realistic compliance documents.
- [ ] Performance optimization (caching extracted texts, batched database operations).
- [ ] Final documentation and user guide.

> **Note on Phase 4 / Phase 5:** the repository contains **no approved Phase 4 or Phase 5
> specification**. The items above are aspirational and are tracked as an open question in
> [`docs/MASTER_ROADMAP.md`](docs/MASTER_ROADMAP.md) §6. Parts of "Phase 4" (the Streamlit shell and
> pages) exist de-facto; see `docs/IMPLEMENTATION_STATUS.md` for the verified state. Do not treat
> Phase 4/5 as specified work.

---

## 8. Getting Started & Setup Guide

### Prerequisites
- **Python:** Python 3.12 or 3.13 recommended (64-bit).
- **Git:** Git 2.40+ installed.

### 1. Clone & Setup Virtual Environment
```bash
git clone https://github.com/your-org/AI-ISO27001.git
cd AI-ISO27001

# Create and activate Python 3.13 virtual environment
py -3.13 -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

# Linux / macOS:
source .venv/bin/activate
```

### 2. Install Dependencies
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
```

### 3. Environment Configuration
```powershell
# Copy example environment configuration
Copy-Item .env.example .env
```
*Note: By default, `AI_PROVIDER="mock"` is enabled. Mock mode supports local/offline legacy AI paths only; real semantic analysis requires `AI_PROVIDER="ollama"` with `OLLAMA_BASE_URL` and `OLLAMA_MODEL`. See `docs/deployment/CONFIGURATION.md`.*

### 4. Initialize Local Access (TASK 05.6A shell)
- The Streamlit UI is a **presentation layer**: authentication, session validation, authorization, project access, and dashboard metrics are handled by existing backend services.
- **First run (no active administrator):** the app shows a secure initial administrator bootstrap form backed by `BootstrapService` (explicit local setup only; no automatic bootstrap). Passwords are never stored/displayed in UI state, logs, or URLs.
- **Sign in:** credentials are authenticated via `AuthenticationService`; an opaque session token is retained **server-side only** and revalidated on every protected render/action.
- **Mandatory password change:** if the authenticated account has `must_change_password=True`, access is restricted to the password-change flow until the backend service completes the change (non-bypassable UI gate; trusted session still revalidated).
- **Project selection:** accessible projects are derived from trusted active memberships and validated server-side on every request; the UI never trusts user-supplied/project URL IDs and does not silently fall back to another project.
- **Dashboard:** project-scoped metrics are sourced from authorized existing services where available; unavailable metrics are shown as **"Not available"** and AI draft assessments are not counted as approved.
- **Current module status:** Dashboard and protected shell are implemented. The **Automation Center** (workflow catalogue, execution, history, recovery view) is implemented — see `ui/automation_center.py` and `docs/guides/AUTOMATION_CENTER_GUIDE.md`. Evidence management is implemented (see §T5.6B below). For the authoritative per-module status of Evidence, ISO Controls, Gap Analysis, Risk Register and Reports, consult `docs/IMPLEMENTATION_STATUS.md` rather than this README. Settings does not expose sensitive runtime secrets/DB URI/tokens.

### 5. Run Test Suite & Linter
```bash
# From repository root (PowerShell)
$env:PYTHONPATH='src'
python -m pytest -q

# Code style/lint checks
python -m ruff check .
```

### 6. Launch Streamlit Application
```bash
# From repository root (PowerShell recommended)
$env:PYTHONPATH='src'
streamlit run ui/app.py
```
- Use temporary/test databases for automated verification; do not run tests against real user data.
- Full browser/manual runtime verification of the Streamlit UI is **not claimed by automated tests alone** (AppTest coverage does not replace a browser session). Manual verification status should be recorded as **NOT VERIFIED** unless explicitly performed and documented.

---

## 9. Security & Compliance Safeguards

- **Offline-by-Default:** Operates with a local deterministic `MockLLMProvider` for zero-leakage local compliance evaluation.
- **Document intake:** filename/path checks, configurable 25 MiB default upload limit, extension/signature checks, OpenXML ZIP integrity check, and project-scoped SHA-256 duplicate detection. This is not a substitute for antivirus scanning or ZIP-bomb resource limits.
- **Tamper-Evident Audit Trail:** Every assessment modification, risk rating, and auditor approval is timestamped and recorded in the SQLite audit log.
- **Copyright Compliance:** Adheres to ISO copyright protections by utilizing only structural clause numbers, standard control codes, and non-copyrighted metadata summaries.

### T5.6B Evidence Management UI (stabilized)

Protected, project-scoped Evidence management in the existing Streamlit shell uses existing backend services (DocumentService, FileValidator/extractors, ControlMappingService, repositories, RBAC, audit logging):
- Upload supported formats (configured allowlist, e.g. PDF/DOCX/XLSX) with server-side validation and synchronous ingestion.
- List/search/filter/sort/paginate evidence with safe metadata/status display (no stored_path, secrets, hashes, tokens, SQL, tracebacks, or absolute paths).
- View extraction details and bounded read-only text preview; missing extracted text is not treated as missing evidence.
- Map evidence to ISO controls with required reason via existing mapping backend (project-isolated, RBAC/audit enforced). Mapping supports assessments but does not change compliance status; AI/draft outputs are not auto-approved.
- Delete with confirmation: DB delete + audit are atomic, stored-file cleanup is best-effort after commit (UI states cleanup attempted, not guaranteed).

**Known limitations:** no backend unlink/unmap API and no CONTROL_UNMAPPED action (UI does not provide fake unmap; mappings removed by cascade on document delete per backend/schema behavior). Stabilization details: docs/reports/task_05_6b_stabilization_report.md. Browser E2E for this stabilization run: NOT VERIFIED (AppTest/integration, full pytest, and ruff passed).

## Backup & Restore Operational Readiness (Stage 5.3)

Automatic Backup (via the existing Automation Engine `iso27001.backup_create`
task), retention planning with quarantine-based safe deletion, operational
monitoring, internal notifications, and isolated Restore Drills are implemented
in `src/iso_assistant/services/backup_operations_service.py` and surfaced in the
existing **Administration -> Backup & Restore** workspace. All automation is
disabled by default; automatic Backup and scheduled Drills require explicit
administrative enablement, and retention deletion is forbidden unless a policy
is enabled. See `docs/operations/BACKUP_RESTORE_RUNBOOK.md` and
`docs/reports/TASK_6_4_3_STAGE_5_3_BACKUP_RESTORE_OPERATIONAL_READINESS.md`.

## Deployment & Upgrade Readiness (Milestone 6.4.6)

Reproducible installation, controlled upgrade and recovery are documented in:

- `docs/INSTALLATION.md` � prerequisites, virtualenv, configuration, bootstrap, run.
- `docs/DEPLOYMENT.md` � supported profiles (Local Development, Local/Single-Host).
- `docs/UPGRADE.md` � preflight, backup, migrate, postflight, statuses.
- `docs/DATABASE_MIGRATIONS.md` � versioned SQLite migration mechanism.
- `docs/RECOVERY.md` � restore via the existing Backup & Restore.
- `docs/SUPPORTED_ENVIRONMENTS.md` � supported environment matrix.

CLI: `iso-assistant readiness`, `iso-assistant migrate [--dry-run]`,
`iso-assistant upgrade [--dry-run] [--backup-verified]`.
