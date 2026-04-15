"""FastAPI app: routes, error shaping, request size limits, HTML landing."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from . import __version__
from .describe import describe as describe_expr
from .engine import (
    CronError,
    TimezoneError,
    iter_fires,
    parse,
    parse_iso_datetime,
)
from .logging import JsonRequestLogger
from .models import (
    DescribeResponse,
    ErrorResponse,
    FireTime,
    HealthResponse,
    NextRequest,
    NextResponse,
    ParsedFields,
    ValidateResponse,
)


def _max_body_bytes() -> int:
    kb = int(os.environ.get("MAX_BODY_KB", "8"))
    return kb * 1024


app = FastAPI(
    title="cron-next-api",
    version=__version__,
    description=(
        "FastAPI service that computes next/prev fire times for cron "
        "expressions. Powered by croniter + zoneinfo. DST-correct."
    ),
)

app.add_middleware(JsonRequestLogger)


def _error(status: int, error: str, detail: str, position: Optional[int] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(error=error, detail=detail, position=position).model_dump(),
    )


LANDING_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>cron-next-api</title>
<style>
  body { font-family: -apple-system, system-ui, sans-serif; max-width: 760px;
         margin: 2rem auto; padding: 0 1rem; color: #222; line-height: 1.5; }
  h1 { margin-bottom: 0.2rem; }
  code, pre { background: #f4f4f4; border-radius: 4px; }
  code { padding: 1px 4px; }
  pre { padding: 12px; overflow-x: auto; }
  a { color: #0b6; }
  .muted { color: #777; font-size: 0.9rem; }
</style>
</head>
<body>
  <h1>cron-next-api</h1>
  <p class="muted">FastAPI + croniter. &quot;When does this cron run next?&quot; over HTTP.</p>
  <h2>Endpoints</h2>
  <ul>
    <li><code>GET  /next?expr=...&amp;count=5&amp;tz=UTC&amp;after=...</code></li>
    <li><code>POST /next</code> &mdash; same, as JSON body</li>
    <li><code>GET  /prev?expr=...&amp;count=5&amp;tz=UTC&amp;before=...</code></li>
    <li><code>GET  /describe?expr=...</code></li>
    <li><code>GET  /validate?expr=...</code></li>
    <li><code>GET  /health</code></li>
    <li><code>GET  /docs</code> &mdash; OpenAPI / Swagger UI</li>
  </ul>
  <h2>Try it</h2>
<pre>curl "http://localhost:8000/next?expr=*/5+*+*+*+*&amp;count=3&amp;tz=UTC" | jq</pre>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def landing() -> HTMLResponse:
    return HTMLResponse(LANDING_HTML)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version=__version__)


def _parsed_fields(expr: str) -> ParsedFields:
    parsed = parse(expr)
    f = parsed.fields
    return ParsedFields(
        minutes=f.get("minutes", "*"),
        hours=f.get("hours", "*"),
        day_of_month=f.get("day_of_month", "*"),
        month=f.get("month", "*"),
        day_of_week=f.get("day_of_week", "*"),
        seconds=f.get("seconds"),
    )


def _compute(
    expr: str,
    count: int,
    tz: str,
    anchor: Optional[str],
    direction: str,
) -> JSONResponse | NextResponse:
    try:
        parsed_fields = _parsed_fields(expr)
    except CronError as exc:
        return _error(422, "invalid_cron", str(exc), getattr(exc, "position", None))

    if anchor:
        try:
            start = parse_iso_datetime(anchor)
        except ValueError as exc:
            return _error(422, "invalid_datetime", str(exc))
    else:
        start = datetime.now(timezone.utc)

    try:
        fires = iter_fires(
            expr, start=start, count=count, tz_name=tz, direction=direction
        )
    except CronError as exc:
        return _error(422, "invalid_cron", str(exc), getattr(exc, "position", None))
    except TimezoneError as exc:
        return _error(422, "invalid_timezone", str(exc))

    return NextResponse(
        expression=expr.strip(),
        timezone=tz,
        after=start.isoformat(),
        fires=[FireTime(utc=u.isoformat(), local=l.isoformat()) for u, l in fires],
        parsed=parsed_fields,
    )


@app.get(
    "/next",
    response_model=NextResponse,
    responses={422: {"model": ErrorResponse}},
)
async def next_get(
    expr: str = Query(..., max_length=256, description="Cron expression"),
    count: int = Query(1, ge=1, le=100),
    tz: str = Query("UTC", max_length=64),
    after: Optional[str] = Query(None, max_length=64),
):
    return _compute(expr, count, tz, after, direction="next")


@app.post(
    "/next",
    response_model=NextResponse,
    responses={413: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def next_post(request: Request):
    max_body = _max_body_bytes()
    body = await request.body()
    if len(body) > max_body:
        return _error(
            413,
            "payload_too_large",
            f"body exceeds MAX_BODY_KB={max_body // 1024}",
        )
    try:
        payload = NextRequest.model_validate_json(body)
    except Exception as exc:
        return _error(422, "invalid_body", str(exc))
    return _compute(
        payload.expr, payload.count, payload.tz, payload.after, direction="next"
    )


@app.get(
    "/prev",
    response_model=NextResponse,
    responses={422: {"model": ErrorResponse}},
)
async def prev_get(
    expr: str = Query(..., max_length=256),
    count: int = Query(1, ge=1, le=100),
    tz: str = Query("UTC", max_length=64),
    before: Optional[str] = Query(None, max_length=64),
):
    return _compute(expr, count, tz, before, direction="prev")


@app.get(
    "/describe",
    response_model=DescribeResponse,
    responses={422: {"model": ErrorResponse}},
)
async def describe_get(expr: str = Query(..., max_length=256)):
    try:
        parse(expr)
    except CronError as exc:
        return _error(422, "invalid_cron", str(exc), getattr(exc, "position", None))
    text = describe_expr(expr)
    return DescribeResponse(
        expression=expr.strip(), description=text, covered=text is not None
    )


@app.get("/validate", response_model=ValidateResponse)
async def validate_get(expr: str = Query(..., max_length=256)):
    try:
        parse(expr)
    except CronError as exc:
        return ValidateResponse(
            expression=expr,
            valid=False,
            error=str(exc),
            error_position=getattr(exc, "position", None),
        )
    return ValidateResponse(expression=expr.strip(), valid=True)
