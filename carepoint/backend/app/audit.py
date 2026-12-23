from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .models import AuditEvent, AuditHead, User

GENESIS = "0" * 64


def _digest(prev_hash: str, payload: dict) -> str:
    return hashlib.sha256((prev_hash + json.dumps(payload, sort_keys=True)).encode()).hexdigest()


def _payload(e: AuditEvent) -> dict:
    return {"ts": e.ts.isoformat(), "actor_id": e.actor_id, "actor_role": e.actor_role, "action": e.action,
            "patient_id": e.patient_id, "outcome": e.outcome, "detail": e.detail}


def ensure_head(engine: Engine) -> None:
    with Session(engine) as db:
        if db.get(AuditHead, 1) is None:
            db.add(AuditHead(id=1, last_hash=GENESIS, seq=0))
            db.commit()


def record(db: Session, now: datetime, actor: User | None, action: str, patient_id: int | None = None,
           outcome: str = "allowed", detail: str = "", actor_role: str | None = None) -> AuditEvent:
    # 1. Take the chain's lock FIRST with a no-op write (a row lock on PostgreSQL, the write lock on SQLite). Anyone else
    #    appending to the chain now waits until this transaction commits, so the head read next cannot be stale.
    db.execute(update(AuditHead).where(AuditHead.id == 1).values(seq=AuditHead.seq + 1))
    head = db.execute(select(AuditHead).where(AuditHead.id == 1).execution_options(populate_existing=True)).scalar_one()
    event = AuditEvent(ts=now, actor_id=actor.id if actor else None, actor_role=actor.role if actor else (actor_role or "anonymous"),
                       action=action, patient_id=patient_id, outcome=outcome, detail=detail[:300], prev_hash=head.last_hash, hash="")
    event.hash = _digest(head.last_hash, _payload(event))
    head.last_hash = event.hash
    db.add(event)
    db.flush()
    return event


def verify_chain(db: Session) -> dict:
    """Recomputes every hash. The head check also catches deletion of the newest events, which the chain alone cannot."""
    prev, count = GENESIS, 0
    for e in db.scalars(select(AuditEvent).order_by(AuditEvent.id)):
        if e.prev_hash != prev or e.hash != _digest(prev, _payload(e)):
            return {"ok": False, "checked": count, "broken_at": e.id}
        prev, count = e.hash, count + 1
    head = db.get(AuditHead, 1)
    if head is not None and head.last_hash != prev:
        return {"ok": False, "checked": count, "broken_at": None}
    return {"ok": True, "checked": count, "broken_at": None}
