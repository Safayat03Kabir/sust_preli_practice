# ---------------------------------------------------------
# frontend/components/api_client.py
# ---------------------------------------------------------
# Thin REST client for the FastAPI backend. Lives in its own
# module so render components can import it without dragging
# the components package (and any cycle) along with them.
# ---------------------------------------------------------
from __future__ import annotations

import os
from typing import Any, Optional

import requests

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")


def api_get(path: str, **params: Any) -> Any:
    """GET wrapper. Raises on non-2xx so the UI can show the message."""
    r = requests.get(f"{API_BASE_URL}{path}", params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def api_post(path: str, payload: Optional[dict] = None) -> Any:
    """POST wrapper. Longer timeout because LLM calls can be slow."""
    r = requests.post(
        f"{API_BASE_URL}{path}",
        json=payload or {},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


__all__ = ["API_BASE_URL", "api_get", "api_post"]