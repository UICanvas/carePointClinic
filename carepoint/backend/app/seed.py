"""Synthetic demo data. Every name, identifier and value is fabricated. Never run against real data."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from .models import Appointment, Medication, Note, Observation, Patient, User
from .security import hash_password
from .services import clinical

DEMO_PASSWORD = "CarePoint-demo-1!"  # dev only; documented in the README


def _next_weekday(d: date) -> date:
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def seed_demo(db: Session, now: datetime) -> dict[str, int]:
    h = hash_password(DEMO_PASSWORD)
    users = {k: User(email=f"{k}@carepoint.test", password_hash=h, role=role, full_name=name, active=True)
             for k, role, name in [("admin", "admin", "Saumyasree Banerjee"), ("rao", "clinician", "Dr Priya Rao"),
                                   ("chen", "clinician", "Dr Wei Chen"), ("anita", "patient", "Anita Sen"),
                                   ("ravi", "patient", "Ravi Iyer"), ("mei", "patient", "Mei Lin")]}
    db.add_all(users.values())
    db.flush()
    patients = {
        "anita": Patient(user_id=users["anita"].id, mrn="MRN-1001", date_of_birth=date(1978, 4, 12), sex="female",
                         allergies=[{"substance": "Penicillin", "reaction": "Rash"}], conditions=["Hypertension"],
                         primary_clinician_id=users["rao"].id),
        "ravi": Patient(user_id=users["ravi"].id, mrn="MRN-1002", date_of_birth=date(1965, 9, 3), sex="male",
                        allergies=[{"substance": "NSAIDs", "reaction": "Bronchospasm"}], conditions=["Asthma", "Type 2 diabetes"],
                        primary_clinician_id=users["rao"].id),
        "mei": Patient(user_id=users["mei"].id, mrn="MRN-1003", date_of_birth=date(1990, 1, 27), sex="female",
                       allergies=[], conditions=["Migraine"], primary_clinician_id=users["chen"].id),
    }
    db.add_all(patients.values())
    db.flush()

    def obs(p: str, code: str, value: float, days_ago: float, by: str) -> None:
        ref = clinical.OBSERVATIONS[code]
        db.add(Observation(patient_id=patients[p].id, code=code, display=ref["display"], value=value, unit=ref["unit"],
                           flag=clinical.flag_observation(code, value), effective_at=now - timedelta(days=days_ago),
                           recorded_by=users[by].id))

    readings = [
        ("anita", "8480-6", 148, 3, "rao"), ("anita", "8462-4", 92, 3, "rao"), ("anita", "8867-4", 78, 3, "rao"),
        ("anita", "8480-6", 136, 30, "rao"), ("anita", "8462-4", 86, 30, "rao"),
        ("ravi", "59408-5", 88, 1, "rao"), ("ravi", "2339-0", 165, 1, "rao"), ("ravi", "8867-4", 96, 1, "rao"),
        ("mei", "8867-4", 72, 5, "chen"), ("mei", "8310-5", 36.8, 5, "chen"),
    ]
    for reading in readings:
        obs(*reading)

    db.add_all([
        Medication(patient_id=patients["anita"].id, name="Lisinopril", drug_class="ace inhibitor", dose="10 mg", frequency="once daily",
                   status="active", prescribed_by=users["rao"].id, started_at=now - timedelta(days=90), warnings=[]),
        Medication(patient_id=patients["ravi"].id, name="Metformin", drug_class="biguanide", dose="500 mg", frequency="twice daily",
                   status="active", prescribed_by=users["rao"].id, started_at=now - timedelta(days=200), warnings=[]),
    ])
    db.add(Note(patient_id=patients["anita"].id, author_id=users["rao"].id, created_at=now - timedelta(days=3),
                text=("Patient Anita Sen (MRN-1001, DOB 1978-04-12, phone 555-0101-2233) reports frequent headaches. "
                      "BP 148/92 today. Assessment: suboptimal blood pressure control. Plan: continue lisinopril 10 mg daily "
                      "and review in two weeks. Email anita.sen@example.com for the results.")))
    tomorrow = _next_weekday(now.date())
    for who, at in (("anita", time(10, 0)), ("ravi", time(10, 30))):
        start = datetime.combine(tomorrow, at)
        db.add(Appointment(patient_id=patients[who].id, clinician_id=users["rao"].id, start=start, end=start + timedelta(minutes=30),
                           reason="Follow-up", status="booked"))
    db.commit()
    return {**{k: u.id for k, u in users.items()}, **{f"p_{k}": p.id for k, p in patients.items()}}
