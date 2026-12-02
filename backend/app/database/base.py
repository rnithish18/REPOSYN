"""SQLAlchemy declarative base and shared column helpers."""

from datetime import datetime, timezone
import uuid

from sqlalchemy.orm import DeclarativeBase


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base class for all REPOSYN ORM models."""
