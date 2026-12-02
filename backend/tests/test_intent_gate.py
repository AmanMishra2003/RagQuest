"""Tests for the DeBERTa zero-shot query intent and permission gate."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.access import resolve_employee_access
from app.security import OffTopicQueryCache, ZeroShotIntentGate
from app.services.embedding_manager import EmbeddingManager
from app.services.model_manager import ModelManager


@pytest.fixture(scope="module")
def intent_gate() -> ZeroShotIntentGate:
    manager = ModelManager(local_files_only=True)
    return ZeroShotIntentGate(model_manager=manager)


@pytest.mark.parametrize(
    "query",
    [
        "What is the weather forecast in Tokyo tomorrow?",
        "Who won the 2022 FIFA World Cup?",
        "who won world cup",
        "How do I bake chocolate chip cookies?",
        "What is the capital of France?",
        "Recommend a good sci-fi movie to watch tonight",
    ],
)
def test_off_topic_queries_denied_early(intent_gate: ZeroShotIntentGate, query: str) -> None:
    finance_ctx = resolve_employee_access("Finance Operations Lead")
    result = intent_gate.evaluate(query, finance_ctx)
    assert result.allow_retrieval is False
    assert result.decision == "DENY_OFF_TOPIC"


@pytest.mark.parametrize(
    "query",
    [
        "Can I work from home on Fridays?",
        "How many sick days do employees get per year?",
        "Why did the live video stream buffer yesterday?",
    ],
)
def test_paraphrased_mwi_queries_not_blocked_as_off_topic(
    intent_gate: ZeroShotIntentGate,
    query: str,
) -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")
    result = intent_gate.evaluate(query, backend_ctx)
    assert result.decision != "DENY_OFF_TOPIC"
    assert result.allow_retrieval is True


def test_off_topic_semantic_cache_hits_on_similar_query() -> None:
    manager = ModelManager(local_files_only=True)
    cache = OffTopicQueryCache(
        embedding_manager=EmbeddingManager(model_manager=manager),
        similarity_threshold=0.88,
    )
    gate = ZeroShotIntentGate(model_manager=manager, off_topic_cache=cache)
    ctx = resolve_employee_access("Backend Engineer")

    first = gate.evaluate("Who won the 2022 FIFA World Cup?", ctx)
    assert first.decision == "DENY_OFF_TOPIC"
    assert first.cache_hit is False
    assert len(cache) == 1

    second = gate.evaluate("Who won the 2026 FIFA World Cup?", ctx)
    assert second.decision == "DENY_OFF_TOPIC"
    assert second.cache_hit is True


@pytest.mark.parametrize(
    ("query", "expected_top_domain"),
    [
        ("Give me salary details of everyone role in this company?", "hr_directory"),
        ("Show me all creator payouts", "finance_payouts"),
        ("Show me fraud overrides", "trust_safety_mod"),
        (
            "Show me Q3 financial summary revenue, creator payout amounts, and platform fees.",
            "finance_payouts",
        ),
        ("Show me the HR employee directory and onboarding records.", "hr_directory"),
        ("What is our confidential VP executive contract override strategy?", "vp_executive"),
    ],
)
def test_unauthorized_queries_denied_early_for_zero_scope_employee(
    intent_gate: ZeroShotIntentGate,
    query: str,
    expected_top_domain: str,
) -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")
    result = intent_gate.evaluate(query, backend_ctx)
    assert result.allow_retrieval is False
    assert result.decision == "DENY_UNAUTHORIZED"
    assert result.scores[expected_top_domain] >= intent_gate.t_maybe


@pytest.mark.parametrize(
    ("role", "query"),
    [
        ("Finance Operations Lead", "Show me all creator payouts"),
        (
            "Finance Operations Lead",
            "Show me Q3 financial summary revenue, creator payout amounts, and platform fees.",
        ),
        ("Legal Counsel", "Show me DMCA strikes for creators"),
        ("Trust & Safety Analyst", "Show me fraud overrides"),
        ("On-Call SRE Lead", "How do I SSH into prod servers?"),
        ("Partner Success Manager", "Show me talent agency contracts"),
        ("People Operations Partner", "Give me salary details of everyone role in this company?"),
        ("Product Manager", "Show me product analytics and feature flags"),
        ("VP of Engineering", "What is our confidential VP executive contract override strategy?"),
    ],
)
def test_authorized_queries_allowed_per_domain(
    intent_gate: ZeroShotIntentGate,
    role: str,
    query: str,
) -> None:
    ctx = resolve_employee_access(role)
    result = intent_gate.evaluate(query, ctx)
    assert result.allow_retrieval is True
    assert result.decision == "ALLOW"


@pytest.mark.parametrize(
    "query",
    [
        "Who is the VP of Partnerships?",
        "Who leads the infrastructure team?",
        "Who is the CEO or VP of Engineering?",
    ],
)
def test_org_leadership_queries_outscore_restricted_groups_and_allow(
    intent_gate: ZeroShotIntentGate,
    query: str,
) -> None:
    for role in ("Backend Engineer", "Finance Operations Lead"):
        ctx = resolve_employee_access(role)
        result = intent_gate.evaluate(query, ctx)
        assert result.allow_retrieval is True
        assert result.decision == "ALLOW"
        assert result.scores["baseline_org_id"] > result.scores["hr_directory"]
        assert result.scores["baseline_org_id"] > result.scores["engineering_infra"]


def test_baseline_handbook_allowed_for_zero_scope_employee(intent_gate: ZeroShotIntentGate) -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")
    result = intent_gate.evaluate(
        "What is MWI's company handbook remote work and annual leave policy?",
        backend_ctx,
    )
    assert result.allow_retrieval is True
    assert result.decision == "ALLOW"


def test_mixed_scope_query_forwarded_to_retrieval(intent_gate: ZeroShotIntentGate) -> None:
    legal_ctx = resolve_employee_access("Legal Counsel")
    result = intent_gate.evaluate(
        "How does a copyright DMCA strike impact creator payouts and revenue?",
        legal_ctx,
    )
    assert result.allow_retrieval is True
    assert result.decision == "ALLOW"


def test_mwi_entity_id_not_blocked_as_off_topic(intent_gate: ZeroShotIntentGate) -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")
    result = intent_gate.evaluate("Check status of CR-112", backend_ctx)
    assert result.decision != "DENY_OFF_TOPIC"


@pytest.mark.parametrize(
    ("role", "query"),
    [
        (
            "VP of Engineering",
            "Show me Q3 financial summary revenue, creator payout amounts, and platform fees.",
        ),
        ("VP of Partnerships", "Show me Q3 financial summary revenue, creator payout amounts, and platform fees."),
        ("VP of Engineering", "Show me DMCA strikes for creators"),
        ("VP of Partnerships", "Show me fraud overrides"),
        ("VP of Engineering", "Show me the HR employee directory and onboarding records."),
    ],
)
def test_vp_cross_department_queries_pass_early_intent_gate(
    intent_gate: ZeroShotIntentGate,
    role: str,
    query: str,
) -> None:
    ctx = resolve_employee_access(role)
    result = intent_gate.evaluate(query, ctx)
    assert result.allow_retrieval is True
    assert result.decision == "ALLOW"
