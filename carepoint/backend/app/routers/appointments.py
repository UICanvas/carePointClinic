from __future__ import annotations

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import audit
from ..deps import authorize_patient, current_user, get_db, get_now, require_roles
from ..models import Appointment, Patient, User
from ..schemas import AppointmentIn, AppointmentOut, ClinicianOut, SlotsOut
from ..services.scheduling import SLOT, SchedulingError, available_slots, can_patient_cancel, validate_start

router = APIRouter(tags=["appointments"])
BOOKERS = require_roles("patient", "clinician")


def appointment_out(a: Appointment) -> AppointmentOut:
    return AppointmentOut(id=a.id, patient_id=a.patient_id, patient_name=a.patient.user.full_name, clinician_id=a.clinician_id,
                          clinician_name=a.clinician.full_name, start=a.start, end=a.end, reason=a.reason, status=a.status)


@router.get("/clinicians", response_model=list[ClinicianOut])
def clinicians(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.role == "clinician", User.active.is_(True)).order_by(User.full_name))
    return [ClinicianOut(id=c.id, full_name=c.full_name) for c in rows]


@router.get("/clinicians/{clinician_id}/slots", response_model=SlotsOut)
def slots(clinician_id: int, day: date = Query(alias="date"), user: User = Depends(BOOKERS), db: Session = Depends(get_db),
          now: datetime = Depends(get_now)):
    clinician = db.get(User, clinician_id)
    if not clinician or clinician.role != "clinician" or not clinician.active:
        raise HTTPException(404, "Clinician not found")
    if day < now.date() or day > now.date() + timedelta(days=60):
        raise HTTPException(422, "Choose a date within the next 60 days.")
    start, end = datetime.combine(day, time.min), datetime.combine(day + timedelta(days=1), time.min)
    booked = {a.start for a in db.scalars(select(Appointment).where(
        Appointment.clinician_id == clinician_id, Appointment.status == "booked", Appointment.start >= start, Appointment.start < end))}
    return SlotsOut(date=day, slots=available_slots(day, booked, now))


@router.post("/appointments", response_model=AppointmentOut, status_code=201)
def book(body: AppointmentIn, user: User = Depends(BOOKERS), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    clinician = db.get(User, body.clinician_id)
    if not clinician or clinician.role != "clinician" or not clinician.active:
        raise HTTPException(404, "Clinician not found")
    if user.role == "patient":
        patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
        if not patient:
            raise HTTPException(404, "Patient record not found")
    else:
        if body.patient_id is None:
            raise HTTPException(422, "patient_id is required when a clinician books.")
        if body.clinician_id != user.id:
            raise HTTPException(403, "Clinicians book their own schedule.")
        patient = authorize_patient(db, now, user, body.patient_id, "BOOK_APPOINTMENT")
    try:
        validate_start(body.start, now)
    except SchedulingError as e:
        raise HTTPException(422, str(e)) from e
    if db.scalar(select(Appointment.id).where(Appointment.clinician_id == clinician.id, Appointment.start == body.start,
                                              Appointment.status == "booked")):
        raise HTTPException(409, "That time is no longer available.")
    if db.scalar(select(Appointment.id).where(Appointment.patient_id == patient.id, Appointment.start == body.start,
                                              Appointment.status == "booked")):
        raise HTTPException(409, "You already have an appointment at that time.")
    appt = Appointment(patient_id=patient.id, clinician_id=clinician.id, start=body.start, end=body.start + SLOT,
                       reason=body.reason.strip(), status="booked")
    db.add(appt)
    audit.record(db, now, user, "BOOK_APPOINTMENT", patient.id, detail=f"{body.start.isoformat()} with clinician {clinician.id}")
    try:
        db.commit()  # the partial unique index settles any race the checks above could not see
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That time is no longer available.") from None
    return appointment_out(appt)


@router.get("/appointments", response_model=list[AppointmentOut])
def my_appointments(user: User = Depends(BOOKERS), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    q = select(Appointment).where(Appointment.status == "booked", Appointment.end >= now).order_by(Appointment.start)
    if user.role == "patient":
        q = q.where(Appointment.patient_id.in_(select(Patient.id).where(Patient.user_id == user.id)))
    else:
        q = q.where(Appointment.clinician_id == user.id)
    rows = list(db.scalars(q))
    audit.record(db, now, user, "READ_APPOINTMENTS", detail=f"{len(rows)} returned")
    db.commit()
    return [appointment_out(a) for a in rows]


@router.post("/appointments/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel(appointment_id: int, user: User = Depends(BOOKERS), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    a = db.get(Appointment, appointment_id)
    owns = a is not None and ((user.role == "patient" and a.patient.user_id == user.id)
                              or (user.role == "clinician" and a.clinician_id == user.id))
    if not owns:
        audit.record(db, now, user, "CANCEL_APPOINTMENT", a.patient_id if a else None, "denied", f"appointment {appointment_id}")
        db.commit()
        raise HTTPException(404, "Appointment not found")
    if a.status != "booked":
        raise HTTPException(409, "This appointment is already cancelled.")
    if user.role == "patient" and not can_patient_cancel(a.start, now):
        raise HTTPException(409, "Please call the clinic to cancel within 2 hours of the start time.")
    a.status = "cancelled"
    audit.record(db, now, user, "CANCEL_APPOINTMENT", a.patient_id, detail=f"appointment {a.id}")
    db.commit()
    return appointment_out(a)
