"""LLM context builder and NVIDIA Nemotron answer generation package."""

from app.llm.context_builder import (
    GenerationContext,
    build_generation_context,
    sanitize_untrusted_evidence,
)
from app.llm.generator import (
    AnswerGenerator,
    GeminiAnswerGenerator,
    GenerationResponse,
    build_structured_evidence_fallback,
)

__all__ = [
    "AnswerGenerator",
    "GeminiAnswerGenerator",
    "GenerationContext",
    "GenerationResponse",
    "build_generation_context",
    "build_structured_evidence_fallback",
    "sanitize_untrusted_evidence",
]
