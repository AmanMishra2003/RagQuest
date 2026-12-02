"""Health-check endpoint for frontend connectivity and readiness."""

from __future__ import annotations

from fastapi import APIRouter

from app.access import ROLE_PROFILES
from app.config import settings

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health_check() -> dict[str, object]:
    """Report backend readiness, evaluation date, and configured role count."""
    return {
        "status": "ok",
        "service": "chatbuddy-mwi-backend",
        "evaluation_date": settings.evaluation_date,
        "roles_count": len(ROLE_PROFILES),
        "intent_model": settings.intent_model_name,
    }
