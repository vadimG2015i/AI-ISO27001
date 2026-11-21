"""Evidence Management page (protected, project-scoped).

Uses existing DocumentService, ControlMappingService, repositories, RBAC,
project isolation, and AuditLogger-backed services. Presentation layer only.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ui.auth import get_valid_selected_project, render_sidebar, require_trusted_session
from ui.evidence import render_evidence_page

trusted = require_trusted_session()
project = get_valid_selected_project(trusted)
render_sidebar(trusted, project)
render_evidence_page(trusted, project)
