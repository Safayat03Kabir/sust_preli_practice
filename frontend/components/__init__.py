# ---------------------------------------------------------
# frontend/components/__init__.py
# ---------------------------------------------------------
# UI component namespace. `app.py` imports renderers from
# here so each tab stays under a few hundred lines.
# ---------------------------------------------------------
from frontend.components.patient_form import render_patient_form
from frontend.components.triage_panel import render_triage_panel

__all__ = ["render_patient_form", "render_triage_panel"]


# ---------------------------------------------------------
# Shared API client lives in its own module to avoid the
# circular import that occurred when renderers tried to pull
# `api_get` / `api_post` through this package.
# ---------------------------------------------------------
from frontend.components.api_client import api_get, api_post  # noqa: F401