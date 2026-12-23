from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..deps import authorize_patient, get_db, get_now, require_roles
from ..models import Medication, Note, Observation, Patient, User
from ..schemas import MedicationIn, MedicationOut, NoteIn, NoteOut, ObservationIn, ObservationOut, PatientOut
from ..services import clinical
from ..services.redaction import redact

router = APIRouter(tags=["clinical"])
CLINICIAN = require_roles("clinician")


def patient_out(p: Patient) -> PatientOut:
    return PatientOut(id=p.id, mrn=p.mrn, full_name=p.user.full_name, date_of_birth=p.date_of_birth, sex=p.sex,
                      allergies=p.allergies or [], conditions=p.conditions or [], primary_clinician_id=p.primary_clinician_id,
                      primary_clinician_name=p.clinician.full_name)


def observation_out(o: Observation) -> ObservationOut:
    return ObservationOut(id=o.id, code=o.code, display=o.display, value=o.value, unit=o.unit, flag=o.flag,
                          critical=o.flag.startswith("critical"), effective_at=o.effective_at)


def medication_out(m: Medication) -> MedicationOut:
    return MedicationOut(id=m.id, name=m.name, drug_class=m.drug_class, dose=m.dose, frequency=m.frequency, status=m.status,
                         started_at=m.started_at, warnings=m.warnings or [], override_reason=m.override_reason)


def note_out(n: Note) -> NoteOut:
    return NoteOut(id=n.id, author_name=n.author.full_name, created_at=n.created_at, text=n.text, draft_summary=n.draft_summary,
                   summary_status=n.summary_status, ai_generated=n.draft_summary is not None)


# ---- patients ------------------------------------------------------------------------------------------
@router.get("/patients", response_model=list[PatientOut])
def list_patients(user: User = Depends(require_roles("patient", "clinician")), db: Session = Depends(get_db),
                  now: datetime = Depends(get_now)):
    if user.role == "patient":
        rows = list(db.scalars(select(Patient).where(Patient.user_id == user.id)))
    else:
        rows = list(db.scalars(select(Patient).where(Patient.primary_clinician_id == user.id).order_by(Patient.id)))
    audit.record(db, now, user, "LIST_PATIENTS", detail=f"{len(rows)} returned")
    db.commit()
    return [patient_out(p) for p in rows]


@router.get("/patients/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: int, user: User = Depends(require_roles("patient", "clinician")), db: Session = Depends(get_db),
                now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "READ_PATIENT")
    audit.record(db, now, user, "READ_PATIENT", p.id)
    db.commit()
    return patient_out(p)


# ---- observations ------------------------------------------------------------------------------------------
@router.get("/patients/{patient_id}/observations", response_model=list[ObservationOut])
def list_observations(patient_id: int, code: str | None = None, user: User = Depends(require_roles("patient", "clinician")),
                      db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "READ_OBSERVATIONS")
    q = select(Observation).where(Observation.patient_id == p.id).order_by(Observation.effective_at.desc(), Observation.id.desc())
    if code:
        q = q.where(Observation.code == code)
    rows = list(db.scalars(q.limit(200)))
    audit.record(db, now, user, "READ_OBSERVATIONS", p.id)
    db.commit()
    return [observation_out(o) for o in rows]


@router.post("/patients/{patient_id}/observations", response_model=ObservationOut, status_code=201)
def add_observation(patient_id: int, body: ObservationIn, user: User = Depends(CLINICIAN), db: Session = Depends(get_db),
                    now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "WRITE_OBSERVATION")
    try:
        ref = clinical.validate_observation(body.code, body.value, body.unit)
    except clinical.ObservationError as e:
        raise HTTPException(422, str(e)) from e
    when = body.effective_at or now
    if when > now + timedelta(minutes=5):
        raise HTTPException(422, "An observation cannot be dated in the future.")
    flag = clinical.flag_observation(body.code, body.value)
    obs = Observation(patient_id=p.id, code=body.code, display=ref["display"], value=body.value, unit=body.unit, flag=flag,
                      effective_at=when, recorded_by=user.id)
    db.add(obs)
    audit.record(db, now, user, "WRITE_OBSERVATION", p.id, detail=f"{body.code} {flag}")
    db.commit()
    return observation_out(obs)


