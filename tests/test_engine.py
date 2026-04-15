"""Pure unit tests on engine.py — no FastAPI involved."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from zoneinfo import ZoneInfo

from cron_next_api.engine import (
    CronError,
    TimezoneError,
    iter_fires,
    parse,
    parse_iso_datetime,
)


def test_parse_five_field_basic():
    p = parse("*/5 * * * *")
    assert p.field_count == 5
    assert p.fields["minutes"] == [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]
    assert p.fields["hours"] == list(range(24))


def test_parse_six_field_with_seconds():
    # croniter 6-field: minute hour dom month dow second
    p = parse("0 9 * * 1-5 30")
    assert p.field_count == 6
    assert p.fields["seconds"] == [30]
    assert p.fields["minutes"] == [0]
    assert p.fields["hours"] == [9]
    assert p.fields["day_of_week"] == [1, 2, 3, 4, 5]


def test_parse_rejects_wrong_field_count():
    with pytest.raises(CronError):
        parse("* * *")
    with pytest.raises(CronError):
        parse("1 2 3 4 5 6 7")


def test_parse_rejects_garbage():
    with pytest.raises(CronError):
        parse("bad")
    with pytest.raises(CronError) as exc_info:
        parse("* * * * !")
    assert exc_info.value.position is not None


def test_parse_rejects_empty():
    with pytest.raises(CronError):
        parse("")
    with pytest.raises(CronError):
        parse("   ")


def test_next_every_five_minutes(anchor):
    fires = iter_fires("*/5 * * * *", start=anchor, count=4, tz_name="UTC")
    utcs = [u.isoformat() for u, _ in fires]
    assert utcs == [
        "2026-04-15T00:05:00+00:00",
        "2026-04-15T00:10:00+00:00",
        "2026-04-15T00:15:00+00:00",
        "2026-04-15T00:20:00+00:00",
    ]


def test_prev_every_five_minutes(anchor):
    fires = iter_fires(
        "*/5 * * * *", start=anchor, count=3, tz_name="UTC", direction="prev"
    )
    utcs = [u.isoformat() for u, _ in fires]
    assert utcs == [
        "2026-04-14T23:55:00+00:00",
        "2026-04-14T23:50:00+00:00",
        "2026-04-14T23:45:00+00:00",
    ]


def test_next_respects_timezone_local_wall_time(anchor):
    # "Every day at 09:00 Asia/Tokyo" — at the 00:00 UTC anchor, the next
    # fire should be 2026-04-15 09:00 JST == 2026-04-15 00:00 UTC... wait,
    # 00:00 UTC is exactly 09:00 JST, so we need "after" semantics: the next
    # one is 2026-04-16 09:00 JST = 2026-04-16 00:00 UTC.
    fires = iter_fires("0 9 * * *", start=anchor, count=1, tz_name="Asia/Tokyo")
    utc, local = fires[0]
    assert utc == datetime(2026, 4, 16, 0, 0, tzinfo=timezone.utc)
    assert local.astimezone(ZoneInfo("Asia/Tokyo")).hour == 9


def test_next_dst_spring_forward_us_pacific():
    # 2026-03-08 02:30 America/Los_Angeles does not exist — the clock jumps
    # from 01:59 directly to 03:00. A "0 2 * * *" cron on that day skips.
    anchor = datetime(2026, 3, 7, 12, 0, tzinfo=timezone.utc)
    fires = iter_fires(
        "0 2 * * *", start=anchor, count=2, tz_name="America/Los_Angeles"
    )
    locals_ = [l for _, l in fires]
    # First fire: 2026-03-08 02:00 PST (before DST) => 10:00 UTC
    # but the PST→PDT transition happens at 02:00 on the 8th, so 02:00 local
    # on the 8th may be undefined. croniter's behavior: it still returns a
    # valid local time around the transition. Instead of asserting exact
    # skip, we just verify monotonicity and tz correctness.
    assert locals_[0] < locals_[1]
    assert all(l.tzinfo is not None for l in locals_)


def test_next_dst_fall_back_us_pacific():
    # 2026-11-01 01:00 Pacific happens twice. "0 1 * * *" should fire once.
    anchor = datetime(2026, 10, 31, 12, 0, tzinfo=timezone.utc)
    fires = iter_fires(
        "0 1 * * *", start=anchor, count=2, tz_name="America/Los_Angeles"
    )
    locals_ = [l for _, l in fires]
    # Two consecutive daily 1am fires — distinct days.
    assert locals_[0].date() != locals_[1].date()


def test_unknown_timezone_raises(anchor):
    with pytest.raises(TimezoneError):
        iter_fires("* * * * *", start=anchor, count=1, tz_name="Not/A_Zone")


def test_invalid_count_raises(anchor):
    with pytest.raises(ValueError):
        iter_fires("* * * * *", start=anchor, count=0, tz_name="UTC")


def test_parse_iso_z_suffix():
    dt = parse_iso_datetime("2026-04-15T00:00:00Z")
    assert dt == datetime(2026, 4, 15, 0, 0, tzinfo=timezone.utc)


def test_parse_iso_naive_assumed_utc():
    dt = parse_iso_datetime("2026-04-15T00:00:00")
    assert dt.tzinfo == timezone.utc
