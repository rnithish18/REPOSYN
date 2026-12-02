"""Pydantic schemas for repository-grounded RAG chat."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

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
    language: Optional[str] = Field(default=None, max_length=40)


class ChatMessageOut(BaseModel):
    id: str
    role: str
    message: str
    citations: List[ChatCitation] = Field(default_factory=list)
    provider_used: str
    created_at: datetime


class ChatAskResponse(BaseModel):
    repository_id: str
    answer: str
    citations: List[ChatCitation]
    sufficient_evidence: bool
    provider_used: str
    model_used: Optional[str] = None
    notice: Optional[str] = None
    message_id: str


class ChatHistoryResponse(BaseModel):
    repository_id: str
    items: List[ChatMessageOut]