@router.get("/alerts")
def clinician_alerts(user: User = Depends(CLINICIAN), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    """Critical results from the last 7 days across the clinician's own patients."""
    rows = db.execute(
        select(Observation, Patient).join(Patient, Patient.id == Observation.patient_id)
        .where(Patient.primary_clinician_id == user.id, Observation.flag.in_(["critical-low", "critical-high"]),
               Observation.effective_at >= now - timedelta(days=7))
        .order_by(Observation.effective_at.desc())).all()
    audit.record(db, now, user, "READ_ALERTS", detail=f"{len(rows)} critical")
    db.commit()
    return [{"patient_id": p.id, "patient_name": p.user.full_name, "observation": observation_out(o).model_dump(mode="json")}
            for o, p in rows]


# ---- medications -----------------------------------------------------------------------------------------------
@router.get("/patients/{patient_id}/medications", response_model=list[MedicationOut])
def list_medications(patient_id: int, user: User = Depends(require_roles("patient", "clinician")), db: Session = Depends(get_db),
                     now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "READ_MEDICATIONS")
    rows = list(db.scalars(select(Medication).where(Medication.patient_id == p.id).order_by(Medication.status, Medication.id.desc())))
    audit.record(db, now, user, "READ_MEDICATIONS", p.id)
    db.commit()
    return [medication_out(m) for m in rows]


@router.post("/patients/{patient_id}/medications", response_model=MedicationOut, status_code=201)
def prescribe(patient_id: int, body: MedicationIn, user: User = Depends(CLINICIAN), db: Session = Depends(get_db),
              now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "PRESCRIBE")
    current = db.scalars(select(Medication).where(Medication.patient_id == p.id, Medication.status == "active"))
    active = [(m.name, m.drug_class) for m in current]
    warnings = clinical.check_prescription(body.name, p.allergies or [], active)
    blocking = [w for w in warnings if w.severity == "contraindicated"]
    reason = (body.override_reason or "").strip() or None
    if blocking and not reason:
        audit.record(db, now, user, "PRESCRIBE", p.id, "denied", f"blocked: {body.name}")
        db.commit()
        raise HTTPException(409, {"message": "Contraindicated. Provide an override reason to prescribe anyway.",
                                  "warnings": [w.as_dict() for w in warnings]})
    med = Medication(patient_id=p.id, name=body.name.strip(), drug_class=clinical.drug_class(body.name), dose=body.dose,
                     frequency=body.frequency, status="active", prescribed_by=user.id, started_at=now,
                     warnings=[w.as_dict() for w in warnings], override_reason=reason if blocking else None)
    db.add(med)
    audit.record(db, now, user, "PRESCRIBE", p.id, detail=f"{body.name}" + (" (override)" if blocking else ""))
    db.commit()
    return medication_out(med)


@router.post("/patients/{patient_id}/medications/{med_id}/stop", response_model=MedicationOut)
def stop_medication(patient_id: int, med_id: int, user: User = Depends(CLINICIAN), db: Session = Depends(get_db),
                    now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "STOP_MEDICATION")
    med = db.get(Medication, med_id)
    if not med or med.patient_id != p.id:
        raise HTTPException(404, "Medication not found")
    med.status = "stopped"
    audit.record(db, now, user, "STOP_MEDICATION", p.id, detail=med.name)
    db.commit()
    return medication_out(med)


# ---- notes + AI-assisted summary ---------------------------------------------------------------------------------
@router.get("/patients/{patient_id}/notes", response_model=list[NoteOut])
def list_notes(patient_id: int, user: User = Depends(CLINICIAN), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "READ_NOTES")
    rows = list(db.scalars(select(Note).where(Note.patient_id == p.id).order_by(Note.created_at.desc(), Note.id.desc())))
    audit.record(db, now, user, "READ_NOTES", p.id)
    db.commit()
    return [note_out(n) for n in rows]


@router.post("/patients/{patient_id}/notes", response_model=NoteOut, status_code=201)
def add_note(patient_id: int, body: NoteIn, user: User = Depends(CLINICIAN), db: Session = Depends(get_db),
             now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "WRITE_NOTE")
    note = Note(patient_id=p.id, author_id=user.id, text=body.text.strip(), created_at=now)
    db.add(note)
    audit.record(db, now, user, "WRITE_NOTE", p.id)
    db.commit()
    return note_out(note)


def _own_note(db: Session, p: Patient, note_id: int) -> Note:
    note = db.get(Note, note_id)
    if not note or note.patient_id != p.id:
        raise HTTPException(404, "Note not found")
    return note


@router.post("/patients/{patient_id}/notes/{note_id}/summary", response_model=NoteOut)
def draft_summary(patient_id: int, note_id: int, request: Request, user: User = Depends(CLINICIAN), db: Session = Depends(get_db),
                  now: datetime = Depends(get_now)):
    """Direct identifiers are redacted BEFORE the text reaches any summarizer. The result is a draft that
    is not part of the record until the author approves it."""
    p = authorize_patient(db, now, user, patient_id, "GENERATE_SUMMARY")
    note = _own_note(db, p, note_id)
    safe = redact(note.text, [p.user.full_name], [p.mrn])
    summarizer = request.app.state.summarizer
    note.draft_summary, note.summary_status, note.summary_approved_by = summarizer.summarize(safe), "draft", None
    audit.record(db, now, user, "GENERATE_SUMMARY", p.id, detail=f"note {note.id} via {summarizer.name}")
    db.commit()
    return note_out(note)


@router.post("/patients/{patient_id}/notes/{note_id}/summary/approve", response_model=NoteOut)
def approve_summary(patient_id: int, note_id: int, user: User = Depends(CLINICIAN), db: Session = Depends(get_db),
                    now: datetime = Depends(get_now)):
    p = authorize_patient(db, now, user, patient_id, "APPROVE_SUMMARY")
    note = _own_note(db, p, note_id)
    if note.summary_status != "draft":
        raise HTTPException(409, "There is no draft summary to approve.")
    note.summary_status, note.summary_approved_by = "approved", user.id
    audit.record(db, now, user, "APPROVE_SUMMARY", p.id, detail=f"note {note.id}")
    db.commit()
    return note_out(note)
