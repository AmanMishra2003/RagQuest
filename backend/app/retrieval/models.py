"""Shared data models for parallel retrieval branches and evidence aggregation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

BranchName = Literal["vector", "sql", "logs"]
SourceType = Literal["document", "email", "slack", "sql", "log"]


@dataclass(frozen=True)
class RetrievedItem:
    """Normalized, citation-preserving evidence item returned by any retrieval branch."""

    item_id: str
    branch: BranchName
    source_type: SourceType
    source_id: str
    title: str
    citation_tag: str
    content: str
    score: float
    cosine_similarity: float | None = None
    reranker_score: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_source_descriptor(self) -> dict[str, Any]:
        """Serialize item into the ChatBuddy frontend SourceCard / SourceViewer shape."""
        compact = " ".join(self.content.splitlines()).strip()
        snippet = compact[:220] + ("..." if len(compact) > 220 else "")
        score_parts = [self.branch.upper(), self.citation_tag]
        if self.reranker_score is not None and self.cosine_similarity is not None:
            score_parts.append(
                f"rerank {self.reranker_score:.2f} · cos {self.cosine_similarity:.2f}"
            )
        return {
            "source_id": self.source_id,
            "type": self.source_type,
            "title": self.title,
            "subtitle": " · ".join(score_parts),
            "citation": self.citation_tag,
            "snippet": snippet,
            "content": self.content,
            "page_number": self.metadata.get("page_number"),
            "isPreview": False,
        }


@dataclass(frozen=True)
class RetrievalResult:
    """Merged, post-retrieval verified output from Vector, SQLite, and Logs branches."""

    items: tuple[RetrievedItem, ...]
    branch_counts: dict[str, int]
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def total_count(self) -> int:
        return len(self.items)

    def format_merged_summary(self) -> str:
        """Render a readable merged retrieval summary for pre-LLM UI verification."""
        counts_line = (
            f"Merged Retrieval Evidence ({self.total_count} authorized items — "
            f"Vector: {self.branch_counts.get('vector', 0)}, "
            f"SQLite: {self.branch_counts.get('sql', 0)}, "
            f"Logs: {self.branch_counts.get('logs', 0)})"
        )
        if not self.items:
            return (
                f"{counts_line}\n\n"
                "No authorized matching evidence was found across documents, emails, Slack, SQLite, or logs."
            )

        lines = [counts_line, ""]
        for idx, item in enumerate(self.items, start=1):
            compact = " ".join(item.content.splitlines()).strip()
            preview = compact[:240] + ("..." if len(compact) > 240 else "")
            if item.reranker_score is not None and item.cosine_similarity is not None:
                score_info = f"rerank {item.reranker_score:.2f}, cos {item.cosine_similarity:.2f}"
            else:
                score_info = f"score {item.score:.2f}"
            lines.append(
                f"{idx}. [{item.branch.upper()}] {item.citation_tag} — {item.title} ({score_info})\n   {preview}"
            )
        return "\n".join(lines)
