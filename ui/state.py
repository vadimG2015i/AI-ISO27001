"""Minimal Streamlit session-state helpers (presentation only).

Trusted identity/session/project authorization are resolved server-side via
`ui.auth` and backend services on every protected render. This module must not
store or construct UserContext, roles, passwords, hashes, or tokens beyond what
Streamlit requires for opaque server-side state managed by auth helpers.
"""

from __future__ import annotations


# Compatibility placeholders kept intentionally empty for 05.6A.
# Previous untrusted keys (active_project_id, current_user_name/role defaults)
# were removed to prevent UI-state trust.
