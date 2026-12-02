"""Role-classification test endpoint printing DeBERTa probabilities to terminal."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.routes.dependencies import (
    RoleQuestionRequest,
    evaluate_and_print_classification,
    get_intent_gate,
)
from app.security import ZeroShotIntentGate

router = APIRouter(tags=["classification"])


@router.post("/api/classify")
def classify_role_question(
    payload: RoleQuestionRequest,
    gate: ZeroShotIntentGate = Depends(get_intent_gate),
) -> dict[str, Any]:
    """Resolve role permissions, run DeBERTa classification, print to terminal, and return scores."""
    context, result, rows = evaluate_and_print_classification(
        role=payload.role,
        question=payload.question,
        gate=gate,
    )
    return {
        "role": context.role,
        "employee": {
            "emp_id": context.emp_id,
            "name": context.name,
            "department": context.department,
            "is_vp": context.is_vp,
            "evaluation_date": context.evaluation_date,
            "active_scopes": sorted(context.allowed_scopes),
        },
        "decision": result.decision,
        "allow_retrieval": result.allow_retrieval,
        "work_relevance": result.work_relevance,
        "cache_hit": result.cache_hit,
        "reason": result.reason,
        "thresholds": {
            "t_low": gate.t_low,
            "t_maybe": gate.t_maybe,
            "t_high": gate.t_high,
            "margin": gate.margin,
        },
        "matched_high_domains": list(result.matched_high_domains),
        "matched_maybe_domains": list(result.matched_maybe_domains),
        "probabilities": rows,
    }
