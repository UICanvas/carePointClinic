from __future__ import annotations

from datetime import datetime
from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import audit
from .models import Patient, User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as db:
        yield db


def get_now(request: Request) -> datetime:
    return request.app.state.now()


def current_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)) -> User:
    """The role is read from the database on every request, never trusted from the token."""
    uid = decode_token(creds.credentials, request.app.state.settings.secret, request.app.state.now()) if creds else None
    user = db.get(User, uid) if uid else None
    if not user or not user.active:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_roles(*roles: str):
    def dependency(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db),
                   now: datetime = Depends(get_now)) -> User:
        if user.role not in roles:
            audit.record(db, now, user, "ACCESS_DENIED", outcome="denied", detail=f"{request.method} {request.url.path}")
            db.commit()
            raise HTTPException(403, "You do not have permission to do that.")
        return user
    return dependency


def authorize_patient(db: Session, now: datetime, user: User, patient_id: int, action: str) -> Patient:
    """Patients reach only their own record; clinicians only their own patients; admins no clinical data
    (minimum necessary). Anything else is audited as denied and answered with 404, so existence is not revealed."""
    patient = db.get(Patient, patient_id)
    allowed = bool(patient) and (
        (user.role == "patient" and patient.user_id == user.id)
        or (user.role == "clinician" and patient.primary_clinician_id == user.id))
    if not allowed:
        audit.record(db, now, user, action, patient_id if patient else None, "denied", f"patient {patient_id}")
        db.commit()
        raise HTTPException(404, "Patient not found")
    return patient
