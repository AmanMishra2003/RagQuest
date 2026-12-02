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
from app.security import IntentGateResult, ZeroShotIntentGate
from app.services.model_manager import ModelManager


class RoleQuestionRequest(BaseModel):
    """Request body sent by frontend or API testers for role-scoped queries."""

    role: str = Field(..., min_length=1, description="Selectable MWI job-role title")
    question: str = Field(..., min_length=1, description="User question to classify/evaluate")


@dataclass
class AppServices:
    """Shared long-lived backend services initialized once per server process."""

    model_manager: ModelManager
    intent_gate: ZeroShotIntentGate


def create_app_services(*, local_files_only: bool = True) -> AppServices:
    """Instantiate shared ML model manager and zero-shot intent gate."""
    model_manager = ModelManager(local_files_only=local_files_only)
    intent_gate = ZeroShotIntentGate(model_manager=model_manager)
    return AppServices(model_manager=model_manager, intent_gate=intent_gate)


def get_intent_gate(request: Request) -> ZeroShotIntentGate:
    """Retrieve the cached ZeroShotIntentGate from app.state (or initialize lazily)."""
    services: AppServices | None = getattr(request.app.state, "services", None)
    if services is None:
        services = create_app_services()
        request.app.state.services = services
    return services.intent_gate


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
