"""Shared API schemas for health, pagination, and consistent errors."""

from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: str
    project: str
    version: str
    environment: str
    database: Dict[str, Any]
    vector_store: Dict[str, Any]
    inference: Dict[str, Any]
    scanners: Dict[str, bool]
