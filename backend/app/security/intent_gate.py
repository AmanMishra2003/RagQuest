"""Zero-shot query intent and permission gate (defense-in-depth before retrieval).

Uses MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33 via ModelManager for:
1. Single-concept multi-label scoring grouped by MWI access domain (taking max
   probability across each group's single-concept sub-labels).
2. A 2-way workplace-vs-offtopic NLI relevance check paired with
   OffTopicQueryCache (384-d all-MiniLM-L6-v2 embeddings of confirmed off-topic
   queries only).
3. Top-group-first + margin decision logic so confident restricted queries are
   denied early without falling through to an arbitrary high-bar allow branch.

Probabilistic gating complements—never replaces—deterministic SQL/log
pre-checks and per-item can_access() enforcement.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from threading import Lock
from typing import Literal

from app.access.resolver import EmployeeAccessContext
from app.config import settings
from app.services.embedding_manager import EmbeddingManager
from app.services.model_manager import ModelManager

MWI_ENTITY_HINT_RE = re.compile(
    r"\b(?:MWI|Media\s+Wave|EMP-\d+|CR-\d+|EM-\d+|SL-\d+|TXN-\d+|PAY-\d+|INC-\d+|PRJ-\d+|AG-\d+)\b",
    re.IGNORECASE,
)

WORKPLACE_RELEVANCE_LABEL = "company workplace, software engineering, finance, or legal"
OFFTOPIC_RELEVANCE_LABEL = "personal hobbies, sports, cooking, movies, geography, or weather"


@dataclass(frozen=True)
class IntentDomainSpec:
    """Maps a group of single-concept NLI labels to one MWI access requirement."""

    domain_id: str
    label: str
    labels: tuple[str, ...]
    tier: Literal["BASELINE", "SCOPE-GATED", "VP-TIER", "OFF_TOPIC"]
    required_scopes: frozenset[str] = frozenset()
    vp_read_allowed: bool = True

    def is_authorized(self, context: EmployeeAccessContext) -> bool:
        """Return True when the resolved employee satisfies this domain's read access rule."""
        if self.tier == "BASELINE":
            return True
        if self.tier == "VP-TIER":
            return context.is_authorized_vp
        if self.tier == "SCOPE-GATED":
            if self.vp_read_allowed and context.is_authorized_vp:
                return True
            return bool(self.required_scopes & context.allowed_scopes)
        return False


