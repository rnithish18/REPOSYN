"""REPOSYN FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.database.base import Base
from app.database.session import check_database_connection, get_engine
import app.models  # noqa: F401

logger = get_logger("main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    db_ok, detail = check_database_connection()
    if db_ok:
        Base.metadata.create_all(bind=get_engine())
        logger.info("Database verified (%s) and schema ensured.", detail)
    else:
        logger.warning("Database connection unavailable during startup (%s).", detail)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="REPOSYN API",
        version=settings.app_version,
        description="REPOSYN – Agentic AI-Powered GitHub Repository Intelligence Platform",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
            payload = {"error": exc.detail}
        else:
            payload = {
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": str(exc.detail),
                }
            }
        return JSONResponse(status_code=exc.status_code, content=payload)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "One or more input fields failed validation.",
                    "details": {"fields": exc.errors()},
                }
            },
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "We couldn't complete this request right now. Please check server logs or try again.",
                }
            },
        )

    @application.get("/", tags=["Root"])
    def home() -> dict[str, str]:
        return {
            "message": "Welcome to REPOSYN",
            "tagline": "REPOSITORY INTELLIGENCE REWIRED.",
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    application.include_router(api_router)
    return application


app = create_app()
