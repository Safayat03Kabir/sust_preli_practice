# ---------------------------------------------------------
# backend/main.py
# ---------------------------------------------------------
# FastAPI entry point. Wires routers, configures CORS for
# the Streamlit frontend, and initializes the schema on
# startup (Phase 1 only — Alembic takes over later).
#
# Run locally:
#     uvicorn backend.main:app --reload --port 8000
#
# Interactive docs:
#     http://localhost:8000/docs
#     http://localhost:8000/redoc
# ---------------------------------------------------------

from __future__ import annotations

import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import __version__
from backend.database import init_db
from backend.routers import intake, patients, triage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s :: %(message)s")
logger = logging.getLogger("backend")


# ---------------------------------------------------------
# App factory
# ---------------------------------------------------------
def create_app() -> FastAPI:
    app = FastAPI(
        title="AI-Powered Rural Healthcare Triage Assistant",
        version=__version__,
        description=(
            "Phase 1 MVP. Text-only symptom intake, deterministic vitals "
            "anomaly detection, and LLM-driven triage scoring."
        ),
    )

    # ---- CORS ----
    # Streamlit runs on 8501 by default. Tighten this list in prod.
    origins = [
        o.strip()
        for o in os.getenv(
            "CORS_ALLOW_ORIGINS",
            "http://localhost:8501,http://127.0.0.1:8501",
        ).split(",")
        if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ---- Routers ----
    app.include_router(patients.router)
    app.include_router(intake.router)
    app.include_router(triage.router)

    # ---- Lifecycle ----
    @app.on_event("startup")
    def _on_startup() -> None:
        logger.info("Starting Triage backend v%s", __version__)
        try:
            init_db()
        except Exception:
            # Don't crash the process if the DB is unreachable;
            # surface the error in logs so devs see it immediately.
            logger.exception("Database initialization failed.")

    @app.get("/health", tags=["meta"], summary="Liveness probe")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app


# uvicorn target: `uvicorn backend.main:app`
app = create_app()