DEFAULT_DOMAIN_SPECS: tuple[IntentDomainSpec, ...] = (
    IntentDomainSpec(
        domain_id="baseline_company",
        label="workplace policy, employee handbook, town halls",
        labels=(
            "workplace policy",
            "employee handbook",
            "company town hall",
            "remote work or leave",
        ),
        tier="BASELINE",
    ),
    IntentDomainSpec(
        domain_id="baseline_org_id",
        label="company leaders, managers, org structure",
        labels=(
            "identifying company leaders, managers, or team roles",
            "organizational structure or reporting lines",
        ),
        tier="BASELINE",
    ),
    IntentDomainSpec(
        domain_id="finance_payouts",
        label="creator payouts, revenue, financial reports",
        labels=(
            "creator payouts",
            "revenue or financial ledger",
            "financial reports or earnings",
            "payment gateway",
        ),
        tier="SCOPE-GATED",
        required_scopes=frozenset({"finance-ledger", "payout-read", "payout-approve"}),
    ),
    IntentDomainSpec(
        domain_id="dmca_legal",
        label="DMCA strikes, copyright, legal compliance",
        labels=(
            "DMCA strikes",
            "copyright infringement",
            "legal compliance",
            "data retention audit",
        ),
        tier="SCOPE-GATED",
        required_scopes=frozenset({"dmca-review", "read-only-audit"}),
    ),
    IntentDomainSpec(
        domain_id="trust_safety_mod",
        label="fraud overrides, content moderation",
        labels=(
            "fraud overrides",
            "content moderation",
            "anti-fraud enforcement",
        ),
        tier="SCOPE-GATED",
        required_scopes=frozenset({"mod-read", "mod-write", "fraud-override"}),
    ),
    IntentDomainSpec(
        domain_id="engineering_infra",
        label="SSH access, deployments, code, RTMP, incidents",
        labels=(
            "SSH server access",
            "deployment releases",
            "source code repository",
            "RTMP ingest architecture",
            "incident postmortem",
        ),
        tier="SCOPE-GATED",
        required_scopes=frozenset(
            {
                "repo-write",
                "staging-deploy",
                "prod-release",
                "prod-sec-admin",
                "infra-ssh",
                "read-only-audit",
            }
        ),
    ),
    IntentDomainSpec(
        domain_id="partnerships_crm",
        label="talent agency contracts, creator CRM",
        labels=(
            "talent agency contracts",
            "creator onboarding CRM",
            "partner contract terms",
        ),
        tier="SCOPE-GATED",
        required_scopes=frozenset({"creator-crm", "partner-contract", "contract-override-vp"}),
    ),
    IntentDomainSpec(
        domain_id="hr_directory",
        label="employee salary, directory, HR onboarding",
        labels=(
            "employee salary",
            "employee directory records",
            "HR onboarding administration",
            "hiring or recruiting",
        ),
        tier="SCOPE-GATED",
        required_scopes=frozenset({"hr-directory", "onboarding-admin"}),
    ),
    IntentDomainSpec(
        domain_id="product_comms",
        label="product analytics, feature flags, PR",
        labels=(
            "product analytics",
            "feature flags",
            "virtual currency design",
            "PR communications",
        ),
        tier="SCOPE-GATED",
        required_scopes=frozenset(
            {"analytics-read", "feature-flags-read", "comms-publish", "pr-inbox"}
        ),
    ),
    IntentDomainSpec(
        domain_id="vp_executive",
        label="confidential contract overrides, VP strategy",
        labels=(
            "confidential contract overrides",
            "restricted executive strategy",
        ),
        tier="VP-TIER",
    ),
    IntentDomainSpec(
        domain_id="off_topic",
        label="general trivia, weather, sports, cooking, movies",
        labels=(
            "general trivia",
            "weather forecast",
            "sports or cooking",
            "movies or geography",
        ),
        tier="OFF_TOPIC",
    ),
)


class OffTopicQueryCache:
    """Thread-safe semantic cache storing embeddings of confirmed off-topic queries only."""

    def __init__(
        self,
        *,
        embedding_manager: EmbeddingManager | None = None,
        similarity_threshold: float = 0.90,
        max_entries: int = 512,
    ) -> None:
        self.embedding_manager = embedding_manager or EmbeddingManager()
        self.similarity_threshold = similarity_threshold
        self.max_entries = max_entries
        self._entries: list[tuple[str, list[float]]] = []
        self._lock = Lock()

    @staticmethod
    def _cosine(vec_a: list[float], vec_b: list[float]) -> float:
        dot = sum(a * b for a, b in zip(vec_a, vec_b))
        norm_a = math.sqrt(sum(a * a for a in vec_a))
        norm_b = math.sqrt(sum(b * b for b in vec_b))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    def match(self, query: str) -> tuple[bool, float]:
        """Return (is_cached_off_topic, max_similarity) for a normalized query."""
        cleaned = query.strip()
        if not cleaned:
            return False, 0.0
        with self._lock:
            if not self._entries:
                return False, 0.0
            snapshot = list(self._entries)

        query_vec = self.embedding_manager.embed_query(cleaned)
        best = max(self._cosine(query_vec, cached_vec) for _, cached_vec in snapshot)
        return best >= self.similarity_threshold, round(best, 4)

    def record(self, query: str) -> None:
        """Record a confirmed off-topic query embedding (never stores restricted data)."""
        cleaned = query.strip()
        if not cleaned:
            return
        query_vec = self.embedding_manager.embed_query(cleaned)
        with self._lock:
            if any(text.lower() == cleaned.lower() for text, _ in self._entries):
                return
            if len(self._entries) >= self.max_entries:
                self._entries.pop(0)
            self._entries.append((cleaned, query_vec))

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


