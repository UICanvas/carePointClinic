from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, PlainSerializer


def _to_naive_utc(d: datetime) -> datetime:
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


def _to_iso(d: datetime) -> str:
    return d.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


InUTC = Annotated[datetime, AfterValidator(_to_naive_utc)]  # accepts any offset, stores naive UTC
OutUTC = Annotated[datetime, PlainSerializer(_to_iso, return_type=str)]  # always serialised with a Z


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    full_name: str
    active: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PatientOut(BaseModel):
    id: int
    mrn: str
    full_name: str
    date_of_birth: date
    sex: str
    allergies: list[dict]
    conditions: list[str]
    primary_clinician_id: int
    primary_clinician_name: str


class ObservationIn(BaseModel):
    code: str = Field(min_length=3, max_length=20)
    value: float
    unit: str = Field(min_length=1, max_length=20)
    effective_at: InUTC | None = None


class ObservationOut(BaseModel):
    id: int
    code: str
    display: str
    value: float
    unit: str
    flag: str
    critical: bool
    effective_at: OutUTC


class MedicationIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    dose: str = Field(min_length=1, max_length=60)
    frequency: str = Field(min_length=1, max_length=60)
    override_reason: str | None = Field(default=None, max_length=300)


class MedicationOut(BaseModel):
    id: int
    name: str
    drug_class: str
    dose: str
    frequency: str
    status: str
    started_at: OutUTC
    warnings: list[dict]
    override_reason: str | None


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class NoteOut(BaseModel):
    id: int
    author_name: str
    created_at: OutUTC
    text: str
    draft_summary: str | None
    summary_status: str  # none | draft | approved
    ai_generated: bool


class AppointmentIn(BaseModel):
    clinician_id: int
    start: InUTC
    reason: str = Field(min_length=1, max_length=200)
    patient_id: int | None = None  # clinicians book on behalf of one of their patients


class AppointmentOut(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    clinician_id: int
    clinician_name: str
    start: OutUTC
    end: OutUTC
    reason: str
    status: str


class AuditOut(BaseModel):
    id: int
    ts: OutUTC
    actor_name: str | None
    actor_role: str
    action: str
    patient_id: int | None
    outcome: str
    detail: str


class ClinicianOut(BaseModel):
    id: int
    full_name: str


class SlotsOut(BaseModel):
    date: date
    slots: list[OutUTC]


class UserPatch(BaseModel):
    active: bool
