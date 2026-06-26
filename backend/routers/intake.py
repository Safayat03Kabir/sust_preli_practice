# ---------------------------------------------------------
# backend/routers/intake.py
# ---------------------------------------------------------
# Symptom intake endpoints. Phase 1 accepts TEXT ONLY.
#
# This router is intentionally small and modality-agnostic.
# It is the entry point for ALL symptom capture. Future
# phases add sibling modules:
#
#   routers/voice_intake.py   ->  Speech-to-Text adapter
#                                that converts audio -> text
#                                then DELEGATES to this
#                                router's pipeline.
#
#   routers/ocr_intake.py     ->  Image -> text via OCR,
#                                then DELEGATES here.
#
# The actual triage is owned by `routers/triage.py`; this
# router simply records an `IntakeEvent` so the UI can
# show "captured" before the clinician clicks "Generate
# Triage Report".
# ---------------------------------------------------------

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend import models, schemas
from backend.database import get_db
from backend.services.translation_service import (
    looks_bengali,
    translate_to_english,
)

router = APIRouter(prefix="/intake", tags=["intake"])

DbSession = Annotated[Session, Depends(get_db)]


class IntakeResponse(BaseModel):
    """Result returned to the UI after capturing symptoms."""
    patient_id: int
    text_original: str
    text_english: str
    detected_language: str        # "bn" | "en"
    was_translated: bool


_NOT_FOUND = "Patient not found"


@router.post(
    "/text",
    status_code=status.HTTP_201_CREATED,
    responses={404: {"description": _NOT_FOUND}},
    summary="Capture typed symptom text (Bengali or English)",
)
def capture_text(
    payload: schemas.TextIntakePayload,
    db: DbSession,
) -> IntakeResponse:
    """
    Phase 1 intake: validate the patient, run translation
    if needed, and persist nothing yet. Triage is generated
    in a separate request so the clinician can review the
    intake before invoking the LLM.
    """
    patient = (
        db.query(models.Patient)
        .filter(models.Patient.id == payload.patient_id)
        .first()
    )
    if patient is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    original = payload.text
    english = translate_to_english(original)

    return IntakeResponse(
        patient_id=patient.id,
        text_original=original,
        text_english=english,
        detected_language="bn" if looks_bengali(original) else "en",
        was_translated=english != original,
    )