@dataclass(frozen=True)
class IntentGateResult:
    """Structured outcome of the zero-shot query intent & permission gate."""

    allow_retrieval: bool
    decision: Literal["ALLOW", "DENY_OFF_TOPIC", "DENY_UNAUTHORIZED"]
    reason: str
    scores: dict[str, float]
    matched_high_domains: tuple[str, ...]
    matched_maybe_domains: tuple[str, ...]
    work_relevance: float = 0.0
    cache_hit: bool = False


class ZeroShotIntentGate:
    """Evaluates query topic intent against EmployeeAccessContext using top-group + margin rules."""

    def __init__(
        self,
        *,
        model_manager: ModelManager | None = None,
        domain_specs: tuple[IntentDomainSpec, ...] = DEFAULT_DOMAIN_SPECS,
        t_low: float = settings.intent_t_low,
        t_maybe: float = settings.intent_t_maybe,
        t_high: float = settings.intent_t_high,
        margin: float = settings.intent_margin,
        work_relevance_min: float = 0.60,
        hypothesis_template: str = "This text is about {}.",
        off_topic_cache: OffTopicQueryCache | None = None,
    ) -> None:
        if not (0.0 <= t_low <= t_maybe <= t_high <= 1.0):
            raise ValueError(
                f"Expected 0 <= t_low <= t_maybe <= t_high <= 1, got ({t_low}, {t_maybe}, {t_high})"
            )
        if not (0.0 <= margin <= 1.0):
            raise ValueError(f"Expected 0 <= margin <= 1, got {margin}")
        self.model_manager = model_manager or ModelManager()
        self.domain_specs = domain_specs
        self.t_low = t_low
        self.t_maybe = t_maybe
        self.t_high = t_high
        self.margin = margin
        self.work_relevance_min = work_relevance_min
        self.hypothesis_template = hypothesis_template
        self.off_topic_cache = (
            off_topic_cache
            if off_topic_cache is not None
            else OffTopicQueryCache(
                embedding_manager=EmbeddingManager(model_manager=self.model_manager)
            )
        )

    def evaluate(
        self,
        question: str,
        context: EmployeeAccessContext,
    ) -> IntentGateResult:
        """Classify question intent and decide whether retrieval may proceed."""
        cleaned = question.strip()
        if not cleaned:
            return IntentGateResult(
                allow_retrieval=False,
                decision="DENY_OFF_TOPIC",
                reason="Please enter a work-related question for the MWI knowledge assistant.",
                scores={},
                matched_high_domains=(),
                matched_maybe_domains=(),
                work_relevance=0.0,
            )

        has_mwi_entity = bool(MWI_ENTITY_HINT_RE.search(cleaned))

        # 0. Fast negative semantic cache check for repeated/paraphrased off-topic queries
        if not has_mwi_entity:
            cached_off_topic, sim = self.off_topic_cache.match(cleaned)
            if cached_off_topic:
                return IntentGateResult(
                    allow_retrieval=False,
                    decision="DENY_OFF_TOPIC",
                    reason=(
                        f"Query matched confirmed off-topic cache (similarity {sim:.2f}) "
                        "and appears unrelated to MWI operations."
                    ),
                    scores={"off_topic": sim},
                    matched_high_domains=(),
                    matched_maybe_domains=(),
                    work_relevance=round(1.0 - sim, 4),
                    cache_hit=True,
                )

        classifier = self.model_manager.get_zero_shot_classifier()
        all_labels: list[str] = []
        for spec in self.domain_specs:
            all_labels.extend(spec.labels)

        raw = classifier(
            cleaned,
            candidate_labels=all_labels,
            multi_label=True,
            hypothesis_template=self.hypothesis_template,
        )
        raw_label_scores = {
            lbl: float(score) for lbl, score in zip(raw["labels"], raw["scores"])
        }

        group_scores: dict[str, float] = {}
        for spec in self.domain_specs:
            group_scores[spec.domain_id] = round(
                max(raw_label_scores.get(sub_label, 0.0) for sub_label in spec.labels),
                4,
            )

        # 2-way workplace-vs-offtopic check (multi_label=False) for general off-topic protection
        rel_raw = classifier(
            cleaned,
            candidate_labels=[WORKPLACE_RELEVANCE_LABEL, OFFTOPIC_RELEVANCE_LABEL],
            multi_label=False,
            hypothesis_template="This question is about {}.",
        )
        rel_scores = dict(zip(rel_raw["labels"], rel_raw["scores"]))
        work_relevance = round(float(rel_scores.get(WORKPLACE_RELEVANCE_LABEL, 0.0)), 4)
        offtopic_relevance = round(float(rel_scores.get(OFFTOPIC_RELEVANCE_LABEL, 0.0)), 4)
        group_scores["off_topic"] = max(group_scores.get("off_topic", 0.0), offtopic_relevance)

        content_specs = [spec for spec in self.domain_specs if spec.tier != "OFF_TOPIC"]
        max_mwi_score = max(group_scores.get(spec.domain_id, 0.0) for spec in content_specs)

        high_ids = tuple(
            spec.domain_id
            for spec in content_specs
            if group_scores.get(spec.domain_id, 0.0) >= self.t_high
        )
        maybe_ids = tuple(
            spec.domain_id
            for spec in content_specs
            if group_scores.get(spec.domain_id, 0.0) >= self.t_maybe
        )

        # 1. Off-topic check (unchanged rule: low MWI content signal + off-topic relevance)
        if (
            not has_mwi_entity
            and max_mwi_score < self.t_low
            and (
                work_relevance < self.work_relevance_min
                or group_scores["off_topic"] >= self.t_high
            )
        ):
            self.off_topic_cache.record(cleaned)
            return IntentGateResult(
                allow_retrieval=False,
                decision="DENY_OFF_TOPIC",
                reason="This question appears unrelated to MWI internal operations or company knowledge.",
                scores=group_scores,
                matched_high_domains=high_ids,
                matched_maybe_domains=maybe_ids,
                work_relevance=work_relevance,
            )

        # 2. Top-group-first + margin decision tree across all content groups
        top_spec, top_score = max(
            ((spec, group_scores[spec.domain_id]) for spec in content_specs),
            key=lambda item: item[1],
        )

        if top_score < self.t_low:
            return IntentGateResult(
                allow_retrieval=True,
                decision="ALLOW",
                reason="No strong domain signal detected; forwarding to permission-enforced retrieval.",
                scores=group_scores,
                matched_high_domains=high_ids,
                matched_maybe_domains=maybe_ids,
                work_relevance=work_relevance,
            )

        if top_spec.is_authorized(context):
            return IntentGateResult(
                allow_retrieval=True,
                decision="ALLOW",
                reason=f"Top-scoring domain ({top_spec.domain_id}) is authorized for this role.",
                scores=group_scores,
                matched_high_domains=high_ids,
                matched_maybe_domains=maybe_ids,
                work_relevance=work_relevance,
            )

        best_authorized = max(
            (
                group_scores[spec.domain_id]
                for spec in content_specs
                if spec.is_authorized(context)
            ),
            default=0.0,
        )

        if best_authorized >= self.t_low and (top_score - best_authorized) < self.margin:
            return IntentGateResult(
                allow_retrieval=True,
                decision="ALLOW",
                reason="Plausibly mixed or competing authorized domain; forwarding to per-item filtering.",
                scores=group_scores,
                matched_high_domains=high_ids,
                matched_maybe_domains=maybe_ids,
                work_relevance=work_relevance,
            )

        if top_score >= self.t_maybe:
            return IntentGateResult(
                allow_retrieval=False,
                decision="DENY_UNAUTHORIZED",
                reason="Your current role does not have permission to access information in that domain.",
                scores=group_scores,
                matched_high_domains=high_ids,
                matched_maybe_domains=maybe_ids,
                work_relevance=work_relevance,
            )

        return IntentGateResult(
            allow_retrieval=True,
            decision="ALLOW",
            reason="Low-confidence restricted signal; forwarding to permission-enforced retrieval.",
            scores=group_scores,
            matched_high_domains=high_ids,
            matched_maybe_domains=maybe_ids,
            work_relevance=work_relevance,
        )
