from __future__ import annotations

from datetime import date, datetime, time, timedelta

SLOT = timedelta(minutes=30)
DAY_START, DAY_END = time(9, 0), time(17, 0)
MIN_LEAD = timedelta(hours=1)  # cannot book a slot starting within the next hour
CANCEL_NOTICE = timedelta(hours=2)  # patients must cancel at least this long before the start


class SchedulingError(ValueError):
    pass


def day_slots(day: date) -> list[datetime]:
    """Every bookable start time that day: weekdays, 09:00 to 17:00, 30-minute slots (clinic time = UTC here)."""
    if day.weekday() >= 5:
        return []
    out, cur = [], datetime.combine(day, DAY_START)
    while cur + SLOT <= datetime.combine(day, DAY_END):
        out.append(cur)
        cur += SLOT
    return out


def available_slots(day: date, booked: set[datetime], now: datetime) -> list[datetime]:
    return [s for s in day_slots(day) if s not in booked and s >= now + MIN_LEAD]


def validate_start(start: datetime, now: datetime) -> None:
    if start.second or start.microsecond or start.minute % 30:
        raise SchedulingError("Appointments start on the hour or half hour.")
    if start not in day_slots(start.date()):
        raise SchedulingError("The clinic is open Monday to Friday, 09:00 to 17:00.")
    if start < now + MIN_LEAD:
        raise SchedulingError("Appointments must be booked at least one hour ahead.")


def can_patient_cancel(start: datetime, now: datetime) -> bool:
    return start - now >= CANCEL_NOTICE
