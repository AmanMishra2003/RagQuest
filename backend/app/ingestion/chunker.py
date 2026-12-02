"""Orchestrator functions for multi-source chunking and token-budget enforcement."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Sequence

from langchain_core.documents import Document

from app.config import settings
from app.ingestion.documents_loader import load_and_chunk_documents
from app.ingestion.emails_loader import load_and_chunk_emails
from app.ingestion.schema import validate_chroma_metadata
from app.ingestion.slack_loader import load_and_chunk_slack
from app.services.embedding_manager import EmbeddingManager
from app.services.model_manager import ModelManager


def _split_oversized_text_by_tokens(
    text: str,
    model_manager: ModelManager,
    max_tokens: int,
) -> list[str]:
    """Sub-split a chunk on whitespace/characters when dense tokens exceed max_seq_length."""
    if model_manager.count_tokens(text) <= max_tokens:
        return [text]

    lines = text.splitlines()
    # Keep first line as provenance header if formatted with [TAG: ...]
    header = lines[0] if lines and lines[0].startswith("[") else ""
    body_text = "\n".join(lines[1:]).strip() if header and len(lines) > 1 else text

    words = body_text.split()
    pieces: list[str] = []
    current: list[str] = []

    def _format(items: list[str]) -> str:
        body = " ".join(items).strip()
        return f"{header}\n{body}" if header else body

    for word in words:
        if current and model_manager.count_tokens(_format([*current, word])) > max_tokens:
            pieces.append(_format(current))
            current = [word]
        else:
            current.append(word)

        # Guard against an unbroken single token (e.g., long hash/URL/separator)
        if len(current) == 1 and model_manager.count_tokens(_format(current)) > max_tokens:
            single = current.pop()
            step = max(32, len(single) // 2)
            for pos in range(0, len(single), step):
                part = single[pos : pos + step]
                pieces.append(f"{header}\n{part}" if header else part)

    if current:
        pieces.append(_format(current))

    return pieces


def enforce_token_limit(
    documents: Sequence[Document],
    model_manager: ModelManager,
    max_tokens: int | None = None,
) -> list[Document]:
    """Ensure every chunk fits within the embedding model's verified max_seq_length."""
    limit = max_tokens or model_manager.get_max_seq_length()
    normalized: list[Document] = []
    sub_counters: dict[str, int] = {}

    for doc in documents:
        parts = _split_oversized_text_by_tokens(doc.page_content, model_manager, limit)
        source_id = str(doc.metadata["source_id"])
        for part in parts:
            idx = sub_counters.get(source_id, 0)
            sub_counters[source_id] = idx + 1
            meta = dict(doc.metadata)
            meta["chunk_index"] = idx
            meta["chunk_id"] = f"{source_id}::chunk_{idx}"
            validate_chroma_metadata(meta)
            normalized.append(Document(page_content=part, metadata=meta))

    return normalized


def chunk_all_sources(
    *,
    documents_dir: Path | None = None,
    emails_json_path: Path | None = None,
    attachments_dir: Path | None = None,
    slack_dir: Path | None = None,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
    model_manager: ModelManager | None = None,
    enforce_tokens: bool = True,
) -> list[Document]:
    """Load and chunk documents, emails (+attachments), and Slack into normalized Documents."""
    doc_chunks = load_and_chunk_documents(
        documents_dir,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    email_chunks = load_and_chunk_emails(
        emails_json_path,
        attachments_dir,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    slack_chunks = load_and_chunk_slack(
        slack_dir,
        max_window_chars=max(chunk_size, settings.slack_window_max_chars),
    )

    combined = [*doc_chunks, *email_chunks, *slack_chunks]
    if enforce_tokens:
        manager = model_manager or ModelManager()
        combined = enforce_token_limit(combined, manager)
    return combined


def summarize_chunks(
    documents: Sequence[Document],
    embedding_manager: EmbeddingManager | None = None,
) -> dict[str, Any]:
    """Compute counts, character distributions, and optional token-budget verification."""
    by_source = Counter(doc.metadata.get("source_type", "unknown") for doc in documents)
    by_format = Counter(
        doc.metadata.get("file_format") or doc.metadata.get("source_type", "unknown")
        for doc in documents
    )
    by_tier = Counter(doc.metadata.get("access_tier", "unknown") for doc in documents)
    char_lengths = [len(doc.page_content) for doc in documents]
    total = len(documents)

    summary: dict[str, Any] = {
        "total_chunks": total,
        "by_source_type": dict(by_source),
        "by_format": dict(by_format),
        "by_access_tier": dict(by_tier),
        "min_chars": min(char_lengths) if total else 0,
        "max_chars": max(char_lengths) if total else 0,
        "avg_chars": round(sum(char_lengths) / total, 2) if total else 0.0,
    }
    if embedding_manager is not None:
        summary["token_budget"] = embedding_manager.validate_token_lengths(documents)
    return summary
