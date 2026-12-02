"""Role listing endpoint returning backend-validated selector profiles."""

from __future__ import annotations

from fastapi import APIRouter

from app.access import list_public_roles

router = APIRouter(tags=["roles"])


@router.get("/api/roles")
def get_roles() -> list[dict[str, str]]:
    """Return selectable job roles without exposing permission scopes."""
    return list_public_roles()
