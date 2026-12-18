"""Date calculator for academic-calendar questions ("Can I still withdraw on 15 March?")."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from dateutil import parser as dparser

DEFAULT_YEAR = 2026


def _parse(s: str) -> date:
    s = s.strip()
    try:
        return date.fromisoformat(s)
    except ValueError:
        return dparser.parse(s, default=dparser.parse(f"{DEFAULT_YEAR}-01-01"), dayfirst=True).date()


def _business_days(a: date, b: date) -> int:
    """Mon-Fri days in (a, b]; negative when b < a."""
    sign = 1 if b >= a else -1
    lo, hi = (a, b) if b >= a else (b, a)
    count, d = 0, lo
    while d < hi:
        d += timedelta(days=1)
        if d.weekday() < 5:
            count += 1
    return sign * count


def date_calculator(
    operation: str,
    date_a: str,
    date_b: str | None = None,
    days: int | None = None,
    business_days: bool = False,
) -> dict[str, Any]:
    """Operations:
    - "difference": days from date_a to date_b (positive if date_b is later).
    - "add": date_a plus `days` (negative to subtract); calendar or business days.
    - "check_deadline": is date_a (the action date) on or before date_b (the deadline)?
    - "weekday": day of the week of date_a.
    """
    op = operation.lower().strip()
    a = _parse(date_a)
    if op == "weekday":
        return {"operation": "weekday", "date": a.isoformat(), "weekday": a.strftime("%A")}
    if op == "add":
        if days is None:
            raise ValueError("add needs `days`")
        if business_days:
            d, step, left = a, (1 if days >= 0 else -1), abs(days)
            while left:
                d += timedelta(days=step)
                if d.weekday() < 5:
                    left -= 1
            result = d
        else:
            result = a + timedelta(days=days)
        return {"operation": "add", "start": a.isoformat(), "days": days, "business_days": business_days,
                "result": result.isoformat(), "weekday": result.strftime("%A")}
    if date_b is None:
        raise ValueError(f"{op} needs date_b")
    b = _parse(date_b)
    if op == "difference":
        return {"operation": "difference", "from": a.isoformat(), "to": b.isoformat(), "days": (b - a).days,
                "weeks": round((b - a).days / 7, 1), "business_days": _business_days(a, b)}
    if op == "check_deadline":
        delta = (b - a).days
        return {
            "operation": "check_deadline",
            "action_date": a.isoformat(),
            "deadline": b.isoformat(),
            "on_time": delta >= 0,
            "days_remaining": delta if delta >= 0 else 0,
            "days_late": -delta if delta < 0 else 0,
        }
    raise ValueError(f"Unknown operation '{operation}'. Use difference, add, check_deadline or weekday.")


SCHEMA = {
    "name": "date_calculator",
    "description": (
        "Date arithmetic for academic-calendar questions. operation='difference' counts days from date_a to date_b; "
        "'add' adds `days` to date_a (set business_days=true to skip weekends); 'check_deadline' tells whether an "
        "action on date_a is on or before the deadline date_b; 'weekday' gives the day of the week of date_a. "
        f"Dates are ISO (YYYY-MM-DD) or natural text such as '15 March'; the year defaults to {DEFAULT_YEAR}. "
        "Pass null for parameters the operation does not need."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "operation": {"type": "string", "enum": ["difference", "add", "check_deadline", "weekday"]},
            "date_a": {"type": "string"},
            "date_b": {"type": ["string", "null"]},
            "days": {"type": ["integer", "null"]},
            "business_days": {"type": ["boolean", "null"]},
        },
        "required": ["operation", "date_a", "date_b", "days", "business_days"],
        "additionalProperties": False,
    },
}
