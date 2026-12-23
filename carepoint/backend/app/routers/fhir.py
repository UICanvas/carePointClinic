from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..deps import authorize_patient, get_db, get_now, require_roles
from ..models import Observation, User
from ..services.fhir import observation_to_fhir, patient_to_fhir

router = APIRouter(prefix="/fhir", tags=["fhir"])
READERS = require_roles("patient", "clinician")


def fhir_json(data: dict) -> JSONResponse:
    return JSONResponse(content=data, media_type="application/fhir+json")


@router.get("/Patient/{patient_id}")
def fhir_patient(patient_id: int, user: User = Depends(READERS), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "READ_FHIR")
    audit.record(db, now, user, "READ_FHIR", p.id, detail="Patient")
    db.commit()
    return fhir_json(patient_to_fhir(p))


@router.get("/Observation")
def fhir_observations(patient: int, user: User = Depends(READERS), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient, "READ_FHIR")
    rows = list(db.scalars(select(Observation).where(Observation.patient_id == p.id).order_by(Observation.effective_at.desc())))
    audit.record(db, now, user, "READ_FHIR", p.id, detail="Observation")
    db.commit()
    return fhir_json({"resourceType": "Bundle", "type": "searchset", "total": len(rows),
                      "entry": [{"resource": observation_to_fhir(o)} for o in rows]})
