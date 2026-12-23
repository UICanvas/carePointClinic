from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Appointment

TUE = "2026-12-15"  # the day after the fixed clock (Monday 08:00)


def slots(ctx, who, clinician, day):
    return ctx.get(who, f"/clinicians/{ctx.ids[clinician]}/slots", params={"date": day})


def book(ctx, who, clinician, start, reason="Check-up", **extra):
    return ctx.post(who, "/appointments", {"clinician_id": ctx.ids[clinician], "start": start, "reason": reason, **extra})


def test_slots_exclude_booked_times_weekends_and_the_next_hour(ctx):
    rao = slots(ctx, "mei", "rao", TUE).json()["slots"]
    assert len(rao) == 14 and "2026-12-15T10:00:00Z" not in rao and "2026-12-15T10:30:00Z" not in rao  # seeded bookings
    assert len(slots(ctx, "mei", "chen", TUE).json()["slots"]) == 16
    assert slots(ctx, "mei", "chen", "2026-12-19").json()["slots"] == []  # Saturday
    today = slots(ctx, "mei", "chen", "2026-12-14").json()["slots"]
    assert today[0] == "2026-12-14T09:00:00Z" and len(today) == 16  # 09:00 is exactly one hour ahead
    ctx.clock["now"] = datetime(2026, 12, 14, 9, 15)
    ctx._headers.clear()  # the earlier 30-minute token has expired on the new clock, so sign in again
    assert slots(ctx, "mei", "chen", "2026-12-14").json()["slots"][0] == "2026-12-14T10:30:00Z"


def test_a_patient_can_book_and_sees_it_while_the_slot_disappears(ctx):
    r = book(ctx, "mei", "chen", f"{TUE}T11:00:00Z")
    assert r.status_code == 201 and r.json()["end"] == f"{TUE}T11:30:00Z" and r.json()["patient_name"] == "Mei Lin"
    assert [a["id"] for a in ctx.get("mei", "/appointments").json()] == [r.json()["id"]]
    assert [a["patient_name"] for a in ctx.get("chen", "/appointments").json()] == ["Mei Lin"]
    assert f"{TUE}T11:00:00Z" not in slots(ctx, "anita", "chen", TUE).json()["slots"]


def test_double_booking_is_refused(ctx):
    assert book(ctx, "mei", "chen", f"{TUE}T11:00:00Z").status_code == 201
    assert book(ctx, "anita", "chen", f"{TUE}T11:00:00Z").status_code == 409  # slot taken
    assert book(ctx, "anita", "chen", f"{TUE}T10:00:00Z").status_code == 409  # Anita already sees Dr Rao at 10:00


def test_the_database_itself_prevents_double_booking(ctx):
    with ctx.db() as db:
        start = datetime(2026, 12, 16, 9, 0)
        db.add(Appointment(patient_id=ctx.ids["p_mei"], clinician_id=ctx.ids["chen"], start=start, end=start, reason="a", status="booked"))
        db.commit()
        db.add(Appointment(patient_id=ctx.ids["p_anita"], clinician_id=ctx.ids["chen"], start=start, end=start, reason="b", status="booked"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add(Appointment(patient_id=ctx.ids["p_anita"], clinician_id=ctx.ids["chen"], start=start, end=start, reason="c", status="cancelled"))
        db.commit()  # cancelled rows do not block the slot


@pytest.mark.parametrize("start,fragment", [
    ("2026-12-15T10:15:00Z", "hour or half hour"), ("2026-12-19T10:00:00Z", "Monday to Friday"), ("2026-12-15T18:00:00Z", "09:00 to 17:00"),
    ("2026-12-15T08:30:00Z", "09:00 to 17:00"), ("2026-12-10T10:00:00Z", "one hour ahead"),
])
def test_invalid_appointment_times_are_rejected(ctx, start, fragment):
    r = book(ctx, "mei", "chen", start)
    assert r.status_code == 422 and fragment in r.json()["detail"]


def test_a_slot_less_than_an_hour_away_cannot_be_booked(ctx):
    ctx.clock["now"] = datetime(2026, 12, 14, 9, 15)
    ctx._headers.clear()
    r = book(ctx, "mei", "chen", "2026-12-14T10:00:00Z")  # 45 minutes ahead
    assert r.status_code == 422 and "one hour ahead" in r.json()["detail"]
    assert book(ctx, "mei", "chen", "2026-12-14T10:30:00Z").status_code == 201  # 75 minutes ahead


def test_other_invalid_requests(ctx):
    assert book(ctx, "mei", "chen", f"{TUE}T11:00:00Z", reason="").status_code == 422
    assert ctx.post("mei", "/appointments", {"clinician_id": 9999, "start": f"{TUE}T11:00:00Z", "reason": "x"}).status_code == 404
    assert ctx.post("mei", "/appointments", {"clinician_id": ctx.ids["admin"], "start": f"{TUE}T11:00:00Z", "reason": "x"}).status_code == 404
    assert slots(ctx, "mei", "chen", "2027-06-01").status_code == 422  # beyond 60 days
    assert slots(ctx, "mei", "chen", "2026-12-01").status_code == 422  # in the past


def test_times_with_an_offset_are_converted_to_utc(ctx):
    r = book(ctx, "mei", "chen", "2026-12-15T16:30:00+05:30")  # 11:00 UTC
    assert r.status_code == 201 and r.json()["start"] == f"{TUE}T11:00:00Z"


def test_clinicians_book_only_for_their_own_patients_on_their_own_schedule(ctx):
    ok = book(ctx, "rao", "rao", f"{TUE}T14:00:00Z", patient_id=ctx.ids["p_anita"])
    assert ok.status_code == 201 and ok.json()["patient_name"] == "Anita Sen"
    assert book(ctx, "rao", "rao", f"{TUE}T14:30:00Z", patient_id=ctx.ids["p_mei"]).status_code == 404  # not Rao's patient
    assert book(ctx, "rao", "chen", f"{TUE}T14:30:00Z", patient_id=ctx.ids["p_anita"]).status_code == 403
    assert book(ctx, "rao", "rao", f"{TUE}T15:00:00Z").status_code == 422  # patient_id required


def test_cancellation_rules(ctx):
    appt = book(ctx, "mei", "chen", f"{TUE}T11:00:00Z").json()["id"]
    assert ctx.post("anita", f"/appointments/{appt}/cancel").status_code == 404  # someone else's
    assert any(e["action"] == "CANCEL_APPOINTMENT" and e["outcome"] == "denied" for e in ctx.audit())
    assert ctx.post("mei", f"/appointments/{appt}/cancel").json()["status"] == "cancelled"
    assert ctx.post("mei", f"/appointments/{appt}/cancel").status_code == 409  # already cancelled
    assert book(ctx, "anita", "chen", f"{TUE}T11:00:00Z").status_code == 201  # freed slot can be rebooked


def test_patients_cannot_cancel_within_two_hours_but_clinicians_can(ctx):
    soon = book(ctx, "mei", "chen", "2026-12-14T09:00:00Z").json()["id"]  # one hour from the fixed clock
    r = ctx.post("mei", f"/appointments/{soon}/cancel")
    assert r.status_code == 409 and "call the clinic" in r.json()["detail"]
    assert ctx.post("chen", f"/appointments/{soon}/cancel").json()["status"] == "cancelled"


def test_clinician_list_is_visible_to_patients_without_clinical_data(ctx):
    r = ctx.get("mei", "/clinicians")
    assert {c["full_name"] for c in r.json()} == {"Dr Priya Rao", "Dr Wei Chen"} and set(r.json()[0]) == {"id", "full_name"}
