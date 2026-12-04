"""AI ISO 27001 Compliance Assistant - secure Streamlit entry point (TASK 05.6A).

Presentation layer only. Authentication, authorization, session validation,
project access checks, and business metrics are delegated to backend services.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Support `streamlit run ui/app.py` from repo root without requiring manual PYTHONPATH edits.
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
try:
    from iso_assistant.config import DatabaseConfigurationError
    from ui.auth import run_app
except DatabaseConfigurationError as exc:
    import streamlit as st

    st.error(f"Application configuration error: {exc}")
    st.stop()
else:
    run_app()
