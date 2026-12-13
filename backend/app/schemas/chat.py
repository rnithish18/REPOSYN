"""Pydantic schemas for repository-grounded RAG chat."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ChatCitation(BaseModel):
    file_path: str
    line_start: int
    line_end: int
    symbol: str
    score: float
    snippet: str


class ChatAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=6, ge=1, le=12)
    language: str | None = Field(default=None, max_length=40)


class ChatMessageOut(BaseModel):
    id: str
    role: str
    message: str
    citations: list[ChatCitation] = Field(default_factory=list)
    provider_used: str
    created_at: datetime


class ChatAskResponse(BaseModel):
    repository_id: str
    answer: str
    citations: list[ChatCitation]
    sufficient_evidence: bool
    provider_used: str
    model_used: str | None = None
    notice: str | None = None
    message_id: str


class ChatHistoryResponse(BaseModel):
    repository_id: str
    items: list[ChatMessageOut]
