"""FastAPI route registration for ChatBuddy."""

from fastapi import APIRouter

from app.routes.chat import router as chat_router
from app.routes.classify import router as classify_router
from app.routes.health import router as health_router
from app.routes.roles import router as roles_router
from app.routes.sources import router as sources_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(roles_router)
api_router.include_router(classify_router)
api_router.include_router(chat_router)
api_router.include_router(sources_router)
