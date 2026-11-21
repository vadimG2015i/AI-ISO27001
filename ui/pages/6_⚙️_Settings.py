"""Settings page (protected shell, no sensitive runtime exposure)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st

from ui.auth import (
    get_valid_selected_project,
    render_password_change_screen,
    render_settings,
    render_sidebar,
    require_trusted_session,
)

trusted = require_trusted_session(allow_password_change=False)
project = get_valid_selected_project(trusted)
render_sidebar(trusted, project)

if st.session_state.get("show_password_change"):
    render_password_change_screen(trusted, mandatory=False)
    if st.button("Cancel"):
        st.session_state["show_password_change"] = False
        st.rerun()
else:
    render_settings(trusted, project)
