"""FastAPI entry point connecting the ChatBuddy React frontend and backend services."""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.routes import api_router
from app.routes.dependencies import create_app_services

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Preload the local zero-shot intent classifier once on server startup."""
    services = create_app_services(local_files_only=True)
    services.model_manager.get_zero_shot_classifier()
    services.model_manager.get_embedding_model()
    services.model_manager.get_cross_encoder()
    app.state.services = services
    yield
    services.model_manager.clear_cache()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application with CORS and all route modules."""
    app = FastAPI(
        title="ChatBuddy — MWI Knowledge Assistant API",
        version="0.1.0",
        lifespan=lifespan,
    )

    extra_origins = [
        origin.strip()
        for origin in os.getenv("CORS_ALLOW_ORIGINS", "").split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[*DEFAULT_CORS_ORIGINS, *extra_origins],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)
    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "server:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", "8000")),
        reload=False,
    )
