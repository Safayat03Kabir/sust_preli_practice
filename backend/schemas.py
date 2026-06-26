# ---------------------------------------------------------
# backend/schemas.py
# ---------------------------------------------------------
# Pydantic v2 schemas for request validation and response
# shaping.
#
# Why a separate schemas layer?
#   - ORM models (`models.py`) describe *storage*.
#   - Schemas describe the *wire contract* — what callers
#     send and what the API returns.
#   - Keeping them apart lets us evolve the DB without
#     breaking clients and vice versa.
#
# Conventions:
#   - `*Create`  : payload the client sends.
#   - `*Read`    : payload the API returns (read-only shape).
#   - `*Update`  : optional-field payload for PATCH.
# ---------------------------------------------------------

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# =========================================================
# Patient
# =========================================================
class PatientBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    age: int = Field(..., ge=0, le=130)
    gender: str = Field(..., pattern="^(male|female|other)$")
    contact: Optional[str] = Field(default=None, max_length=40)


class PatientCreate(PatientBase):
    """Payload to create a new patient."""


class PatientUpdate(BaseModel):
    """All fields optional — used for PATCH semantics."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    age: Optional[int] = Field(default=None, ge=0, le=130)
    gender: Optional[str] = Field(default=None, pattern="^(male|female|other)$")
    contact: Optional[str] = Field(default=None, max_length=40)


class PatientRead(PatientBase):
    id: int
    created_at: datetime

    # Pydantic v2 ORM-mode flag — read attributes off ORM
    # objects without manual `.from_orm()` calls.
    model_config = ConfigDict(from_attributes=True)


# =========================================================
# Vitals
# =========================================================
class VitalsBase(BaseModel):
    blood_pressure: Optional[str] = Field(
        default=None,
        description='Systolic/diastolic, e.g. "120/80".',
        pattern=r"^\d{2,3}/\d{2,3}$",
    )
    heart_rate: Optional[float] = Field(default=None, ge=20, le=250)
    temp: Optional[float] = Field(default=None, ge=25.0, le=45.0)        # Celsius
    spo2: Optional[float] = Field(default=None, ge=0.0, le=100.0)       # Percent
    glucose: Optional[float] = Field(default=None, ge=0.0, le=1000.0)   # mg/dL


class VitalsCreate(VitalsBase):
    patient_id: int


class VitalsRead(VitalsBase):
    id: int
    patient_id: int
    timestamp: datetime

    model_config = ConfigDict(from_attributes=True)


# =========================================================
# Triage Report
# =========================================================
class TriageRequest(BaseModel):
    """
    Payload to generate a new triage report.

    Sentiment of `symptoms_text` is intentionally permissive
    — Bengali or English, single line or paragraph.
    """
    patient_id: int
    symptoms_text: str = Field(..., min_length=1, max_length=2000)
    vitals: VitalsBase = Field(default_factory=VitalsBase)


class TriageReportRead(BaseModel):
    id: int
    patient_id: int
    symptoms_text: str
    triage_score: int = Field(..., ge=0, le=10)
    referral_urgency: str
    ai_reasoning: str
    differential: list[str]
    suggested_actions: list[str]
    vitals_snapshot: dict[str, Any]
    vitals_flags: dict[str, Any]
    raw_response: dict[str, Any]
    timestamp: datetime

    model_config = ConfigDict(from_attributes=True)


class VitalsAnomalyReport(BaseModel):
    """Standalone vitals check (used by /triage/check-vitals)."""
    anomalies: list[str] = []
    score_modifier: int = 0
    details: dict[str, Any] = {}


# =========================================================
# Intake (Text) — Phase 1 placeholder for Voice/OCR
# =========================================================
class TextIntakePayload(BaseModel):
    """
    Plain-text symptom intake. In Phase 1 this is the only
    supported modality. When Voice/OCR modules land, new
    payload classes (AudioIntakePayload, ImageIntakePayload)
    will live alongside this one and be routed by the
    `intake` router.
    """
    patient_id: int
    text: str = Field(..., min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()