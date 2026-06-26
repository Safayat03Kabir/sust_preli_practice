# ---------------------------------------------------------
# backend/routers/patients.py
# ---------------------------------------------------------
# Patient CRUD endpoints. Phase 1 keeps the surface minimal:
#   POST   /patients/        create
#   GET    /patients/        list (with optional ?search=)
#   GET    /patients/{id}    retrieve (with vitals + reports)
#   PATCH  /patients/{id}    update
#   DELETE /patients/{id}    remove (cascades to vitals + reports)
#
# Routers contain HTTP-shape logic only. All persistence
# concerns live behind the SQLAlchemy session injected via
# `Depends(get_db)`.
# ---------------------------------------------------------

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session, selectinload

from backend import models, schemas
from backend.database import get_db

router = APIRouter(prefix="/patients", tags=["patients"])


# ---------------------------------------------------------
# Reusable dependency annotations
# ---------------------------------------------------------
DbSession = Annotated[Session, Depends(get_db)]
_NOT_FOUND = "Patient not found"


@router.post(
    "/",
    response_model=schemas.PatientRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new patient record",
)
def create_patient(payload: schemas.PatientCreate, db: DbSession) -> models.Patient:
    patient = models.Patient(**payload.model_dump())
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


@router.get(
    "/",
    response_model=list[schemas.PatientRead],
    summary="List patients (optional search by name)",
)
def list_patients(
    db: DbSession,
    search: Annotated[Optional[str], Query(description="Case-insensitive name match")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[models.Patient]:
    q = db.query(models.Patient)
    if search:
        q = q.filter(models.Patient.name.ilike(f"%{search}%"))
    return q.order_by(models.Patient.created_at.desc()).limit(limit).all()


@router.get(
    "/{patient_id}",
    response_model=schemas.PatientRead,
    responses={404: {"description": _NOT_FOUND}},
    summary="Retrieve a single patient",
)
def get_patient(patient_id: int, db: DbSession) -> models.Patient:
    patient = (
        db.query(models.Patient)
        .options(
            selectinload(models.Patient.vitals),
            selectinload(models.Patient.triage_reports),
        )
        .filter(models.Patient.id == patient_id)
        .first()
    )
    if patient is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return patient


@router.patch(
    "/{patient_id}",
    response_model=schemas.PatientRead,
    responses={404: {"description": _NOT_FOUND}},
    summary="Partially update a patient",
)
def update_patient(
    patient_id: int,
    payload: schemas.PatientUpdate,
    db: DbSession,
) -> models.Patient:
    patient = db.query(models.Patient).filter(models.Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(patient, field, value)

    db.commit()
    db.refresh(patient)
    return patient


@router.delete(
    "/{patient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={404: {"description": _NOT_FOUND}},
    summary="Delete a patient (cascades to vitals + reports)",
)
def delete_patient(patient_id: int, db: DbSession) -> Response:
    patient = db.query(models.Patient).filter(models.Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    db.delete(patient)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)