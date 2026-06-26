# ---------------------------------------------------------
# backend/routers/triage.py
# ---------------------------------------------------------
# Triage orchestration endpoints.
#
#   POST /triage/                generate + persist a report
#   GET  /triage/check-vitals    run threshold analysis only
#   GET  /triage/patient/{id}    list historical reports
#   GET  /triage/{report_id}     fetch one report
#
# Pipeline (POST /triage/):
#   1. Validate the patient exists.
#   2. Translate symptoms -> English (if Bengali).
#   3. Run deterministic vitals anomaly analysis.
#   4. Call the LLM service for clinical reasoning.
#   5. Persist `Vitals` + `TriageReport` atomically.
#
# This router owns the WORKFLOW. Each individual step is a
# pure function in `services/`, so swapping the LLM or
# adding RAG is a one-file change.
# ---------------------------------------------------------

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend import models, schemas
from backend.database import get_db
from backend.services.llm_service import generate_triage
from backend.services.translation_service import translate_to_english
from backend.services.vitals_service import analyze_vitals

router = APIRouter(prefix="/triage", tags=["triage"])

DbSession = Annotated[Session, Depends(get_db)]

_NOT_FOUND_PATIENT = "Patient not found"
_NOT_FOUND_REPORT = "Triage report not found"


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------
def _snapshot(payload: schemas.VitalsBase) -> dict:
    """Strip Nones so the JSON column stays clean."""
    return {k: v for k, v in payload.model_dump().items() if v is not None}


# ---------------------------------------------------------
# Endpoints
# ---------------------------------------------------------
@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    responses={404: {"description": _NOT_FOUND_PATIENT}},
    summary="Generate and persist a triage report",
)
def create_triage_report(
    payload: schemas.TriageRequest,
    db: DbSession,
) -> schemas.TriageReportRead:
    # 1) Patient must exist
    patient = (
        db.query(models.Patient)
        .filter(models.Patient.id == payload.patient_id)
        .first()
    )
    if patient is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND_PATIENT)

    # 2) Translate symptoms if needed
    symptoms_en = translate_to_english(payload.symptoms_text)

    # 3) Deterministic vitals analysis
    anomaly_report = analyze_vitals(**payload.vitals.model_dump())

    # 4) Persist the vitals row so the snapshot has an FK anchor
    vitals_row = models.Vitals(
        patient_id=patient.id,
        **_snapshot(payload.vitals),
    )
    db.add(vitals_row)

    # 5) LLM call
    triage = generate_triage(
        symptoms_en=symptoms_en,
        anomaly_report=anomaly_report,
        patient_context={"age": patient.age, "gender": patient.gender},
    )

    # 6) Persist the triage report
    report = models.TriageReport(
        patient_id=patient.id,
        symptoms_text=payload.symptoms_text,
        triage_score=triage["triage_score"],
        referral_urgency=triage["referral_urgency"],
        ai_reasoning=triage["reasoning"],
        differential=triage["differential"],
        suggested_actions=triage["first_aid"],
        vitals_snapshot=_snapshot(payload.vitals),
        vitals_flags=anomaly_report,
        raw_response=triage.get("raw_response", {}),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@router.post(
    "/check-vitals",
    summary="Run threshold analysis without persisting or calling the LLM",
)
def check_vitals(payload: schemas.VitalsBase) -> schemas.VitalsAnomalyReport:
    """Useful for the UI to preview anomalies live as the user types."""
    result = analyze_vitals(**payload.model_dump())
    return schemas.VitalsAnomalyReport(
        anomalies=result["anomalies"],
        score_modifier=result["score_modifier"],
        details=result["details"],
    )


@router.get(
    "/patient/{patient_id}",
    response_model=list[schemas.TriageReportRead],
    summary="List all triage reports for a patient (newest first)",
)
def list_patient_reports(patient_id: int, db: DbSession) -> list[models.TriageReport]:
    return (
        db.query(models.TriageReport)
        .filter(models.TriageReport.patient_id == patient_id)
        .order_by(models.TriageReport.timestamp.desc())
        .all()
    )


@router.get(
    "/{report_id}",
    response_model=schemas.TriageReportRead,
    responses={404: {"description": _NOT_FOUND_REPORT}},
    summary="Retrieve a single triage report",
)
def get_triage_report(report_id: int, db: DbSession) -> models.TriageReport:
    report = (
        db.query(models.TriageReport)
        .filter(models.TriageReport.id == report_id)
        .first()
    )
    if report is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND_REPORT)
    return report