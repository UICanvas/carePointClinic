from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..deps import current_user, get_db, get_now
from ..models import User
from ..schemas import LoginIn, TokenOut, UserOut
from ..security import DUMMY_HASH, create_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def user_out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, role=u.role, full_name=u.full_name, active=u.active)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    key = body.email.strip().lower()
    throttle, settings = request.app.state.throttle, request.app.state.settings
    if throttle.locked(key):
        audit.record(db, now, None, "LOGIN_BLOCKED", outcome="denied", detail="too many failed attempts")
        db.commit()
        raise HTTPException(429, "Too many failed attempts. Try again later.")
    user = db.scalar(select(User).where(User.email == key))
    password_ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)  # same work either way
    if not (user and user.active and password_ok):
        throttle.fail(key)
        audit.record(db, now, None, "LOGIN_FAILED", outcome="failed", detail="invalid credentials")
        db.commit()
        raise HTTPException(401, "Incorrect email or password.")
    throttle.reset(key)
    audit.record(db, now, user, "LOGIN_SUCCESS")
    db.commit()
    return TokenOut(access_token=create_token(user.id, settings.secret, settings.token_minutes, now), user=user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user_out(user)
