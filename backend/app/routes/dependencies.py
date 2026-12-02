"""Shared FastAPI route dependencies, Pydantic schemas, and terminal classification logger."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from app.access import (
    EmployeeAccessContext,
    EmployeeResolutionError,
    UnknownRoleError,
    resolve_employee_access,
)
from app.llm import AnswerGenerator
from app.retrieval import AnalyzedQuery, RetrievalCoordinator, RetrievalResult, VectorRetriever
from app.security import InputSecurityGuard, IntentGateResult, ZeroShotIntentGate
from app.services.embedding_manager import EmbeddingManager
from app.services.model_manager import ModelManager
from app.services.vector_store import VectorStoreManager


class RoleQuestionRequest(BaseModel):
    """Request body sent by frontend or API testers for role-scoped queries."""

    role: str = Field(..., min_length=1, description="Selectable MWI job-role title")
    question: str = Field(..., min_length=1, description="User question to classify/evaluate")


@dataclass
class AppServices:
    """Shared long-lived backend services initialized once per server process."""

    model_manager: ModelManager
    input_guard: InputSecurityGuard
    intent_gate: ZeroShotIntentGate
    retrieval_coordinator: RetrievalCoordinator
    answer_generator: AnswerGenerator


def create_app_services(*, local_files_only: bool = True) -> AppServices:
    """Instantiate shared ML model manager, security guards, retrieval coordinator, and LLM generator."""
    model_manager = ModelManager(local_files_only=local_files_only)
    input_guard = InputSecurityGuard()
    intent_gate = ZeroShotIntentGate(model_manager=model_manager)
    embedding_manager = EmbeddingManager(model_manager=model_manager)
    vector_store = VectorStoreManager(embedding_manager=embedding_manager)
    retrieval_coordinator = RetrievalCoordinator(
        vector_retriever=VectorRetriever(
            vector_store=vector_store,
            model_manager=model_manager,
        )
    )
    answer_generator = AnswerGenerator()
    return AppServices(
        model_manager=model_manager,
        input_guard=input_guard,
        intent_gate=intent_gate,
        retrieval_coordinator=retrieval_coordinator,
        answer_generator=answer_generator,
    )


def _get_or_init_services(request: Request) -> AppServices:
    services: AppServices | None = getattr(request.app.state, "services", None)
    if services is None:
        services = create_app_services()
        request.app.state.services = services
    return services


def get_input_guard(request: Request) -> InputSecurityGuard:
    """Retrieve the cached InputSecurityGuard from app.state."""
    return _get_or_init_services(request).input_guard


def get_intent_gate(request: Request) -> ZeroShotIntentGate:
    """Retrieve the cached ZeroShotIntentGate from app.state (or initialize lazily)."""
    return _get_or_init_services(request).intent_gate


def get_retrieval_coordinator(request: Request) -> RetrievalCoordinator:
    """Retrieve the cached RetrievalCoordinator from app.state (or initialize lazily)."""
    return _get_or_init_services(request).retrieval_coordinator


def get_answer_generator(request: Request) -> AnswerGenerator:
    """Retrieve the cached AnswerGenerator from app.state."""
    return _get_or_init_services(request).answer_generator


def resolve_role_context(role: str) -> EmployeeAccessContext:
    """Resolve role to SQLite EmployeeAccessContext or raise clean HTTP error."""
    try:
        return resolve_employee_access(role)
    except UnknownRoleError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmployeeResolutionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def build_probability_rows(
    gate: ZeroShotIntentGate,
    result: IntentGateResult,
    context: EmployeeAccessContext,
) -> list[dict[str, Any]]:
    """Build sorted per-domain probability entries annotated with role authorization."""
    rows: list[dict[str, Any]] = []
    for spec in gate.domain_specs:
        prob = result.scores.get(spec.domain_id, 0.0)
        rows.append(
            {
                "domain_id": spec.domain_id,
                "label": spec.label,
                "tier": spec.tier,
                "required_scopes": sorted(spec.required_scopes),
                "probability": prob,
                "authorized": spec.is_authorized(context),
            }
        )
    rows.sort(key=lambda item: item["probability"], reverse=True)
    return rows


def print_classification_report(
    *,
    question: str,
    context: EmployeeAccessContext,
    gate: ZeroShotIntentGate,
    result: IntentGateResult,
    probability_rows: list[dict[str, Any]],
) -> None:
    """Print role resolution, gate decision, and sorted label probabilities to terminal."""
    scopes_str = ", ".join(sorted(context.allowed_scopes)) or "(none)"
    bar_width = 24
    lines = [
        "",
        "=" * 78,
        f"[ROLE CLASSIFICATION] Role: {context.role} -> {context.emp_id} ({context.name}, {context.department})",
        f"  VP-TIER: {context.is_vp} | Active Scopes ({context.evaluation_date}): {scopes_str}",
        f"  Question: {question}",
        f"  Gate Decision: {result.decision} | allow_retrieval={result.allow_retrieval} | "
        f"work_relevance={result.work_relevance:.4f} | cache_hit={result.cache_hit}",
        f"  Thresholds: T_low={gate.t_low:.2f}, T_maybe={gate.t_maybe:.2f}, "
        f"T_high={gate.t_high:.2f}, margin={gate.margin:.2f}",
        "  Domain Probabilities:",
    ]

    for row in probability_rows:
        prob = row["probability"]
        filled = int(round(prob * bar_width))
        bar = "#" * filled + "-" * (bar_width - filled)
        if row["tier"] == "OFF_TOPIC":
            auth_tag = "OFF-TOPIC"
        elif row["authorized"]:
            auth_tag = "ALLOWED  "
        else:
            auth_tag = "NO-SCOPE "

        zone = (
            "HIGH "
            if prob >= gate.t_high
            else "MAYBE"
            if prob >= gate.t_maybe
            else "LOW  "
            if prob >= gate.t_low
            else "NOISE"
        )
        lines.append(
            f"    {prob:6.4f} [{bar}] {zone} | {auth_tag} | {row['domain_id']:<18} ({row['label']})"
        )

    lines.append("=" * 78)
    print("\n".join(lines), flush=True)


def evaluate_and_print_classification(
    *,
    role: str,
    question: str,
    gate: ZeroShotIntentGate,
) -> tuple[EmployeeAccessContext, IntentGateResult, list[dict[str, Any]]]:
    """Resolve role from SQLite, classify question with DeBERTa, and log probabilities."""
    context = resolve_role_context(role)
    result = gate.evaluate(question, context)
    rows = build_probability_rows(gate, result, context)
    print_classification_report(
        question=question,
        context=context,
        gate=gate,
        result=result,
        probability_rows=rows,
    )
    return context, result, rows


def print_retrieval_report(
    *,
    context: EmployeeAccessContext,
    analyzed: AnalyzedQuery,
    retrieval: RetrievalResult,
) -> None:
    """Print QueryAnalyzer breakdown and parallel retrieval summary to terminal."""
    entities = {k: list(v) for k, v in analyzed.entity_ids.items() if v}
    citations = [item.citation_tag for item in retrieval.items]
    lines = [
        "[QUERY ANALYZER]",
        f"  Raw Question    : {analyzed.raw_question}",
        f"  Entity IDs      : {entities or '(none)'}",
        f"  Technical Tokens: {list(analyzed.technical_tokens) or '(none)'}",
        f"  Name Candidates : {list(analyzed.name_candidates) or '(none)'}",
        f"  SQL Intents     : {list(analyzed.sql_intents) or '(none)'} (wants_aggregation={analyzed.wants_aggregation})",
        f"  Log Targets     : {list(analyzed.log_targets) or '(none)'}",
        f"  Keywords        : {list(analyzed.keywords) or '(none)'}",
        f"[PARALLEL RETRIEVAL] emp={context.emp_id} | total={retrieval.total_count} | "
        f"vector={retrieval.branch_counts.get('vector', 0)}, "
        f"sql={retrieval.branch_counts.get('sql', 0)}, "
        f"logs={retrieval.branch_counts.get('logs', 0)}",
        f"  Citations       : {citations or '(none)'}",
    ]
    if retrieval.errors:
        lines.append(f"  Branch Errors   : {retrieval.errors}")
    lines.append("=" * 78)
    print("\n".join(lines), flush=True)
