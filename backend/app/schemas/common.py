"""Shared API schemas for health, pagination, and consistent errors."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: str
    project: str
    version: str
    environment: str
    database: dict[str, Any]
    vector_store: dict[str, Any]
    inference: dict[str, Any]
    scanners: dict[str, bool]
