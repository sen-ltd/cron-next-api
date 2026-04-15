"""Shared fixtures. The engine takes time as a parameter, so 'freezing' is
just 'pass this datetime in.' No freezegun needed."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest


@pytest.fixture
def anchor() -> datetime:
    # 2026-04-15 00:00:00 UTC — the env-declared current date for this project.
    return datetime(2026, 4, 15, 0, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from cron_next_api.main import app

    return TestClient(app)
