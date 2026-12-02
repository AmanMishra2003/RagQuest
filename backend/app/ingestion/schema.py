"""Shared Document metadata schema, Chroma primitive checks, and text splitting."""

from __future__ import annotations

import re
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings

CHROMA_PRIMITIVE_TYPES = (str, int, float, bool)
DEFAULT_SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


def slugify_section(section_title: str) -> str:
    """Convert a section title into a stable URL/citation-safe slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", section_title.strip().lower()).strip("-")
    return cleaned[:64] or "overview"


def validate_chroma_metadata(metadata: dict[str, Any]) -> None:
    """Ensure every metadata value is a Chroma-supported primitive type."""
    for key, value in metadata.items():
        if not isinstance(value, CHROMA_PRIMITIVE_TYPES):
            raise TypeError(
                f"Metadata field '{key}' must be str/int/float/bool, got {type(value).__name__}"
            )


def build_chunk_metadata(
    *,
    source_type: str,
    source_id: str,
    chunk_index: int,
    title: str,
    citation_tag: str,
    access_tier: str = settings.unassigned_access_tier,
    required_scope: str = "",
    scope_match_mode: str = "",
    allowed_emp_ids: str = "",
    member_emp_ids: str = "",
    participant_emp_ids: str = "",
    is_restricted: bool = False,
    vp_read_allowed: bool = True,
    contains_secrets: bool = False,
    sensitivity: str = "",
    extra: dict[str, Any] | None = None,
) -> dict[str, str | int | float | bool]:
    """Construct validated, primitive-only metadata for a LangChain Document chunk."""
    allowed_tiers = (*settings.valid_access_tiers, settings.unassigned_access_tier)
    if access_tier not in allowed_tiers:
        raise ValueError(f"Unsupported access_tier '{access_tier}'; expected one of {allowed_tiers}")

    metadata: dict[str, Any] = {
        "source_type": source_type,
        "source_id": source_id,
        "chunk_id": f"{source_id}::chunk_{chunk_index}",
        "chunk_index": chunk_index,
        "title": title,
        "citation_tag": citation_tag,
        "access_tier": access_tier,
        "required_scope": required_scope,
        "scope_match_mode": scope_match_mode,
        "allowed_emp_ids": allowed_emp_ids,
        "member_emp_ids": member_emp_ids,
        "participant_emp_ids": participant_emp_ids,
        "is_restricted": is_restricted,
        "vp_read_allowed": vp_read_allowed,
        "contains_secrets": contains_secrets,
        "sensitivity": sensitivity,
    }
    if extra:
        for key, value in extra.items():
            if value is not None:
                metadata[key] = value

    validate_chroma_metadata(metadata)
    return metadata


def split_text_with_prefix(
    body_text: str,
    prefix: str = "",
    *,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
    separators: list[str] | None = None,
) -> list[str]:
    """Split body_text cleanly and prepend a provenance prefix to every chunk."""
    normalized = body_text.strip()
    if not normalized:
        return []

    clean_prefix = prefix.strip()
    overhead = len(clean_prefix) + 1 if clean_prefix else 0
    effective_size = max(220, chunk_size - overhead)
    effective_overlap = min(chunk_overlap, max(0, effective_size // 3))

    if len(normalized) <= effective_size:
        return [f"{clean_prefix}\n{normalized}" if clean_prefix else normalized]

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=effective_size,
        chunk_overlap=effective_overlap,
        separators=separators or DEFAULT_SEPARATORS,
    )
    parts = [part.strip() for part in splitter.split_text(normalized) if part.strip()]
    if not clean_prefix:
        return parts
    return [f"{clean_prefix}\n{part}" for part in parts]
