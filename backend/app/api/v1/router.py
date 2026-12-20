"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1.analysis import router as analysis_router
from app.api.v1.auth import router as auth_router
from app.api.v1.chat import router as chat_router
from app.api.v1.collaboration import router as collaboration_router
from app.api.v1.health import router as health_router
from app.api.v1.repositories import router as repositories_router
from app.api.v1.vscode import router as vscode_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(repositories_router)
api_router.include_router(chat_router)
api_router.include_router(analysis_router)
api_router.include_router(collaboration_router)
api_router.include_router(vscode_router)
