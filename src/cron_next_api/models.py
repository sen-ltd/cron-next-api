"""Pydantic models for request/response shapes."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    version: str


class ErrorResponse(BaseModel):
    error: str
    detail: str
    position: Optional[int] = None


class FireTime(BaseModel):
    utc: str = Field(..., description="ISO-8601 UTC timestamp")
    local: str = Field(..., description="ISO-8601 timestamp in requested tz")


class ParsedFields(BaseModel):
    minutes: list[int] | str
    hours: list[int] | str
    day_of_month: list[int] | str
    month: list[int] | str
    day_of_week: list[int] | str
    seconds: Optional[list[int] | str] = None


class NextResponse(BaseModel):
    expression: str
    timezone: str
    after: str
    fires: list[FireTime]
    parsed: ParsedFields


class NextRequest(BaseModel):
    expr: str = Field(..., max_length=256)
    count: int = Field(1, ge=1, le=100)
    tz: str = Field("UTC", max_length=64)
    after: Optional[str] = Field(None, max_length=64)


class DescribeResponse(BaseModel):
    expression: str
    description: Optional[str]
    covered: bool = Field(
        ..., description="True if the naive describer produced a description"
    )


class ValidateResponse(BaseModel):
    expression: str
    valid: bool
    error: Optional[str] = None
    error_position: Optional[int] = None
