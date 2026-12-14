"""Late fees.

Rules: a book returned at most GRACE_DAYS days after its due date is free.
Later than that, every late day since the due date is charged, up to MAX_FINE.
"""
from datetime import date

GRACE_DAYS = 3
DAILY_RATE = {"student": 0.5, "teacher": 1.0, "librarian": 0.0}
MAX_FINE = 20.0


def days_late(due: date, returned: date) -> int:
    return max((returned - due).days, 0)


def fine_for(due: date, returned: date, role: str) -> float:
    late = days_late(due, returned)
    if late < GRACE_DAYS:
        return 0.0
    return min(late * DAILY_RATE[role], MAX_FINE)
