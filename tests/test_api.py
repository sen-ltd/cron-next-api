"""FastAPI integration tests via TestClient."""

from __future__ import annotations


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_landing_html(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "cron-next-api" in r.text
    assert "curl" in r.text


def test_openapi_available(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert "paths" in r.json()


def test_next_get_basic(client):
    r = client.get(
        "/next",
        params={
            "expr": "*/5 * * * *",
            "count": 3,
            "tz": "UTC",
            "after": "2026-04-15T00:00:00Z",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["expression"] == "*/5 * * * *"
    assert body["timezone"] == "UTC"
    assert len(body["fires"]) == 3
    assert body["fires"][0]["utc"].startswith("2026-04-15T00:05:00")
    assert body["parsed"]["hours"] == list(range(24))


def test_next_post_parity(client):
    r = client.post(
        "/next",
        json={
            "expr": "*/5 * * * *",
            "count": 3,
            "tz": "UTC",
            "after": "2026-04-15T00:00:00Z",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["fires"]) == 3
    assert body["fires"][0]["utc"].startswith("2026-04-15T00:05:00")


def test_next_respects_timezone(client):
    r = client.get(
        "/next",
        params={
            "expr": "0 9 * * *",
            "count": 1,
            "tz": "Asia/Tokyo",
            "after": "2026-04-15T00:00:01Z",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["timezone"] == "Asia/Tokyo"
    # next "09:00 Tokyo" after 00:00:01 UTC (= 09:00:01 Tokyo) is the next day.
    assert body["fires"][0]["utc"].startswith("2026-04-16T00:00:00")
    assert "+09:00" in body["fires"][0]["local"]


def test_prev_basic(client):
    r = client.get(
        "/prev",
        params={
            "expr": "*/5 * * * *",
            "count": 2,
            "tz": "UTC",
            "before": "2026-04-15T00:00:00Z",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["fires"][0]["utc"].startswith("2026-04-14T23:55:00")
    assert body["fires"][1]["utc"].startswith("2026-04-14T23:50:00")


def test_next_invalid_cron_422(client):
    r = client.get("/next", params={"expr": "totally broken"})
    assert r.status_code == 422
    body = r.json()
    assert body["error"] == "invalid_cron"


def test_next_unknown_timezone_422(client):
    r = client.get(
        "/next",
        params={
            "expr": "* * * * *",
            "tz": "Not/A_Real_Zone",
            "after": "2026-04-15T00:00:00Z",
        },
    )
    assert r.status_code == 422
    assert r.json()["error"] == "invalid_timezone"


def test_validate_ok(client):
    r = client.get("/validate", params={"expr": "0 9 * * 1-5"})
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is True
    assert body["error"] is None


def test_validate_bad(client):
    r = client.get("/validate", params={"expr": "nope"})
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is False
    assert body["error"]


def test_describe_common(client):
    r = client.get("/describe", params={"expr": "0 9 * * 1-5"})
    assert r.status_code == 200
    body = r.json()
    assert body["covered"] is True
    assert "weekday" in body["description"].lower()


def test_describe_uncovered(client):
    r = client.get("/describe", params={"expr": "5,10,15 * * * *"})
    assert r.status_code == 200
    body = r.json()
    assert body["covered"] is False
    assert body["description"] is None


def test_describe_invalid_422(client):
    r = client.get("/describe", params={"expr": "xx"})
    assert r.status_code == 422


def test_next_six_field_seconds(client):
    # croniter 6-field: minute hour dom month dow second
    # "0 * * * * 30" = every hour, at minute 0, second 30 => :00:30
    r = client.get(
        "/next",
        params={
            "expr": "0 * * * * 30",
            "count": 2,
            "tz": "UTC",
            "after": "2026-04-15T00:00:00Z",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["parsed"]["seconds"] == [30]
    assert body["fires"][0]["utc"].startswith("2026-04-15T00:00:30")
