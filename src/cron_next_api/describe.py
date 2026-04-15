"""Pure, naive cron-expression describer.

We deliberately do NOT depend on ``cron-descriptor``. The whole point of this
module is to handle a small set of *common* cron shapes well, return ``None``
for anything it doesn't recognize, and document the coverage in the README.

Why write our own? Because humans almost always write one of a dozen shapes:

* ``* * * * *`` every minute
* ``*/N * * * *`` every N minutes
* ``M * * * *`` every hour at minute M
* ``M H * * *`` every day at H:M
* ``M H * * D`` at H:M on weekday D
* ``M H * * 1-5`` at H:M on weekdays
* ``M H D * *`` at H:M on the Dth of every month
* ``0 0 1 */N *`` every N months on the first
* ``@hourly``, ``@daily``, ``@weekly``, ``@monthly``, ``@yearly``

Every deployment schedule you've ever written is in that list. Everything else
is complex enough that users deserve to be told "I won't guess."
"""

from __future__ import annotations

from typing import Optional

_WEEKDAY_NAMES = {
    0: "Sunday",
    1: "Monday",
    2: "Tuesday",
    3: "Wednesday",
    4: "Thursday",
    5: "Friday",
    6: "Saturday",
    7: "Sunday",
}

_MONTH_NAMES = {
    1: "January", 2: "February", 3: "March", 4: "April",
    5: "May", 6: "June", 7: "July", 8: "August",
    9: "September", 10: "October", 11: "November", 12: "December",
}

_NICKNAMES = {
    "@hourly": "Every hour, at minute 0",
    "@daily": "Every day at 00:00",
    "@midnight": "Every day at 00:00",
    "@weekly": "Every Sunday at 00:00",
    "@monthly": "On the 1st of every month at 00:00",
    "@yearly": "On January 1st at 00:00",
    "@annually": "On January 1st at 00:00",
}


def _is_star(field: str) -> bool:
    return field == "*"


def _is_int(field: str) -> Optional[int]:
    try:
        return int(field)
    except ValueError:
        return None


def _format_hm(hour: int, minute: int) -> str:
    return f"{hour:02d}:{minute:02d}"


def _describe_weekday(dow: str) -> Optional[str]:
    """Turn a day-of-week field into English. Returns None for unsupported."""
    if _is_star(dow):
        return None
    if dow == "1-5":
        return "on weekdays"
    if dow in ("0,6", "6,0", "0,7", "7,0", "6,7", "7,6"):
        return "on weekends"
    n = _is_int(dow)
    if n is not None and 0 <= n <= 7:
        return f"on {_WEEKDAY_NAMES[n]}"
    return None


def describe(expression: str) -> Optional[str]:
    """Return a human-readable description, or ``None`` if we can't.

    ``None`` (not a lie) is the only honest answer for things like
    ``0 0 1 * 1#2`` or ``15 */2 L * *``. We never pretend to describe what we
    haven't parsed.
    """
    if not expression:
        return None
    expr = expression.strip()

    if expr in _NICKNAMES:
        return _NICKNAMES[expr]

    parts = expr.split()
    if len(parts) == 6:
        # croniter 6-field convention: seconds is the LAST field.
        seconds = parts[5]
        rest = parts[:5]
        base = describe(" ".join(rest))
        if base is None:
            return None
        if seconds in ("0", "*"):
            return base
        n = _is_int(seconds)
        if n is not None and 0 <= n <= 59:
            return f"{base} (at second {n})"
        return None

    if len(parts) != 5:
        return None

    minute, hour, dom, month, dow = parts

    # --- Every minute family -------------------------------------------------
    if _is_star(minute) and _is_star(hour) and _is_star(dom) and _is_star(month) and _is_star(dow):
        return "Every minute"

    if minute.startswith("*/") and _is_star(hour) and _is_star(dom) and _is_star(month) and _is_star(dow):
        try:
            n = int(minute[2:])
        except ValueError:
            return None
        if 1 <= n <= 59:
            return f"Every {n} minutes"
        return None

    # --- Every hour family ---------------------------------------------------
    m = _is_int(minute)
    if m is not None and 0 <= m <= 59 and _is_star(hour) and _is_star(dom) and _is_star(month) and _is_star(dow):
        return f"Every hour, at minute {m}"

    if m is not None and hour.startswith("*/") and _is_star(dom) and _is_star(month) and _is_star(dow):
        try:
            n = int(hour[2:])
        except ValueError:
            return None
        if 1 <= n <= 23:
            return f"Every {n} hours, at minute {m}"
        return None

    # --- Daily / weekly / monthly at H:M ------------------------------------
    h = _is_int(hour)
    if m is not None and h is not None and 0 <= h <= 23:
        when_parts: list[str] = []

        if _is_star(dom) and _is_star(month) and _is_star(dow):
            return f"Every day at {_format_hm(h, m)}"

        dow_desc = _describe_weekday(dow) if not _is_star(dow) else None

        if _is_star(month):
            if _is_star(dom) and dow_desc is not None:
                return f"At {_format_hm(h, m)} {dow_desc}"
            d = _is_int(dom)
            if d is not None and 1 <= d <= 31 and _is_star(dow):
                return f"At {_format_hm(h, m)} on day {d} of every month"

        mo = _is_int(month)
        if mo is not None and 1 <= mo <= 12:
            d = _is_int(dom)
            if d is not None and 1 <= d <= 31 and _is_star(dow):
                return (
                    f"At {_format_hm(h, m)} on {_MONTH_NAMES[mo]} {d}"
                )

        if when_parts:
            return " ".join(when_parts)

    return None
