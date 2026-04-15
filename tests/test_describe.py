"""Tests for the naive describer."""

from __future__ import annotations

import pytest

from cron_next_api.describe import describe


@pytest.mark.parametrize(
    "expr,expected",
    [
        ("* * * * *", "Every minute"),
        ("*/5 * * * *", "Every 5 minutes"),
        ("*/15 * * * *", "Every 15 minutes"),
        ("30 * * * *", "Every hour, at minute 30"),
        ("0 9 * * *", "Every day at 09:00"),
        ("30 14 * * *", "Every day at 14:30"),
        ("0 9 * * 1", "At 09:00 on Monday"),
        ("30 9 * * 1-5", "At 09:30 on weekdays"),
        ("0 0 1 * *", "At 00:00 on day 1 of every month"),
        ("@hourly", "Every hour, at minute 0"),
        ("@daily", "Every day at 00:00"),
        ("@weekly", "Every Sunday at 00:00"),
        ("0 0 1 1 *", "At 00:00 on January 1"),
    ],
)
def test_describe_common_patterns(expr, expected):
    assert describe(expr) == expected


def test_describe_returns_none_for_complex():
    # Quartz "last day of month" — our naive describer must not lie.
    assert describe("0 0 L * *") is None
    # nth weekday (#) — not supported.
    assert describe("0 9 * * 1#2") is None


def test_describe_six_field_seconds_zero():
    # croniter 6-field: min hour dom month dow sec
    assert describe("0 9 * * * 0") == "Every day at 09:00"


def test_describe_six_field_with_nonzero_second():
    assert describe("0 9 * * * 30") == "Every day at 09:00 (at second 30)"


def test_describe_empty_returns_none():
    assert describe("") is None
    assert describe("   ") is None


def test_describe_unknown_format_returns_none():
    # Valid cron, but not one of our templates
    assert describe("5,10,15 * * * *") is None
