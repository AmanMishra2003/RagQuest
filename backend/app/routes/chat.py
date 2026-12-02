"""Chat endpoint connecting role resolution, security guards, parallel retrieval, and LLM generation."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.llm import AnswerGenerator, build_generation_context
from app.retrieval import RetrievalCoordinator
from app.routes.dependencies import (
    RoleQuestionRequest,
    evaluate_and_print_classification,
    get_answer_generator,
    get_input_guard,
    get_intent_gate,
    get_retrieval_coordinator,
    print_retrieval_report,
    resolve_role_context,
)
from app.security import InputSecurityGuard, ZeroShotIntentGate

router = APIRouter(tags=["chat"])


@router.post("/api/chat")
def chat_endpoint(
    payload: RoleQuestionRequest,
    input_guard: InputSecurityGuard = Depends(get_input_guard),
    gate: ZeroShotIntentGate = Depends(get_intent_gate),
    coordinator: RetrievalCoordinator = Depends(get_retrieval_coordinator),
    generator: AnswerGenerator = Depends(get_answer_generator),
) -> dict[str, Any]:
    """Resolve role, screen for SQLi/prompt injection, retrieve authorized evidence, and generate answer."""
    context = resolve_role_context(payload.role)

    # 1. Contextual SQL injection & prompt injection guard (never sends malicious queries to retrieval/LLM)
    guard_res = input_guard.evaluate(payload.question, context)
    if not guard_res.allowed:
        return {
            "answer": guard_res.response_text,
            "sources": [],
            "grouped_evidence": {"documents": [], "sql": [], "logs": [], "emails": [], "slack": []},
            "security": {
                "blocked": True,
                "category": guard_res.category,
                "rule": guard_res.matched_rule,
            },
            "retrieval": {
                "executed": False,
                "branch_counts": {"vector": 0, "sql": 0, "logs": 0},
                "total_count": 0,
            },
            "classification": None,
        }

    # 2. Early zero-shot query intent & permission gate
    context, result, rows = evaluate_and_print_classification(
        role=payload.role,
        question=payload.question,
        gate=gate,
    )

    if not result.allow_retrieval:
        denied_answer = (
            "No information regarding this"
            if result.decision == "DENY_OFF_TOPIC"
            else (
                "**Answer**\n\n"
                f"- {result.reason}\n"
                f"- Active employee profile: `{context.name}` (`{context.emp_id}`, {context.role})."
            )
        )
        return {
            "answer": denied_answer,
            "sources": [],
            "grouped_evidence": {"documents": [], "sql": [], "logs": [], "emails": [], "slack": []},
            "security": {"blocked": False, "category": result.decision},
            "retrieval": {
                "executed": False,
                "branch_counts": {"vector": 0, "sql": 0, "logs": 0},
                "total_count": 0,
            },
            "classification": _build_classification_payload(context, gate, result, rows),
        }

    # 3. Parallel retrieval + final deterministic authorization check before prompt construction
    analyzed, retrieval = coordinator.retrieve(payload.question, context)
    print_retrieval_report(context=context, analyzed=analyzed, retrieval=retrieval)

    gen_ctx = build_generation_context(context, retrieval)
    gen_resp = generator.generate(payload.question, context, gen_ctx)

    no_info = gen_resp.answer.strip().rstrip(".!").lower() == "no information regarding this"
    if no_info:
        sources = []
        grouped_evidence = {"documents": [], "sql": [], "logs": [], "emails": [], "slack": []}
        answer_text = "No information regarding this"
    else:
        sources = [item.to_source_descriptor() for item in gen_ctx.authorized_items]
        grouped_evidence = gen_ctx.grouped_evidence
        answer_text = gen_resp.answer

    return {
        "answer": answer_text,
        "sources": sources,
        "grouped_evidence": grouped_evidence,
        "security": {
            "blocked": not gen_resp.guard_result.is_safe,
            "violations": list(gen_resp.guard_result.violations),
            "verified_citations": list(gen_resp.guard_result.verified_citations),
        },
        "generation": {
            "used_llm": gen_resp.used_llm,
            "model_name": gen_resp.model_name,
            "fallback_reason": gen_resp.fallback_reason,
        },
        "retrieval": {
            "executed": True,
            "branch_counts": retrieval.branch_counts,
            "total_count": len(gen_ctx.authorized_items),
            "entity_ids": {k: list(v) for k, v in analyzed.entity_ids.items() if v},
            "technical_tokens": list(analyzed.technical_tokens),
            "sql_intents": list(analyzed.sql_intents),
            "log_targets": list(analyzed.log_targets),
            "keywords": list(analyzed.keywords),
            "errors": retrieval.errors,
        },
        "classification": _build_classification_payload(context, gate, result, rows),
    }


def _build_classification_payload(
    context: Any,
    gate: ZeroShotIntentGate,
    result: Any,
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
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
    }
