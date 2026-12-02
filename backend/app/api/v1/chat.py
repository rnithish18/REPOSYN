"""Repository-grounded RAG chat API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_repository
from app.database.session import get_db
from app.models import ChatMessage, Repository, User
from app.schemas.chat import (
    ChatAskRequest,
    ChatAskResponse,
    ChatCitation,
    ChatHistoryResponse,
    ChatMessageOut,
)
from app.services.chat_service import answer_repository_question

router = APIRouter(prefix="/repositories", tags=["Repository Chat"])


@router.post("/{repo_id}/chat", response_model=ChatAskResponse)
async def ask_repository_chat(
    payload: ChatAskRequest,
    repo: Repository = Depends(get_owned_repository),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatAskResponse:
    """Answer a question grounded in the indexed repository chunks and structural metadata."""
    result = await answer_repository_question(
        repo=repo,
        user=user,
        question=payload.question,
        top_k=payload.top_k,
        language=payload.language,
        db=db,
    )
    return ChatAskResponse(
        repository_id=result["repository_id"],
        answer=result["answer"],
        citations=[ChatCitation(**c) for c in result["citations"]],
        sufficient_evidence=result["sufficient_evidence"],
        provider_used=result["provider_used"],
        model_used=result["model_used"],
        notice=result["notice"],
        message_id=result["message_id"],
    )


@router.get("/{repo_id}/chat", response_model=ChatHistoryResponse)
def get_repository_chat_history(
    repo: Repository = Depends(get_owned_repository),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatHistoryResponse:
    """Retrieve persisted chat history for an owned repository."""
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.repo_id == repo.id, ChatMessage.user_id == user.id)
        .order_by(ChatMessage.created_at.asc())
    ).all()

    return ChatHistoryResponse(
        repository_id=repo.id,
        items=[
            ChatMessageOut(
                id=row.id,
                role=row.role,
                message=row.message,
                citations=[ChatCitation(**c) for c in (row.citations_json or [])],
                provider_used=row.provider_used,
                created_at=row.created_at,
            )
            for row in rows
        ],
    )


@router.delete("/{repo_id}/chat", status_code=status.HTTP_204_NO_CONTENT)
def clear_repository_chat_history(
    repo: Repository = Depends(get_owned_repository),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Clear conversation history for this repository."""
    db.execute(
        delete(ChatMessage).where(
            ChatMessage.repo_id == repo.id, ChatMessage.user_id == user.id
        )
    )
    db.commit()
