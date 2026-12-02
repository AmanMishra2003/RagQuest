"""Authorized evidence grouping, final access check, and indirect-injection-safe prompt packing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.access import EmployeeAccessContext
from app.retrieval import RetrievalResult, RetrievedItem, verify_item_authorized

TAG_ESCAPE_RE = re.compile(r"</?(?:evidence|system|instruction|prompt)[^>]*>", re.IGNORECASE)

GROUP_KEY_BY_SOURCE_TYPE: dict[str, str] = {
    "document": "documents",
    "sql": "sql",
    "log": "logs",
    "email": "emails",
    "slack": "slack",
}


def sanitize_untrusted_evidence(text: str) -> str:
    """Neutralize XML-like delimiter tags inside untrusted retrieved content."""
    return TAG_ESCAPE_RE.sub("[filtered-tag]", text).strip()


@dataclass(frozen=True)
class GenerationContext:
    """Final verified evidence bundle passed to the LLM and citation verifier."""

    authorized_items: tuple[RetrievedItem, ...]
    allowed_citations: frozenset[str]
    evidence_prompt: str
    grouped_evidence: dict[str, list[dict[str, Any]]]


def build_generation_context(
    context: EmployeeAccessContext,
    retrieval: RetrievalResult,
) -> GenerationContext:
    """Re-verify every retrieved item and construct delimited untrusted evidence blocks."""
    verified_items: list[RetrievedItem] = []
    grouped: dict[str, list[dict[str, Any]]] = {
        "documents": [],
        "sql": [],
        "logs": [],
        "emails": [],
        "slack": [],
    }
    prompt_blocks: list[str] = []

    for item in retrieval.items:
        # Mandatory final authorization assertion immediately before LLM prompt construction
        if not verify_item_authorized(item, context):
            continue
        verified_items.append(item)
        group_key = GROUP_KEY_BY_SOURCE_TYPE.get(item.source_type, "documents")
        grouped[group_key].append(item.to_source_descriptor())

        clean_body = sanitize_untrusted_evidence(item.content)
        extra_attrs = ""
        if item.source_type == "slack" and item.metadata.get("message_ids"):
            extra_attrs = f' message_ids="{item.metadata["message_ids"]}"'
        prompt_blocks.append(
            f'<evidence index="{len(verified_items)}" source_type="{item.source_type}" '
            f'source_id="{item.source_id}" citation="{item.citation_tag}"'
            f'{extra_attrs} title="{sanitize_untrusted_evidence(item.title)}">\n'
            f"{clean_body}\n"
            f"</evidence>"
        )

    allowed_set: set[str] = set()
    for item in verified_items:
        allowed_set.add(" ".join(item.citation_tag.split()))
        if item.source_type == "document":
            allowed_set.add(f"[DOC: {item.source_id}]")
            page_num = item.metadata.get("page_number")
            if page_num:
                allowed_set.add(f"[DOC: {item.source_id}#p{page_num}]")
        elif item.source_type == "slack":
            raw_ids = str(item.metadata.get("message_ids", ""))
            for mid in raw_ids.split(","):
                cleaned_mid = mid.strip()
                if cleaned_mid:
                    allowed_set.add(f"[SLACK: {cleaned_mid}]")
        elif item.source_type == "email":
            allowed_set.add(f"[EMAIL: {item.source_id}]")

    allowed_citations = frozenset(allowed_set)
    evidence_prompt = "\n\n".join(prompt_blocks) if prompt_blocks else "<no_authorized_evidence />"

    return GenerationContext(
        authorized_items=tuple(verified_items),
        allowed_citations=allowed_citations,
        evidence_prompt=evidence_prompt,
        grouped_evidence=grouped,
    )
