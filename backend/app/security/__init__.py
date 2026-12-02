"""Security guardrails and zero-shot query intent & permission gate."""

from app.security.intent_gate import (
    DEFAULT_DOMAIN_SPECS,
    IntentDomainSpec,
    IntentGateResult,
    OffTopicQueryCache,
    ZeroShotIntentGate,
)

__all__ = [
    "DEFAULT_DOMAIN_SPECS",
    "IntentDomainSpec",
    "IntentGateResult",
    "OffTopicQueryCache",
    "ZeroShotIntentGate",
]
