# ---------------------------------------------------------
# backend/database.py
# ---------------------------------------------------------
# Centralized SQLAlchemy bootstrap for the Triage MVP.
#
# Responsibilities:
#   1. Load connection settings from environment variables.
#   2. Construct a single SQLAlchemy Engine (connection pool).
#   3. Expose a `SessionLocal` factory for request-scoped
#      database sessions.
#   4. Declare the declarative `Base` used by every ORM model
#      in `backend/models.py`.
#   5. Provide a FastAPI dependency (`get_db`) that yields a
#      session and guarantees proper teardown.
#
# DESIGN NOTE — PLUG-AND-PLAY:
#   The data layer is intentionally isolated from the
#   routers/services so we can swap PostgreSQL for another
#   store (e.g. SQLite for offline field use) by changing
#   only the `DATABASE_URL`. No router code touches the
#   engine directly.
# ---------------------------------------------------------

import os
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# Load .env from the project root so DATABASE_URL is available
# regardless of where uvicorn is launched from.
load_dotenv()


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------
DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    # Fallback matches docker-compose.yml defaults.
    # psycopg3 dialect: SQLAlchemy speaks it natively; only the
    # prefix differs from the legacy psycopg2 DSN.
    "postgresql+psycopg://triage_admin:triage_pass@localhost:5432/triage_db",
)

# Echo SQL to stdout — handy while wiring the schema.
# Set SQL_ECHO=0 in production to silence it.
SQL_ECHO: bool = os.getenv("SQL_ECHO", "1") == "1"


# ---------------------------------------------------------
# Engine & Session factory
# ---------------------------------------------------------
# `pool_pre_ping` revives stale connections — important for
# long-running workers and remote DBs.
engine: Engine = create_engine(
    DATABASE_URL,
    echo=SQL_ECHO,
    pool_pre_ping=True,
    future=True,
)

# `autoflush=False` keeps transactions predictable for
# services that read-then-write within a single request.
SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    future=True,
)


# ---------------------------------------------------------
# Declarative base
# ---------------------------------------------------------
# All ORM models in `backend/models.py` inherit from `Base`.
class Base(DeclarativeBase):
    """Project-wide declarative base for ORM models."""
    pass


# ---------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------
def get_db() -> Generator[Session, None, None]:
    """
    Yield a request-scoped SQLAlchemy session.

    Usage in a router::

        @router.get("/...")
        def handler(db: Session = Depends(get_db)):
            ...

    The session is always closed, even when the handler
    raises an exception.
    """
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------
# Startup helper
# ---------------------------------------------------------
def init_db() -> None:
    """
    Create all tables declared on `Base.metadata`.

    For Phase 1 this is sufficient; once schema evolves we
    will introduce Alembic migrations (already in
    `requirements.txt`) and replace this call with
    `alembic upgrade head`.
    """
    # Import models here to avoid circular imports and ensure
    # every table is registered against `Base.metadata`.
    from backend import models  # noqa: F401  (side-effect import)

    Base.metadata.create_all(bind=engine)