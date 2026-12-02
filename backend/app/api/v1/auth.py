"""Authentication and user settings endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    encrypt_secret,
    hash_password,
    verify_password,
)
from app.database.session import get_db
from app.models import User
from app.schemas.auth import (
    LoginRequest,
    ProviderSettingsResponse,
    ProviderSettingsUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

logger = get_logger("auth")
router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        preferred_provider=user.preferred_provider,
        preferred_model=user.preferred_model,
        has_github_token=bool(user.encrypted_github_token),
        created_at=user.created_at,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Create a new user account with securely hashed credentials."""
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMAIL_EXISTS",
                "message": "An account with this email already exists.",
            },
        )

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    logger.info("Registered user id=%s", user.id)
    return TokenResponse(access_token=token, user=_to_user_response(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate an existing user and issue a bearer token."""
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Invalid email or password.",
            },
        )

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    logger.info("User signed in id=%s", user.id)
    return TokenResponse(access_token=token, user=_to_user_response(user))


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return _to_user_response(user)


@router.get("/settings", response_model=ProviderSettingsResponse)
def get_provider_settings(user: User = Depends(get_current_user)) -> ProviderSettingsResponse:
    """Return non-sensitive AI provider and GitHub authorization status."""
    settings = get_settings()
    return ProviderSettingsResponse(
        preferred_provider=user.preferred_provider,
        preferred_model=user.preferred_model,
        has_github_token=bool(user.encrypted_github_token),
        server_groq_configured=bool(settings.groq_api_key.strip()),
        default_groq_model=settings.effective_groq_model,
        ollama_base_url=settings.ollama_base_url,
        default_ollama_model=settings.ollama_model,
    )


@router.put("/settings", response_model=ProviderSettingsResponse)
def update_provider_settings(
    payload: ProviderSettingsUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProviderSettingsResponse:
    """Update preferred inference provider and optionally store an encrypted GitHub token."""
    user.preferred_provider = payload.preferred_provider
    user.preferred_model = payload.preferred_model.strip() if payload.preferred_model else None

    if payload.clear_github_token:
        user.encrypted_github_token = None
    elif payload.github_token:
        token_value = payload.github_token.strip()
        user.encrypted_github_token = encrypt_secret(token_value)

    db.add(user)
    db.commit()
    db.refresh(user)

    return get_provider_settings(user)
