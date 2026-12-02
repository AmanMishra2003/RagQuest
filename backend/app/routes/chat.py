"""Chat endpoint connecting the React frontend to role resolution and classification."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.routes.dependencies import (
    RoleQuestionRequest,
    evaluate_and_print_classification,
    get_intent_gate,
)
from app.security import ZeroShotIntentGate

router = APIRouter(tags=["chat"])


@router.post("/api/chat")
def chat_endpoint(
    payload: RoleQuestionRequest,
    gate: ZeroShotIntentGate = Depends(get_intent_gate),
) -> dict[str, Any]:
    """Run role resolution + DeBERTa classification (prints probabilities) and return UI response."""
    context, result, rows = evaluate_and_print_classification(
        role=payload.role,
        question=payload.question,
        gate=gate,
    )
    scopes_str = ", ".join(sorted(context.allowed_scopes)) or "none"
    prob_lines = "\n".join(
        f"- {row['domain_id']}: {row['probability']:.2%} "
        f"({'OFF-TOPIC' if row['tier'] == 'OFF_TOPIC' else 'ALLOWED' if row['authorized'] else 'NO-SCOPE'})"
        for row in rows
    )

    if not result.allow_retrieval:
        answer = (
            f"[{result.decision}] {result.reason}\n\n"
            f"Resolved Employee: {context.name} ({context.emp_id}, {context.role}) | "
            f"Active Scopes: {scopes_str}\n\n"
            f"Classification Probabilities:\n{prob_lines}"
        )
    else:
        answer = (
            f"[{result.decision}] Role & intent check passed for {context.name} ({context.emp_id}, {context.role}).\n\n"
            f"Active Scopes ({context.evaluation_date}): {scopes_str}\n\n"
            f"Classification Probabilities:\n{prob_lines}"
        )

    return {
        "answer": answer,
        "sources": [],
        "classification": {
            "decision": result.decision,
            "allow_retrieval": result.allow_retrieval,
            "work_relevance": result.work_relevance,
            "cache_hit": result.cache_hit,
            "reason": result.reason,
            "role": context.role,
            "emp_id": context.emp_id,
            "name": context.name,
            "department": context.department,
            "is_vp": context.is_vp,
            "active_scopes": sorted(context.allowed_scopes),
            "thresholds": {
                "t_low": gate.t_low,
                "t_maybe": gate.t_maybe,
                "t_high": gate.t_high,
                "margin": gate.margin,
            },
            "matched_high_domains": list(result.matched_high_domains),
            "matched_maybe_domains": list(result.matched_maybe_domains),
            "probabilities": rows,
        },
    }
