from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..deps import get_db, get_now, require_roles
from ..models import AuditEvent, Patient, User
from ..schemas import AuditOut, UserOut, UserPatch
from .auth import user_out

router = APIRouter(tags=["admin"])
ADMIN = require_roles("admin")


def audit_out(e: AuditEvent) -> AuditOut:
    return AuditOut(id=e.id, ts=e.ts, actor_name=e.actor.full_name if e.actor else None, actor_role=e.actor_role,
                    action=e.action, patient_id=e.patient_id, outcome=e.outcome, detail=e.detail)


@router.get("/audit", response_model=list[AuditOut])
def audit_log(patient_id: int | None = None, actor_id: int | None = None, limit: int = Query(100, ge=1, le=500),
              user: User = Depends(ADMIN), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    q = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if patient_id is not None:
        q = q.where(AuditEvent.patient_id == patient_id)
    if actor_id is not None:
        q = q.where(AuditEvent.actor_id == actor_id)
    rows = list(db.scalars(q))
    audit.record(db, now, user, "READ_AUDIT", detail=f"{len(rows)} returned")  # the auditors are audited too
    db.commit()
    return [audit_out(e) for e in rows]


@router.get("/audit/verify")
def verify_audit(user: User = Depends(ADMIN), db: Session = Depends(get_db)):
    return audit.verify_chain(db)


@router.get("/users", response_model=list[UserOut])
def users(user: User = Depends(ADMIN), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.id))]


@router.patch("/users/{user_id}", response_model=UserOut)
def set_active(user_id: int, body: UserPatch, user: User = Depends(ADMIN), db: Session = Depends(get_db),
               now: datetime = Depends(get_now)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == user.id:
        raise HTTPException(409, "You cannot deactivate your own account.")
    target.active = body.active
    audit.record(db, now, user, "SET_USER_ACTIVE", detail=f"user {target.id} -> {body.active}")
    db.commit()
    return user_out(target)


@router.get("/me/access-log", response_model=list[AuditOut])
def my_access_log(user: User = Depends(require_roles("patient")), db: Session = Depends(get_db)):
    """Who has viewed or changed my record, including attempts that were denied."""
    patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
    if not patient:
        return []
    rows = db.scalars(select(AuditEvent).where(AuditEvent.patient_id == patient.id).order_by(AuditEvent.id.desc()).limit(200))
    return [audit_out(e) for e in rows]
