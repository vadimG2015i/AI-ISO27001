"""Risk register placeholder page (protected shell)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ui.auth import (
    get_valid_selected_project,
    render_placeholder,
    render_sidebar,
    require_trusted_session,
)

trusted = require_trusted_session()
project = get_valid_selected_project(trusted)
render_sidebar(trusted, project)
render_placeholder(
    "Risk register",
    "Risk identification, treatment, and effectiveness review workflows are not implemented in this phase.",
    trusted,
    project,
)
