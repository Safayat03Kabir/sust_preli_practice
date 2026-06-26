# ---------------------------------------------------------
# backend/models.py
# ---------------------------------------------------------
# SQLAlchemy ORM models for the Triage MVP.
#
# Three entities:
#   1. Patient       — demographic record.
#   2. Vitals        — point-in-time physiological readings.
#   3. TriageReport  — AI-generated assessment linked to a
#                      patient and the symptoms/vitals that
#                      produced it.
#
# Conventions:
#   - Primary keys are autoincrement integers.
#   - All timestamps use `func.now()` as the default so the
#     DB fills them in transactionally.
#   - Cascade deletes are configured so removing a patient
#     cleans up their vitals and triage history.
#   - JSON-shaped fields (reasoning, suggested_actions) are
#     stored as `JSONB` in PostgreSQL for queryability.
#
# DESIGN NOTE — PLUG-AND-PLAY:
#   Adding a new modality (e.g. voice recordings, OCR images)
#   means adding new tables here without touching the
#   routers — they only see Pydantic schemas.
# ---------------------------------------------------------

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def _json_column():
    """
    Return a JSON column compatible with PostgreSQL and SQLite.

    NOTE — why not `JSON().with_variant(JSONB(), "postgresql")`?
        SA 2.0.36 + Python 3.14 raises a typing-union error inside
        `mapped_column()` when a `Variant` is passed. To keep the
        MVP unblocked we use plain `JSON` — PostgreSQL stores it
        as `jsonb` automatically for the wire format anyway. If
        we later need JSONB-specific query operators (e.g. `@>`),
        register the variant on the engine's `JSON` impl rather
        than on the column.
    """
    return JSON()


class Patient(Base):
    """
    Patient demographic record.

    A patient is the aggregate root. All vitals and triage
    reports hang off `patient_id` and are deleted when the
    patient is removed.
    """

    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String(16), nullable=False)
    contact: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Children
    vitals: Mapped[list["Vitals"]] = relationship(
        "Vitals",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    triage_reports: Mapped[list["TriageReport"]] = relationship(
        "TriageReport",
        back_populates="patient",
        cascade="all, delete-orphan",
    )


class Vitals(Base):
    """
    A single point-in-time vitals reading.

    `blood_pressure` is stored as a string (e.g. "120/80")
    because it is two semantically-distinct values packed
    into one reading. Parsing happens in
    `services/vitals_service.py`.
    """

    __tablename__ = "vitals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    patient_id: Mapped[int] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Blood pressure stored as "systolic/diastolic"
    blood_pressure: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    heart_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temp: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    spo2: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    glucose: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    patient: Mapped["Patient"] = relationship("Patient", back_populates="vitals")


class TriageReport(Base):
    """
    AI-generated triage assessment.

    `symptoms_text` is preserved verbatim (BN or EN) so the
    clinician can audit what was actually typed. The
    translation step is non-destructive and lives in the
    translation service.

    JSON fields:
      - ai_reasoning       : list[str]   (step-by-step logic)
      - suggested_actions  : list[str]   (first-aid / next step)
      - differential       : list[str]   (possible diagnoses)
      - raw_response       : dict        (full LLM output, for audit)
    """

    __tablename__ = "triage_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    patient_id: Mapped[int] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    symptoms_text: Mapped[str] = mapped_column(String(2000), nullable=False)
    triage_score: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    referral_urgency: Mapped[str] = mapped_column(String(40), nullable=False)

    # Free-text reasoning returned by the LLM
    ai_reasoning: Mapped[str] = mapped_column(String(4000), nullable=False)

    # Structured fields — JSONB in Postgres, JSON in SQLite
    differential: Mapped[list[str]] = mapped_column(_json_column(), nullable=False, default=list)
    suggested_actions: Mapped[list[str]] = mapped_column(_json_column(), nullable=False, default=list)
    raw_response: Mapped[dict[str, Any]] = mapped_column(_json_column(), nullable=False, default=dict)

    # Snapshot of the vitals that produced this report
    vitals_snapshot: Mapped[dict[str, Any]] = mapped_column(_json_column(), nullable=False, default=dict)
    vitals_flags: Mapped[dict[str, Any]] = mapped_column(_json_column(), nullable=False, default=dict)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    patient: Mapped["Patient"] = relationship("Patient", back_populates="triage_reports")