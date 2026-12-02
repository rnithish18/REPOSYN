"""Authentication and user settings schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    preferred_provider: str
    preferred_model: Optional[str] = None
    has_github_token: bool = False
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ProviderSettingsUpdateRequest(BaseModel):
    preferred_provider: Literal["auto", "groq", "ollama"] = "auto"
    preferred_model: Optional[str] = Field(default=None, max_length=120)
    github_token: Optional[str] = Field(default=None, max_length=300)
    clear_github_token: bool = False


class ProviderSettingsResponse(BaseModel):
    preferred_provider: str
    preferred_model: Optional[str] = None
    has_github_token: bool
    server_groq_configured: bool
    default_groq_model: str
    ollama_base_url: str
    default_ollama_model: str
