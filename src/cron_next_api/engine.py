"""Pure cron computation engine.

Wraps ``croniter`` with a stable, typed API. Nothing in this module reads the
wall clock: callers pass ``now`` explicitly. That keeps the whole thing
trivially testable and deterministic across time zones.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter


class CronError(ValueError):
    """Raised when a cron expression is invalid or unparseable."""

    def __init__(self, message: str, position: Optional[int] = None) -> None:
        super().__init__(message)
        self.position = position


class TimezoneError(ValueError):
    """Raised when the timezone string is unknown."""


# croniter's 6-field form is: minute hour dom month dow second
# (seconds tacked onto the *end*, not the front — verified against croniter
# behavior, not the Quartz convention).
_FIELD_NAMES_5 = ("minutes", "hours", "day_of_month", "month", "day_of_week")
_FIELD_NAMES_6 = _FIELD_NAMES_5 + ("seconds",)


@dataclass(frozen=True)
class ParsedExpression:
    expression: str
    field_count: int
    fields: dict[str, list[int] | str]


def _field_count(expr: str) -> int:
    parts = expr.strip().split()
    if len(parts) not in (5, 6):
        raise CronError(
            f"cron expression must have 5 or 6 fields (got {len(parts)})"
        )
    return len(parts)


def _resolve_tz(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise TimezoneError(f"unknown timezone: {tz_name}") from exc
    except Exception as exc:  # zoneinfo raises ValueError on weird input
        raise TimezoneError(f"invalid timezone: {tz_name}") from exc


def _expand_field(spec: str, low: int, high: int) -> list[int] | str:
    """Expand a cron field into a sorted list of integers.

    Returns the original string for fields that don't fit the simple shape
    (e.g. ``L``, ``W``, ``#`` extensions, ``?`` placeholders) so we never lie
    about having parsed something we didn't.
    """
    if any(ch in spec for ch in "L?#W"):
        return spec
    # Handle comma-separated ranges and step values like */5, 1-10/2, 0,15,30
    values: set[int] = set()
    for chunk in spec.split(","):
        step = 1
        if "/" in chunk:
            base, step_s = chunk.split("/", 1)
            if not step_s.isdigit():
                return spec
            step = int(step_s)
            if step <= 0:
                return spec
        else:
            base = chunk
        if base in ("*", ""):
            start, end = low, high
        elif "-" in base:
            a, b = base.split("-", 1)
            try:
                start, end = int(a), int(b)
            except ValueError:
                return spec
        else:
            try:
                v = int(base)
            except ValueError:
                return spec
            start = end = v
        if start < low or end > high or start > end:
            return spec
        values.update(range(start, end + 1, step))
    return sorted(values)


def parse(expression: str) -> ParsedExpression:
    """Validate ``expression`` and return a structured breakdown.

    Raises ``CronError`` on failure.
    """
    if not expression or not expression.strip():
        raise CronError("empty cron expression", position=0)
    # Reject obviously bogus characters up front so the error is nicer.
    if not re.match(r"^[0-9A-Za-z\*\-\?\/\,\s#LW]+$", expression):
        m = re.search(r"[^0-9A-Za-z\*\-\?\/\,\s#LW]", expression)
        pos = m.start() if m else None
        raise CronError("cron expression contains illegal characters", position=pos)
    count = _field_count(expression)
    # Let croniter be the source of truth for validity.
    try:
        croniter(expression)
    except Exception as exc:  # croniter raises CroniterBadCronError, etc.
        raise CronError(f"invalid cron expression: {exc}") from exc

    parts = expression.strip().split()
    names = _FIELD_NAMES_6 if count == 6 else _FIELD_NAMES_5
    ranges = {
        "seconds": (0, 59),
        "minutes": (0, 59),
        "hours": (0, 23),
        "day_of_month": (1, 31),
        "month": (1, 12),
        "day_of_week": (0, 7),
    }
    parsed: dict[str, list[int] | str] = {}
    for name, raw in zip(names, parts):
        low, high = ranges[name]
        parsed[name] = _expand_field(raw, low, high)
    return ParsedExpression(
        expression=expression.strip(), field_count=count, fields=parsed
    )


def _to_tz(dt: datetime, tz: ZoneInfo) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz)


def iter_fires(
    expression: str,
    *,
    start: datetime,
    count: int,
    tz_name: str = "UTC",
    direction: str = "next",
) -> list[tuple[datetime, datetime]]:
    """Return ``count`` fire times as ``(utc, local)`` pairs.

    ``start`` is the exclusive anchor ("after" for next, "before" for prev).
    The computation happens inside the given timezone so DST transitions are
    handled correctly by ``croniter``.
    """
    if count < 1:
        raise ValueError("count must be >= 1")
    if direction not in ("next", "prev"):
        raise ValueError("direction must be 'next' or 'prev'")
    # Validate before iterating so the error is surfaced cleanly.
    parse(expression)

    tz = _resolve_tz(tz_name)
    local_start = _to_tz(start, tz)

    it = croniter(expression, start_time=local_start)
    method = it.get_next if direction == "next" else it.get_prev

    fires: list[tuple[datetime, datetime]] = []
    for _ in range(count):
        local_next = method(datetime)
        # croniter preserves tzinfo from start_time
        if local_next.tzinfo is None:
            local_next = local_next.replace(tzinfo=tz)
        utc_next = local_next.astimezone(timezone.utc)
        fires.append((utc_next, local_next))
    return fires


def parse_iso_datetime(value: str) -> datetime:
    """Parse an ISO-8601 string, accepting trailing ``Z`` for UTC."""
    if not value:
        raise ValueError("empty datetime string")
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt
